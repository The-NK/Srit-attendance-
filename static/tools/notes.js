(() => {
  const esc = (s) => window.SRITTools.escapeHtml(s);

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

  window.NotesApp = {
    notes: [],
    searchTimer: null,
    reportingNoteId: null,

    init() {
      window.SRITTools.onIdentityChange = () => this.loadNotes();
      window.SRITTools.mountHeader('notes');
      this.bindDropzone();
      this.loadNotes();
    },

    bindDropzone() {
      const dz = document.getElementById('noteDropzone');
      const inp = document.getElementById('upFile');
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
        const files = ev.dataTransfer && ev.dataTransfer.files;
        if (files && files.length) {
          inp.files = files;
          this.onFileSelected();
        }
      });
    },

    onFileSelected() {
      const inp = document.getElementById('upFile');
      const info = document.getElementById('upFileInfo');
      if (!info) return;
      const file = inp && inp.files && inp.files[0];
      if (!file) {
        info.textContent = 'Drop a file here or choose from your device.';
        return;
      }
      info.textContent = `Selected: ${file.name} (${formatBytes(file.size)})`;
    },

    selectBranch(branch) {
      const sel = document.getElementById('fNoteBranch');
      if (sel) sel.value = branch;
      this.syncBranchPills();
      this.loadNotes();
    },

    syncBranchPills() {
      const val = (document.getElementById('fNoteBranch') || {}).value || 'ALL';
      document.querySelectorAll('#quickBranchPills .branch-pill').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-branch') === val);
      });
    },

    showAlert(msg) {
      const box = document.getElementById('notesAlertBox');
      const ok = document.getElementById('notesSuccessBox');
      ok.classList.add('hidden');
      if (!msg) {
        box.classList.add('hidden');
        return;
      }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    showSuccess(msg) {
      const box = document.getElementById('notesSuccessBox');
      const err = document.getElementById('notesAlertBox');
      err.classList.add('hidden');
      box.textContent = msg;
      box.classList.remove('hidden');
      setTimeout(() => box.classList.add('hidden'), 4500);
    },

    scheduleReload() {
      clearTimeout(this.searchTimer);
      this.searchTimer = setTimeout(() => this.loadNotes(), 260);
    },

    resetFilters() {
      document.getElementById('fNoteSearch').value = '';
      document.getElementById('fNoteBranch').value = 'ALL';
      document.getElementById('fNoteSemester').value = 'ALL';
      document.getElementById('fNoteSubject').value = '';
      document.getElementById('fNoteSort').value = 'newest';
      this.syncBranchPills();
      this.loadNotes();
    },

    async loadNotes() {
      const q = document.getElementById('fNoteSearch').value.trim();
      const branch = document.getElementById('fNoteBranch').value;
      const semester = document.getElementById('fNoteSemester').value;
      const subject = document.getElementById('fNoteSubject').value.trim();
      const sort = document.getElementById('fNoteSort').value;

      const params = new URLSearchParams();
      if (q) params.set('q', q);
      if (branch && branch !== 'ALL') params.set('branch', branch);
      if (semester && semester !== 'ALL') params.set('semester', semester);
      if (subject) params.set('subject', subject);
      if (sort) params.set('sort', sort);

      const countEl = document.getElementById('notesCountLabel');
      const listEl = document.getElementById('notesListContainer');
      countEl.textContent = 'Loading...';

      try {
        const res = await fetch(`/api/tools/notes?${params.toString()}`, {
          credentials: 'same-origin',
          cache: 'no-store',
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not load notes.');
        this.notes = data.notes || [];
        this.showAlert('');
        this.renderNotes();
      } catch (err) {
        countEl.textContent = 'Error';
        listEl.innerHTML = `<div class="empty-box" style="grid-column:1/-1;">${esc(err.message)}</div>`;
        this.showAlert(err.message);
      }
    },

    renderNotes() {
      const countEl = document.getElementById('notesCountLabel');
      const listEl = document.getElementById('notesListContainer');
      countEl.textContent = `${this.notes.length} note${this.notes.length === 1 ? '' : 's'} found`;

      if (!this.notes.length) {
        listEl.innerHTML = `
          <div class="empty-box" style="grid-column:1/-1;">
            <div style="font-weight:800;font-size:0.95rem;color:var(--ink);margin-bottom:6px;">No matching notes yet</div>
            <div>Try adjusting your filters or be the first to share notes for this subject.</div>
          </div>`;
        return;
      }

      listEl.innerHTML = this.notes.map((n) => {
        const myRating = n.myRating || 0;
        const stars = [1, 2, 3, 4, 5].map((v) => {
          const filled = myRating ? v <= myRating : v <= Math.round(n.avgRating || 0);
          return `<button type="button" class="star-btn ${filled ? 'filled' : ''}" aria-label="Rate ${v} stars" title="Rate ${v}/5" onclick="NotesApp.rateNote('${esc(n.id)}', ${v})">★</button>`;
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
              Shared by <strong>${esc(n.uploaderName)}</strong> · ${esc(formatDate(n.createdAt))} · <span class="mono">${n.downloads}</span> download${n.downloads === 1 ? '' : 's'}
            </div>

            <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;">
              <div class="star-bar" role="group" aria-label="Rate note">
                ${stars}
              </div>
              <span style="font-size:0.76rem;color:var(--ink-secondary);" class="mono">
                ${n.ratingCount ? `${n.avgRating.toFixed(1)} / 5 (${n.ratingCount})` : 'Not rated yet'}
                ${myRating ? ` · Your rating: ${myRating}★` : ''}
              </span>
            </div>

            <div class="note-footer">
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <a href="${esc(n.downloadUrl)}" class="btn btn-primary btn-sm" onclick="NotesApp.onDownloadClick()">Download</a>
                ${n.canPreview ? `<button type="button" class="btn btn-secondary btn-sm" onclick="NotesApp.openPreviewModal('${esc(n.id)}')">Preview</button>` : ''}
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="btn btn-secondary btn-sm" onclick="NotesApp.openReportModal('${esc(n.id)}')">Report</button>
                ${n.canDelete ? `<button type="button" class="btn btn-danger-soft btn-sm" onclick="NotesApp.deleteNote('${esc(n.id)}')">Delete</button>` : ''}
              </div>
            </div>
          </article>`;
      }).join('');
    },

    async openPreviewModal(noteId) {
      const note = this.notes.find((x) => x.id === noteId);
      if (!note || !note.previewUrl) return;
      document.getElementById('previewNoteTitle').textContent = note.title || 'Preview Note';
      document.getElementById('previewNoteMeta').textContent = `${note.branchCode} · Sem ${note.semester} · ${note.subject} · ${formatBytes(note.fileSize)}`;
      const dl = document.getElementById('previewNoteDownloadBtn');
      if (dl) dl.href = note.downloadUrl;
      const body = document.getElementById('previewNoteBody');
      const ext = fileExtLabel(note.originalName);
      if (ext === 'PDF') {
        body.innerHTML = `<iframe class="note-preview-frame" src="${esc(note.previewUrl)}" title="PDF Preview"></iframe>`;
      } else if (ext === 'PNG' || ext === 'JPG' || ext === 'JPEG') {
        body.innerHTML = `<img class="note-preview-img" src="${esc(note.previewUrl)}" alt="${esc(note.title)}" />`;
      } else if (ext === 'TXT') {
        body.innerHTML = '<div class="field-hint">Loading text preview...</div>';
        try {
          const res = await fetch(note.previewUrl, { credentials: 'same-origin', cache: 'no-store' });
          const txt = await res.text();
          body.innerHTML = `<pre class="note-preview-text">${esc(txt.slice(0, 60000))}</pre>`;
        } catch {
          body.innerHTML = '<div class="alert alert-error">Could not load text preview. Please use Download instead.</div>';
        }
      }
      document.getElementById('previewNoteModal').classList.remove('hidden');
    },

    closePreviewModal() {
      document.getElementById('previewNoteModal').classList.add('hidden');
      const body = document.getElementById('previewNoteBody');
      if (body) body.innerHTML = '';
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
      try {
        const res = await fetch(`/api/tools/notes/${encodeURIComponent(noteId)}/rate`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rating }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not save rating.');
        this.showSuccess(`Saved your ${rating}★ rating.`);
        await this.loadNotes();
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    openUploadModal() {
      document.getElementById('uploadErrorBox').classList.add('hidden');
      document.getElementById('uploadNoteForm').reset();
      const info = document.getElementById('upFileInfo');
      if (info) info.textContent = 'Drop a file here or choose from your device.';
      document.getElementById('uploadNoteModal').classList.remove('hidden');
    },

    closeUploadModal() {
      document.getElementById('uploadNoteModal').classList.add('hidden');
    },

    async submitUpload(ev) {
      ev.preventDefault();
      const errBox = document.getElementById('uploadErrorBox');
      errBox.classList.add('hidden');
      const fileInput = document.getElementById('upFile');
      const file = fileInput.files && fileInput.files[0];
      if (!file) {
        errBox.textContent = 'Please choose a file to upload.';
        errBox.classList.remove('hidden');
        return;
      }
      if (file.size > 10 * 1024 * 1024) {
        errBox.textContent = 'File exceeds the 10 MB maximum limit.';
        errBox.classList.remove('hidden');
        return;
      }

      const fd = new FormData();
      fd.append('title', document.getElementById('upTitle').value.trim());
      fd.append('subject', document.getElementById('upSubject').value.trim());
      fd.append('branchCode', document.getElementById('upBranch').value);
      fd.append('semester', document.getElementById('upSemester').value);
      fd.append('description', document.getElementById('upDesc').value.trim());
      fd.append('file', file);

      const btn = document.getElementById('upSubmitBtn');
      btn.disabled = true;
      btn.textContent = 'Uploading...';
      try {
        const res = await fetch('/api/tools/notes', {
          method: 'POST',
          credentials: 'same-origin',
          body: fd,
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Upload failed.');
        this.closeUploadModal();
        this.showSuccess('Note uploaded successfully!');
        await this.loadNotes();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove('hidden');
      } finally {
        btn.disabled = false;
        btn.textContent = 'Upload Note';
      }
    },

    openReportModal(noteId) {
      this.reportingNoteId = noteId;
      document.getElementById('reportErrorBox').classList.add('hidden');
      document.getElementById('reportReason').value = '';
      document.getElementById('reportNoteModal').classList.remove('hidden');
    },

    closeReportModal() {
      this.reportingNoteId = null;
      document.getElementById('reportNoteModal').classList.add('hidden');
    },

    async submitReport() {
      const reason = document.getElementById('reportReason').value.trim();
      const errBox = document.getElementById('reportErrorBox');
      if (reason.length < 3) {
        errBox.textContent = 'Please provide a brief reason (at least 3 characters).';
        errBox.classList.remove('hidden');
        return;
      }
      try {
        const res = await fetch(`/api/tools/notes/${encodeURIComponent(this.reportingNoteId)}/report`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Report failed.');
        this.closeReportModal();
        this.showSuccess(data.message || 'Report submitted.');
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove('hidden');
      }
    },

    async deleteNote(noteId) {
      if (!confirm('Permanently remove this note from Notes Sharing?')) return;
      try {
        const res = await fetch(`/api/tools/notes/${encodeURIComponent(noteId)}`, {
          method: 'DELETE',
          credentials: 'same-origin',
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not delete note.');
        this.showSuccess('Note removed.');
        await this.loadNotes();
      } catch (err) {
        this.showAlert(err.message);
      }
    },
  };

  document.addEventListener('DOMContentLoaded', () => window.NotesApp.init());
})();
