const AssignmentsApp = (() => {
  const DRAFT_ID_KEY = 'srit_tools_active_draft_id';
  let currentBundle = null; // { id, reportType, pinnedTemplate, draft, files, ... }
  let currentStep = 1;
  let saveTimer = null;
  let branchReqSeq = 0;
  let previewReqSeq = 0;
  let previewAbort = null;
  let aiAbort = null;
  let pendingRegen = null; // { sectionId, previous, candidate }
  let cachedOfferings = [];
  let cachedPaginated = null;

  const esc = (s) => SRITTools.escapeHtml(s);

  function isoToDmy(iso) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso || '';
    const [y, m, d] = iso.split('-');
    return `${d}-${m}-${y}`;
  }

  function dmyToIso(dmy) {
    if (!dmy || !/^\d{2}-\d{2}-\d{4}$/.test(dmy)) return '';
    const [d, m, y] = dmy.split('-');
    return `${y}-${m}-${d}`;
  }

  function setGlobalAlert(msg, isError = true) {
    const el = document.getElementById('globalAlertBox');
    if (!msg) { el.classList.add('hidden'); return; }
    el.className = `alert ${isError ? 'alert-error' : 'alert-safe'}`;
    el.textContent = msg;
    el.classList.remove('hidden');
  }

  function setSavePill(txt, kind = '') {
    const el = document.getElementById('saveStatusPill');
    const mob = document.getElementById('mobileSaveLabel');
    if (el) {
      el.textContent = txt;
      el.className = `pill ${kind}`;
    }
    if (mob) mob.textContent = txt;
  }

  async function init() {
    SRITTools.onIdentityChange = (me) => {
      const hasProfile = !!(me && me.profile && me.profile.consentToReuse);
      document.getElementById('applyProfileBtn').classList.toggle('hidden', !hasProfile);
      document.getElementById('openTemplateEditorBtn').classList.toggle('hidden', !(me && me.isAuthor));
    };
    SRITTools.mountHeader('assignments');

    // Build SDG 1..17 multi-select chips
    const sdgHost = document.getElementById('sdgMultiSelect');
    sdgHost.innerHTML = Array.from({ length: 17 }, (_, i) => {
      const code = `SDG ${i + 1}`;
      return `<button type="button" class="sdg-chip" data-sdg="${code}" onclick="AssignmentsApp.toggleSdg('${code}')">${code}</button>`;
    }).join('');

    // Restore last active draft on refresh, or start a fresh Mini Project
    const savedId = localStorage.getItem(DRAFT_ID_KEY);
    if (savedId) {
      try {
        const res = await fetch(`/api/tools/assignments/drafts/${savedId}`, { credentials: 'same-origin', cache: 'no-store' });
        if (res.ok) {
          currentBundle = await res.json();
          renderAll();
          return;
        }
      } catch (e) {}
    }
    await startNewReport('mini');
  }

  async function startNewReport(reportType, duplicateFromId = null) {
    setGlobalAlert('');
    cachedPaginated = null;
    try {
      const res = await fetch('/api/tools/assignments/drafts', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reportType, duplicateFromId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not create draft.');
      currentBundle = data;
      localStorage.setItem(DRAFT_ID_KEY, currentBundle.id);
      currentStep = 1;
      renderAll();
      setSavePill('New Draft', 'pill-accent');
    } catch (e) {
      setGlobalAlert(e.message || 'Failed to start report.');
    }
  }

  async function duplicateCurrentDraft() {
    if (!currentBundle) return;
    await startNewReport(currentBundle.reportType, currentBundle.id);
    setGlobalAlert('Duplicated draft created. Please select Academic Year (and Branch for Mini Project).', false);
  }

  function setStep(step) {
    currentStep = step;
    document.getElementById('step1Pane').classList.toggle('hidden', step !== 1);
    document.getElementById('step2Pane').classList.toggle('hidden', step !== 2);
    document.getElementById('step3Pane').classList.toggle('hidden', step !== 3);
    document.querySelectorAll('.step-btn').forEach(b => b.classList.toggle('active', Number(b.dataset.step) === step));
    const mobBtn = document.getElementById('mobilePrimaryBtn');
    if (mobBtn) mobBtn.textContent = step < 3 ? 'Next →' : 'Download .docx';
    if (step === 3) {
      updateExportReadiness();
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function nextStepOrDownload(mode) {
    if (mode === 'preview') {
      document.getElementById('liveDocumentPreview').scrollIntoView({ behavior: 'smooth' });
      return;
    }
    if (currentStep < 3) setStep(currentStep + 1);
    else downloadDocx();
  }

  function populateBranchDropdown() {
    const sel = document.getElementById('fBranchCode');
    const tpl = currentBundle.pinnedTemplate;
    const opts = tpl.mini.branchSelector.options || [];
    const branches = tpl.branches || {};
    sel.innerHTML = `<option value="">${esc(tpl.mini.branchSelector.placeholder || 'Select branch')}</option>` +
      opts.map(code => {
        const b = branches[code] || {};
        const full = b.specialization ? `${code} — ${b.branch} (${b.specialization})` : `${code} — ${b.branch}`;
        return `<option value="${esc(code)}">${esc(full)}</option>`;
      }).join('');
    sel.value = currentBundle.draft.branchCode || '';
  }

  function renderAll() {
    if (!currentBundle) return;
    const rt = currentBundle.reportType;
    const d = currentBundle.draft;

    document.querySelectorAll('[data-rtype]').forEach(btn => {
      const active = btn.dataset.rtype === rt;
      btn.className = `btn ${active ? 'btn-primary' : 'btn-secondary'}`;
    });
    document.getElementById('duplicateDraftBtn').classList.remove('hidden');

    // Template upgrade notice
    const upg = document.getElementById('templateUpgradeBanner');
    upg.classList.toggle('hidden', !currentBundle.hasTemplateUpdate);

    // Visibility per report type
    const isMini = rt === 'mini';
    const isSeminar = rt === 'seminar';
    document.getElementById('branchSelectorWrap').classList.toggle('hidden', !isMini);
    document.getElementById('topSelectorGrid').className = isMini ? 'form-grid cols-2' : 'form-grid';
    document.getElementById('topicChapterWrap').classList.toggle('hidden', !isMini);
    document.getElementById('datePlaceWrap').classList.toggle('hidden', isSeminar);
    document.getElementById('seminarFieldsWrap').classList.toggle('hidden', !isSeminar);
    document.getElementById('seminarPhotosCard').classList.toggle('hidden', !isSeminar);
    document.getElementById('rubricEditorCard').classList.toggle('hidden', isMini);
    document.getElementById('fDeptOverrideWrap').classList.toggle('hidden', isMini);
    document.getElementById('fAssessWrap').classList.toggle('hidden', !isMini);
    document.getElementById('miniOfficersWrap').classList.toggle('hidden', !isMini);
    document.getElementById('guideFieldsWrap').classList.toggle('hidden', rt === 'caseStudy');
    document.getElementById('createPptFromSeminarBtn').classList.toggle('hidden', !isSeminar);

    if (isMini) {
      populateBranchDropdown();
      renderBranchVmPreview(d.branchCode);
    } else {
      document.getElementById('branchVmPreviewBox').classList.add('hidden');
    }

    // Bind Step 1 inputs
    document.getElementById('fAcademicYear').value = d.academicYear || '';
    document.getElementById('fTitle').value = d.title || '';
    document.getElementById('fTopicChapterTitle').value = d.topicChapterTitle || '';
    document.getElementById('fStudentName').value = d.studentName || '';
    document.getElementById('fRollNumber').value = d.rollNumber || '';
    document.getElementById('fYearOfStudy').value = d.yearOfStudy || '';
    document.getElementById('fSemester').value = d.semester || '';
    document.getElementById('fSection').value = d.section || '';
    document.getElementById('fDate').value = dmyToIso(d.date);
    document.getElementById('fPlace').value = d.place || '';
    document.getElementById('fPresDate').value = dmyToIso(d.presentationDate);
    document.getElementById('fDurationVal').value = d.durationValue || '';
    document.getElementById('fDurationUnit').value = d.durationUnit || 'Minutes';
    document.getElementById('fMode').value = d.mode || 'Offline';
    document.getElementById('fNotes').value = d.notes || '';

    document.getElementById('fCourseTitle').value = d.courseTitle || '';
    document.getElementById('fCourseCode').value = d.courseCode || '';
    document.getElementById('fCourseType').value = d.courseType || 'Theory';
    document.getElementById('fRegulation').value = d.regulation || 'SRIT R23';
    document.getElementById('fDepartment').value = d.department || '';
    document.getElementById('fAssessmentLabel').value = d.assessmentLabel || 'CAA';
    document.getElementById('fGuideName').value = d.guideName || '';
    document.getElementById('fGuideQual').value = d.guideQualifications || '';
    document.getElementById('fGuideDesig').value = d.guideDesignation || '';
    document.getElementById('fCoordName').value = d.coordinatorName || '';
    document.getElementById('fCoordQual').value = d.coordinatorQualifications || '';
    document.getElementById('fCoordDesig').value = d.coordinatorDesignation || '';
    document.getElementById('fHodName').value = d.hodName || '';
    document.getElementById('fHodQual').value = d.hodQualifications || '';
    document.getElementById('fHodDesig').value = d.hodDesignation || '';
    document.getElementById('fPrincipalName').value = d.principalName || '';
    document.getElementById('fChairName').value = d.chairpersonName || '';
    document.getElementById('fSecName').value = d.secretaryName || '';

    // SDGs
    const selectedSdgs = new Set(d.sdgs || []);
    document.querySelectorAll('#sdgMultiSelect .sdg-chip').forEach(ch => {
      ch.classList.toggle('selected', selectedSdgs.has(ch.dataset.sdg));
    });

    // Style controls
    const st = d.style || {};
    document.getElementById('stFont').value = st.font || 'Times New Roman';
    document.getElementById('stPaper').value = st.paper || currentBundle.pinnedTemplate[rt].paper || 'A4';
    document.getElementById('stBodyPt').value = st.bodyPt || 12;
    document.getElementById('stHeadingPt').value = st.headingPt || 16;
    document.getElementById('stSubPt').value = st.subheadingPt || 14;

    renderSectionsEditor();
    renderReferencesEditor();
    renderRubricEditor();
    renderSeminarPhotos();
    renderLivePreview();
    setStep(currentStep);
    loadCourseOfferings();
  }

  function getSortedMissions(missionObj) {
    return Object.keys(missionObj || {})
      .sort((a, b) => (parseInt(a.replace(/\D/g, ''), 10) || 99) - (parseInt(b.replace(/\D/g, ''), 10) || 99))
      .map(k => ({ key: k, label: k.replace(/^DM(\d+)$/i, 'DM $1'), text: missionObj[k] }));
  }

  async function renderBranchVmPreview(branchCode) {
    const box = document.getElementById('branchVmPreviewBox');
    if (!branchCode) {
      box.innerHTML = '';
      box.classList.add('hidden');
      return;
    }
    const seq = ++branchReqSeq;
    const pinned = currentBundle.pinnedTemplate;
    const rec = pinned.branches[branchCode];
    if (!rec) {
      box.innerHTML = '';
      box.classList.add('hidden');
      return;
    }
    // Render immediately from server-pinned template record (never calls AI!)
    const dms = getSortedMissions(rec.mission);
    if (seq !== branchReqSeq) return;
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <h4>${esc(rec.department)} — Official Vision &amp; Mission (Read-Only)</h4>
        <span class="pill pill-accent">${esc(branchCode)} · ${dms.length} Missions</span>
      </div>
      <div><strong>VISION:</strong> ${esc(rec.vision)}</div>
      <div>
        <strong>MISSION:</strong>
        <ul class="vm-list" style="margin-top:4px;">
          ${dms.map(m => `<li><strong>${esc(m.label)}:</strong> ${esc(m.text)}</li>`).join('')}
        </ul>
      </div>
    `;
    box.classList.remove('hidden');
  }

  async function onBranchChange(newCode) {
    if (!currentBundle) return;
    const code = newCode || null;
    // Cancel any in-flight preview for the previous branch (stale response protection!)
    if (previewAbort) { previewAbort.abort(); previewAbort = null; }
    previewReqSeq += 1;
    cachedPaginated = null;

    const d = currentBundle.draft;
    d.branchCode = code;
    if (code && currentBundle.pinnedTemplate.branches[code]) {
      d.department = currentBundle.pinnedTemplate.branches[code].department;
    } else {
      d.department = '';
    }
    // Clear stale branch-specific coordinator & HOD prefills (preserve student details, academicYear, topic, prose, dates, images, formatting!)
    d.coordinatorName = '';
    d.coordinatorQualifications = '';
    d.coordinatorDesignation = '';
    d.hodName = '';
    d.hodQualifications = '';
    d.hodDesignation = '';

    document.getElementById('fCoordName').value = '';
    document.getElementById('fCoordQual').value = '';
    document.getElementById('fCoordDesig').value = '';
    document.getElementById('fHodName').value = '';
    document.getElementById('fHodQual').value = '';
    document.getElementById('fHodDesig').value = '';
    document.getElementById('errBranchCode').classList.add('hidden');

    renderBranchVmPreview(code);
    renderLivePreview();
    scheduleSave();
    loadCourseOfferings();
  }

  function onFieldChange(field, value) {
    if (!currentBundle) return;
    cachedPaginated = null;
    currentBundle.draft[field] = value;
    if (field === 'academicYear') {
      document.getElementById('errAcademicYear').classList.add('hidden');
      loadCourseOfferings();
    }
    if (field === 'title') document.getElementById('errTitle').classList.add('hidden');
    if (field === 'rollNumber') document.getElementById('errRollNumber').classList.add('hidden');
    renderLivePreview();
    scheduleSave();
  }

  function onDateInput(field, isoVal) {
    onFieldChange(field, isoToDmy(isoVal));
  }

  function onDurationChange() {
    const v = document.getElementById('fDurationVal').value.trim();
    const u = document.getElementById('fDurationUnit').value;
    currentBundle.draft.durationValue = v;
    currentBundle.draft.durationUnit = u;
    currentBundle.draft.duration = v ? `${v} ${u}` : '';
    cachedPaginated = null;
    renderLivePreview();
    scheduleSave();
  }

  function toggleSdg(code) {
    const arr = currentBundle.draft.sdgs || [];
    const idx = arr.indexOf(code);
    if (idx >= 0) arr.splice(idx, 1);
    else arr.push(code);
    arr.sort((a, b) => parseInt(a.replace(/\D/g, ''), 10) - parseInt(b.replace(/\D/g, ''), 10));
    currentBundle.draft.sdgs = arr;
    document.querySelectorAll('#sdgMultiSelect .sdg-chip').forEach(ch => {
      ch.classList.toggle('selected', arr.includes(ch.dataset.sdg));
    });
    cachedPaginated = null;
    renderLivePreview();
    scheduleSave();
  }

  function onStyleChange(key, value) {
    currentBundle.draft.style = currentBundle.draft.style || {};
    currentBundle.draft.style[key] = value;
    cachedPaginated = null;
    renderLivePreview();
    scheduleSave();
  }

  function resetStyle() {
    const tpl = currentBundle.pinnedTemplate;
    currentBundle.draft.style = {
      ...tpl.reportStyle,
      paper: tpl[currentBundle.reportType].paper || 'A4',
    };
    cachedPaginated = null;
    renderAll();
    scheduleSave();
  }

  function applySavedProfile() {
    const p = SRITTools.me && SRITTools.me.profile;
    if (!p || !p.consentToReuse) return;
    const d = currentBundle.draft;
    if (p.name) d.studentName = p.name;
    if (p.rollNumber) d.rollNumber = p.rollNumber;
    if (p.yearOfStudy) d.yearOfStudy = p.yearOfStudy;
    if (p.semester) d.semester = p.semester;
    if (p.section) d.section = p.section;
    // Note: Academic Year is NEVER inferred from profile; for Mini Project, branch is suggested only via hint
    renderAll();
    if (currentBundle.reportType === 'mini' && p.branchCode && !d.branchCode) {
      setGlobalAlert(`Profile applied. Your profile suggests branch ${p.branchCode} — please explicitly select Branch and Academic Year.`, false);
    } else {
      setGlobalAlert('Private profile applied. Select Academic Year explicitly for this report.', false);
    }
    scheduleSave();
  }

  async function loadCourseOfferings() {
    if (!currentBundle) return;
    const b = currentBundle.draft.branchCode || '';
    const y = currentBundle.draft.academicYear || '';
    const qs = new URLSearchParams();
    if (b) qs.set('branchCode', b);
    if (y) qs.set('academicYear', y);
    try {
      const res = await fetch(`/api/tools/course-offerings?${qs}`, { credentials: 'same-origin' });
      if (!res.ok) return;
      const data = await res.json();
      cachedOfferings = data.offerings || [];
      const sel = document.getElementById('fOfferingSelect');
      sel.innerHTML = '<option value="">Manual entry</option>' +
        cachedOfferings.map(o => `<option value="${o.id}">${esc(o.courseCode)} — ${esc(o.courseTitle)} (${esc(o.academicYear)})</option>`).join('');
    } catch (e) {}
  }

  function applyCourseOffering(idStr) {
    const off = cachedOfferings.find(o => String(o.id) === String(idStr));
    if (!off) return;
    const d = currentBundle.draft;
    d.courseCode = off.courseCode;
    d.courseTitle = off.courseTitle;
    d.courseType = off.courseType;
    d.regulation = off.regulation;
    d.assessmentLabel = off.assessmentLabel || 'CAA';
    d.guideName = off.guideName;
    d.guideQualifications = off.guideQualifications;
    d.guideDesignation = off.guideDesignation;
    d.coordinatorName = off.coordinatorName;
    d.coordinatorQualifications = off.coordinatorQualifications;
    d.coordinatorDesignation = off.coordinatorDesignation;
    d.hodName = off.hodName;
    d.hodQualifications = off.hodQualifications;
    d.hodDesignation = off.hodDesignation;
    d.principalName = off.principalName;
    d.chairpersonName = off.chairpersonName;
    d.secretaryName = off.secretaryName;
    cachedPaginated = null;
    renderAll();
    scheduleSave();
  }

  function scheduleSave() {
    setSavePill('Saving...', 'pill-warn');
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveNow, 450);
  }

  async function saveNow() {
    if (!currentBundle) return true;
    clearTimeout(saveTimer);
    try {
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}`, {
        method: 'PUT',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ draft: currentBundle.draft }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Save failed.');
      currentBundle = data;
      setSavePill('Saved', 'pill-safe');
      return true;
    } catch (e) {
      setSavePill('Unsaved', 'pill-danger');
      setGlobalAlert(e.message || 'Could not save draft.');
      return false;
    }
  }

  function getSectionDefinitions() {
    const rt = currentBundle.reportType;
    const tpl = currentBundle.pinnedTemplate;
    if (rt === 'mini') {
      return [
        { id: 'abstract', label: 'Abstract (summarize chapters after drafting)' },
        { id: 'ch1_1', label: '1.1 Overview' },
        { id: 'ch1_2', label: '1.2 Core Concepts' },
        { id: 'ch1_3', label: '1.3 Types and Components' },
        { id: 'ch1_4', label: '1.4 Applications' },
        { id: 'ch1_5', label: '1.5 SDGs Addressed' },
        { id: 'ch2_1', label: '2.1 Literature Survey' },
        { id: 'ch2_2', label: '2.2 Need for the Study' },
        { id: 'ch2_3', label: '2.3 Topic Review I' },
        { id: 'ch2_4', label: '2.4 Topic Review II' },
        { id: 'ch3_1', label: '3.1 Architecture & Components' },
        { id: 'ch3_2', label: '3.2 Working Method' },
        { id: 'ch3_3', label: '3.3 Design Details & Diagram' },
        { id: 'ch3_4', label: '3.4 Practical Considerations' },
        { id: 'ch4_1', label: '4.1 Operation Workflow' },
        { id: 'ch4_2', label: '4.2 Worked Example' },
        { id: 'ch4_3', label: '4.3 Performance and Efficiency' },
        { id: 'ch4_4', label: '4.4 Advantages and Limitations' },
        { id: 'conclusion', label: 'Conclusion' },
      ];
    }
    const list = rt === 'caseStudy' ? tpl.caseStudy.sections : tpl.seminar.sections;
    return list.map((lbl, idx) => ({
      id: lbl.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''),
      label: `${idx + 1}. ${lbl}`,
    }));
  }

  function renderSectionsEditor() {
    const host = document.getElementById('sectionsEditorList');
    const defs = getSectionDefinitions();
    const secs = currentBundle.draft.sections || {};
    const hist = currentBundle.draft.sectionHistory || {};

    let filled = 0;
    host.innerHTML = defs.map(def => {
      const s = secs[def.id] || { paragraphs: [], bullets: [] };
      const paraText = (s.paragraphs || []).join('\n\n');
      const bulletText = (s.bullets || []).join('\n');
      const hasContent = !!(paraText.trim() || bulletText.trim());
      if (hasContent) filled += 1;
      const canUndo = !!(hist[def.id] && hist[def.id].length > 0);
      return `
        <div style="border:1px solid var(--border);border-radius:14px;padding:14px;display:flex;flex-direction:column;gap:10px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:0.86rem;">${esc(s.title ? `${def.label} — ${s.title}` : def.label)}</strong>
            <div style="display:flex;gap:6px;align-items:center;">
              <span class="pill ${hasContent ? 'pill-safe' : ''}">${hasContent ? 'Filled' : 'Empty'}</span>
              ${canUndo ? `<button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.undoSection('${esc(def.id)}')">Undo</button>` : ''}
              <button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.regenerateSection('${esc(def.id)}', '${esc(def.label)}')">Regenerate</button>
            </div>
          </div>
          <div class="field">
            <label for="sec_p_${esc(def.id)}">Paragraphs (separate with a blank line)</label>
            <textarea id="sec_p_${esc(def.id)}" class="textarea" oninput="AssignmentsApp.onSectionTextChange('${esc(def.id)}', 'paragraphs', this.value)">${esc(paraText)}</textarea>
          </div>
          <div class="field">
            <label for="sec_b_${esc(def.id)}">Optional Bullet Points (one per line)</label>
            <textarea id="sec_b_${esc(def.id)}" class="textarea" style="min-height:64px;" oninput="AssignmentsApp.onSectionTextChange('${esc(def.id)}', 'bullets', this.value)">${esc(bulletText)}</textarea>
          </div>
        </div>
      `;
    }).join('');

    document.getElementById('sectionProgressText').textContent = `${filled} of ${defs.length} sections completed`;

    const uq = currentBundle.draft.unresolvedQuestions || [];
    const uqBox = document.getElementById('unresolvedQuestionsBox');
    uqBox.classList.toggle('hidden', uq.length === 0);
    document.getElementById('unresolvedQuestionsList').innerHTML = uq.map(q => `<li>${esc(q)}</li>`).join('');
  }

  function onSectionTextChange(sid, field, val) {
    currentBundle.draft.sections = currentBundle.draft.sections || {};
    currentBundle.draft.sections[sid] = currentBundle.draft.sections[sid] || { paragraphs: [], bullets: [] };
    if (field === 'paragraphs') {
      currentBundle.draft.sections[sid].paragraphs = val.split(/\n\s*\n/).map(x => x.trim()).filter(Boolean);
    } else {
      currentBundle.draft.sections[sid].bullets = val.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
    }
    cachedPaginated = null;
    renderLivePreview();
    scheduleSave();
  }

  function renderReferencesEditor() {
    const refs = currentBundle.draft.references || [];
    const host = document.getElementById('referencesList');
    if (refs.length === 0) {
      host.innerHTML = '<div class="field-hint">No references yet. Click "+ Add Source" to add real textbooks, papers, or verified websites.</div>';
      return;
    }
    host.innerHTML = refs.map((r, idx) => `
      <div class="form-grid cols-2" style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface-subtle);">
        <div class="field">
          <label>Citation #${idx + 1}</label>
          <input type="text" class="input" value="${esc(r.citation || '')}" placeholder="Author, Title, Publisher, Year" oninput="AssignmentsApp.updateRef(${idx}, 'citation', this.value)" />
        </div>
        <div class="field">
          <label>URL &amp; Verification Status</label>
          <div style="display:flex;gap:6px;">
            <input type="url" class="input" value="${esc(r.url || '')}" placeholder="https://..." oninput="AssignmentsApp.updateRef(${idx}, 'url', this.value)" />
            <select class="select" style="width:128px;flex-shrink:0;" onchange="AssignmentsApp.updateRef(${idx}, 'status', this.value)">
              <option value="student-entered" ${r.status === 'student-entered' ? 'selected' : ''}>Student</option>
              <option value="verified" ${r.status === 'verified' ? 'selected' : ''}>Verified</option>
              <option value="unverified" ${r.status === 'unverified' ? 'selected' : ''}>Needs check</option>
            </select>
            <button type="button" class="btn btn-danger-soft btn-sm" onclick="AssignmentsApp.removeRef(${idx})">✕</button>
          </div>
        </div>
      </div>
    `).join('');
  }

  function addReference() {
    currentBundle.draft.references = currentBundle.draft.references || [];
    currentBundle.draft.references.push({ id: `src_${Date.now()}`, citation: '', url: '', status: 'student-entered' });
    renderReferencesEditor();
    scheduleSave();
  }

  function updateRef(idx, key, val) {
    if (!currentBundle.draft.references[idx]) return;
    currentBundle.draft.references[idx][key] = val;
    cachedPaginated = null;
    renderLivePreview();
    scheduleSave();
  }

  function removeRef(idx) {
    currentBundle.draft.references.splice(idx, 1);
    cachedPaginated = null;
    renderReferencesEditor();
    renderLivePreview();
    scheduleSave();
  }

  function renderRubricEditor() {
    if (currentBundle.reportType === 'mini') return;
    const rubric = currentBundle.draft.rubric || currentBundle.pinnedTemplate[currentBundle.reportType].rubric || [];
    const host = document.getElementById('rubricRowsList');
    host.innerHTML = rubric.map((row, idx) => `
      <div style="display:grid;grid-template-columns:1fr 84px;gap:8px;">
        <input type="text" class="input" value="${esc(row[0] || '')}" oninput="AssignmentsApp.updateRubric(${idx}, 0, this.value)" aria-label="Criterion ${idx + 1}" />
        <input type="number" min="1" max="20" class="input mono" value="${esc(row[1] ?? 2)}" oninput="AssignmentsApp.updateRubric(${idx}, 1, Number(this.value))" aria-label="Max Marks ${idx + 1}" />
      </div>
    `).join('');
  }

  function updateRubric(idx, col, val) {
    const r = currentBundle.draft.rubric || JSON.parse(JSON.stringify(currentBundle.pinnedTemplate[currentBundle.reportType].rubric));
    r[idx][col] = val;
    r[idx][2] = null; // Marks obtained ALWAYS blank
    currentBundle.draft.rubric = r;
    cachedPaginated = null;
    renderLivePreview();
    scheduleSave();
  }

  function resetRubric() {
    currentBundle.draft.rubric = JSON.parse(JSON.stringify(currentBundle.pinnedTemplate[currentBundle.reportType].rubric));
    renderRubricEditor();
    renderLivePreview();
    scheduleSave();
  }

  // ==================== SEMINAR PHOTO MANAGER ====================
  function renderSeminarPhotos() {
    if (currentBundle.reportType !== 'seminar') return;
    const files = (currentBundle.files || []).filter(f => f.kind === 'seminar_photo');
    const host = document.getElementById('seminarPhotosList');
    if (files.length === 0) {
      host.innerHTML = '<div style="border:1.5px dashed var(--border-strong);border-radius:12px;padding:18px;text-align:center;font-size:0.8rem;color:var(--ink-muted);">No seminar photos uploaded yet. Empty photo areas are automatically omitted from the Word document.</div>';
      return;
    }
    host.innerHTML = files.map((f, idx) => `
      <div style="display:flex;gap:12px;align-items:flex-start;padding:10px;border:1px solid var(--border);border-radius:12px;background:var(--surface-subtle);flex-wrap:wrap;">
        <img src="${esc(f.url)}?r=${f.rotation}" alt="${esc(f.caption || f.originalName)}" style="width:92px;height:70px;object-fit:cover;border-radius:8px;transform:rotate(${f.rotation}deg);" />
        <div style="flex:1;min-width:180px;display:flex;flex-direction:column;gap:8px;">
          <input type="text" class="input" style="min-height:36px;padding:6px 10px;font-size:0.8rem;" placeholder="Optional photo caption" value="${esc(f.caption || '')}" onchange="AssignmentsApp.updatePhoto('${esc(f.id)}', {caption: this.value})" />
          <label style="display:flex;align-items:center;gap:6px;font-size:0.76rem;cursor:pointer;">
            <input type="checkbox" ${f.isGeotagged ? 'checked' : ''} onchange="AssignmentsApp.updatePhoto('${esc(f.id)}', {isGeotagged: this.checked})" />
            <span>Identify as Geotagged Photo (uses "Geo tagged Photos" heading)</span>
          </label>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.updatePhoto('${esc(f.id)}', {rotation: (${f.rotation} + 90) % 360})">Rotate 90°</button>
            ${idx > 0 ? `<button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.movePhoto(${idx}, -1)">↑</button>` : ''}
            ${idx < files.length - 1 ? `<button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.movePhoto(${idx}, 1)">↓</button>` : ''}
            <button type="button" class="btn btn-danger-soft btn-sm" onclick="AssignmentsApp.deletePhoto('${esc(f.id)}')">Remove</button>
          </div>
        </div>
      </div>
    `).join('');
  }

  async function uploadPhotos(ev) {
    const fileList = Array.from(ev.target.files || []);
    if (!fileList.length || !currentBundle) return;
    await saveNow();
    for (const file of fileList) {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('kind', 'seminar_photo');
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files`, {
        method: 'POST', credentials: 'same-origin', body: fd,
      });
      const data = await res.json();
      if (!res.ok) { setGlobalAlert(data.detail || 'Photo upload failed.'); break; }
      currentBundle.files = data.files;
    }
    ev.target.value = '';
    cachedPaginated = null;
    renderSeminarPhotos();
    renderLivePreview();
  }

  async function updatePhoto(fid, patch) {
    const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files/${fid}`, {
      method: 'PATCH', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    const data = await res.json();
    if (res.ok) { currentBundle.files = data.files; cachedPaginated = null; renderSeminarPhotos(); renderLivePreview(); }
  }

  async function movePhoto(idx, delta) {
    const files = (currentBundle.files || []).filter(f => f.kind === 'seminar_photo');
    const target = idx + delta;
    if (target < 0 || target >= files.length) return;
    [files[idx], files[target]] = [files[target], files[idx]];
    const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files/reorder`, {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fileIds: files.map(f => f.id) }),
    });
    const data = await res.json();
    if (res.ok) { currentBundle.files = data.files; cachedPaginated = null; renderSeminarPhotos(); renderLivePreview(); }
  }

  async function deletePhoto(fid) {
    const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/files/${fid}`, {
      method: 'DELETE', credentials: 'same-origin',
    });
    const data = await res.json();
    if (res.ok) { currentBundle.files = data.files; cachedPaginated = null; renderSeminarPhotos(); renderLivePreview(); }
  }

  // ==================== VALIDATION & AI DRAFTING ====================
  function validateRequiredClient() {
    const d = currentBundle.draft;
    let ok = true;
    if (currentBundle.reportType === 'mini' && !d.branchCode) {
      const el = document.getElementById('errBranchCode');
      el.textContent = 'Please select a Branch.';
      el.classList.remove('hidden');
      ok = false;
    }
    if (!d.academicYear) {
      const el = document.getElementById('errAcademicYear');
      el.textContent = 'Please select an Academic Year (YYYY-YYYY).';
      el.classList.remove('hidden');
      ok = false;
    }
    if (!(d.title || '').trim()) {
      const el = document.getElementById('errTitle');
      el.textContent = 'Please enter a Report Title / Topic.';
      el.classList.remove('hidden');
      ok = false;
    }
    return ok;
  }

  async function generateDraftAI() {
    setGlobalAlert('');
    if (!validateRequiredClient()) { setStep(1); return; }
    if (!(await saveNow())) return;

    const btn = document.getElementById('aiGenerateBtn');
    const cancelBtn = document.getElementById('aiCancelBtn');
    const notice = document.getElementById('aiNoticeBox');
    btn.disabled = true;
    cancelBtn.classList.remove('hidden');
    notice.className = 'alert alert-info';
    notice.textContent = 'Generating undergraduate engineering sections from your topic & notes (personal details and institutional templates are excluded from AI)...';
    notice.classList.remove('hidden');

    aiAbort = new AbortController();
    try {
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/generate`, {
        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          length: document.getElementById('aiLengthSelect').value,
          notes: currentBundle.draft.notes || '',
        }),
        signal: aiAbort.signal,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const msg = (data.detail && data.detail.message) || data.detail || `AI generation failed (${res.status}).`;
        throw new Error(msg);
      }
      currentBundle = data;
      notice.className = 'alert alert-safe';
      notice.textContent = `Drafted ${(data.generatedSectionIds || []).length} sections cleanly. Review and edit any section below.`;
      renderSectionsEditor();
      renderLivePreview();
    } catch (e) {
      if (e.name === 'AbortError') {
        notice.className = 'alert alert-warn';
        notice.textContent = 'Generation cancelled. Your existing draft was preserved.';
      } else {
        notice.className = 'alert alert-error';
        notice.textContent = e.message;
      }
    } finally {
      btn.disabled = false;
      cancelBtn.classList.add('hidden');
      aiAbort = null;
    }
  }

  function cancelAI() {
    if (aiAbort) aiAbort.abort();
  }

  async function regenerateSection(sectionId, label) {
    setGlobalAlert('');
    if (!validateRequiredClient()) { setStep(1); return; }
    if (!(await saveNow())) return;
    const guidance = prompt(`Optional focus for regenerating "${label}" (leave blank for standard refresh):`) || '';
    const notice = document.getElementById('aiNoticeBox');
    notice.className = 'alert alert-info';
    notice.textContent = `Regenerating "${label}"...`;
    notice.classList.remove('hidden');
    try {
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/regenerate-section`, {
        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sectionId,
          length: document.getElementById('aiLengthSelect').value,
          guidance,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error((data.detail && data.detail.message) || data.detail || 'Section regeneration failed.');
      pendingRegen = data;
      notice.classList.add('hidden');
      document.getElementById('regenDiffTitle').textContent = `Compare Regenerated Section — ${label}`;
      document.getElementById('diffOldContent').innerHTML = formatSectionDiffHtml(data.previous);
      document.getElementById('diffNewContent').innerHTML = formatSectionDiffHtml(data.candidate);
      document.getElementById('regenDiffModal').classList.remove('hidden');
    } catch (e) {
      notice.className = 'alert alert-error';
      notice.textContent = e.message;
    }
  }

  function formatSectionDiffHtml(sec) {
    if (!sec) return '<em>Empty</em>';
    const ps = (sec.paragraphs || []).map(p => `<p style="margin:0 0 8px;">${esc(p)}</p>`).join('');
    const bs = (sec.bullets || []).length ? `<ul style="margin:0;padding-left:18px;">${sec.bullets.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : '';
    return ps + bs || '<em>Empty</em>';
  }

  function acceptRegenCandidate() {
    if (!pendingRegen || !currentBundle) return;
    const { sectionId, previous, candidate } = pendingRegen;
    currentBundle.draft.sectionHistory = currentBundle.draft.sectionHistory || {};
    currentBundle.draft.sectionHistory[sectionId] = currentBundle.draft.sectionHistory[sectionId] || [];
    currentBundle.draft.sectionHistory[sectionId].push(previous);
    currentBundle.draft.sections[sectionId] = candidate;
    pendingRegen = null;
    closeModal('regenDiffModal');
    cachedPaginated = null;
    renderSectionsEditor();
    renderLivePreview();
    scheduleSave();
  }

  function undoSection(sectionId) {
    const hist = currentBundle.draft.sectionHistory && currentBundle.draft.sectionHistory[sectionId];
    if (!hist || !hist.length) return;
    currentBundle.draft.sections[sectionId] = hist.pop();
    cachedPaginated = null;
    renderSectionsEditor();
    renderLivePreview();
    scheduleSave();
  }

  // ==================== PREVIEW & DOCX DOWNLOAD ====================
  function renderLivePreview() {
    const host = document.getElementById('liveDocumentPreview');
    if (!currentBundle) return;

    if (cachedPaginated && cachedPaginated.previewImagesBase64 && cachedPaginated.previewImagesBase64.length > 0) {
      document.getElementById('previewMetaText').textContent =
        `Exact LibreOffice paginated preview · ${cachedPaginated.totalPages} pages (${cachedPaginated.paper})`;
      host.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px;">` +
        cachedPaginated.previewImagesBase64.map((b64, idx) =>
          `<div><div style="font-size:0.72rem;color:var(--ink-muted);margin-bottom:4px;">Page ${idx + 1} of ${cachedPaginated.totalPages}</div>` +
          `<img class="png-page-img" src="data:image/png;base64,${b64}" alt="Rendered Page ${idx + 1}" /></div>`
        ).join('') + `</div>`;
      return;
    }

    const rt = currentBundle.reportType;
    const d = currentBundle.draft;
    const tpl = currentBundle.pinnedTemplate;
    const inst = tpl.institution;
    const branchRec = d.branchCode ? tpl.branches[d.branchCode] : null;
    const st = d.style || tpl.reportStyle;

    document.getElementById('previewMetaText').textContent =
      `Live structured draft preview · ${st.paper || tpl[rt].paper} · ${st.font || 'Times New Roman'} ${st.bodyPt || 12}pt`;

    let html = `<div class="doc-sheet" style="font-family:'${esc(st.font || 'Times New Roman')}', Times, serif;">`;
    if (rt === 'mini') {
      html += `
        <div class="doc-center" style="padding-bottom:16px;border-bottom:1px dashed #ccc;">
          <div style="font-style:italic;font-weight:700;">${esc(tpl.mini.coverLine)}</div>
          <div style="font-size:1.2rem;font-weight:700;color:#99261e;margin:6px 0;">${esc(d.title || '[Report Title]')}</div>
          <div style="font-style:italic;font-size:0.84rem;">${esc((tpl.mini.degreeLeadIn || []).join(' '))}</div>
          <div style="font-weight:700;margin-top:6px;">${esc(tpl.programme.degree.toUpperCase())}</div>
          <div style="font-style:italic;">in</div>
          ${branchRec ? `<div style="font-weight:700;color:#2b542c;">${esc(branchRec.branch.toUpperCase())}</div>` : `<div style="color:#b91c1c;">[Select branch]</div>`}
          ${branchRec && branchRec.specialization ? `<div style="font-weight:700;color:#2b542c;">(${esc(branchRec.specialization.toUpperCase())})</div>` : ''}
          <div style="margin-top:8px;"><em>by</em><br/><strong>${esc(d.studentName || '[Student Name]')} (${esc(d.rollNumber || '[Roll Number]')})</strong></div>
          <img src="/static/tools/assets/srit_logo.png" alt="SRIT Logo" style="height:68px;width:auto;margin:10px auto;display:block;" />
          <div style="margin-top:6px;font-weight:700;color:#1e5b7a;">${esc(branchRec ? branchRec.department.toUpperCase() : '')}</div>
          <div style="font-weight:700;color:#6e2b22;">${esc(inst.name.toUpperCase())} (${esc(inst.status.toUpperCase())})</div>
          <div style="font-weight:700;margin-top:6px;">${esc(d.academicYear || '[Select academic year]')}</div>
        </div>
        <div style="padding-top:14px;">
          <div class="doc-center" style="font-weight:700;font-size:1.02rem;">VISION &amp; MISSION</div>
          <div style="margin-top:8px;"><strong>INSTITUTION VISION:</strong> ${esc(inst.vision)}</div>
          ${branchRec ? `
            <div style="margin-top:10px;"><strong>DEPARTMENT VISION (${esc(d.branchCode)}):</strong> ${esc(branchRec.vision)}</div>
            <div style="margin-top:6px;"><strong>DEPARTMENT MISSION:</strong>
              ${getSortedMissions(branchRec.mission).map(m => `<div><strong>${esc(m.label)}:</strong> ${esc(m.text)}</div>`).join('')}
            </div>
          ` : '<div style="margin-top:8px;color:#b91c1c;">Select a Branch to preview Department Vision &amp; Mission.</div>'}
        </div>
      `;
    } else if (rt === 'caseStudy') {
      html += `
        <img src="/static/tools/assets/srit_letterhead.png" alt="SRIT Letterhead" style="width:100%;height:auto;margin-bottom:12px;display:block;" />
        <div class="doc-center">
          <div style="font-style:italic;font-weight:700;">${esc(tpl.caseStudy.coverLine)}</div>
          <div style="font-weight:700;font-size:1.1rem;margin:6px 0;">“${esc(d.title || '[Case Study Title]')}”</div>
          <div><strong>${esc(d.studentName || '[Student Name]')} (${esc(d.rollNumber || '[Roll Number]')})</strong></div>
          <img src="/static/tools/assets/srit_logo.png" alt="SRIT Logo" style="height:62px;width:auto;margin:8px auto;display:block;" />
          <div style="margin-top:4px;font-weight:700;">${esc(d.academicYear || '[Select academic year]')}</div>
        </div>
        <table>
          ${tpl.caseStudy.fields.map(([k, lbl]) => `<tr><th style="text-align:left;width:42%;">${esc(lbl)}</th><td>${esc(resolvePreviewField(k, d))}</td></tr>`).join('')}
        </table>
      `;
    } else {
      html += `
        <img src="/static/tools/assets/srit_letterhead.png" alt="SRIT Letterhead" style="width:100%;height:auto;margin-bottom:12px;display:block;" />
        <div class="doc-center">
          <div style="font-style:italic;font-weight:700;">${esc(tpl.seminar.coverLine)}</div>
          <div style="font-weight:700;font-size:1.1rem;color:#99261e;margin:6px 0;">“${esc(d.title || '[Seminar Title]')}”</div>
          <div><strong>${esc(d.studentName || '[Student Name]')} (${esc(d.rollNumber || '[Roll Number]')})</strong></div>
          <img src="/static/tools/assets/srit_logo.png" alt="SRIT Logo" style="height:62px;width:auto;margin:8px auto;display:block;" />
          <div style="margin-top:4px;font-weight:700;">${esc(d.academicYear || '[Select academic year]')}</div>
        </div>
        <table>
          ${tpl.seminar.fields.map(([k, lbl]) => `<tr><th style="text-align:left;width:44%;">${esc(lbl)}</th><td>${esc(resolvePreviewField(k, d))}</td></tr>`).join('')}
        </table>
      `;
    }
    html += '</div>';
    host.innerHTML = html;
  }

  function resolvePreviewField(key, d) {
    if (key === 'coordinator') return d.coordinatorName || '';
    if (key === 'classLine') return [d.yearOfStudy, d.semester, d.section].filter(Boolean).join(', ');
    if (key === 'sdgs') return (d.sdgs || []).join(', ');
    return d[key] || '';
  }

  async function refreshPaginatedPreview() {
    setGlobalAlert('');
    if (!validateRequiredClient()) { setStep(1); return; }
    if (!(await saveNow())) return;

    if (previewAbort) previewAbort.abort();
    previewAbort = new AbortController();
    const mySeq = ++previewReqSeq;
    const expectedBranch = currentBundle.draft.branchCode;

    document.getElementById('previewMetaText').textContent = 'Rendering paginated Word preview...';
    try {
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/preview`, {
        method: 'POST', credentials: 'same-origin', signal: previewAbort.signal,
      });
      const data = await res.json();
      if (mySeq !== previewReqSeq || currentBundle.draft.branchCode !== expectedBranch) return; // Discard stale preview!
      if (!res.ok) throw new Error(data.detail || 'Preview failed.');

      cachedPaginated = data;
      const fontNotice = document.getElementById('previewFontNotice');
      const notices = [];
      if (data.fontInfo && data.fontInfo.substituted && data.fontInfo.notice) notices.push(data.fontInfo.notice);
      if (data.wordRefreshHint) notices.push(data.wordRefreshHint);
      if (notices.length) {
        fontNotice.textContent = notices.join(' ');
        fontNotice.classList.remove('hidden');
      } else {
        fontNotice.classList.add('hidden');
      }
      renderLivePreview();
      updateExportReadiness(data.unresolvedTokens || []);
    } catch (e) {
      if (e.name !== 'AbortError') setGlobalAlert(e.message);
    }
  }

  function updateExportReadiness(unresolvedTokens = []) {
    const box = document.getElementById('exportCheckBox');
    const d = currentBundle.draft;
    const warnings = [];
    if (currentBundle.reportType === 'mini' && !d.branchCode) warnings.push('Branch is required.');
    if (!d.academicYear) warnings.push('Academic Year is required.');
    if (!(d.title || '').trim()) warnings.push('Report title is required.');
    if (!(d.studentName || '').trim() || !(d.rollNumber || '').trim()) warnings.push('Student Name and Roll Number are required.');
    if (unresolvedTokens.length) warnings.push(`Unresolved template fields: ${unresolvedTokens.join(', ')} (open "Review details" in Step 1 to fill staff names).`);
    if (warnings.length) {
      box.textContent = 'Before final submission: ' + warnings.join(' ');
      box.classList.remove('hidden');
    } else {
      box.classList.add('hidden');
    }
  }

  async function downloadDocx() {
    setGlobalAlert('');
    if (!validateRequiredClient()) { setStep(1); return; }
    if (!(await saveNow())) return;
    const btn = document.getElementById('downloadDocxBtn');
    btn.disabled = true;
    btn.textContent = 'Building .docx...';
    try {
      const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/export/docx`, {
        method: 'POST', credentials: 'same-origin',
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Export failed (${res.status}).`);
      }
      const blob = await res.blob();
      const cd = res.headers.get('content-disposition') || '';
      const m = cd.match(/filename="([^"]+)"/);
      const fname = m ? m[1] : 'SRIT_Report.docx';
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
    } catch (e) {
      setGlobalAlert(e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Download Word (.docx)';
    }
  }

  async function createPptFromSeminar() {
    if (!currentBundle || currentBundle.reportType !== 'seminar') return;
    await saveNow();
    window.location.href = `/tools/ppt?draftId=${encodeURIComponent(currentBundle.id)}`;
  }

  // ==================== DRAFTS MODAL & TEMPLATE DIFF ====================
  async function openDraftsModal() {
    const res = await fetch('/api/tools/assignments/drafts', { credentials: 'same-origin', cache: 'no-store' });
    const data = await res.json();
    const list = document.getElementById('draftsModalList');
    const drafts = data.drafts || [];
    list.innerHTML = drafts.length ? drafts.map(d => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px;border:1px solid var(--border);border-radius:12px;">
        <div style="min-width:0;">
          <div style="font-weight:700;font-size:0.86rem;">${esc(d.title || '(Untitled Draft)')}</div>
          <div style="font-size:0.74rem;color:var(--ink-secondary);">${esc(d.reportType)} ${d.branchCode ? '· ' + esc(d.branchCode) : ''} ${d.academicYear ? '· ' + esc(d.academicYear) : ''} · rev ${d.templateRevision}</div>
        </div>
        <div style="display:flex;gap:6px;">
          <button type="button" class="btn btn-primary btn-sm" onclick="AssignmentsApp.loadDraft('${esc(d.id)}')">Open</button>
          <button type="button" class="btn btn-danger-soft btn-sm" onclick="AssignmentsApp.deleteDraft('${esc(d.id)}')">✕</button>
        </div>
      </div>
    `).join('') : '<p style="font-size:0.82rem;color:var(--ink-muted);">No saved drafts yet.</p>';
    document.getElementById('draftsModal').classList.remove('hidden');
  }

  async function loadDraft(id) {
    const res = await fetch(`/api/tools/assignments/drafts/${id}`, { credentials: 'same-origin', cache: 'no-store' });
    if (res.ok) {
      currentBundle = await res.json();
      localStorage.setItem(DRAFT_ID_KEY, id);
      cachedPaginated = null;
      closeModal('draftsModal');
      renderAll();
    }
  }

  async function deleteDraft(id) {
    if (!confirm('Delete this saved draft?')) return;
    await fetch(`/api/tools/assignments/drafts/${id}`, { method: 'DELETE', credentials: 'same-origin' });
    if (currentBundle && currentBundle.id === id) {
      localStorage.removeItem(DRAFT_ID_KEY);
      await startNewReport('mini');
    }
    openDraftsModal();
  }

  function openTemplateDiffModal() {
    const diffs = currentBundle.templateDiff || [];
    document.getElementById('templateDiffList').innerHTML = diffs.map(df => `
      <div style="padding:10px;border:1px solid var(--border);border-radius:10px;font-size:0.78rem;">
        <strong class="mono">${esc(df.path)}</strong>
        <div style="color:var(--danger);margin-top:4px;">Old: ${esc(JSON.stringify(df.old))}</div>
        <div style="color:var(--safe);margin-top:2px;">New: ${esc(JSON.stringify(df.new))}</div>
      </div>
    `).join('') || '<p>No differences found.</p>';
    document.getElementById('templateDiffModal').classList.remove('hidden');
  }

  async function confirmUpgradeTemplate() {
    const res = await fetch(`/api/tools/assignments/drafts/${currentBundle.id}/upgrade-template`, {
      method: 'POST', credentials: 'same-origin',
    });
    if (res.ok) {
      currentBundle = await res.json();
      cachedPaginated = null;
      closeModal('templateDiffModal');
      renderAll();
    }
  }

  // ==================== AUTHOR TEMPLATE EDITOR ====================
  async function openTemplateEditor() {
    const res = await fetch('/api/tools/admin/templates', { credentials: 'same-origin', cache: 'no-store' });
    if (!res.ok) { setGlobalAlert('Author authentication required to open Template Editor.'); return; }
    const data = await res.json();
    const editing = data.draft ? data.draft.data : data.published;
    document.getElementById('tplRevInfo').textContent = `Published Revision: ${data.publishedRevision} ${data.draft ? '(Unpublished draft exists)' : ''}`;
    document.getElementById('tplJsonTextarea').value = JSON.stringify(editing, null, 2);
    document.getElementById('tplRevisionsList').innerHTML = (data.revisions || []).map(r => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border:1px solid var(--border);border-radius:10px;font-size:0.78rem;">
        <span><strong>Rev ${r.revision}</strong> (${esc(r.status)}) — ${esc(r.note)}</span>
        ${r.status !== 'draft' ? `<button type="button" class="btn btn-secondary btn-sm" onclick="AssignmentsApp.rollbackTemplate(${r.revision})">Rollback</button>` : ''}
      </div>
    `).join('');
    document.getElementById('tplEditorAlert').classList.add('hidden');
    document.getElementById('templateEditorModal').classList.remove('hidden');
  }

  function _tplAlert(msg, isErr = false) {
    const el = document.getElementById('tplEditorAlert');
    el.className = `alert ${isErr ? 'alert-error' : 'alert-safe'}`;
    el.textContent = msg;
    el.classList.remove('hidden');
  }

  async function saveTemplateDraft() {
    try {
      const parsed = JSON.parse(document.getElementById('tplJsonTextarea').value);
      const res = await fetch('/api/tools/admin/templates/draft', {
        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ data: parsed, note: document.getElementById('tplChangeNote').value }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Draft save failed.');
      _tplAlert(`Draft saved (revision ${data.revision}). Click Publish to make it live for new reports.`);
    } catch (e) { _tplAlert(e.message, true); }
  }

  async function publishTemplateDraft() {
    const res = await fetch('/api/tools/admin/templates/publish', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ note: document.getElementById('tplChangeNote').value }),
    });
    const data = await res.json();
    if (!res.ok) { _tplAlert(data.detail || 'Publish failed.', true); return; }
    _tplAlert(`Published revision ${data.revision}. Existing student drafts remain pinned until upgraded.`);
    openTemplateEditor();
  }

  async function rollbackTemplate(rev) {
    if (!confirm(`Roll back published template to revision ${rev}?`)) return;
    const res = await fetch('/api/tools/admin/templates/rollback', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ targetRevision: rev }),
    });
    const data = await res.json();
    if (!res.ok) { _tplAlert(data.detail || 'Rollback failed.', true); return; }
    _tplAlert(`Rolled back cleanly (new revision ${data.revision}).`);
    openTemplateEditor();
  }

  async function uploadAsset(kind, ev) {
    const f = ev.target.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append('kind', kind);
    fd.append('file', f);
    const res = await fetch('/api/tools/admin/templates/assets', { method: 'POST', credentials: 'same-origin', body: fd });
    const data = await res.json();
    if (!res.ok) { _tplAlert(data.detail || 'Asset upload failed.', true); return; }
    try {
      const parsed = JSON.parse(document.getElementById('tplJsonTextarea').value);
      parsed.institution[kind === 'logo' ? 'logoAssetId' : 'letterheadAssetId'] = data.assetId;
      document.getElementById('tplJsonTextarea').value = JSON.stringify(parsed, null, 2);
      _tplAlert(`Uploaded ${kind} (${data.assetId}). Save Draft & Publish to activate.`);
    } catch (e) {}
    ev.target.value = '';
  }

  function closeModal(id) {
    document.getElementById(id).classList.add('hidden');
  }

  document.addEventListener('DOMContentLoaded', init);

  return {
    startNewReport, duplicateCurrentDraft, setStep, nextStepOrDownload,
    onBranchChange, onFieldChange, onDateInput, onDurationChange, toggleSdg,
    onStyleChange, resetStyle, applySavedProfile, applyCourseOffering,
    onSectionTextChange, addReference, updateRef, removeRef,
    updateRubric, resetRubric, uploadPhotos, updatePhoto, movePhoto, deletePhoto,
    generateDraftAI, cancelAI, regenerateSection, acceptRegenCandidate, undoSection,
    refreshPaginatedPreview, downloadDocx, createPptFromSeminar,
    openDraftsModal, loadDraft, deleteDraft, openTemplateDiffModal, confirmUpgradeTemplate,
    openTemplateEditor, saveTemplateDraft, publishTemplateDraft, rollbackTemplate, uploadAsset,
    closeModal,
  };
})();
