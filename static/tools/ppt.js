(() => {
  const esc = (s) => window.SRITTools.escapeHtml(s);

  const THEME_STYLES = {
    cobalt: { bg: '#f8f9fc', darkBg: '#0f2242', primary: '#1857c0', ink: '#141d2e', muted: '#526075', soft: '#eaf1fc' },
    slate: { bg: '#faf8f5', darkBg: '#1b222c', primary: '#234e70', ink: '#181f29', muted: '#5a6472', soft: '#eef2f6' },
    emerald: { bg: '#f7faf8', darkBg: '#0d2d26', primary: '#0f6b54', ink: '#11221e', muted: '#4e635d', soft: '#e8f5f0' },
  };

  window.PptApp = {
    sourceMode: 'topic',
    theme: 'cobalt',
    currentDeckId: null,
    currentDeck: null,
    selectedIndex: 0,
    seminarDrafts: [],
    dirty: false,

    async init() {
      window.SRITTools.mountHeader('ppt');
      await this.loadSeminarDrafts();

      // Check query string (?draftId=...) from Seminar "Create PPT from this report"
      const params = new URLSearchParams(window.location.search);
      const draftId = params.get('draftId');
      if (draftId) {
        this.setSourceMode('seminar');
        const sel = document.getElementById('fSeminarDraft');
        if (sel) {
          sel.value = draftId;
          await this.onSeminarDraftChange(draftId);
        }
      }

      document.addEventListener('keydown', (ev) => {
        if (!this.currentDeck || !this.currentDeck.slides || !this.currentDeck.slides.length) return;
        const tag = (ev.target && ev.target.tagName || '').toLowerCase();
        if (tag === 'input' || tag === 'textarea' || tag === 'select' || ev.target.isContentEditable) return;
        if (ev.key === 'ArrowLeft') { ev.preventDefault(); this.stepSlide(-1); }
        else if (ev.key === 'ArrowRight') { ev.preventDefault(); this.stepSlide(1); }
      });
    },

    setStatus(text, cls = 'pill') {
      const p = document.getElementById('pptStatusPill');
      if (!p) return;
      p.textContent = text;
      p.className = cls;
    },

    showAlert(msg) {
      const box = document.getElementById('pptAlertBox');
      if (!msg) {
        box.classList.add('hidden');
        return;
      }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    showNotice(msg) {
      const box = document.getElementById('pptNoticeBox');
      if (!msg) {
        box.classList.add('hidden');
        return;
      }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    setSourceMode(mode) {
      this.sourceMode = mode;
      document.getElementById('modeTopicBtn').className = mode === 'topic' ? 'btn btn-primary btn-sm' : 'btn btn-secondary btn-sm';
      document.getElementById('modeSeminarBtn').className = mode === 'seminar' ? 'btn btn-primary btn-sm' : 'btn btn-secondary btn-sm';
      document.getElementById('seminarDraftWrap').classList.toggle('hidden', mode !== 'seminar');
    },

    setTheme(theme) {
      this.theme = theme;
      document.querySelectorAll('.theme-chip').forEach((el) => {
        el.classList.toggle('selected', el.getAttribute('data-theme') === theme);
      });
      if (this.currentDeck) {
        this.currentDeck.theme = theme;
        this.dirty = true;
        this.renderPreview();
      }
    },

    async loadSeminarDrafts() {
      try {
        const res = await fetch('/api/tools/assignments/drafts', { credentials: 'same-origin', cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        this.seminarDrafts = (data.drafts || []).filter((d) => d.reportType === 'seminar');
        const sel = document.getElementById('fSeminarDraft');
        if (!sel) return;
        sel.innerHTML = '<option value="">Choose a saved Seminar draft...</option>' +
          this.seminarDrafts.map((d) => `<option value="${esc(d.id)}">${esc(d.title || 'Untitled Seminar')} (${esc(d.academicYear || 'No Year')})</option>`).join('');
      } catch (e) {}
    },

    async onSeminarDraftChange(draftId) {
      if (!draftId) return;
      try {
        const res = await fetch(`/api/tools/assignments/drafts/${encodeURIComponent(draftId)}`, {
          credentials: 'same-origin',
          cache: 'no-store',
        });
        if (!res.ok) return;
        const bundle = await res.json();
        const d = bundle.draft || {};
        if (d.title) document.getElementById('fPptTopic').value = d.title;
        if (d.courseTitle) document.getElementById('fPptCourse').value = d.courseTitle;
        if (d.studentName) document.getElementById('fPptPresenter').value = d.studentName;
        if (d.rollNumber) document.getElementById('fPptRoll').value = d.rollNumber;
        if (d.department) document.getElementById('fPptDept').value = d.department;
      } catch (e) {}
    },

    async generateDeck() {
      const topic = document.getElementById('fPptTopic').value.trim();
      const sourceDraftId = this.sourceMode === 'seminar' ? (document.getElementById('fSeminarDraft').value || null) : null;
      if (!topic && !sourceDraftId) {
        this.showAlert('Please enter a presentation topic or select a saved Seminar draft.');
        return;
      }
      this.showAlert('');
      this.showNotice('');

      const btn = document.getElementById('generateDeckBtn');
      btn.disabled = true;
      btn.textContent = 'Generating...';
      this.setStatus('Generating...', 'pill pill-accent');

      try {
        const payload = {
          sourceDraftId,
          topic,
          courseTitle: document.getElementById('fPptCourse').value.trim(),
          presenterName: document.getElementById('fPptPresenter').value.trim(),
          presenterRoll: document.getElementById('fPptRoll').value.trim().toUpperCase(),
          department: document.getElementById('fPptDept').value.trim(),
          slideCount: parseInt(document.getElementById('fSlideCount').value, 10) || 8,
          simplicity: document.getElementById('fSimplicity').value,
          tone: document.getElementById('fTone').value,
          notes: document.getElementById('fPptNotes').value.trim(),
        };

        const res = await fetch('/api/tools/ppt/generate', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          const msg = (data.detail && data.detail.message) || data.detail || 'Could not generate presentation.';
          throw new Error(msg);
        }

        this.currentDeckId = data.id;
        this.currentDeck = data.deck;
        this.currentDeck.theme = this.theme;
        this.selectedIndex = 0;
        this.dirty = this.theme !== 'cobalt';

        if (this.theme !== 'cobalt') {
          await this.saveDeck(true);
        }

        if (data.notice) this.showNotice(data.notice);
        this.setStatus(`${this.currentDeck.slides.length} slides ready`, 'pill pill-safe');
        this.renderDeckWorkspace();
      } catch (err) {
        this.setStatus('Error', 'pill pill-danger');
        this.showAlert(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = 'Generate Presentation';
      }
    },

    renderDeckWorkspace() {
      const hasDeck = !!(this.currentDeck && Array.isArray(this.currentDeck.slides) && this.currentDeck.slides.length);
      document.getElementById('slideEditorCard').classList.toggle('hidden', !hasDeck);
      document.getElementById('topExportPptBtn').classList.toggle('hidden', !hasDeck);
      document.getElementById('mainExportPptBtn').classList.toggle('hidden', !hasDeck);
      document.getElementById('previewNavBtns').classList.toggle('hidden', !hasDeck);
      document.getElementById('speakerNotesPreview').classList.toggle('hidden', !hasDeck);
      if (!hasDeck) return;

      const slides = this.currentDeck.slides;
      if (this.selectedIndex >= slides.length) this.selectedIndex = slides.length - 1;
      if (this.selectedIndex < 0) this.selectedIndex = 0;

      document.getElementById('deckSlideCountBadge').textContent = String(slides.length);
      const strip = document.getElementById('slideThumbStrip');
      strip.innerHTML = slides.map((s, idx) => `
        <button type="button" class="slide-thumb ${idx === this.selectedIndex ? 'active' : ''}" onclick="PptApp.selectSlide(${idx})">
          <span class="mono" style="font-size:0.68rem;color:var(--accent-ink);font-weight:700;">#${idx + 1} · ${esc(s.layout || 'content')}</span>
          <span style="font-size:0.75rem;font-weight:700;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(s.title || 'Untitled')}</span>
        </button>`).join('');

      this.populateEditor();
      this.renderPreview();
    },

    selectSlide(idx) {
      this.selectedIndex = idx;
      this.renderDeckWorkspace();
    },

    stepSlide(delta) {
      if (!this.currentDeck || !this.currentDeck.slides.length) return;
      const next = this.selectedIndex + delta;
      if (next >= 0 && next < this.currentDeck.slides.length) {
        this.selectedIndex = next;
        this.renderDeckWorkspace();
      }
    },

    populateEditor() {
      const s = this.currentDeck.slides[this.selectedIndex];
      if (!s) return;
      document.getElementById('editingSlideLabel').textContent = `Editing Slide ${this.selectedIndex + 1} of ${this.currentDeck.slides.length}`;
      document.getElementById('edSlideTitle').value = s.title || '';
      document.getElementById('edSlideSubtitle').value = s.subtitle || '';
      document.getElementById('edSlideLayout').value = s.layout || 'content';
      document.getElementById('edSlideBullets').value = (s.bullets || []).join('\n');
      document.getElementById('edSlideNotes').value = s.speakerNotes || '';

      const isTwoCol = (s.layout || 'content') === 'two_column';
      document.getElementById('twoColFields').classList.toggle('hidden', !isTwoCol);
      if (isTwoCol) {
        document.getElementById('edLeftHeading').value = s.leftHeading || 'Key Points';
        document.getElementById('edRightHeading').value = s.rightHeading || 'Implications & Practice';
        document.getElementById('edLeftBullets').value = (s.leftBullets || []).join('\n');
        document.getElementById('edRightBullets').value = (s.rightBullets || []).join('\n');
      }
    },

    updateSlideField(key, value) {
      if (!this.currentDeck) return;
      const s = this.currentDeck.slides[this.selectedIndex];
      s[key] = value;
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      if (key === 'layout') this.populateEditor();
      if (key === 'title' || key === 'layout') this.renderDeckWorkspace();
      else this.renderPreview();
    },

    updateSlideBullets(text) {
      if (!this.currentDeck) return;
      const s = this.currentDeck.slides[this.selectedIndex];
      s.bullets = text.split('\n').map((x) => x.trim()).filter(Boolean);
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      this.renderPreview();
    },

    updateColBullets(key, text) {
      if (!this.currentDeck) return;
      const s = this.currentDeck.slides[this.selectedIndex];
      s[key] = text.split('\n').map((x) => x.trim()).filter(Boolean);
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      this.renderPreview();
    },

    moveSlide(delta) {
      const slides = this.currentDeck && this.currentDeck.slides;
      if (!slides) return;
      const target = this.selectedIndex + delta;
      if (target < 0 || target >= slides.length) return;
      const [item] = slides.splice(this.selectedIndex, 1);
      slides.splice(target, 0, item);
      this.selectedIndex = target;
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      this.renderDeckWorkspace();
    },

    addSlide() {
      const slides = this.currentDeck && this.currentDeck.slides;
      if (!slides || slides.length >= 20) {
        this.showAlert('Maximum 20 slides per presentation.');
        return;
      }
      const insertAt = Math.max(1, slides.length - 1);
      slides.splice(insertAt, 0, {
        title: `New Slide ${insertAt + 1}`,
        subtitle: '',
        layout: 'content',
        bullets: ['Key concept point 1', 'Supporting technical detail 2', 'Practical implication 3'],
        speakerNotes: 'Explain the key concept and connect it to the main presentation theme.',
      });
      this.selectedIndex = insertAt;
      this.currentDeck.slideCount = slides.length;
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      this.renderDeckWorkspace();
    },

    removeCurrentSlide() {
      const slides = this.currentDeck && this.currentDeck.slides;
      if (!slides || slides.length <= 4) {
        this.showAlert('Minimum 4 slides required per presentation.');
        return;
      }
      slides.splice(this.selectedIndex, 1);
      this.currentDeck.slideCount = slides.length;
      if (this.selectedIndex >= slides.length) this.selectedIndex = slides.length - 1;
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      this.renderDeckWorkspace();
    },

    async saveDeck(silent = false) {
      if (!this.currentDeckId || !this.currentDeck) return;
      try {
        const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(this.currentDeckId)}`, {
          method: 'PUT',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: this.currentDeck.title,
            slideCount: this.currentDeck.slides.length,
            simplicity: this.currentDeck.simplicity,
            tone: this.currentDeck.tone,
            theme: this.theme,
            slides: this.currentDeck.slides,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not save presentation.');
        this.currentDeck = data.deck;
        this.dirty = false;
        if (!silent) this.setStatus('Saved', 'pill pill-safe');
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    async regenerateCurrentSlide() {
      if (!this.currentDeckId) return;
      const guidance = prompt('Optional guidance for regenerating this slide with AI (e.g., "add concrete metrics", "simplify into 3 bullets"):');
      if (guidance === null) return;
      if (this.dirty) await this.saveDeck(true);
      this.setStatus('Regenerating slide with AI...', 'pill pill-accent');
      try {
        const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(this.currentDeckId)}/regenerate-slide`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ slideIndex: this.selectedIndex, guidance: guidance.trim() }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error((data.detail && data.detail.message) || data.detail || 'Slide regeneration failed.');
        this.currentDeck = data.deck;
        this.dirty = false;
        this.setStatus(data.aiUsed ? 'Slide regenerated with AI' : 'Slide regenerated', 'pill pill-safe');
        this.renderDeckWorkspace();
      } catch (err) {
        this.setStatus('Error', 'pill pill-danger');
        this.showAlert(err.message);
      }
    },

    renderPreview() {
      const host = document.getElementById('slideStageHost');
      const meta = document.getElementById('previewSlideMeta');
      const notesEl = document.getElementById('speakerNotesPreviewText');
      const deck = this.currentDeck;
      if (!deck || !deck.slides.length) return;

      const idx = this.selectedIndex;
      const s = deck.slides[idx];
      const total = deck.slides.length;
      const th = THEME_STYLES[this.theme] || THEME_STYLES.cobalt;
      const layout = s.layout || 'content';
      const isDark = (idx === 0 && layout === 'title') || (idx === total - 1 && layout === 'closing');

      meta.textContent = `Slide ${idx + 1} of ${total} · ${deck.simplicity} · ${deck.tone} · ${this.theme}`;
      notesEl.textContent = s.speakerNotes || '(No speaker notes for this slide)';

      let bodyHtml = '';
      if (isDark && idx === 0) {
        const presenter = deck.presenterName ? `${deck.presenterName}${deck.presenterRoll ? ` (${deck.presenterRoll})` : ''}` : '';
        bodyHtml = `
          <div style="border-left:5px solid ${th.primary};padding-left:14px;margin-top:auto;">
            <div style="font-size:1.25rem;font-weight:800;color:#fff;line-height:1.2;">${esc(s.title)}</div>
            ${s.subtitle ? `<div style="font-size:0.82rem;color:#c8d7ee;margin-top:6px;">${esc(s.subtitle)}</div>` : ''}
          </div>
          <div style="margin-top:auto;font-size:0.74rem;color:#a9bcd8;display:flex;flex-direction:column;gap:2px;">
            ${presenter ? `<strong style="color:#fff;">${esc(presenter)}</strong>` : ''}
            ${deck.department ? `<span>${esc(deck.department)}</span>` : ''}
            <span>Srinivasa Ramanujan Institute of Technology (Autonomous)</span>
          </div>`;
      } else if (isDark) {
        bodyHtml = `
          <div style="margin:auto;text-align:center;display:flex;flex-direction:column;gap:8px;max-width:88%;">
            <div style="font-size:1.3rem;font-weight:800;color:#fff;">${esc(s.title)}</div>
            ${(s.bullets || []).slice(0, 5).map((b) => `<div style="font-size:0.82rem;color:#d2dff2;">${esc(b)}</div>`).join('')}
          </div>`;
      } else {
        let inner = '';
        if (layout === 'two_column') {
          const lb = (s.leftBullets && s.leftBullets.length) ? s.leftBullets : (s.bullets || []).slice(0, Math.ceil((s.bullets || []).length / 2));
          const rb = (s.rightBullets && s.rightBullets.length) ? s.rightBullets : (s.bullets || []).slice(Math.ceil((s.bullets || []).length / 2));
          inner = `
            <div class="slide-two-col">
              <div class="slide-col-box">
                <div style="font-size:0.76rem;font-weight:800;color:${th.primary};margin-bottom:4px;">${esc(s.leftHeading || 'Key Points')}</div>
                <ul class="slide-bullets" style="color:${th.ink};">${lb.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
              </div>
              <div class="slide-col-box">
                <div style="font-size:0.76rem;font-weight:800;color:${th.primary};margin-bottom:4px;">${esc(s.rightHeading || 'Implications & Practice')}</div>
                <ul class="slide-bullets" style="color:${th.ink};">${rb.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
              </div>
            </div>`;
        } else if (layout === 'table' && s.table && Array.isArray(s.table.headers) && s.table.headers.length) {
          inner = `
            <table class="slide-table">
              <thead><tr>${s.table.headers.map((h) => `<th style="background:${th.primary};color:#fff;">${esc(h)}</th>`).join('')}</tr></thead>
              <tbody>${(s.table.rows || []).map((rw) => `<tr>${rw.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody>
            </table>`;
        } else if (layout === 'diagram' && s.diagram && Array.isArray(s.diagram.nodes) && s.diagram.nodes.length) {
          inner = `
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px;background:${th.soft};border-radius:8px;">
              ${s.diagram.nodes.map((nd, ni) => `${ni > 0 ? '<span style="font-weight:800;">→</span>' : ''}<span style="padding:4px 8px;border-radius:6px;background:#fff;border:1px solid ${th.primary};font-size:0.72rem;font-weight:700;color:${th.ink};">${esc(nd.label || nd.id)}</span>`).join('')}
            </div>
            <ul class="slide-bullets" style="color:${th.ink};margin-top:4px;">${(s.bullets || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
        } else {
          inner = `<div class="slide-col-box" style="flex:1;"><ul class="slide-bullets" style="color:${th.ink};">${(s.bullets || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
        }

        bodyHtml = `
          <div style="border-bottom:1.5px solid rgba(0,0,0,0.12);padding-bottom:6px;">
            <div style="font-size:1.05rem;font-weight:800;color:${th.ink};">${esc(s.title)}</div>
            ${s.subtitle ? `<div style="font-size:0.72rem;color:${th.muted};">${esc(s.subtitle)}</div>` : ''}
          </div>
          ${inner}`;
      }

      host.innerHTML = `
        <div class="slide-stage" style="background:${isDark ? th.darkBg : th.bg};color:${isDark ? '#fff' : th.ink};">
          ${!isDark ? `<div style="height:5px;background:${th.primary};"></div>` : ''}
          <div class="slide-stage-body">${bodyHtml}</div>
          <div class="slide-stage-footer" style="color:${isDark ? '#b8c7df' : th.muted};">
            <span>${esc(deck.title || '')}</span>
            <span class="mono">Slide ${idx + 1} / ${total}</span>
          </div>
        </div>`;
    },

    async exportPptx() {
      if (!this.currentDeckId) return;
      if (this.dirty) await this.saveDeck(true);
      this.setStatus('Building .pptx...', 'pill pill-accent');
      try {
        const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(this.currentDeckId)}/export/pptx`, {
          method: 'POST',
          credentials: 'same-origin',
        });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(data.detail || 'Could not export PowerPoint.');
        }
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
      }
    },

    async openDecksModal() {
      const list = document.getElementById('savedDecksList');
      list.innerHTML = '<div class="field-hint">Loading saved decks...</div>';
      document.getElementById('savedDecksModal').classList.remove('hidden');
      try {
        const res = await fetch('/api/tools/ppt/decks', { credentials: 'same-origin', cache: 'no-store' });
        const data = await res.json();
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
              <button type="button" class="btn btn-primary btn-sm" onclick="PptApp.loadDeck('${esc(d.id)}')">Open</button>
              <button type="button" class="btn btn-danger-soft btn-sm" onclick="PptApp.deleteDeck('${esc(d.id)}')">Delete</button>
            </div>
          </div>`).join('');
      } catch (err) {
        list.innerHTML = `<div class="alert alert-error">${esc(err.message)}</div>`;
      }
    },

    closeDecksModal() {
      document.getElementById('savedDecksModal').classList.add('hidden');
    },

    async loadDeck(deckId) {
      try {
        const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}`, { credentials: 'same-origin', cache: 'no-store' });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Could not open deck.');
        this.currentDeckId = data.id;
        this.currentDeck = data.deck;
        this.theme = data.deck.theme || 'cobalt';
        this.setTheme(this.theme);
        document.getElementById('fPptTopic').value = data.deck.title || '';
        document.getElementById('fPptCourse').value = data.deck.courseTitle || '';
        document.getElementById('fPptPresenter').value = data.deck.presenterName || '';
        document.getElementById('fPptRoll').value = data.deck.presenterRoll || '';
        document.getElementById('fPptDept').value = data.deck.department || '';
        document.getElementById('fSlideCount').value = data.slideCount || 8;
        document.getElementById('slideCountVal').textContent = String(data.slideCount || 8);
        document.getElementById('fSimplicity').value = data.simplicity || 'Balanced';
        document.getElementById('fTone').value = data.tone || 'Formal';
        this.selectedIndex = 0;
        this.dirty = false;
        this.closeDecksModal();
        this.setStatus('Loaded', 'pill pill-safe');
        this.renderDeckWorkspace();
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    async deleteDeck(deckId) {
      if (!confirm('Delete this saved presentation?')) return;
      await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}`, { method: 'DELETE', credentials: 'same-origin' });
      if (this.currentDeckId === deckId) {
        this.currentDeckId = null;
        this.currentDeck = null;
        this.renderDeckWorkspace();
      }
      await this.openDecksModal();
    },
  };

  document.addEventListener('DOMContentLoaded', () => window.PptApp.init());
})();
