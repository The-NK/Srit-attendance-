(() => {
  const esc = (s) => window.SRITTools.escapeHtml(s);
  const $ = (id) => document.getElementById(id);

  function formatBytes(bytes) {
    if (!bytes || bytes < 1024) return `${bytes || 0} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatDate(ts) {
    if (!ts) return '';
    try {
      return new Date(ts * 1000).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
    } catch {
      return '';
    }
  }

  function fileExtLabel(name) {
    const idx = String(name || '').lastIndexOf('.');
    return idx >= 0 ? name.slice(idx + 1).toUpperCase() : 'FILE';
  }

  function errorMessage(data, fallback) {
    const d = data && data.detail;
    if (typeof d === 'string' && d) return d;
    if (d && typeof d.message === 'string') return d.message;
    if (Array.isArray(d) && d.length) {
      return d.map((item) => {
        const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
        return `${field ? `${field}: ` : ''}${item.msg || 'Invalid value'}`;
      }).join(' ');
    }
    if (data && data.error && data.error.message) return data.error.message;
    return fallback;
  }

  async function jsonRequest(url, options = {}) {
    const res = await fetch(url, { credentials: 'same-origin', ...options });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(errorMessage(data, `The request failed (${res.status}). Please try again.`));
      err.status = res.status;
      throw err;
    }
    return data;
  }

  const modalClosers = {
    previewNoteModal: 'closePreviewModal',
    uploadNoteModal: 'closeUploadModal',
    reportNoteModal: 'closeReportModal',
  };
  const returnFocus = {};

  function showModal(id) {
    const modal = $(id);
    if (modal.classList.contains('hidden')) returnFocus[id] = document.activeElement;
    modal.classList.remove('hidden');
    const first = modal.querySelector('input:not([type=hidden]), textarea, select, button, a[href]');
    if (first) first.focus();
  }

  function hideModal(id) {
    const modal = $(id);
    if (modal.classList.contains('hidden')) return;
    modal.classList.add('hidden');
    const previous = returnFocus[id];
    delete returnFocus[id];
    if (previous && previous.isConnected && typeof previous.focus === 'function') previous.focus();
  }

  window.NotesApp = {
    notes: [],
    searchTimer: null,
    searchController: null,
    searchSequence: 0,
    hasMore: false,
    nextOffset: 0,
    reportingNoteId: null,
    uploadRequest: null,
    uploadDraft: false,
    previewSequence: 0,
    previewController: null,
    pendingActions: new Set(),
    successTimer: null,
    identityKey: undefined,

    init() {
      window.SRITTools.onIdentityChange = (me) => {
        const key = me ? JSON.stringify([!!me.isAuthenticatedUser, me.user && (me.user.id || me.user.email), !!me.isAuthor]) : '';
        if (this.identityKey !== undefined && this.identityKey !== key) {
          if (this.uploadRequest) this.cancelUpload();
          this.resetUploadForm();
          this.closeUploadModal();
          this.closePreviewModal();
          this.closeReportModal();
        }
        this.identityKey = key;
        this.loadNotes();
      };
      window.SRITTools.mountHeader('notes');
      this.bindDropzone();
      this.bindDialogs();
      this.loadNotes();
    },

    bindDialogs() {
      document.addEventListener('keydown', (ev) => {
        const open = Object.keys(modalClosers).map($).filter((m) => m && !m.classList.contains('hidden'));
        if (!open.length) return;
        const modal = open[open.length - 1];
        if (ev.key === 'Escape') {
          ev.preventDefault();
          this[modalClosers[modal.id]]();
        } else if (ev.key === 'Tab') {
          const items = Array.from(modal.querySelectorAll('a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), iframe'))
            .filter((el) => el.getClientRects().length > 0);
          if (!items.length) return;
          const first = items[0];
          const last = items[items.length - 1];
          if (ev.shiftKey && document.activeElement === first) {
            ev.preventDefault();
            last.focus();
          } else if (!ev.shiftKey && document.activeElement === last) {
            ev.preventDefault();
            first.focus();
          }
        }
      });
      $('uploadNoteForm').addEventListener('input', () => { this.uploadDraft = true; });
      $('uploadNoteForm').addEventListener('change', () => { this.uploadDraft = true; });
    },

    bindDropzone() {
      const dz = $('noteDropzone');
      const inp = $('upFile');
      if (!dz || !inp) return;
      ['dragenter', 'dragover'].forEach((evName) => {
        dz.addEventListener(evName, (ev) => {
          ev.preventDefault();
          dz.classList.add('drag-over');
        });
      });
      ['dragleave', 'drop'].forEach((evName) => {
        dz.addEventListener(evName, (ev) => {
          ev.preventDefault();
          dz.classList.remove('drag-over');
        });
      });
      dz.addEventListener('drop', (ev) => {
        if (this.uploadRequest) return;
        const files = ev.dataTransfer && ev.dataTransfer.files;
        if (files && files.length) {
          if (files.length > 1) {
            this.uploadError('Choose one file at a time.');
            return;
          }
          inp.files = files;
          this.uploadDraft = true;
          this.onFileSelected();
        }
      });
    },

    fileProblem(file) {
      if (!file) return 'Please choose a file to upload.';
      if (!['PDF', 'DOCX', 'PPTX', 'PNG', 'JPG', 'JPEG', 'TXT'].includes(fileExtLabel(file.name))) {
        return 'Unsupported file type. Choose a PDF, DOCX, PPTX, PNG, JPG, or TXT file.';
      }
      if (!file.size) return 'This file is empty. Choose a file containing study notes.';
      if (file.size > 10 * 1024 * 1024) return 'File exceeds the 10 MB maximum limit. Choose a smaller file.';
      return '';
    },

    onFileSelected() {
      const inp = $('upFile');
      const info = $('upFileInfo');
      if (!info) return;
      const file = inp && inp.files && inp.files[0];
      if (!file) {
        info.textContent = 'Drop a file here or choose from your device.';
        return;
      }
      info.textContent = `Selected: ${file.name} (${formatBytes(file.size)})`;
      const problem = this.fileProblem(file);
      if (problem) this.uploadError(problem);
      else $('uploadErrorBox').classList.add('hidden');
    },

    selectBranch(branch) {
      const sel = $('fNoteBranch');
      if (sel) sel.value = branch;
      this.syncBranchPills();
      this.loadNotes();
    },

    syncBranchPills() {
      const val = ($('fNoteBranch') || {}).value || 'ALL';
      document.querySelectorAll('#quickBranchPills .branch-pill').forEach((btn) => {
        const active = btn.getAttribute('data-branch') === val;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', String(active));
      });
    },

    showAlert(msg) {
      const box = $('notesAlertBox');
      const ok = $('notesSuccessBox');
      ok.classList.add('hidden');
      if (!msg) {
        box.classList.add('hidden');
        return;
      }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    showSuccess(msg) {
      const box = $('notesSuccessBox');
      $('notesAlertBox').classList.add('hidden');
      box.textContent = msg;
      box.classList.remove('hidden');
      clearTimeout(this.successTimer);
      this.successTimer = setTimeout(() => box.classList.add('hidden'), 6000);
    },

    invalidateSearch() {
      this.searchSequence += 1;
      if (this.searchController) {
        this.searchController.abort();
        this.searchController = null;
      }
    },

    scheduleReload() {
      clearTimeout(this.searchTimer);
      // Invalidate immediately, including during the debounce interval.
      this.invalidateSearch();
      this.searchTimer = setTimeout(() => this.loadNotes(), 260);
    },

    resetFilters() {
      $('fNoteSearch').value = '';
      $('fNoteBranch').value = 'ALL';
      $('fNoteSemester').value = 'ALL';
      $('fNoteSubject').value = '';
      $('fNoteSort').value = 'newest';
      $('fNoteType').value = 'all';
      $('fNoteMine').checked = false;
      this.syncBranchPills();
      this.loadNotes();
    },

    hasFilters() {
      return !!(
        $('fNoteSearch').value.trim() ||
        $('fNoteBranch').value !== 'ALL' ||
        $('fNoteSemester').value !== 'ALL' ||
        $('fNoteSubject').value.trim() ||
        $('fNoteType').value !== 'all' ||
        $('fNoteMine').checked
      );
    },

    async loadNotes(append = false) {
      clearTimeout(this.searchTimer);
      this.searchTimer = null;
      this.invalidateSearch();
      const sequence = this.searchSequence;
      const controller = new AbortController();
      this.searchController = controller;

      const q = $('fNoteSearch').value.trim();
      const branch = $('fNoteBranch').value;
      const semester = $('fNoteSemester').value;
      const subject = $('fNoteSubject').value.trim();
      const sort = $('fNoteSort').value;
      const fileType = $('fNoteType').value;

      const params = new URLSearchParams();
      if (q) params.set('q', q);
      if (branch && branch !== 'ALL') params.set('branch', branch);
      if (semester && semester !== 'ALL') params.set('semester', semester);
      if (subject) params.set('subject', subject);
      if (sort) params.set('sort', sort);
      if (fileType && fileType !== 'all') params.set('fileType', fileType);
      if ($('fNoteMine').checked) params.set('mine', 'true');
      if (append === true) params.set('offset', String(this.nextOffset));

      const countEl = $('notesCountLabel');
      const listEl = $('notesListContainer');
      countEl.textContent = 'Loading...';
      listEl.setAttribute('aria-busy', 'true');

      try {
        const data = await jsonRequest(`/api/tools/notes?${params.toString()}`, {
          cache: 'no-store',
          signal: controller.signal,
        });
        if (sequence !== this.searchSequence) return;
        if (!data || !Array.isArray(data.notes)) throw new Error('The portal returned an unreadable list of notes.');
        if (append === true) {
          const seen = new Set(this.notes.map((n) => n.id));
          this.notes = this.notes.concat(data.notes.filter((n) => !seen.has(n.id)));
        } else {
          this.notes = data.notes;
        }
        this.hasMore = !!data.hasMore;
        this.nextOffset = Number.isInteger(data.nextOffset) ? data.nextOffset : this.notes.length;
        if (this.listLoadFailed) {
          this.showAlert('');
          this.listLoadFailed = false;
        }
        this.renderNotes();
      } catch (err) {
        if (sequence !== this.searchSequence || err.name === 'AbortError') return;
        const message = err instanceof TypeError ? 'Could not connect to the portal. Check your connection and try again.' : err.message;
        if (append === true) {
          countEl.textContent = `${this.notes.length} notes loaded`;
          this.showAlert(message);
          return;
        }
        this.listLoadFailed = true;
        countEl.textContent = 'Could not load notes';
        listEl.innerHTML = `
          <div class="empty-box" style="grid-column:1/-1;" role="alert">
            <p>${esc(message)}</p>
            <div class="notes-state-actions">
              <button type="button" class="btn btn-primary btn-sm" onclick="NotesApp.loadNotes()">Try Again</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="NotesApp.resetFilters()">Reset Filters</button>
            </div>
          </div>`;
      } finally {
        if (sequence === this.searchSequence) {
          listEl.setAttribute('aria-busy', 'false');
          this.searchController = null;
        }
      }
    },

    renderNotes() {
      const countEl = $('notesCountLabel');
      const listEl = $('notesListContainer');
      countEl.textContent = `${this.notes.length} note${this.notes.length === 1 ? '' : 's'} ${this.hasMore ? 'loaded' : 'found'}`;

      if (!this.notes.length) {
        const filtered = this.hasFilters();
        listEl.innerHTML = `
          <div class="empty-box" style="grid-column:1/-1;">
            <div style="font-weight:800;font-size:0.95rem;color:var(--ink);margin-bottom:6px;">${filtered ? 'No matching notes yet' : 'No shared notes yet'}</div>
            <div>${filtered ? 'Try a different search or clear your filters.' : 'Be the first to share study notes with other students.'}</div>
            <div class="notes-state-actions">
              ${filtered ? '<button type="button" class="btn btn-secondary btn-sm" onclick="NotesApp.resetFilters()">Reset Filters</button>' : ''}
              <button type="button" class="btn btn-primary btn-sm" onclick="NotesApp.openUploadModal()">Upload Notes</button>
            </div>
          </div>`;
        return;
      }

      listEl.innerHTML = this.notes.map((n) => {
        const myRating = n.myRating || 0;
        const id = esc(n.id);
        const stars = [1, 2, 3, 4, 5].map((v) => {
          const filled = myRating ? v <= myRating : v <= Math.round(n.avgRating || 0);
          return `<button type="button" class="star-btn ${filled ? 'filled' : ''}" aria-label="Rate ${v} ${v === 1 ? 'star' : 'stars'}" aria-pressed="${myRating === v}" title="${n.isOwner ? 'You cannot rate your own note' : `Rate ${v}/5`}" ${n.isOwner ? 'disabled' : ''} data-action="rate" data-note="${id}" data-rating="${v}">★</button>`;
        }).join('');

        return `
          <article class="note-card">
            <div class="note-meta-row">
              <span class="pill pill-accent">${esc(n.branchCode)}</span>
              <span class="pill">Sem ${esc(n.semester)}</span>
              <span class="pill mono">${esc(fileExtLabel(n.originalName))} · ${esc(formatBytes(n.fileSize))}</span>
            </div>
            <h3 class="note-title">${esc(n.title)}</h3>
            <div style="font-size:0.8rem;font-weight:700;color:var(--accent-ink);">${esc(n.subject)}</div>
            ${n.description ? `<p class="note-desc">${esc(n.description)}</p>` : ''}
            <div style="font-size:0.74rem;color:var(--ink-muted);">
              Shared by <strong>${esc(n.uploaderName)}</strong> · ${esc(formatDate(n.createdAt))} · <span class="mono">${esc(n.downloads)}</span> download${n.downloads === 1 ? '' : 's'}
            </div>

            <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;">
              <div class="star-bar" role="group" aria-label="Rate note">
                ${stars}
              </div>
              <span style="font-size:0.76rem;color:var(--ink-secondary);" class="mono">
                ${n.ratingCount ? `${Number(n.avgRating).toFixed(1)} / 5 (${esc(n.ratingCount)})` : 'Not rated yet'}
                ${myRating ? ` · Your rating: ${esc(myRating)}★` : ''}
              </span>
            </div>

            <div class="note-footer">
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <a href="${esc(n.downloadUrl)}" class="btn btn-primary btn-sm" data-action="download" data-note="${id}">Download</a>
                ${n.canPreview ? `<button type="button" class="btn btn-secondary btn-sm" data-action="preview" data-note="${id}">Preview</button>` : ''}
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="btn btn-secondary btn-sm" data-action="report" data-note="${id}" ${n.reportedByMe ? 'disabled' : ''}>${n.reportedByMe ? 'Reported' : 'Report'}</button>
                ${n.canDelete ? `<button type="button" class="btn btn-danger-soft btn-sm" data-action="delete" data-note="${id}">Delete</button>` : ''}
              </div>
            </div>
          </article>`;
      }).join('') + (this.hasMore ? `
        <div class="notes-state-actions" style="grid-column:1/-1;">
          <button type="button" class="btn btn-secondary" onclick="NotesApp.loadNotes(true)">Load More Notes</button>
        </div>` : '');

      listEl.querySelectorAll('[data-action]').forEach((el) => {
        el.addEventListener('click', (ev) => {
          const id = el.getAttribute('data-note');
          switch (el.getAttribute('data-action')) {
            case 'rate': this.rateNote(id, Number(el.getAttribute('data-rating'))); break;
            case 'preview': this.openPreviewModal(id); break;
            case 'report': this.openReportModal(id); break;
            case 'delete': this.deleteNote(id); break;
            case 'download': this.downloadNote(ev, id); break;
          }
        });
      });
    },

    previewError(note, message) {
      const body = $('previewNoteBody');
      body.innerHTML = `
        <div class="alert alert-error" role="alert">${esc(message)}</div>
        <div class="notes-state-actions">
          <button type="button" id="retryPreviewBtn" class="btn btn-secondary btn-sm">Retry Preview</button>
          <a href="${esc(note.downloadUrl)}" class="btn btn-primary btn-sm" id="errorPreviewDownload">Download File</a>
        </div>`;
      $('retryPreviewBtn').addEventListener('click', () => this.openPreviewModal(note.id));
      $('errorPreviewDownload').addEventListener('click', (ev) => this.downloadNote(ev, note.id));
    },

    async openPreviewModal(noteId) {
      const note = this.notes.find((x) => x.id === noteId);
      if (!note || !note.previewUrl) return;
      if (this.previewController) this.previewController.abort();
      const sequence = ++this.previewSequence;
      const controller = new AbortController();
      this.previewController = controller;
      this.previewNoteId = noteId;

      $('previewNoteTitle').textContent = note.title || 'Preview Note';
      $('previewNoteMeta').textContent = `${note.branchCode} · Sem ${note.semester} · ${note.subject} · ${formatBytes(note.fileSize)}`;
      const dl = $('previewNoteDownloadBtn');
      if (dl) {
        dl.href = note.downloadUrl;
        dl.onclick = (ev) => this.downloadNote(ev, note.id);
      }
      const body = $('previewNoteBody');
      const ext = fileExtLabel(note.originalName);
      body.innerHTML = '<div class="field-hint" role="status">Loading preview...</div>';
      showModal('previewNoteModal');

      try {
        const headers = ext === 'PDF' ? { Range: 'bytes=0-0' } : {};
        const res = await fetch(note.previewUrl, {
          credentials: 'same-origin',
          cache: 'no-store',
          signal: controller.signal,
          headers,
        });
        if (sequence !== this.previewSequence) return;
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(errorMessage(data, 'Could not load this preview. Retry or download the file.'));
        }
        if (ext === 'TXT') {
          const txt = await res.text();
          if (sequence !== this.previewSequence) return;
          body.innerHTML = `<pre class="note-preview-text">${esc(txt.slice(0, 60000))}</pre>` +
            (txt.length > 60000 ? '<p class="field-hint">This preview shows the beginning of the file. Download the file to read all of it.</p>' : '');
        } else if (ext === 'PDF') {
          controller.abort();
          const narrow = window.matchMedia && window.matchMedia('(max-width: 900px)').matches;
          if (narrow || navigator.pdfViewerEnabled === false) {
            await this.renderPdfPage(note, 1);
          } else {
            body.innerHTML = `<iframe class="note-preview-frame" src="${esc(note.previewUrl)}" title="PDF Preview: ${esc(note.title)}"></iframe>
              <p class="field-hint">If your browser cannot display PDFs, use Download to open the file.</p>`;
          }
        } else if (ext === 'PNG' || ext === 'JPG' || ext === 'JPEG') {
          const blob = await res.blob();
          if (sequence !== this.previewSequence) return;
          this.releasePreviewUrl();
          this.previewObjectUrl = URL.createObjectURL(blob);
          const img = document.createElement('img');
          img.className = 'note-preview-img';
          img.alt = note.title || 'Note preview';
          img.onerror = () => {
            if (sequence === this.previewSequence) this.previewError(note, 'Could not display this image. Retry or download the file.');
          };
          img.src = this.previewObjectUrl;
          body.replaceChildren(img);
        }
      } catch (err) {
        if (sequence !== this.previewSequence || err.name === 'AbortError') return;
        this.previewError(note, err instanceof TypeError ? 'Could not connect to the portal. Retry the preview or download the file.' : err.message);
      }
    },

    async renderPdfPage(note, pageNumber, moveFocus = false) {
      if (this.previewController) this.previewController.abort();
      const sequence = ++this.previewSequence;
      const controller = new AbortController();
      this.previewController = controller;
      const body = $('previewNoteBody');
      body.setAttribute('aria-busy', 'true');
      try {
        const url = `/api/tools/notes/${encodeURIComponent(note.id)}/preview/pages/${pageNumber}`;
        const res = await fetch(url, { credentials: 'same-origin', cache: 'no-store', signal: controller.signal });
        if (sequence !== this.previewSequence) return;
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(errorMessage(data, 'Could not load this PDF page. Retry or download the file.'));
        }
        const count = Number(res.headers.get('X-PDF-Page-Count')) || 1;
        const blob = await res.blob();
        if (sequence !== this.previewSequence) return;
        this.releasePreviewUrl();
        this.previewObjectUrl = URL.createObjectURL(blob);
        body.innerHTML = `
          <img class="note-preview-img note-pdf-page" src="${esc(this.previewObjectUrl)}" alt="${esc(note.title)} — page ${pageNumber} of ${count}" />
          <div class="note-pdf-navigation">
            <button type="button" id="pdfPreviousPage" class="btn btn-secondary btn-sm" ${pageNumber <= 1 ? 'disabled' : ''}>Previous Page</button>
            <span role="status">Page ${pageNumber} of ${count}</span>
            <button type="button" id="pdfNextPage" class="btn btn-secondary btn-sm" ${pageNumber >= count ? 'disabled' : ''}>Next Page</button>
          </div>`;
        body.querySelector('img').onerror = () => {
          if (sequence === this.previewSequence) this.previewError(note, 'Could not display this PDF page. Retry or download the file.');
        };
        $('pdfPreviousPage').addEventListener('click', () => this.renderPdfPage(note, pageNumber - 1, true));
        $('pdfNextPage').addEventListener('click', () => this.renderPdfPage(note, pageNumber + 1, true));
        if (moveFocus) {
          const focusTarget = pageNumber < count ? $('pdfNextPage') : $('pdfPreviousPage');
          if (focusTarget && !focusTarget.disabled) focusTarget.focus();
        }
      } catch (err) {
        if (sequence !== this.previewSequence || err.name === 'AbortError') return;
        this.previewError(note, err instanceof TypeError ? 'Could not connect to the portal. Retry the preview or download the file.' : err.message);
      } finally {
        if (sequence === this.previewSequence) body.setAttribute('aria-busy', 'false');
      }
    },

    releasePreviewUrl() {
      if (this.previewObjectUrl) {
        URL.revokeObjectURL(this.previewObjectUrl);
        this.previewObjectUrl = null;
      }
    },

    closePreviewModal() {
      this.previewSequence += 1;
      if (this.previewController) this.previewController.abort();
      this.previewController = null;
      hideModal('previewNoteModal');
      const body = $('previewNoteBody');
      if (body) body.innerHTML = '';
      this.releasePreviewUrl();
    },

    async downloadNote(ev, noteId) {
      if (ev) ev.preventDefault();
      const note = this.notes.find((n) => n.id === noteId);
      if (!note) return;
      const key = `download:${noteId}`;
      if (this.pendingActions.has(key)) return;
      this.pendingActions.add(key);
      try {
        const res = await fetch(note.downloadUrl, { credentials: 'same-origin', cache: 'no-store' });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(errorMessage(data, 'Could not download this note. Please try again.'));
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = note.originalName || 'SRIT_Note';
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
        note.downloads = (Number(note.downloads) || 0) + 1;
        this.showSuccess(`Downloaded ${note.title}.`);
        this.onDownloadClick();
      } catch (err) {
        const message = err instanceof TypeError ? 'The download was interrupted. Check your connection and try again.' : err.message;
        if (!$('previewNoteModal').classList.contains('hidden') && this.previewNoteId === noteId) {
          const existing = $('previewDownloadError');
          if (existing) existing.remove();
          const alert = document.createElement('div');
          alert.id = 'previewDownloadError';
          alert.className = 'alert alert-error';
          alert.setAttribute('role', 'alert');
          alert.textContent = message;
          $('previewNoteBody').prepend(alert);
        } else {
          this.showAlert(message);
        }
      } finally {
        this.pendingActions.delete(key);
      }
    },

    onDownloadClick() {
      setTimeout(() => this.loadNotes(), 900);
    },

    async rateNote(noteId, rating) {
      if (!window.SRITTools.me || !window.SRITTools.me.isAuthenticatedUser) {
        this.showAlert('Sign in with an optional Student Account (top-right) to rate notes — one changeable rating per account per note.');
        window.SRITTools.openAccountModal();
        return;
      }
      const key = `rate:${noteId}`;
      if (this.pendingActions.has(key)) return;
      this.pendingActions.add(key);
      try {
        await jsonRequest(`/api/tools/notes/${encodeURIComponent(noteId)}/rate`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rating }),
        });
        this.showSuccess(`Saved your ${rating}★ rating.`);
        await this.loadNotes();
      } catch (err) {
        this.showAlert(err instanceof TypeError ? 'Could not save your rating. Check your connection and try again.' : err.message);
      } finally {
        this.pendingActions.delete(key);
      }
    },

    uploadError(message) {
      const box = $('uploadErrorBox');
      box.textContent = message;
      box.classList.remove('hidden');
    },

    setUploadBusy(busy) {
      $('upSubmitBtn').disabled = busy;
      $('upSubmitBtn').textContent = busy ? 'Uploading...' : 'Upload Note';
      $('uploadNoteForm').querySelectorAll('input, select, textarea').forEach((el) => { el.disabled = busy; });
      $('cancelUploadBtn').classList.toggle('hidden', !busy);
      $('uploadNoteForm').setAttribute('aria-busy', String(busy));
    },

    resetUploadForm() {
      $('uploadNoteForm').reset();
      this.uploadDraft = false;
      $('uploadErrorBox').classList.add('hidden');
      $('uploadProgressArea').classList.add('hidden');
      $('upProgress').value = 0;
      $('upProgressText').textContent = '';
      $('retryUploadBtn').classList.add('hidden');
      this.setUploadBusy(false);
      this.onFileSelected();
    },

    openUploadModal() {
      if (!this.uploadDraft && !this.uploadRequest) this.resetUploadForm();
      showModal('uploadNoteModal');
    },

    closeUploadModal() {
      // Keep an unfinished form so the student can reopen it and continue.
      hideModal('uploadNoteModal');
    },

    discardUpload() {
      if (this.uploadRequest) this.cancelUpload();
      this.resetUploadForm();
      this.closeUploadModal();
    },

    cancelUpload() {
      if (this.uploadRequest) this.uploadRequest.abort();
    },

    async submitUpload(ev) {
      if (ev) ev.preventDefault();
      if (this.uploadRequest) return;
      $('uploadErrorBox').classList.add('hidden');
      const fileInput = $('upFile');
      const file = fileInput.files && fileInput.files[0];
      const problem = this.fileProblem(file);
      if (problem) {
        this.uploadError(problem);
        return;
      }
      const title = $('upTitle').value.trim();
      const subject = $('upSubject').value.trim();
      if (title.length < 3) {
        this.uploadError('Please enter a descriptive note title (at least 3 characters).');
        $('upTitle').focus();
        return;
      }
      if (!subject) {
        this.uploadError('Subject is required.');
        $('upSubject').focus();
        return;
      }

      const fd = new FormData();
      fd.append('title', title);
      fd.append('subject', subject);
      fd.append('branchCode', $('upBranch').value);
      fd.append('semester', $('upSemester').value);
      fd.append('description', $('upDesc').value.trim());
      fd.append('file', file);

      this.uploadDraft = true;
      const xhr = new XMLHttpRequest();
      this.uploadRequest = xhr;
      this.setUploadBusy(true);
      $('retryUploadBtn').classList.add('hidden');
      $('uploadProgressArea').classList.remove('hidden');
      const progress = $('upProgress');
      const status = $('upProgressText');
      progress.value = 0;
      status.textContent = 'Starting upload...';

      const result = await new Promise((resolve) => {
        xhr.open('POST', '/api/tools/notes');
        xhr.withCredentials = true;
        xhr.timeout = 120000;
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable && event.total > 0) {
            const percent = Math.min(100, Math.round((event.loaded / event.total) * 100));
            progress.value = percent;
            status.textContent = percent < 100 ? `Uploading: ${percent}%` : 'Upload sent. Checking and saving the file...';
          } else {
            status.textContent = `Uploading: ${formatBytes(event.loaded)} sent`;
          }
        };
        xhr.onload = () => {
          let data = {};
          try { data = JSON.parse(xhr.responseText || '{}'); } catch { data = {}; }
          if (xhr.status >= 200 && xhr.status < 300 && data && data.ok && data.id) {
            resolve({ ok: true, data });
          } else {
            resolve({
              ok: false,
              message: errorMessage(data, xhr.status >= 200 && xhr.status < 300
                ? 'The portal returned an unreadable upload response. Retry to check whether the note was saved.'
                : `Upload failed (${xhr.status}). Please try again.`),
            });
          }
        };
        xhr.onerror = () => resolve({ ok: false, message: 'The connection was interrupted. Check your connection and retry.' });
        xhr.ontimeout = () => resolve({ ok: false, message: 'The upload took too long. Retry to check or complete the upload.' });
        xhr.onabort = () => resolve({
          ok: false,
          cancelled: true,
          message: 'Upload cancelled. Your form has been kept. If the file had already reached the server, check the notes list before retrying.',
        });
        try {
          xhr.send(fd);
        } catch {
          resolve({ ok: false, message: 'Could not start the upload. Please try again.' });
        }
      });

      if (this.uploadRequest === xhr) this.uploadRequest = null;
      this.setUploadBusy(false);
      if (result.ok) {
        progress.value = 100;
        status.textContent = 'Upload complete.';
        this.resetUploadForm();
        this.closeUploadModal();
        this.showSuccess(result.data.duplicate ? result.data.message : 'Note uploaded successfully!');
        await this.loadNotes();
      } else {
        const separator = /[.!?…]$/.test(result.message) ? '' : '.';
        this.uploadError(`${result.message}${result.cancelled ? '' : `${separator} Your form has been kept.`}`);
        status.textContent = result.cancelled ? 'Upload cancelled.' : 'Upload not completed.';
        $('retryUploadBtn').classList.remove('hidden');
      }
    },

    openReportModal(noteId) {
      if (this.reportingNoteId !== noteId || !$('reportReason').value) {
        $('reportReason').value = '';
      }
      this.reportingNoteId = noteId;
      $('reportErrorBox').classList.add('hidden');
      showModal('reportNoteModal');
    },

    closeReportModal() {
      this.reportingNoteId = null;
      hideModal('reportNoteModal');
    },

    async submitReport() {
      const noteId = this.reportingNoteId;
      if (!noteId) return;
      const reason = $('reportReason').value.trim();
      const errBox = $('reportErrorBox');
      if (reason.length < 3) {
        errBox.textContent = 'Please provide a brief reason (at least 3 characters).';
        errBox.classList.remove('hidden');
        return;
      }
      const key = `report:${noteId}`;
      if (this.pendingActions.has(key)) return;
      this.pendingActions.add(key);
      $('submitReportBtn').disabled = true;
      try {
        const data = await jsonRequest(`/api/tools/notes/${encodeURIComponent(noteId)}/report`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        });
        $('reportReason').value = '';
        this.closeReportModal();
        this.showSuccess(data.message || 'Report submitted.');
        await this.loadNotes();
      } catch (err) {
        errBox.textContent = err instanceof TypeError ? 'Could not submit the report. Your reason has been kept; please try again.' : err.message;
        errBox.classList.remove('hidden');
      } finally {
        this.pendingActions.delete(key);
        $('submitReportBtn').disabled = false;
      }
    },

    async deleteNote(noteId) {
      if (!confirm('Permanently remove this note from Notes Sharing?')) return;
      const key = `delete:${noteId}`;
      if (this.pendingActions.has(key)) return;
      this.pendingActions.add(key);
      try {
        const data = await jsonRequest(`/api/tools/notes/${encodeURIComponent(noteId)}`, { method: 'DELETE' });
        if (data.cleanupPending) {
          this.showSuccess('Note removed from Notes Sharing. The server could not finish removing the stored file.');
        } else {
          this.showSuccess('Note removed.');
        }
        await this.loadNotes();
      } catch (err) {
        this.showAlert(err instanceof TypeError ? 'Could not remove the note. Check your connection and try again.' : err.message);
      } finally {
        this.pendingActions.delete(key);
      }
    },
  };

  document.addEventListener('DOMContentLoaded', () => window.NotesApp.init());
})();
