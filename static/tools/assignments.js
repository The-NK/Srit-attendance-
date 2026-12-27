(() => {
  const esc = s => window.SRITTools.escapeHtml(s);
  const STYLE_PREF_KEY = 'srit.pdfStyle.v1';
  const ACTIVE_DRAFT_KEY = 'srit.activeAssignmentDraft.v1';
  const VALID_STYLES = ['modern', 'classic', 'original'];

  let cfg = null;
  let currentBundle = null;
  let renderBundle = null; // { renderId, revisionHash, title, totalPages, variants: {modern, classic, original} }
  let selectedStyle = 'modern';
  let renderVersion = 0;
  let activeAbort = null;
  let saveTimer = null;
  let priorBranch = '';
  let offeringsCache = [];

  const $ = id => document.getElementById(id);

  function getSavedStylePref() {
    try {
      const v = localStorage.getItem(STYLE_PREF_KEY);
      if (VALID_STYLES.includes(v)) return v;
    } catch {}
    return (cfg && cfg.defaultStyle) || 'modern';
  }

  function saveStylePref(style) {
    if (!VALID_STYLES.includes(style)) return;
    try { localStorage.setItem(STYLE_PREF_KEY, style); } catch {}
  }

  function setSavePill(text, tone = '') {
    const el = $('saveStatusPill');
    if (!el) return;
    el.textContent = text;
    el.className = 'pill' + (tone ? ` ${tone}` : '');
  }

  function setGlobalAlert(msg, kind = 'error') {
    const box = $('globalAlertBox');
    if (!msg) {
      box.classList.add('hidden');
      box.textContent = '';
      return;
    }
    box.className = `alert alert-${kind}`;
    box.textContent = msg;
    box.classList.remove('hidden');
  }

  function setFormStatus(msg, isError = false) {
    const el = $('formStatusText');
    el.textContent = msg || '';
    el.style.color = isError ? 'var(--danger)' : 'var(--ink-secondary)';
    el.style.fontWeight = isError ? '700' : '500';
  }

  function getSortedMissions(missionMap) {
    return Object.entries(missionMap || {})
      .sort((a, b) => {
        const na = parseInt(a[0].replace(/\D/g, ''), 10) || 999;
        const nb = parseInt(b[0].replace(/\D/g, ''), 10) || 999;
        return na - nb;
      })
      .map(([k, text]) => ({
        key: k,
        label: /^DM\s*\d+$/i.test(k) ? 'DM ' + k.replace(/\D/g, '') : k,
        text,
      }));
  }

  function ddmmyyyyToIso(val) {
    const m = /^(\d{2})-(\d{2})-(\d{4})$/.exec(String(val || '').trim());
    return m ? `${m[3]}-${m[2]}-${m[1]}` : '';
  }

  function isoToDdmmyyyy(val) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(val || '').trim());
    return m ? `${m[3]}-${m[2]}-${m[1]}` : '';
  }

  function invalidatePreview(reasonText = '') {
    renderVersion++;
    if (activeAbort) {
      activeAbort.abort();
      activeAbort = null;
    }
    renderBundle = null;
    if (document.fullscreenElement === $('pdfViewerCard')) {
      document.exitFullscreen().catch(() => {});
    }
    $('pdfStyleBar').classList.add('hidden');
    $('pdfControlsBar').classList.add('hidden');
    $('downloadPdfBtn').classList.add('hidden');
    $('downloadPdfBtn').setAttribute('href', '#');
    $('openPdfBtn').setAttribute('href', '#');
    $('pdfPagesWrap').replaceChildren();
    $('pdfPagesWrap').classList.add('hidden');
    $('pdfEmptyState').classList.remove('hidden');
    $('pdfStage').classList.add('empty');
    $('pdfPageJump').replaceChildren();
    $('pdfSummaryText').textContent = 'No PDF generated';
    $('pdfEmptyTitle').textContent = 'Your clean A4 workspace is ready';
    $('pdfEmptyText').textContent =
      reasonText || 'Enter your own topic, branch/department, and student details on the left — then generate to inspect every page exactly as it downloads.';
    $('generatePdfBtn').disabled = false;
    $('cancelGenerateBtn').classList.add('hidden');
    $('workedExampleBtn').disabled = $('tryExampleBtn').disabled = false;
  }

  function updateStyleUI() {
    for (const input of document.querySelectorAll('input[name="pdfStyle"]')) {
      const checked = input.value === selectedStyle;
      input.checked = checked;
      const card = input.closest('.style-card');
      if (card) card.classList.toggle('selected', checked);
    }
    for (const btn of document.querySelectorAll('[data-preview-style]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.previewStyle === selectedStyle));
    }
  }

  function updateCoverThumbnails(kind) {
    for (const st of VALID_STYLES) {
      const img = $('sample-' + st);
      if (img) img.src = `/static/tools/covers/${kind}/${st}.png`;
    }
  }

  function syncDraftStyleOnly() {
    if (!currentBundle) return;
    currentBundle.draft.pdfStyle = selectedStyle;
    fetch(`/api/tools/assignments/drafts/${currentBundle.id}`, {
      method: 'PUT',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pdfStyle: selectedStyle }),
    }).catch(() => {});
  }

  function displayRenderedPDF(isStyleSwitch) {
    if (!renderBundle || !renderBundle.variants || !renderBundle.variants[selectedStyle]) return;
    const variant = renderBundle.variants[selectedStyle];
    const count = variant.pageCount;
    const prevIndex = isStyleSwitch ? AssignmentsApp.currentPageIndex : 0;
    const oldScrollTop = $('pdfStage').scrollTop;
    const oldScrollLeft = $('pdfStage').scrollLeft;
    const oldZoom = AssignmentsApp.zoom;

    const dl = $('downloadPdfBtn');
    const op = $('openPdfBtn');
    dl.href = variant.downloadUrl;
    dl.download = variant.filename;
    op.href = variant.openUrl;

    dl.classList.remove('hidden');
    $('pdfStyleBar').classList.remove('hidden');
    $('pdfControlsBar').classList.remove('hidden');
    $('pdfEmptyState').classList.add('hidden');
    $('pdfStage').classList.remove('empty');
    $('pdfPagesWrap').classList.remove('hidden');

    const jump = $('pdfPageJump');
    const wrap = $('pdfPagesWrap');
    jump.replaceChildren();
    wrap.replaceChildren();

    variant.pageUrls.forEach((url, idx) => {
      const fig = document.createElement('figure');
      const img = document.createElement('img');
      const cap = document.createElement('figcaption');
      img.alt = `${variant.label} PDF page ${idx + 1}`;
      img.loading = idx === prevIndex || idx <= 1 ? 'eager' : 'lazy';
      img.width = 983;
      img.height = 1390;
      img.src = url;
      cap.textContent = `Page ${idx + 1} of ${count}`;
      fig.append(img, cap);
      wrap.append(fig);
      jump.add(new Option(cap.textContent, String(idx)));
    });

    $('pdfSummaryText').textContent = `${variant.label} · ${count} pages · A4`;
    updateStyleUI();

    if (isStyleSwitch) {
      AssignmentsApp.zoom = oldZoom;
      applyZoomWidth();
      AssignmentsApp.currentPageIndex = Math.max(0, Math.min(prevIndex, count - 1));
      jump.value = String(AssignmentsApp.currentPageIndex);
      updatePrevNextDisabled();
      requestAnimationFrame(() => {
        $('pdfStage').scrollTop = oldScrollTop;
        $('pdfStage').scrollLeft = oldScrollLeft;
      });
    } else {
      AssignmentsApp.zoom = 100;
      applyZoomWidth();
      AssignmentsApp.goPage(0);
      $('pdfStage').scrollLeft = 0;
      if (window.innerWidth < 960) {
        $('pdfViewerCard').scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  }

  function applyZoomWidth() {
    const wrap = $('pdfPagesWrap');
    wrap.style.width = `${AssignmentsApp.zoom}%`;
    wrap.style.minWidth = '0';
    wrap.style.maxWidth = 'none';
    $('pdfFitBtn').textContent = AssignmentsApp.zoom === 100 ? 'Fit width' : `${AssignmentsApp.zoom}%`;
  }

  function updatePrevNextDisabled() {
    const count = $('pdfPagesWrap').childElementCount;
    $('pdfPrevBtn').disabled = AssignmentsApp.currentPageIndex <= 0;
    $('pdfNextBtn').disabled = AssignmentsApp.currentPageIndex >= count - 1;
  }

  function populateYearDropdown() {
    const sel = $('fAcademicYear');
    if (sel.options.length > 1) return;
    const now = new Date().getFullYear();
    for (let y = now - 5; y <= now + 4; y++) {
      sel.add(new Option(`${y}–${y + 1}`, `${y}-${y + 1}`));
    }
  }

  function populateBranchDropdown(tpl) {
    const sel = $('fBranchCode');
    const cur = sel.value;
    sel.innerHTML = '<option value="">Select your branch or choose Custom</option>';
    const options = (tpl.mini && tpl.mini.branchSelector && tpl.mini.branchSelector.options) || Object.keys(tpl.branches || {});
    options.forEach(code => {
      const b = tpl.branches[code];
      if (!b) return;
      const lbl = `${code} — ${b.branch}${b.specialization ? ' (' + b.specialization + ')' : ''}`;
      sel.add(new Option(lbl, code));
    });
    sel.add(new Option('Other / Custom Department…', 'CUSTOM'));
    if (cur) sel.value = cur;
  }

  function updatePageBreakdown() {
    const box = $('pageBreakdown');
    if (!box || !currentBundle) return;
    box.replaceChildren();
    const rt = currentBundle.reportType;
    const n = Number(currentBundle.draft.totalPages) || (rt === 'mini' ? 17 : 9);
    const photoPages = rt === 'seminar' ? Math.ceil(((currentBundle.files || []).length) / 2) : 0;
    const pills = rt === 'mini'
      ? [`Cover (1)`, `Front Matter (${n === 12 ? 6 : 7})`, `Chapters 1–4 (${Math.max(4, n - (n === 12 ? 8 : 9))})`, `Conclusion & Refs (1)`]
      : rt === 'caseStudy'
        ? [`Cover (1)`, `Course + Intro (1)`, `Analysis & Diagrams (${Math.max(3, n - 3)})`, `Rubric & Signatures (1)`]
        : [`Cover (1)`, `13-Row Table + Summary (1)`, `Sections & Photos (${6 + photoPages})`, `Evaluation & Refs (1)`];
    pills.forEach(t => {
      const sp = document.createElement('span');
      sp.textContent = t;
      box.append(sp);
    });
  }

  function updateDeptBadge() {
    const badge = $('deptBadge');
    const nameEl = $('deptBadgeName');
    if (!badge || !nameEl || !currentBundle) return;
    const d = currentBundle.draft;
    const code = d.branchCode || '';
    const isCustom = code === 'CUSTOM';
    $('customDeptWrap').classList.toggle('hidden', !isCustom);
    $('customStatementsWrap').classList.toggle('hidden', !(isCustom && currentBundle.reportType === 'mini'));

    const customDept = String(d.customDepartment || '').trim();
    let shown = '';
    if (isCustom) {
      const cb = String(d.customBranch || '').trim();
      const cs = String(d.customSpecialization || '').trim();
      if (customDept) {
        shown = /^Department\s+of\s+/i.test(customDept) ? customDept : `Department of ${customDept}`;
      } else if (cb) {
        shown = `Department of ${cb}${cs ? ' (' + cs + ')' : ''}`;
      }
    } else if (code && currentBundle.pinnedTemplate.branches && currentBundle.pinnedTemplate.branches[code]) {
      const base = currentBundle.pinnedTemplate.branches[code].department;
      if (customDept) {
        shown = /^Department\s+of\s+/i.test(customDept) ? customDept : `Department of ${customDept}`;
      } else {
        shown = base;
      }
    }
    badge.classList.toggle('hidden', !shown);
    nameEl.textContent = shown;
  }

  function updatePageRangeUI() {
    if (!currentBundle) return;
    const rt = currentBundle.reportType;
    const d = currentBundle.draft;
    const isSample = d.contentSource === 'sample';
    const isMini = rt === 'mini';
    const isSem = rt === 'seminar';

    $('totalPagesWrap').classList.toggle('hidden', isSem);
    const example = cfg.workedExamples[rt];
    const fixed = isSample && d.topicInput === example[0];
    $('workedExampleBtn').textContent = 'Try ' + ({mini:'database normalization',caseStudy:'a maintenance agent',seminar:'oral history'})[rt];
    const input = $('fTotalPages');
    const badge = $('pageRangeBadge');
    const help = $('totalPagesHelp');

    if (isSem) {
      help.textContent = 'Seminar pagination is 9 pages plus 1 page per two uploaded photos.';
    } else {
      const lo = fixed ? example[1] : isMini ? 12 : 6;
      const hi = fixed ? example[1] : isMini ? (isSample ? 17 : 24) : (isSample ? 11 : 18);
      input.min = String(lo);
      input.max = String(hi);
      badge.textContent = fixed ? String(lo) + ' pages' : `${lo}–${hi} pages`;
      let val = Number(d.totalPages || (isMini ? 17 : 9));
      if (val < lo) val = lo;
      if (val > hi) val = hi;
      d.totalPages = val;
      input.value = String(val);
      help.textContent = `Allowed: ${lo}–${hi} pages. Counts cover, front matter, body chapters, visuals, tables, evaluation, signatures, and references.`;
    }

    const info = $('sourceInfoBox');
    if (isSample) {
      info.textContent = 'Choose Trigonometry or “' + example[0] + '” below to load a worked example. Custom topics require AI.';
    } else {
      info.textContent = 'AI generates full-page chapters, worked examples, tables, and subject-specific diagrams. Student name, roll number, staff names, attendance, and photos stay private.';
    }
    $('aiNotesWrap').classList.toggle('hidden', isSample);
    updatePageBreakdown();
  }

  function updateModeUI() {
    if (!currentBundle) return;
    const isTopic = (currentBundle.draft.inputMode || 'topic') === 'topic';
    const isSample = currentBundle.draft.contentSource === 'sample';
    $('modeOptTopic').classList.toggle('active', isTopic);
    $('modeOptTitle').classList.toggle('active', !isTopic);
    const rTopic = $('modeOptTopic').querySelector('input');
    const rTitle = $('modeOptTitle').querySelector('input');
    if (rTopic) rTopic.checked = isTopic;
    if (rTitle) rTitle.checked = !isTopic;
    $('topicInputLabel').textContent = isTopic ? 'Topic' : 'Exact title';
    $('fTopicInput').placeholder = isTopic
      ? (isSample ? 'Enter Trigonometry (offline sample)' : 'e.g. Autonomous Agent Architectures, Smart Grid IoT, Solar Microgrid')
      : 'Enter the exact title to print verbatim across every page';
    $('modeHelpText').textContent = isTopic
      ? 'AI interprets the topic, fixes obvious spelling, generates a crisp academic title, and writes every chapter & subsection heading.'
      : 'Your supplied title is preserved verbatim across all pages. Chapter and subsection headings are created automatically.';

    const hasGeneratedTitle = isTopic && currentBundle.draft.reportPlan && currentBundle.draft.title;
    $('generatedTitleBox').classList.toggle('hidden', !hasGeneratedTitle);
    if (hasGeneratedTitle) $('fGeneratedTitle').value = currentBundle.draft.title || '';

    const sug = !isTopic ? (currentBundle.draft.titleSuggestion || '') : '';
    const showSug = Boolean(sug && sug !== (currentBundle.draft.topicInput || ''));
    $('titleSuggestionBox').classList.toggle('hidden', !showSug);
    if (showSug) $('titleSuggestionText').textContent = `Spelling suggestion: “${sug}”`;
  }

  function renderBranchVmPreview(branchCode) {
    const box = $('branchVmPreviewBox');
    if (!currentBundle || currentBundle.reportType !== 'mini' || !branchCode || branchCode === 'CUSTOM') {
      box.classList.add('hidden');
      box.innerHTML = '';
      return;
    }
    const tpl = currentBundle.pinnedTemplate;
    const b = tpl.branches && tpl.branches[branchCode];
    if (!b) {
      box.classList.add('hidden');
      return;
    }
    const missions = getSortedMissions(b.mission);
    box.classList.remove('hidden');
    box.innerHTML = `
      <div class="vm-title">${esc(b.department)} (${esc(branchCode)}) · Read-Only Vision &amp; Mission</div>
      <div><strong>Vision:</strong> ${esc(b.vision)}</div>
      <div style="margin-top:6px;"><strong>Mission (${missions.length} statements):</strong></div>
      <ul>${missions.map(m => `<li><strong>${esc(m.label)}:</strong> ${esc(m.text)}</li>`).join('')}</ul>
    `;
  }

  function renderPhotosList() {
    const list = $('seminarPhotosList');
    if (!currentBundle || currentBundle.reportType !== 'seminar') {
      list.innerHTML = '';
      return;
    }
    const files = currentBundle.files || [];
    if (!files.length) {
      list.innerHTML = '<div style="font-size:0.76rem;color:var(--ink-secondary);">No photos uploaded. Two clean boxes will be reserved for printed photographs.</div>';
      return;
    }
    list.innerHTML = files.map((f, idx) => `
      <div style="display:flex;align-items:center;gap:10px;padding:8px;border:1px solid var(--border);border-radius:10px;background:var(--surface-subtle);">
        <img src="${esc(f.url)}?t=${Date.now()}" alt="Photo ${idx + 1}" style="width:52px;height:52px;object-fit:cover;border-radius:7px;transform:rotate(${Number(f.rotation || 0)}deg);" />
        <div style="flex:1;min-width:0;">
          <div style="font-size:0.76rem;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${idx + 1}. ${esc(f.originalName)}</div>
          <div style="font-size:0.7rem;color:var(--ink-muted);">${f.width}×${f.height} · EXIF stripped</div>
        </div>
        <div style="display:flex;gap:4px;">
          <button type="button" class="btn btn-secondary btn-sm" title="Move up" ${idx === 0 ? 'disabled' : ''} onclick="AssignmentsApp.movePhoto(${idx}, -1)">↑</button>
          <button type="button" class="btn btn-secondary btn-sm" title="Move down" ${idx === files.length - 1 ? 'disabled' : ''} onclick="AssignmentsApp.movePhoto(${idx}, 1)">↓</button>
          <button type="button" class="btn btn-secondary btn-sm" title="Rotate 90°" onclick="AssignmentsApp.rotatePhoto('${esc(f.id)}', ${(Number(f.rotation || 0) + 90) % 360})">↻</button>
          <button type="button" class="btn btn-danger-soft btn-sm" title="Remove" onclick="AssignmentsApp.deletePhoto('${esc(f.id)}')">✕</button>
        </div>
      </div>
    `).join('');
  }

  function renderRubricRows() {
    const list = $('rubricRowsList');
    if (!currentBundle || currentBundle.reportType === 'mini') {
      list.innerHTML = '';
      return;
    }
    const rows = currentBundle.draft.rubric || currentBundle.pinnedTemplate[currentBundle.reportType].rubric || [];
    list.innerHTML = rows.map((row, idx) => `
      <div class="criterion-row">
        <input type="text" class="input" maxlength="62" value="${esc(row[0])}" aria-label="Criterion ${idx + 1}" oninput="AssignmentsApp.onRubricChange(${idx}, 0, this.value)" />
        <input type="number" class="input mono" min="1" max="100" value="${Number(row[1] || 2)}" aria-label="Maximum marks ${idx + 1}" oninput="AssignmentsApp.onRubricChange(${idx}, 1, this.value)" />
      </div>
    `).join('');
  }

  function renderReferencesList() {
    const list = $('referencesList');
    const refs = (currentBundle && currentBundle.draft.references) || [];
    $('refsCountPill').textContent = `${refs.length} added`;
    if (!refs.length) {
      list.innerHTML = '<div style="font-size:0.75rem;color:var(--ink-secondary);">No manual citations added yet. AI mode also gathers verified web sources automatically.</div>';
      return;
    }
    list.innerHTML = refs.map((r, idx) => `
      <div style="display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px;align-items:start;padding:8px;border:1px solid var(--border);border-radius:10px;">
        <div style="display:flex;flex-direction:column;gap:6px;">
          <input type="text" class="input" placeholder="Citation title / author / source" value="${esc(r.citation || '')}" oninput="AssignmentsApp.onRefChange(${idx}, 'citation', this.value)" />
          <input type="url" class="input mono" style="font-size:0.78rem;" placeholder="https://..." value="${esc(r.url || '')}" oninput="AssignmentsApp.onRefChange(${idx}, 'url', this.value)" />
        </div>
        <button type="button" class="btn btn-danger-soft btn-sm" onclick="AssignmentsApp.removeReference(${idx})">✕</button>
      </div>
    `).join('');
  }

  function renderPostGenEditor() {
    const card = $('postGenEditorCard');
    const plan = currentBundle && currentBundle.draft.reportPlan;
    const notes = (currentBundle && currentBundle.draft.unresolvedQuestions) || [];
    if (!plan || !Array.isArray(plan.body)) {
      card.classList.add('hidden');
      return;
    }
    card.classList.remove('hidden');

    const uqBox = $('unresolvedQuestionsBox');
    const uqList = $('unresolvedQuestionsList');
    if (notes.length) {
      uqBox.classList.remove('hidden');
      uqList.innerHTML = notes.map(n => `<li>${esc(n)}</li>`).join('');
    } else {
      uqBox.classList.add('hidden');
      uqList.innerHTML = '';
    }

    const host = $('proseEditorList');
    let html = '';

    if (currentBundle.reportType === 'mini' && Array.isArray(plan.abstract)) {
      const absParas = plan.abstract
        .map((blk, bi) => ({ blk, bi }))
        .filter(x => Array.isArray(x.blk) && x.blk[0] === 'p');
      if (absParas.length) {
        html += `<div class="prose-page-card"><strong style="font-size:0.82rem;">Abstract</strong>`;
        absParas.forEach(({ blk, bi }, idx) => {
          html += `<textarea class="textarea" rows="3" aria-label="Abstract paragraph ${idx + 1}" oninput="AssignmentsApp.onPlanAbstractEdit(${bi}, this.value)">${esc(blk[1])}</textarea>`;
        });
        html += `</div>`;
      }
    }

    plan.body.forEach((pg, pi) => {
      const heading = pg[0] || `Section ${pi + 1}`;
      const ch = pg[1] ? ` (${pg[1]})` : '';
      const blocks = Array.isArray(pg[2]) ? pg[2] : [];
      html += `<div class="prose-page-card"><strong style="font-size:0.82rem;">${esc(heading + ch)}</strong>`;
      blocks.forEach((blk, bi) => {
        if (!Array.isArray(blk)) return;
        if (blk[0] === 'h') {
          html += `<input type="text" class="input" style="font-weight:700;font-size:0.82rem;" value="${esc(blk[1])}" aria-label="Heading" oninput="AssignmentsApp.onPlanBlockEdit(${pi}, ${bi}, this.value)" />`;
        } else if (blk[0] === 'p') {
          html += `<textarea class="textarea" rows="3" aria-label="Paragraph" oninput="AssignmentsApp.onPlanBlockEdit(${pi}, ${bi}, this.value)">${esc(blk[1])}</textarea>`;
        }
      });
      html += `</div>`;
    });

    host.innerHTML = html;
  }

  function hydrateFormFromBundle() {
    if (!currentBundle) return;
    const rt = currentBundle.reportType;
    const d = currentBundle.draft;
    const tpl = currentBundle.pinnedTemplate;
    const isMini = rt === 'mini';
    const isSem = rt === 'seminar';

    document.querySelectorAll('[data-rtype]').forEach(btn => {
      const active = btn.dataset.rtype === rt;
      btn.className = `btn ${active ? 'btn-primary' : 'btn-secondary'}`;
      btn.setAttribute('aria-pressed', String(active));
    });

    selectedStyle = VALID_STYLES.includes(d.pdfStyle) ? d.pdfStyle : getSavedStylePref();
    updateCoverThumbnails(rt);
    updateStyleUI();

    populateBranchDropdown(tpl);
    populateYearDropdown();

    $('fContentSource').value = d.contentSource || 'ai';
    if (cfg && !cfg.aiConfigured) {
      $('fContentSource').options[0].disabled = true;
      if ($('fContentSource').value === 'ai') {
        $('fContentSource').value = 'sample';
        d.contentSource = 'sample';
      }
    }
    $('fTopicInput').value = d.topicInput || d.title || '';
    $('fBranchCode').value = d.branchCode || '';
    priorBranch = d.branchCode || '';
    $('fCustomBranch').value = d.customBranch || '';
    $('fCustomSpecialization').value = d.customSpecialization || '';
    $('fCustomDepartment').value = d.customDepartment || (d.branchCode && tpl.branches && tpl.branches[d.branchCode] ? tpl.branches[d.branchCode].department : '');
    $('fCustomVision').value = d.customVision || '';
    $('fCustomMission').value = d.customMission || '';
    $('fAcademicYear').value = d.academicYear || '';
    $('fStudentName').value = d.studentName || '';
    $('fRollNumber').value = d.rollNumber || '';
    $('fDate').value = ddmmyyyyToIso(d.date);
    $('fPlace').value = d.place || 'Ananthapuramu';
    $('fGuideName').value = d.guideName || '';
    $('fGuideDesig').value = d.guideDesignation || '';
    const refHods = (cfg && cfg.referenceHods) || {};
    let loadedHod = String(d.hodName || '').trim();
    if (isMini && loadedHod) {
      const otherRefHods = Object.entries(refHods)
        .filter(([kb, v]) => kb !== (d.branchCode || '') && v)
        .map(([, v]) => String(v).trim().toLowerCase());
      if (otherRefHods.includes(loadedHod.toLowerCase())) {
        loadedHod = (!d.branchCode || d.branchCode === 'CUSTOM') ? '' : (refHods[d.branchCode] || '');
        d.hodName = loadedHod;
      }
    }
    $('fHodName').value = loadedHod;
    $('fMiniCoordName').value = d.coordinatorName || '';
    $('fAssessmentLabel').value = d.assessmentLabel || 'CAA';
    $('fCourseCoord').value = d.coordinatorName || '';
    $('fCourseTitle').value = d.courseTitle || '';
    $('fCourseCode').value = d.courseCode || '';
    $('fCourseType').value = d.courseType || 'Theory';
    $('fClassLine').value = d.classLine || '';
    $('fRegulation').value = d.regulation || 'SRIT R23';
    $('fPresDate').value = ddmmyyyyToIso(d.presentationDate);
    const durMatch = /\d+/.exec(String(d.durationValue || d.duration || ''));
    $('fDurationVal').value = durMatch ? durMatch[0] : '';
    $('fMode').value = d.mode || 'Offline';
    $('fSdgsInput').value = Array.isArray(d.sdgs) ? d.sdgs.join(', ') : String(d.sdgs || '');
    $('fNotes').value = d.notes || '';

    // Visibility per report type
    $('datePlaceWrap').classList.toggle('hidden', isSem);
    $('guideWrap').classList.toggle('hidden', rt === 'caseStudy');
    $('miniStaffWrap').classList.toggle('hidden', !isMini);
    $('courseFieldsWrap').classList.toggle('hidden', isMini);
    $('seminarFieldsWrap').classList.toggle('hidden', !isSem);
    $('rubricDetails').classList.toggle('hidden', isMini);
    $('createPptFromSeminarBtn').classList.toggle('hidden', !isSem);
    $('duplicateDraftBtn').classList.remove('hidden');

    // Template upgrade banner
    const upg = $('templateUpgradeBanner');
    if (currentBundle.hasTemplateUpdate) {
      $('templateUpgradeText').textContent = `Template rev ${currentBundle.latestTemplateRevision} is available (this draft is pinned to rev ${currentBundle.templateRevision}).`;
      upg.classList.remove('hidden');
    } else {
      upg.classList.add('hidden');
    }

    // Branch HOD hint
    if (isMini && d.branchCode && d.branchCode !== 'CUSTOM' && refHods[d.branchCode]) {
      $('hodNote').textContent = `Prefilled from the SRIT ${d.branchCode} reference (${refHods[d.branchCode]}). Verify current appointment before submission.`;
    } else {
      $('hodNote').textContent = 'Enter the HOD’s name with title for your selected department. Only Guide, HOD, and Department change in the locked 6-paragraph acknowledgement.';
    }

    updateModeUI();
    updateDeptBadge();
    updatePageRangeUI();
    renderBranchVmPreview(d.branchCode);
    renderPhotosList();
    renderRubricRows();
    renderReferencesList();
    renderPostGenEditor();
    loadOfferingsDropdown();
  }

  async function loadOfferingsDropdown() {
    if (!currentBundle || currentBundle.reportType === 'mini') return;
    try {
      const qs = new URLSearchParams();
      if (currentBundle.draft.branchCode && currentBundle.draft.branchCode !== 'CUSTOM') qs.set('branchCode', currentBundle.draft.branchCode);
      if (currentBundle.draft.academicYear) qs.set('academicYear', currentBundle.draft.academicYear);
      const res = await fetch('/api/tools/course-offerings?' + qs.toString(), { credentials: 'same-origin' });
      if (!res.ok) return;
      const data = await res.json();
      offeringsCache = data.offerings || [];
      const wrap = $('offeringSelectWrap');
      const sel = $('fOfferingSelect');
      if (!offeringsCache.length) {
        wrap.classList.add('hidden');
        return;
      }
      wrap.classList.remove('hidden');
      sel.innerHTML = '<option value="">Manual entry</option>';
      offeringsCache.forEach(o => {
        sel.add(new Option(`${o.courseCode} — ${o.courseTitle} (${o.academicYear})`, String(o.id)));
      });
    } catch {}
  }

  function scheduleSave() {
    if (!currentBundle) return;
    setSavePill('Unsaved…');
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => { saveNow(); }, 450);
  }

  // Serialize autosave and Generate so an older response cannot undo a recovery.
  let saves = Promise.resolve();
  function saveNow(allowRecovery = false) {
    clearTimeout(saveTimer);
    const bundle = currentBundle;
    saves = saves.then(() => saveBundle(bundle, allowRecovery));
    return saves;
  }

  async function saveBundle(bundle, allowRecovery) {
    if (!bundle || currentBundle !== bundle) return false;
    setSavePill('Saving…');
    const send = (path, method, payload) => fetch('/api/tools/assignments/drafts' + path, {
      method, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    try {
      let recovered = false;
      let missingPhotos = false;

      for (let attempt = 0; attempt < 2; attempt++) {
        const snapshot = JSON.stringify(bundle.draft);
        const res = await send('/' + bundle.id, 'PUT', { draft: bundle.draft });
        const data = await res.json();
        if (currentBundle !== bundle) return false;
        if (res.ok) {
          if (JSON.stringify(bundle.draft) !== snapshot) {
            scheduleSave();
            if (allowRecovery) setGlobalAlert('The form changed while saving. Click Generate again.');
            return false;
          }
          Object.assign(bundle, data);
          setSavePill('Saved', 'ok');
          if (missingPhotos) {
            setGlobalAlert('Form recovered. Please upload the seminar photos again before generating.');
            return false;
          }
          if (recovered) setGlobalAlert('');
          return true;
        }
        if (res.status !== 404 || data.detail !== 'Draft not found.' || attempt) {
          throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not save draft.');
        }
        setSavePill('Unsaved', 'warn');
        const notice = 'This draft is unavailable in the current session. Keep this tab open.';
        if (!allowRecovery || !confirm(notice + ' Save the visible form as a new draft in this session? Uploaded files cannot be copied.')) {
          setGlobalAlert(notice + ' Click Generate to recover the form.');
          return false;
        }
        const created = await send('', 'POST', {
          reportType: bundle.reportType, pdfStyle: bundle.draft.pdfStyle || selectedStyle,
        });
        const replacement = await created.json();
        if (currentBundle !== bundle) return false;
        if (!created.ok || !replacement.id) throw new Error(replacement.detail || 'Could not recover draft.');
        missingPhotos = Boolean(bundle.files?.length);
        const draft = bundle.draft;
        Object.assign(bundle, replacement, { draft });
        try { sessionStorage.setItem(ACTIVE_DRAFT_KEY, bundle.id); } catch {}
        recovered = true;
        invalidatePreview();
        if (missingPhotos) renderPhotosList();
        const url = new URL(window.location.href);
        if (url.searchParams.has('draft')) {
          url.searchParams.set('draft', bundle.id);
          history.replaceState(history.state, '', url);
        }
      }
    } catch (err) {
      if (currentBundle === bundle) {
        setSavePill('Save error', 'warn');
        setGlobalAlert(err.message || 'Could not save draft. Keep this tab open and retry.');
      }
    }
    return false;
  }

  async function createFreshDraft(reportType, duplicateFromId = null) {
    setGlobalAlert('');
    invalidatePreview();
    setSavePill('Creating…');
    const styleToUse = getSavedStylePref();
    try {
      const res = await fetch('/api/tools/assignments/drafts', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reportType, duplicateFromId, pdfStyle: styleToUse }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not create draft.');
      currentBundle = data;
      try { sessionStorage.setItem(ACTIVE_DRAFT_KEY, currentBundle.id); } catch {}
      hydrateFormFromBundle();
      setSavePill('Ready', 'ok');
    } catch (e) {
      setGlobalAlert(e.message || 'Could not create draft.');
      setSavePill('Error', 'warn');
    }
  }

  function canAutoRestorePreview(bundle) {
    if (!bundle || !bundle.draft || !bundle.draft.reportPlan) return false;
    const d = bundle.draft;
    if (!d.topicInput || !d.branchCode || !d.academicYear || !d.studentName || !d.rollNumber) return false;
    if (d.branchCode === 'CUSTOM' && !(d.customBranch || d.customDepartment)) return false;
    if (bundle.reportType === 'mini') return Boolean(d.guideName && d.hodName);
    return Boolean(d.courseTitle && d.courseCode && d.coordinatorName);
  }

  async function loadExistingDraft(draftId) {
    setGlobalAlert('');
    invalidatePreview();
    try {
      const res = await fetch(`/api/tools/assignments/drafts/${draftId}`, {
        credentials: 'same-origin',
        cache: 'no-store',
      });
      if (!res.ok) return false;
      currentBundle = await res.json();
      try { sessionStorage.setItem(ACTIVE_DRAFT_KEY, currentBundle.id); } catch {}
      hydrateFormFromBundle();
      setSavePill('Loaded', 'ok');
      if (canAutoRestorePreview(currentBundle)) {
        executeRender('rerender');
      }
      return true;
    } catch {
      return false;
    }
  }

  let activeJobId = null;

  async function parseJsonSafe(res) {
    const ct = (res.headers.get('content-type') || '').toLowerCase();
    if (ct.includes('application/json')) {
      try { return await res.json(); } catch {}
    }
    const raw = await res.text().catch(() => '');
    return {
      detail: raw && raw.length < 220 && !raw.trim().startsWith('<')
        ? raw.trim()
        : `Server returned HTTP ${res.status}. Please retry in a few seconds.`,
    };
  }

  function setGenProgress(show, pct = 0, label = '') {
    const wrap = $('genProgressWrap');
    const fill = $('genProgressFill');
    const lbl = $('genProgressLabel');
    const pctEl = $('genProgressPct');
    const stageWrap = $('stageProgressWrap');
    const stageFill = $('stageProgressFill');
    const clamped = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
    if (wrap) wrap.classList.toggle('hidden', !show);
    if (stageWrap) stageWrap.classList.toggle('hidden', !show);
    if (fill) fill.style.width = `${clamped}%`;
    if (stageFill) stageFill.style.width = `${clamped}%`;
    if (lbl && label) lbl.textContent = label;
    if (pctEl) pctEl.textContent = `${clamped}%`;
  }

  function cancelServerJobIfActive() {
    setGenProgress(false, 0, '');
    if (activeJobId && currentBundle) {
      const jid = activeJobId;
      const did = currentBundle.id;
      activeJobId = null;
      fetch(`/api/tools/assignments/drafts/${did}/render-pdf/jobs/${jid}`, {
        method: 'DELETE',
        credentials: 'same-origin',
      }).catch(() => {});
    }
  }

  async function executeRender(action) {
    if (!currentBundle) return;
    setGlobalAlert('');
    cancelServerJobIfActive();
    const saved = await saveNow(true);
    if (!saved) return;

    invalidatePreview();
    const myVersion = renderVersion;
    activeAbort = new AbortController();
    const signal = activeAbort.signal;

    $('generatePdfBtn').disabled = true;
    $('workedExampleBtn').disabled = $('tryExampleBtn').disabled = true;
    $('cancelGenerateBtn').classList.remove('hidden');
    const isAI = action === 'generate' && currentBundle.draft.contentSource === 'ai';
    const stageMsg = action === 'rerender'
      ? 'Re-rendering Modern, SRIT Classic & SRIT Original PDFs from your edited content…'
      : isAI
        ? 'Starting fast parallel AI generation & 3 PDF styles…'
        : 'Rendering Modern, SRIT Classic & SRIT Original PDFs…';
    setFormStatus(stageMsg, false);
    setGenProgress(true, isAI ? 6 : 35, stageMsg);
    $('pdfEmptyTitle').textContent = 'Preparing your A4 PDFs';
    $('pdfEmptyText').textContent = stageMsg;

    const reqBody = JSON.stringify({
      action,
      style: selectedStyle,
      includeAll: true,
      includeInlinePages: false,
    });

    try {
      let data = null;
      if (isAI) {
        // Non-blocking background job + live stage polling (never hits Render's 100s HTTP proxy timeout)
        const startRes = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/render-pdf/start`, {
          method: 'POST',
          credentials: 'same-origin',
          signal,
          headers: { 'Content-Type': 'application/json' },
          body: reqBody,
        });
        const startData = await parseJsonSafe(startRes);
        if (myVersion !== renderVersion) return;
        if (!startRes.ok) {
          const msg = typeof startData.detail === 'string'
            ? startData.detail
            : (startData.detail && startData.detail.message) || 'Could not start PDF generation.';
          throw new Error(msg);
        }
        activeJobId = startData.jobId;
        const maxPollMs = 240000;
        const pollStart = Date.now();
        let transientPollErrors = 0;
        let lastKnownStage = startData.stage || 'Starting PDF generation…';
        while (myVersion === renderVersion) {
          await new Promise(resolve => setTimeout(resolve, 1000));
          if (myVersion !== renderVersion || signal.aborted) return;
          if (Date.now() - pollStart > maxPollMs) {
            cancelServerJobIfActive();
            throw new Error(`AI generation took longer than expected during "${lastKnownStage}". Your inputs are saved — please retry.`);
          }
          let pollRes;
          try {
            pollRes = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/render-pdf/jobs/${activeJobId}`, {
              credentials: 'same-origin',
              cache: 'no-store',
              signal,
            });
          } catch (netErr) {
            if (netErr && netErr.name === 'AbortError') return;
            transientPollErrors += 1;
            if (transientPollErrors <= 3) continue;
            throw new Error('Temporary network interruption while checking progress. Please retry.');
          }
          const job = await parseJsonSafe(pollRes);
          if (myVersion !== renderVersion) return;
          if (!pollRes.ok) {
            if (pollRes.status >= 500 && transientPollErrors < 3) {
              transientPollErrors += 1;
              continue;
            }
            throw new Error(typeof job.detail === 'string' ? job.detail : 'Render job status unavailable. Please retry.');
          }
          transientPollErrors = 0;
          if (job.status === 'running') {
            const elapsed = Number(job.elapsedSeconds || 0);
            const pct = Math.max(8, Math.min(96, Number(job.progress || 10)));
            lastKnownStage = job.stage || lastKnownStage;
            const liveMsg = `${lastKnownStage}${elapsed > 0 ? ` (${elapsed}s)` : ''}`;
            setGenProgress(true, pct, liveMsg);
            setFormStatus(liveMsg, false);
            $('pdfEmptyText').textContent = liveMsg;
            continue;
          }
          activeJobId = null;
          if (job.status === 'done' && job.result) {
            setGenProgress(true, 100, 'Complete!');
            data = job.result;
            break;
          }
          if (job.status === 'canceled') return;
          throw new Error(typeof job.detail === 'string' ? job.detail : 'Could not render the PDF.');
        }
      } else {
        const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/render-pdf`, {
          method: 'POST',
          credentials: 'same-origin',
          signal,
          headers: { 'Content-Type': 'application/json' },
          body: reqBody,
        });
        data = await parseJsonSafe(res);
        if (myVersion !== renderVersion) return;
        if (!res.ok) {
          const msg = typeof data.detail === 'string'
            ? data.detail
            : (data.detail && data.detail.message) || 'Could not render the PDF.';
          throw new Error(msg);
        }
      }

      if (!data || myVersion !== renderVersion) return;
      currentBundle.draft = data.draft;
      currentBundle.revisionHash = data.revisionHash;
      renderBundle = data;
      updateModeUI();
      renderPostGenEditor();
      displayRenderedPDF(false);
      setGenProgress(false, 100, '');
      const qaWarns = (data.qa && Array.isArray(data.qa.warnings) && data.qa.warnings.length)
        ? ` Note: ${data.qa.warnings.join(' ')}`
        : '';
      const review = data.qa?.academicReview;
      const reviewText = review?.status === 'automated'
        ? `AI evidence review ${review.rubricScore}/10. ${review.flagged} blocks need review. ` +
          Object.values(review.ledger).filter(row => row.level < 2).slice(0, 2).map(row => row.finding).join(' ')
        : 'Academic content has not been independently verified.';
      setFormStatus(`All three styles passed automated PDF checks. ${reviewText}${qaWarns} Review every page, details, and citations before submitting.`, false);
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (myVersion !== renderVersion) return;
      activeJobId = null;
      setGenProgress(false, 0, '');
      invalidatePreview(err.message || 'Could not render the PDF.');
      $('pdfEmptyTitle').textContent = 'PDF unavailable';
      setFormStatus(err.message || 'Could not render the PDF.', true);
      setGlobalAlert(err.message || 'Could not render the PDF.');
    } finally {
      if (myVersion === renderVersion) {
        $('generatePdfBtn').disabled = false;
        $('workedExampleBtn').disabled = $('tryExampleBtn').disabled = false;
        $('cancelGenerateBtn').classList.add('hidden');
        setGenProgress(false, 0, '');
        activeAbort = null;
      }
    }
  }

  window.AssignmentsApp = {
    zoom: 100,
    currentPageIndex: 0,

    async init() {
      window.SRITTools.mountHeader('assignments');
      window.SRITTools.onIdentityChange = me => {
        const isAuthor = Boolean(me && me.isAuthor);
        $('openTemplateEditorBtn').classList.toggle('hidden', !isAuthor);
        const hasProfile = Boolean(me && me.profile && (me.profile.name || me.profile.rollNumber));
        $('applyProfileBtn').classList.toggle('hidden', !hasProfile);
      };

      if (document.fullscreenEnabled) {
        $('pdfFullBtn').classList.remove('hidden');
        document.addEventListener('fullscreenchange', () => {
          $('pdfFullBtn').textContent = document.fullscreenElement === $('pdfViewerCard') ? 'Exit fullscreen' : 'Fullscreen';
        });
      }

      $('pdfStage').addEventListener('scroll', () => {
        if (!renderBundle) return;
        const figs = $('pdfPagesWrap').children;
        let i = 0;
        for (const fig of figs) {
          if (fig.offsetTop <= $('pdfStage').scrollTop + 100) i++;
          else break;
        }
        const idx = Math.max(0, i - 1);
        AssignmentsApp.currentPageIndex = idx;
        $('pdfPageJump').value = String(idx);
        updatePrevNextDisabled();
      });

      try {
        const [cfgRes] = await Promise.all([
          fetch('/api/tools/assignments/config', { credentials: 'same-origin', cache: 'no-store' }),
          window.SRITTools.loadMe(),
        ]);
        if (!cfgRes.ok) throw new Error('Could not load Assignment Generator configuration.');
        cfg = await cfgRes.json();
        selectedStyle = getSavedStylePref();
        updateStyleUI();

        // Check URL ?draft= or sessionStorage restore
        const params = new URLSearchParams(window.location.search);
        const urlDraft = params.get('draft');
        let restored = false;
        if (urlDraft) {
          restored = await loadExistingDraft(urlDraft);
        } else {
          let prevId = null;
          try { prevId = sessionStorage.getItem(ACTIVE_DRAFT_KEY); } catch {}
          if (prevId) restored = await loadExistingDraft(prevId);
        }
        if (!restored) {
          await createFreshDraft('mini');
        }
      } catch (e) {
        setGlobalAlert(e.message || 'Initialization failed.');
      }
    },

    selectStyle(style, persist = false) {
      if (!VALID_STYLES.includes(style)) return;
      const changed = selectedStyle !== style;
      selectedStyle = style;
      if (persist) saveStylePref(style);
      updateStyleUI();
      if (currentBundle) syncDraftStyleOnly();
      if (changed && renderBundle && renderBundle.variants && renderBundle.variants[style]) {
        displayRenderedPDF(true);
      }
    },

    async switchReportType(reportType) {
      if (currentBundle && currentBundle.reportType === reportType) return;
      await createFreshDraft(reportType);
    },

    async startNewReport(reportType, confirmReset = false) {
      const rt = reportType || (currentBundle ? currentBundle.reportType : 'mini');
      if (confirmReset && currentBundle && (currentBundle.draft.topicInput || currentBundle.draft.studentName)) {
        if (!confirm('Start a fresh report with blank Academic Year and Branch?')) return;
      }
      await createFreshDraft(rt);
    },

    async duplicateCurrentDraft() {
      if (!currentBundle) return;
      await saveNow();
      await createFreshDraft(currentBundle.reportType, currentBundle.id);
      setFormStatus('Duplicated draft. Select Branch (for Mini Project) and Academic Year before generating.', false);
    },

    async clearAllFields() {
      if (!currentBundle) return;
      const rt = currentBundle.reportType;
      const tpl = currentBundle.pinnedTemplate;
      const d = currentBundle.draft;
      const aiReady = Boolean(cfg && cfg.aiConfigured);
      d.contentSource = aiReady ? 'ai' : 'sample';
      d.inputMode = 'topic';
      d.topicInput = '';
      d.title = '';
      d.titleSuggestion = '';
      d.totalPages = rt === 'mini' ? 17 : 9;
      d.branchCode = null;
      d.customBranch = '';
      d.customSpecialization = '';
      d.customDepartment = '';
      d.customVision = '';
      d.customMission = '';
      d.department = '';
      d.academicYear = null;
      d.studentName = '';
      d.rollNumber = '';
      d.classLine = '';
      d.courseTitle = '';
      d.courseCode = '';
      d.courseType = 'Theory';
      d.regulation = 'SRIT R23';
      d.assessmentLabel = 'CAA';
      d.guideName = '';
      d.guideDesignation = '';
      d.coordinatorName = '';
      d.hodName = '';
      d.date = '';
      d.place = (tpl.institution && tpl.institution.location) || 'Ananthapuramu';
      d.presentationDate = '';
      d.durationValue = '';
      d.duration = '';
      d.mode = 'Offline';
      d.sdgs = [];
      d.notes = '';
      d.references = [];
      d.reportPlan = null;
      d.unresolvedQuestions = [];
      if (rt !== 'mini' && tpl[rt] && tpl[rt].rubric) {
        d.rubric = JSON.parse(JSON.stringify(tpl[rt].rubric));
      }
      invalidatePreview();
      hydrateFormFromBundle();
      setFormStatus('All fields cleared. Ready for a fresh report.', false);
      await saveNow();
    },

    onSourceChange(val) {
      if (!currentBundle) return;
      currentBundle.draft.contentSource = val;
      invalidatePreview('Content source changed — generate PDF to refresh preview.');
      updateModeUI();
      updatePageRangeUI();
      scheduleSave();
    },

    onInputModeChange(mode) {
      if (!currentBundle) return;
      currentBundle.draft.inputMode = mode;
      if (mode === 'title') {
        currentBundle.draft.title = currentBundle.draft.topicInput || '';
      }
      invalidatePreview('Input mode changed — generate PDF to refresh preview.');
      updateModeUI();
      scheduleSave();
    },

    onTopicInputChange(val) {
      if (!currentBundle) return;
      currentBundle.draft.topicInput = val;
      if (currentBundle.draft.inputMode === 'title') {
        currentBundle.draft.title = val;
        currentBundle.draft.titleSuggestion = '';
      }
      invalidatePreview('Topic/title changed — generate PDF to refresh preview.');
      scheduleSave();
    },

    onGeneratedTitleEdit(val) {
      if (!currentBundle) return;
      currentBundle.draft.title = val;
      if (currentBundle.draft.reportPlan) {
        currentBundle.draft.reportPlan.title = val;
      }
      invalidatePreview('Generated title edited — click Update PDFs (No AI Call) to refresh.');
      scheduleSave();
    },

    applyTitleSuggestion() {
      if (!currentBundle || !currentBundle.draft.titleSuggestion) return;
      const sug = currentBundle.draft.titleSuggestion;
      currentBundle.draft.topicInput = sug;
      currentBundle.draft.title = sug;
      currentBundle.draft.titleSuggestion = '';
      $('fTopicInput').value = sug;
      if (currentBundle.draft.reportPlan) currentBundle.draft.reportPlan.title = sug;
      invalidatePreview('Applied spelling suggestion — update or generate PDF to refresh.');
      updateModeUI();
      scheduleSave();
    },

    onTotalPagesChange(val) {
      if (!currentBundle) return;
      const n = parseInt(val, 10);
      if (!Number.isNaN(n)) {
        currentBundle.draft.totalPages = n;
        updatePageBreakdown();
        invalidatePreview('Page count changed — generate PDF to refresh preview.');
        scheduleSave();
      }
    },

    onBranchChange(branchCode) {
      if (!currentBundle) return;
      const prev = priorBranch;
      priorBranch = branchCode;
      currentBundle.draft.branchCode = branchCode || null;
      const tpl = currentBundle.pinnedTemplate;
      const isCustom = branchCode === 'CUSTOM';
      if (branchCode && !isCustom && tpl.branches && tpl.branches[branchCode]) {
        const officialDept = tpl.branches[branchCode].department;
        currentBundle.draft.department = officialDept;
        currentBundle.draft.customDepartment = officialDept;
        $('fCustomDepartment').value = officialDept;
      } else if (isCustom) {
        currentBundle.draft.department = '';
        if (branchCode !== prev) {
          currentBundle.draft.customDepartment = '';
          $('fCustomDepartment').value = '';
        }
      } else {
        currentBundle.draft.department = '';
        currentBundle.draft.customDepartment = '';
        $('fCustomDepartment').value = '';
      }
      const refHods = (cfg && cfg.referenceHods) || {};
      const otherRefHods = Object.entries(refHods)
        .filter(([kb, v]) => kb !== (branchCode || '') && v)
        .map(([, v]) => String(v).trim().toLowerCase());
      const curHodLow = String($('fHodName').value || currentBundle.draft.hodName || '').trim().toLowerCase();
      if (branchCode !== prev || (currentBundle.reportType === 'mini' && curHodLow && otherRefHods.includes(curHodLow))) {
        if (currentBundle.reportType === 'mini') {
          const suggestedHod = (branchCode && !isCustom && refHods[branchCode]) ? refHods[branchCode] : '';
          currentBundle.draft.hodName = suggestedHod;
          currentBundle.draft.coordinatorName = '';
          $('fHodName').value = suggestedHod;
          $('fMiniCoordName').value = '';
          $('hodNote').textContent = suggestedHod
            ? `Prefilled from the SRIT ${branchCode} reference (${suggestedHod}). Verify current appointment before submission.`
            : 'Enter the HOD’s name with title for your selected department. Only Guide, HOD, and Department change in the locked 6-paragraph acknowledgement.';
        } else if (prev && branchCode !== prev) {
          currentBundle.draft.coordinatorName = '';
          currentBundle.draft.courseTitle = '';
          currentBundle.draft.courseCode = '';
          currentBundle.draft.classLine = '';
          $('fCourseCoord').value = '';
          $('fCourseTitle').value = '';
          $('fCourseCode').value = '';
          $('fClassLine').value = '';
        }
      }
      invalidatePreview('Branch changed — generate or update PDF to refresh preview.');
      updateDeptBadge();
      renderBranchVmPreview(branchCode);
      loadOfferingsDropdown();
      scheduleSave();
    },

    onCustomDeptField(key, value) {
      if (!currentBundle) return;
      currentBundle.draft[key] = value;
      if (key === 'customDepartment') {
        currentBundle.draft.department = value;
      }
      updateDeptBadge();
      invalidatePreview('Department details changed — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    onFieldChange(key, value) {
      if (!currentBundle) return;
      currentBundle.draft[key] = value;
      invalidatePreview('Report details changed — generate or update PDF to refresh preview.');
      if (key === 'academicYear') {
        loadOfferingsDropdown();
        this._checkSubmissionDateWarning();
      }
      scheduleSave();
    },

    onDateInput(key, isoVal) {
      if (!currentBundle) return;
      currentBundle.draft[key] = isoToDdmmyyyy(isoVal);
      invalidatePreview('Date changed — generate or update PDF to refresh preview.');
      if (key === 'date') this._checkSubmissionDateWarning();
      scheduleSave();
    },

    _checkSubmissionDateWarning() {
      if (!currentBundle) return;
      const d = currentBundle.draft || {};
      const dtVal = String(d.date || '').trim();
      const yrVal = String(d.academicYear || '').trim();
      if (!dtVal || !/^\d{4}-\d{4}$/.test(yrVal)) return;
      const m = dtVal.match(/(\d{4})$/);
      if (!m) return;
      const dy = Number(m[1]);
      const [y1, y2] = yrVal.split('-').map(Number);
      if (dy < y1 || dy > y2) {
        setFormStatus(`Heads up: submission date (${dtVal}) falls outside academic year ${yrVal}.`, true);
      }
    },

    onDurationChange(val) {
      if (!currentBundle) return;
      currentBundle.draft.durationValue = String(val || '').trim();
      currentBundle.draft.duration = val ? `${val} minutes` : '';
      invalidatePreview('Presentation duration changed — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    onSdgsInput(val) {
      if (!currentBundle) return;
      currentBundle.draft.sdgs = String(val || '')
        .split(',')
        .map(s => s.trim())
        .filter(Boolean);
      invalidatePreview('SDGs changed — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    onRubricChange(idx, col, val) {
      if (!currentBundle) return;
      const base = currentBundle.draft.rubric || JSON.parse(JSON.stringify(currentBundle.pinnedTemplate[currentBundle.reportType].rubric));
      if (base[idx]) {
        base[idx][col] = col === 1 ? Math.max(1, Math.min(100, parseInt(val, 10) || 2)) : val;
        base[idx][2] = null;
      }
      currentBundle.draft.rubric = base;
      invalidatePreview('Evaluation rubric changed — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    resetRubric() {
      if (!currentBundle || currentBundle.reportType === 'mini') return;
      currentBundle.draft.rubric = JSON.parse(JSON.stringify(currentBundle.pinnedTemplate[currentBundle.reportType].rubric));
      renderRubricRows();
      invalidatePreview('Evaluation rubric reset — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    addReference() {
      if (!currentBundle) return;
      currentBundle.draft.references = currentBundle.draft.references || [];
      currentBundle.draft.references.push({ id: `src_${Date.now()}`, citation: '', url: '' });
      renderReferencesList();
      scheduleSave();
    },

    onRefChange(idx, field, val) {
      if (!currentBundle || !currentBundle.draft.references[idx]) return;
      currentBundle.draft.references[idx][field] = val;
      invalidatePreview('References changed — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    removeReference(idx) {
      if (!currentBundle) return;
      currentBundle.draft.references.splice(idx, 1);
      renderReferencesList();
      invalidatePreview('References changed — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    onPlanAbstractEdit(blockIdx, val) {
      if (!currentBundle || !currentBundle.draft.reportPlan || !currentBundle.draft.reportPlan.abstract) return;
      currentBundle.draft.reportPlan.abstract[blockIdx][1] = val;
      invalidatePreview('Abstract edited — click Update PDFs (No AI Call) to refresh.');
      scheduleSave();
    },

    onPlanBlockEdit(pageIdx, blockIdx, val) {
      if (!currentBundle || !currentBundle.draft.reportPlan || !currentBundle.draft.reportPlan.body[pageIdx]) return;
      currentBundle.draft.reportPlan.body[pageIdx][2][blockIdx][1] = val;
      invalidatePreview('Report prose edited — click Update PDFs (No AI Call) to refresh.');
      scheduleSave();
    },

    async onSubmitGenerate(event) {
      event.preventDefault();
      await executeRender('generate');
    },

    async rerenderEditedPlan() {
      await executeRender('rerender');
    },

    cancelGeneration() {
      cancelServerJobIfActive();
      invalidatePreview('Generation canceled. Your form inputs were preserved.');
      setFormStatus('Generation canceled.', false);
    },

    async loadExample(worked = false) {
      if (!currentBundle) return;
      if ((currentBundle.draft.studentName || currentBundle.draft.topicInput) &&
          !confirm('Replace this draft’s report and form fields with a worked example and synthetic details?')) {
        return;
      }
      const rt = currentBundle.reportType;
      const d = currentBundle.draft;
      d.contentSource = 'sample';
      d.inputMode = 'topic';
      const example = cfg.workedExamples[rt];
      d.topicInput = worked ? example[0] : 'Trigonometry';
      d.branchCode = 'CAD';
      d.customBranch = '';
      d.customSpecialization = '';
      d.customDepartment = currentBundle.pinnedTemplate.branches.CAD.department;
      d.customVision = '';
      d.customMission = '';
      d.department = currentBundle.pinnedTemplate.branches.CAD.department;
      d.academicYear = '2026-2027';
      d.totalPages = worked ? example[1] : rt === 'mini' ? 17 : 9;
      d.studentName = 'Example Student';
      d.rollNumber = 'TEST01';
      d.place = 'Ananthapuramu';
      d.guideName = 'Example Guide';
      d.guideDesignation = 'Assistant Professor';
      d.hodName = 'Dr. A. Example';
      // Only set Example Coordinator on Case Study/Seminar so Mini Project never leaks stale demo coordinator
      d.coordinatorName = rt !== 'mini' ? 'Example Coordinator' : '';
      d.assessmentLabel = 'CAA';
      [d.courseTitle, d.courseCode] = worked ? {
        mini: ['Database Systems','DB101'], caseStudy: ['Artificial Intelligence','AI101'],
        seminar: ['Oral History','HIST101']
      }[rt] : ['Engineering Mathematics', 'MATH101'];
      d.courseType = 'Theory';
      d.classLine = 'II B.Tech, Semester I';
      d.regulation = 'SRIT R23';
      d.presentationDate = '25-12-2026';
      d.durationValue = '20';
      d.duration = '20 minutes';
      d.mode = 'Offline';
      d.sdgs = worked && rt === 'seminar' ? ['11'] : ['9'];
      d.reportPlan = null;
      hydrateFormFromBundle();
      await executeRender('generate');
    },

    goPage(index) {
      const figs = $('pdfPagesWrap').children;
      if (!figs.length) return;
      const clamped = Math.max(0, Math.min(index, figs.length - 1));
      AssignmentsApp.currentPageIndex = clamped;
      const fig = figs[clamped];
      if (fig) $('pdfStage').scrollTop = Math.max(0, fig.offsetTop - 10);
      $('pdfPageJump').value = String(clamped);
      updatePrevNextDisabled();
    },

    zoomTo(nextZoom) {
      AssignmentsApp.zoom = Math.max(80, Math.min(220, nextZoom));
      applyZoomWidth();
      AssignmentsApp.goPage(AssignmentsApp.currentPageIndex);
    },

    async toggleFullscreen() {
      try {
        if (document.fullscreenElement === $('pdfViewerCard')) {
          await document.exitFullscreen();
        } else {
          await $('pdfViewerCard').requestFullscreen();
        }
      } catch {
        setFormStatus('Use Open PDF ↗ to view the report in a full browser tab.', false);
      }
    },

    applySavedProfile() {
      const me = window.SRITTools.me;
      if (!me || !me.profile || !currentBundle) return;
      const p = me.profile;
      if (p.name) currentBundle.draft.studentName = p.name;
      if (p.rollNumber) currentBundle.draft.rollNumber = p.rollNumber;
      if (p.branchCode && currentBundle.pinnedTemplate.branches[p.branchCode]) {
        AssignmentsApp.onBranchChange(p.branchCode);
      }
      const cls = [p.yearOfStudy, p.semester, p.section].filter(Boolean).join(', ');
      if (cls && !currentBundle.draft.classLine) currentBundle.draft.classLine = cls;
      hydrateFormFromBundle();
      invalidatePreview('Profile applied — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    applyCourseOffering(idStr) {
      if (!idStr || !currentBundle) return;
      const off = offeringsCache.find(o => String(o.id) === String(idStr));
      if (!off) return;
      const d = currentBundle.draft;
      d.courseCode = off.courseCode || d.courseCode;
      d.courseTitle = off.courseTitle || d.courseTitle;
      d.courseType = off.courseType || d.courseType;
      d.regulation = off.regulation || d.regulation;
      d.classLine = off.classLine || d.classLine;
      if (off.coordinatorName) d.coordinatorName = off.coordinatorName;
      if (off.guideName) d.guideName = off.guideName;
      if (off.guideDesignation) d.guideDesignation = off.guideDesignation;
      hydrateFormFromBundle();
      invalidatePreview('Course offering applied — generate or update PDF to refresh preview.');
      scheduleSave();
    },

    onPhotoDrop(event) {
      event.preventDefault();
      const dz = $('seminarDropzone');
      if (dz) dz.classList.remove('drag-over');
      const files = event.dataTransfer && event.dataTransfer.files;
      if (files && files.length) {
        AssignmentsApp.uploadPhotos({ target: { files, value: '' } });
      }
    },

    async uploadPhotos(event) {
      if (!currentBundle) return;
      const files = Array.from(event.target.files || []);
      if (event.target) event.target.value = '';
      if (!files.length) return;
      setGlobalAlert('');
      for (const file of files) {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('kind', 'seminar_photo');
        try {
          const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files`, {
            method: 'POST',
            credentials: 'same-origin',
            body: fd,
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data.detail || 'Photo upload failed.');
          currentBundle.files = data.files;
          currentBundle.revisionHash = data.revisionHash;
        } catch (e) {
          setGlobalAlert(e.message || 'Could not upload photo.');
          break;
        }
      }
      invalidatePreview('Photos updated — generate or update PDF to refresh preview.');
      renderPhotosList();
      updatePageBreakdown();
    },

    async rotatePhoto(fileId, newRot) {
      if (!currentBundle) return;
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files/${fileId}`, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rotation: newRot }),
      });
      if (res.ok) {
        const data = await res.json();
        currentBundle.files = data.files;
        currentBundle.revisionHash = data.revisionHash;
        invalidatePreview('Photo rotated — update PDF to refresh preview.');
        renderPhotosList();
      }
    },

    async movePhoto(idx, delta) {
      if (!currentBundle) return;
      const arr = [...(currentBundle.files || [])];
      const next = idx + delta;
      if (next < 0 || next >= arr.length) return;
      [arr[idx], arr[next]] = [arr[next], arr[idx]];
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files/reorder`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fileIds: arr.map(f => f.id) }),
      });
      if (res.ok) {
        const data = await res.json();
        currentBundle.files = data.files;
        currentBundle.revisionHash = data.revisionHash;
        invalidatePreview('Photo order changed — update PDF to refresh preview.');
        renderPhotosList();
      }
    },

    async deletePhoto(fileId) {
      if (!currentBundle) return;
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files/${fileId}`, {
        method: 'DELETE',
        credentials: 'same-origin',
      });
      if (res.ok) {
        const data = await res.json();
        currentBundle.files = data.files;
        currentBundle.revisionHash = data.revisionHash;
        invalidatePreview('Photo removed — update PDF to refresh preview.');
        renderPhotosList();
        updatePageBreakdown();
      }
    },

    async createPptFromSeminar() {
      if (!currentBundle) return;
      await saveNow();
      window.location.href = `/tools/ppt?sourceDraftId=${encodeURIComponent(currentBundle.id)}`;
    },

    async openDraftsModal() {
      $('draftsModal').classList.remove('hidden');
      const list = $('draftsModalList');
      list.innerHTML = '<div style="font-size:0.82rem;color:var(--ink-secondary);">Loading saved drafts…</div>';
      try {
        const res = await fetch('/api/tools/assignments/drafts', { credentials: 'same-origin', cache: 'no-store' });
        const data = await res.json();
        const drafts = data.drafts || [];
        if (!drafts.length) {
          list.innerHTML = '<div style="font-size:0.82rem;color:var(--ink-secondary);">No saved drafts yet.</div>';
          return;
        }
        const names = { mini: 'Mini Project', caseStudy: 'Case Study', seminar: 'Seminar' };
        list.innerHTML = drafts.map(dr => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 12px;border:1px solid var(--border);border-radius:12px;">
            <div style="min-width:0;">
              <div style="font-size:0.84rem;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(dr.title || 'Untitled ' + (names[dr.reportType] || dr.reportType))}</div>
              <div style="font-size:0.72rem;color:var(--ink-muted);">${esc(names[dr.reportType] || dr.reportType)} · ${esc(dr.branchCode || 'No branch')} · ${esc(dr.academicYear || 'No year')} · ${esc(dr.pdfStyle || 'modern')}</div>
            </div>
            <div style="display:flex;gap:6px;flex-shrink:0;">
              <button type="button" class="btn btn-primary btn-sm" onclick="AssignmentsApp.openDraftById('${esc(dr.id)}')">Open</button>
              <button type="button" class="btn btn-danger-soft btn-sm" onclick="AssignmentsApp.deleteDraftById('${esc(dr.id)}')">✕</button>
            </div>
          </div>
        `).join('');
      } catch {
        list.innerHTML = '<div class="alert alert-error">Could not load drafts.</div>';
      }
    },

    async openDraftById(id) {
      AssignmentsApp.closeModal('draftsModal');
      await loadExistingDraft(id);
    },

    async deleteDraftById(id) {
      if (!confirm('Delete this saved draft?')) return;
      await fetch(`/api/tools/assignments/drafts/${id}`, { method: 'DELETE', credentials: 'same-origin' });
      if (currentBundle && currentBundle.id === id) {
        await createFreshDraft(currentBundle.reportType);
      }
      AssignmentsApp.openDraftsModal();
    },

    openTemplateDiffModal() {
      if (!currentBundle) return;
      const list = $('templateDiffList');
      const diffs = currentBundle.templateDiff || [];
      list.innerHTML = diffs.length
        ? diffs.map(d => `<div class="diff-pane"><strong>${esc(d.path)}</strong><div style="margin-top:4px;font-size:0.75rem;">Old: ${esc(JSON.stringify(d.old))}<br/>New: ${esc(JSON.stringify(d.new))}</div></div>`).join('')
        : '<div style="font-size:0.82rem;">No field differences detected.</div>';
      $('templateDiffModal').classList.remove('hidden');
    },

    async confirmUpgradeTemplate() {
      if (!currentBundle) return;
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/upgrade-template`, {
        method: 'POST',
        credentials: 'same-origin',
      });
      if (res.ok) {
        currentBundle = await res.json();
        AssignmentsApp.closeModal('templateDiffModal');
        invalidatePreview('Template upgraded — generate or update PDF to apply latest revision.');
        hydrateFormFromBundle();
      }
    },

    async openTemplateEditor() {
      $('templateEditorModal').classList.remove('hidden');
      const alertBox = $('tplEditorAlert');
      alertBox.classList.add('hidden');
      try {
        const res = await fetch('/api/tools/admin/templates', { credentials: 'same-origin' });
        if (!res.ok) throw new Error('Author session required.');
        const data = await res.json();
        $('tplRevInfo').textContent = `Published Revision: ${data.publishedRevision}${data.draft ? ' · Draft ready to publish' : ''}`;
        $('tplJsonTextarea').value = JSON.stringify(data.draft ? data.draft.data : data.published, null, 2);
        $('tplRevisionsList').innerHTML = (data.revisions || []).map(r => `
          <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border:1px solid var(--border);border-radius:10px;font-size:0.76rem;">
            <span><strong>Rev ${r.revision}</strong> (${esc(r.status)}) — ${esc(r.note || '')}</span>
            ${r.status !== 'published' && r.status !== 'draft' ? `<button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.rollbackTemplate(${r.revision})">Rollback</button>` : ''}
          </div>
        `).join('');
      } catch (e) {
        alertBox.textContent = e.message || 'Could not load template editor.';
        alertBox.className = 'alert alert-error';
        alertBox.classList.remove('hidden');
      }
    },

    async saveTemplateDraft() {
      const alertBox = $('tplEditorAlert');
      try {
        const parsed = JSON.parse($('tplJsonTextarea').value);
        const res = await fetch('/api/tools/admin/templates/draft', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ data: parsed, note: $('tplChangeNote').value || '' }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Could not save template draft.');
        alertBox.textContent = `Saved template draft (rev ${data.revision}). Click Publish Revision to make it live for new reports.`;
        alertBox.className = 'alert alert-info';
        alertBox.classList.remove('hidden');
      } catch (e) {
        alertBox.textContent = e.message || 'Invalid template JSON.';
        alertBox.className = 'alert alert-error';
        alertBox.classList.remove('hidden');
      }
    },

    async publishTemplateDraft() {
      const alertBox = $('tplEditorAlert');
      const res = await fetch('/api/tools/admin/templates/publish', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ note: $('tplChangeNote').value || '' }),
      });
      const data = await res.json();
      if (!res.ok) {
        alertBox.textContent = data.detail || 'Publish failed.';
        alertBox.className = 'alert alert-error';
        alertBox.classList.remove('hidden');
        return;
      }
      alertBox.textContent = `Published revision ${data.revision}. Existing drafts remain pinned unless upgraded.`;
      alertBox.className = 'alert alert-info';
      alertBox.classList.remove('hidden');
      AssignmentsApp.openTemplateEditor();
    },

    async rollbackTemplate(rev) {
      if (!confirm(`Roll back published template to revision ${rev}?`)) return;
      await fetch('/api/tools/admin/templates/rollback', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ targetRevision: rev }),
      });
      AssignmentsApp.openTemplateEditor();
    },

    async uploadAsset(kind, event) {
      const file = event.target.files && event.target.files[0];
      event.target.value = '';
      if (!file) return;
      const fd = new FormData();
      fd.append('kind', kind);
      fd.append('file', file);
      const res = await fetch('/api/tools/admin/templates/assets', {
        method: 'POST',
        credentials: 'same-origin',
        body: fd,
      });
      const data = await res.json();
      if (res.ok && data.assetId) {
        try {
          const parsed = JSON.parse($('tplJsonTextarea').value);
          parsed.institution[kind === 'logo' ? 'logoAssetId' : 'letterheadAssetId'] = data.assetId;
          $('tplJsonTextarea').value = JSON.stringify(parsed, null, 2);
          const alertBox = $('tplEditorAlert');
          alertBox.textContent = `Uploaded ${kind} asset (${data.assetId}). Save Draft & Publish to activate.`;
          alertBox.className = 'alert alert-info';
          alertBox.classList.remove('hidden');
        } catch {}
      }
    },

    closeModal(id) {
      $(id).classList.add('hidden');
    },
  };

  document.addEventListener('DOMContentLoaded', () => AssignmentsApp.init());
})();
