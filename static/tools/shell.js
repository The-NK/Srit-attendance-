(() => {
  const THEME_KEY = 'srit_tools_theme_v1';
  const ICON_SUN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2m-7.07-17.07 1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>';
  const ICON_MOON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>';

  window.SRITTools = {
    me: null,
    onIdentityChange: null,
    escapeHtml(s) {
      return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    },
    getTheme() {
      try {
        const saved = localStorage.getItem(THEME_KEY);
        if (saved === 'dark' || saved === 'light') return saved;
      } catch (e) { return 'light'; }
      // Read dark-mode preference from attendance settings passively ONLY for visual theme continuity
      try {
        const raw = localStorage.getItem('srit_ecap_tracker_v4');
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed && parsed.settings && parsed.settings.darkMode) return 'dark';
        }
      } catch (e) {}
      return 'light';
    },
    applyTheme(mode) {
      const dark = mode === 'dark';
      document.documentElement.classList.toggle('dark', dark);
      const iconEl = document.getElementById('toolThemeIcon');
      if (iconEl) iconEl.innerHTML = dark ? ICON_SUN : ICON_MOON;
    },
    toggleTheme() {
      const next = document.documentElement.classList.contains('dark') ? 'light' : 'dark';
      try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
      this.applyTheme(next);
    },
    async loadMe() {
      try {
        const res = await fetch('/api/tools/me', { credentials: 'same-origin', cache: 'no-store' });
        if (res.ok) {
          this.me = await res.json();
          this.updateAccountButton();
          if (typeof this.onIdentityChange === 'function') this.onIdentityChange(this.me);
        }
      } catch (e) {}
      return this.me;
    },
    updateAccountButton() {
      const btn = document.getElementById('toolAccountBtn');
      if (!btn || !this.me) return;
      if (this.me.isAuthenticatedUser && this.me.user) {
        btn.textContent = this.me.user.displayName;
      } else if (this.me.profile && this.me.profile.name) {
        btn.textContent = 'Profile (Guest)';
      } else {
        btn.textContent = 'Account / Profile';
      }
    },
    mountHeader(activeTool) {
      this.applyTheme(this.getTheme());
      const host = document.getElementById('toolHeaderMount');
      if (!host) return;
      const links = [
        { id: 'assignments', label: 'Assignments', href: '/tools/assignments' },
        { id: 'notes', label: 'Notes', href: '/tools/notes' },
        { id: 'assistant', label: 'AI Assistant', href: '/tools/assistant' },
        { id: 'ppt', label: 'PPT Generator', href: '/tools/ppt' },
      ];
      host.innerHTML = `
        <header class="tool-topbar">
          <div class="tool-topbar-inner">
            <a href="/" class="back-link" id="backToAttendanceLink">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"><path d="m15 18-6-6 6-6"/></svg>
              <span>Back to Attendance</span>
            </a>
            <nav class="tool-nav" aria-label="Student Tools">
              ${links.map(l => `<a href="${l.href}" class="${l.id === activeTool ? 'active' : ''}">${l.label}</a>`).join('')}
            </nav>
            <div class="tool-actions">
              <button type="button" id="toolAccountBtn" class="btn btn-secondary btn-sm" onclick="SRITTools.openAccountModal()">Account / Profile</button>
              <button type="button" class="icon-btn" aria-label="Toggle Theme" onclick="SRITTools.toggleTheme()"><span id="toolThemeIcon"></span></button>
            </div>
          </div>
        </header>
        <div id="toolAccountModal" class="hidden modal-backdrop" onclick="if(event.target===this) SRITTools.closeAccountModal()">
          <div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="toolAccTitle">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
              <div>
                <h2 id="toolAccTitle" style="margin:0;font-size:1.04rem;font-weight:800;">Optional Account &amp; Private Profile</h2>
                <p style="margin:4px 0 0;font-size:0.78rem;color:var(--ink-secondary);">No login is required to use Attendance or draft reports. Sign in optionally to rate Notes or sync drafts.</p>
              </div>
              <button type="button" class="icon-btn" aria-label="Close" onclick="SRITTools.closeAccountModal()">✕</button>
            </div>

            <div id="accStatusBox" class="alert alert-info hidden"></div>
            <div id="accErrorBox" class="alert alert-error hidden"></div>

            <div id="accSignedInPane" class="hidden" style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px;border-radius:12px;background:var(--surface-subtle);">
              <div id="accUserInfo" style="font-size:0.84rem;font-weight:700;"></div>
              <button type="button" class="btn btn-danger-soft btn-sm" onclick="SRITTools.logout()">Sign Out</button>
            </div>

            <div id="accAuthPane" style="display:flex;flex-direction:column;gap:10px;padding:14px;border:1px solid var(--border);border-radius:14px;">
              <div style="font-size:0.82rem;font-weight:800;">Optional Student Account</div>
              <div class="form-grid cols-2">
                <div class="field"><label for="accEmail">Email</label><input id="accEmail" type="email" class="input" placeholder="student@srit.ac.in" /></div>
                <div class="field"><label for="accPassword">Password (8+ chars)</label><input id="accPassword" type="password" class="input" placeholder="••••••••" /></div>
              </div>
              <div class="field"><label for="accDisplayName">Display Name (for registration)</label><input id="accDisplayName" type="text" class="input" placeholder="Your Name" /></div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="button" class="btn btn-primary btn-sm" onclick="SRITTools.login()">Sign In</button>
                <button type="button" class="btn btn-secondary btn-sm" onclick="SRITTools.register()">Create Account</button>
              </div>
            </div>

            <div style="display:flex;flex-direction:column;gap:10px;padding:14px;border:1px solid var(--border);border-radius:14px;">
              <div style="font-size:0.82rem;font-weight:800;">Optional Private Student Profile</div>
              <div class="form-grid cols-2">
                <div class="field"><label for="profName">Full Name</label><input id="profName" type="text" class="input" /></div>
                <div class="field"><label for="profRoll">Roll Number</label><input id="profRoll" type="text" class="input mono" oninput="this.value=this.value.toUpperCase()" /></div>
                <div class="field">
                  <label for="profBranch">Suggested Branch</label>
                  <select id="profBranch" class="select">
                    <option value="">None</option>
                    <option value="CSE">CSE</option><option value="CSM">CSM</option><option value="CAD">CAD</option>
                    <option value="ECE">ECE</option><option value="EEE">EEE</option><option value="MEC">MEC</option><option value="CIVIL">CIVIL</option>
                  </select>
                </div>
                <div class="field"><label for="profYear">Year of Study</label><input id="profYear" type="text" class="input" placeholder="e.g. II B.Tech" /></div>
                <div class="field"><label for="profSem">Semester</label><input id="profSem" type="text" class="input" placeholder="e.g. I Semester" /></div>
                <div class="field"><label for="profSec">Section</label><input id="profSec" type="text" class="input" placeholder="e.g. A" /></div>
              </div>
              <label style="display:flex;align-items:flex-start;gap:8px;font-size:0.78rem;color:var(--ink-secondary);cursor:pointer;">
                <input id="profConsent" type="checkbox" style="margin-top:2px;width:16px;height:16px;" />
                <span>I consent to save my private profile for optional reuse in future reports (Roll Numbers never authenticate anyone, and Academic Year is always chosen fresh per report).</span>
              </label>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="button" class="btn btn-primary btn-sm" onclick="SRITTools.saveProfile()">Save Private Profile</button>
                <button type="button" class="btn btn-danger-soft btn-sm" onclick="SRITTools.clearGuestData()">Clear Guest Data</button>
              </div>
            </div>
          </div>
        </div>
      `;
      this.applyTheme(this.getTheme());
      this.loadMe();
    },
    openAccountModal() {
      const m = document.getElementById('toolAccountModal');
      if (!m) return;
      document.getElementById('accStatusBox').classList.add('hidden');
      document.getElementById('accErrorBox').classList.add('hidden');
      const me = this.me || {};
      const signedIn = !!me.isAuthenticatedUser;
      document.getElementById('accSignedInPane').classList.toggle('hidden', !signedIn);
      document.getElementById('accAuthPane').classList.toggle('hidden', signedIn);
      document.getElementById('accSignedInPane').style.display = signedIn ? 'flex' : 'none';
      document.getElementById('accAuthPane').style.display = signedIn ? 'none' : 'flex';
      if (signedIn && me.user) {
        document.getElementById('accUserInfo').textContent = `${me.user.displayName} (${me.user.email})`;
      }
      const p = me.profile || {};
      document.getElementById('profName').value = p.name || '';
      document.getElementById('profRoll').value = p.rollNumber || '';
      document.getElementById('profBranch').value = p.branchCode || '';
      document.getElementById('profYear').value = p.yearOfStudy || '';
      document.getElementById('profSem').value = p.semester || '';
      document.getElementById('profSec').value = p.section || '';
      document.getElementById('profConsent').checked = !!p.consentToReuse;
      m.classList.remove('hidden');
    },
    closeAccountModal() {
      const m = document.getElementById('toolAccountModal');
      if (m) m.classList.add('hidden');
    },
    _showAccMsg(msg, isErr) {
      const okBox = document.getElementById('accStatusBox');
      const errBox = document.getElementById('accErrorBox');
      okBox.classList.add('hidden');
      errBox.classList.add('hidden');
      const box = isErr ? errBox : okBox;
      box.textContent = msg;
      box.setAttribute('role', isErr ? 'alert' : 'status');
      box.setAttribute('aria-live', isErr ? 'assertive' : 'polite');
      box.classList.remove('hidden');
      if (typeof box.scrollIntoView === 'function') box.scrollIntoView({block:'nearest'});
    },
    async login() {
      ['accStatusBox', 'accErrorBox'].forEach(id => document.getElementById(id).classList.add('hidden'));
      try {
        const res = await fetch('/api/tools/auth/login', {
          method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            email: document.getElementById('accEmail').value,
            password: document.getElementById('accPassword').value,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Sign in failed.');
        await this.loadMe();
        this.openAccountModal();
        this._showAccMsg('Signed in cleanly.', false);
      } catch (e) { this._showAccMsg(e.message, true); }
    },
    async register() {
      ['accStatusBox', 'accErrorBox'].forEach(id => document.getElementById(id).classList.add('hidden'));
      try {
        const res = await fetch('/api/tools/auth/register', {
          method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            email: document.getElementById('accEmail').value,
            password: document.getElementById('accPassword').value,
            displayName: document.getElementById('accDisplayName').value,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Registration failed.');
        await this.loadMe();
        this.openAccountModal();
        this._showAccMsg('Account created and signed in.', false);
      } catch (e) { this._showAccMsg(e.message, true); }
    },
    async logout() {
      try {
        const res = await fetch('/api/tools/auth/logout', { method: 'POST', credentials: 'same-origin' });
        if (!res.ok) throw new Error('Could not sign out. Please try again.');
        // Reload to remove the previous account's content from every tool.
        this.discardAssistantDraft();
        location.reload();
      } catch (e) {
        this._showAccMsg(e.message || 'Could not sign out. Please try again.', true);
      }
    },
    async saveProfile() {
      try {
        const res = await fetch('/api/tools/profile', {
          method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: document.getElementById('profName').value,
            rollNumber: document.getElementById('profRoll').value,
            branchCode: document.getElementById('profBranch').value,
            yearOfStudy: document.getElementById('profYear').value,
            semester: document.getElementById('profSem').value,
            section: document.getElementById('profSec').value,
            consentToReuse: document.getElementById('profConsent').checked,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not save profile.');
        await this.loadMe();
        this._showAccMsg('Private profile saved.', false);
      } catch (e) { this._showAccMsg(e.message, true); }
    },
    async clearGuestData() {
      if (!confirm('Clear all guest drafts, uploads, assistant chats, and PPT decks from this browser session?')) return;
      try {
        const res = await fetch('/api/tools/guest/clear', { method: 'POST', credentials: 'same-origin' });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not clear guest data. Please try again.');
        }
        try {
          Object.keys(localStorage).forEach(k => {
            if (k.startsWith('srit_tools_')) localStorage.removeItem(k);
          });
        } catch (e) {}
        this.discardAssistantDraft();
        location.reload();
      } catch (e) {
        this._showAccMsg(e.message || 'Could not clear guest data. Please try again.', true);
      }
    },
    discardAssistantDraft() {
      this.assistantDraftDiscarded = true;
      try { sessionStorage.removeItem('srit_assistant_draft_v1'); } catch (e) {}
    },
  };

  const app = window.SRITTools;
  const originalFetch = window.fetch.bind(window);
  const pending = new Set();

  function describeError(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === 'string' && data.detail) return data.detail;
    if (Array.isArray(data.detail)) {
      const fields = data.detail.map(d => {
        const loc = Array.isArray(d.loc) ? d.loc.filter(x => x !== 'body').join('.') : '';
        return (loc ? loc + ': ' : '') + (d.msg || 'Invalid value');
      });
      if (fields.length) return fields.join('; ');
    }
    if (data.detail && typeof data.detail === 'object') return data.detail.message || fallback;
    return (data.error && data.error.message) || fallback;
  }
  app.describeError = describeError;

  function banner(id, message, actions) {
    let box = document.getElementById(id);
    if (!box) {
      box = document.createElement('div');
      box.id = id;
      box.className = 'srit-status-banner';
      box.setAttribute('role', 'status');
      box.setAttribute('aria-live', 'polite');
      document.body.appendChild(box);
    }
    box.replaceChildren();
    const text = document.createElement('span');
    text.textContent = message;
    box.appendChild(text);
    (actions || []).forEach(a => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn btn-secondary btn-sm';
      b.textContent = a[0];
      b.addEventListener('click', a[1]);
      box.appendChild(b);
    });
    return box;
  }

  function showExpired() {
    banner('sritSessionBanner', 'Your session has ended. Sign in again to access your saved work.', [
      ['Sign in', () => app.openAccountModal()],
      ['Continue as guest', async () => {
        try {
          const r = await originalFetch('/api/tools/auth/logout', {method:'POST', credentials:'same-origin'});
          if (!r.ok) throw new Error();
          location.reload();
        } catch (e) { showExpired(); }
      }],
    ]);
  }

  window.fetch = async function(input, init) {
    let url;
    try { url = new URL(typeof input === 'string' ? input : (input instanceof URL ? input.href : input.url), location.href); }
    catch (e) { return originalFetch(input, init); }
    if (url.origin !== location.origin || !url.pathname.startsWith('/api/tools/')) return originalFetch(input, init);
    const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    const generation = method === 'POST' && /\/(generate|render-pdf(?:\/start)?|regenerate-slide|regenerate-section|chat)$/.test(url.pathname);
    const key = method + ' ' + url.pathname;
    if (generation && pending.has(key)) {
      return new Response(JSON.stringify({
        detail:'This request is already in progress. Wait for it to finish.',
        error:{category:'retryable', code:'OPERATION_IN_PROGRESS', message:'This request is already in progress.', nextAction:'Wait for it to finish.', retryable:true}
      }), {status:409, headers:{'Content-Type':'application/json'}});
    }
    if (generation) pending.add(key);
    try {
      const response = await originalFetch(input, init);
      if (!response.ok) {
        const type = response.headers.get('content-type') || '';
        if (type.includes('application/json')) {
          try {
            const data = await response.clone().json();
            if (data.error && data.error.code === 'SESSION_EXPIRED') showExpired();
            if (Array.isArray(data.detail)) {
              data.detail = describeError(data, 'The request could not be completed.');
              return new Response(JSON.stringify(data), {status:response.status, statusText:response.statusText, headers:response.headers});
            }
          } catch (e) {}
        } else if (response.status >= 500 || response.status === 413) {
          const message = response.status === 413 ? 'The submitted file is too large.' : 'The server is temporarily unavailable. Your saved work is preserved; try again shortly.';
          return new Response(JSON.stringify({detail:message}), {status:response.status, headers:{'Content-Type':'application/json'}});
        }
      }
      return response;
    } catch (e) {
      if (e && e.name === 'AbortError') throw e;
      throw new TypeError('Connection interrupted. Check your connection and try again. Any previously saved work remains available.');
    } finally {
      if (generation) pending.delete(key);
    }
  };

  window.addEventListener('offline', () => {
    banner('sritNetworkBanner', 'You are offline. Keep this page open and reconnect before saving or generating.');
  });
  window.addEventListener('online', () => {
    const box = document.getElementById('sritNetworkBanner');
    if (box) box.remove();
  });

  async function accountCall(path, body) {
    const options = {method: body === undefined ? 'GET' : 'POST', credentials:'same-origin', cache:'no-store'};
    if (body !== undefined) {
      options.headers = {'Content-Type':'application/json'};
      options.body = JSON.stringify(body);
    }
    const r = await fetch('/api/tools/auth/' + path, options);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(describeError(data, 'The account request failed.'));
    return data;
  }

  function field(parent, id, label, type) {
    const wrap = document.createElement('div');
    wrap.className = 'field';
    const l = document.createElement('label');
    l.htmlFor = id;
    l.textContent = label;
    const input = document.createElement('input');
    input.id = id;
    input.type = type || 'text';
    input.className = 'input';
    input.autocomplete = type === 'password' ? 'current-password' : 'off';
    wrap.append(l, input);
    parent.appendChild(wrap);
    return input;
  }
  function button(parent, label, action) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'btn btn-secondary btn-sm';
    b.textContent = label;
    b.addEventListener('click', async () => {
      if (b.disabled) return;
      b.disabled = true;
      ['accStatusBox','accErrorBox'].forEach(id => {
        const box = document.getElementById(id);
        if (box) { box.classList.add('hidden'); box.textContent = ''; }
      });
      try { await action(); }
      catch (e) { app._showAccMsg(e.message || 'The account request failed.', true); }
      finally {
        b.disabled = false;
        const modal = document.getElementById('toolAccountModal');
        if (modal && !modal.classList.contains('hidden') && b.isConnected && !modal.contains(document.activeElement)) b.focus({preventScroll:true});
      }
    });
    parent.appendChild(b);
    return b;
  }
  function paragraph(parent, text) {
    const p = document.createElement('p');
    p.textContent = text;
    p.style.margin = '0';
    parent.appendChild(p);
    return p;
  }
  function details(parent, title) {
    const d = document.createElement('details');
    d.className = 'srit-account-extra';
    const summary = document.createElement('summary');
    summary.textContent = title;
    d.appendChild(summary);
    parent.appendChild(d);
    return d;
  }
  function showCode(parent, code) {
    let out = parent.querySelector('.srit-recovery-code');
    if (!out) {
      out = document.createElement('div');
      out.className = 'srit-recovery-code';
      out.setAttribute('role','status');
      parent.appendChild(out);
    }
    out.replaceChildren();
    paragraph(out, 'Save this recovery code somewhere private. It is shown only once and replaces any previous code.');
    const value = document.createElement('code');
    value.textContent = code;
    out.appendChild(value);
  }

  let previousFocus = null;
  const openOriginal = app.openAccountModal.bind(app);
  const closeOriginal = app.closeAccountModal.bind(app);

  app.openAccountModal = function() {
    const modal = document.getElementById('toolAccountModal');
    if (modal && modal.classList.contains('hidden')) previousFocus = document.activeElement;
    openOriginal();
    if (!modal) return;
    const dialog = modal.querySelector('.modal-box');
    let host = document.getElementById('sritAccountSecurity');
    if (!host) {
      host = document.createElement('div');
      host.id = 'sritAccountSecurity';
      dialog.appendChild(host);
    }
    host.replaceChildren();
    const signedIn = !!(app.me && app.me.isAuthenticatedUser);
    if (signedIn) {
      const recovery = details(host, 'Account recovery code');
      paragraph(recovery, 'Create a one-time code to reset your password if you forget it.');
      const current = field(recovery, 'sritRecoveryCurrent', 'Current password', 'password');
      button(recovery, 'Create recovery code', async () => {
        const data = await accountCall('recovery-code', {password:current.value});
        current.value = '';
        showCode(recovery, data.recoveryCode);
      });

      const change = details(host, 'Change password');
      const oldPw = field(change, 'sritOldPassword', 'Current password', 'password');
      const newPw = field(change, 'sritNewPassword', 'New password (8+ characters)', 'password');
      newPw.autocomplete = 'new-password';
      button(change, 'Change password', async () => {
        await accountCall('change-password', {currentPassword:oldPw.value, newPassword:newPw.value});
        oldPw.value = ''; newPw.value = '';
        app._showAccMsg('Password changed. Other sessions have been signed out.', false);
      });

      accountCall('guest-work').then(data => {
        if (!host.isConnected || !(app.me && app.me.isAuthenticatedUser)) return;
        const c = data.counts || {};
        const work = (c.reports || 0) + (c.presentations || 0) + (c.notes || 0) + (c.messages || 0) + (c.profile || 0);
        if (!work || host.querySelector('#sritGuestTransfer')) return;
        const transfer = details(host, 'Transfer guest work to this account');
        transfer.id = 'sritGuestTransfer';
        paragraph(transfer, `This browser has guest work: ${c.reports} reports, ${c.presentations} presentations, ${c.notes} shared notes and ${c.messages} assistant messages.`);
        paragraph(transfer, 'If this account already has a profile, that profile will be kept and the separate guest profile will remain in this browser.');
        button(transfer, 'Transfer to my account', async () => {
          if (!confirm('Transfer the guest work in this browser to your signed-in account?')) return;
          await accountCall('guest-work', {});
          try { sessionStorage.setItem('srit_guest_transfer_done', '1'); } catch (e) {}
          location.reload();
        });
      }).catch(() => {});
    } else {
      const recover = details(host, 'Recover account');
      paragraph(recover, 'Use the recovery code you created while signed in. If you do not have one, contact the portal administrator.');
      const email = field(recover, 'sritRecoverEmail', 'Email', 'email');
      email.autocomplete = 'email';
      const code = field(recover, 'sritRecoverCode', 'Recovery code', 'text');
      const pw = field(recover, 'sritRecoverPassword', 'New password (8+ characters)', 'password');
      pw.autocomplete = 'new-password';
      button(recover, 'Reset password', async () => {
        const data = await accountCall('recover', {email:email.value, recoveryCode:code.value, newPassword:pw.value});
        code.value = ''; pw.value = '';
        document.getElementById('accEmail').value = email.value;
        showCode(recover, data.recoveryCode);
        app._showAccMsg(data.message, false);
      });
    }
    if (!modal.contains(document.activeElement)) {
      const first = dialog.querySelector('button, input');
      if (first) first.focus();
    }
  };

  app.closeAccountModal = function() {
    closeOriginal();
    const host = document.getElementById('sritAccountSecurity');
    if (host) host.replaceChildren();
    if (previousFocus && previousFocus.isConnected) previousFocus.focus();
    previousFocus = null;
  };

  document.addEventListener('keydown', e => {
    const modal = document.getElementById('toolAccountModal');
    if (!modal || modal.classList.contains('hidden')) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      app.closeAccountModal();
    } else if (e.key === 'Tab') {
      const items = Array.from(modal.querySelectorAll('a[href],button,input,select,textarea,summary,[tabindex]:not([tabindex="-1"])'))
        .filter(el => {
          if (el.disabled || !el.getClientRects().length || getComputedStyle(el).visibility === 'hidden') return false;
          let parent = el.parentElement;
          while (parent && parent !== modal) {
            if (parent.tagName === 'DETAILS' && !parent.open) {
              const summary = parent.querySelector(':scope > summary');
              if (el !== summary && !(summary && summary.contains(el))) return false;
            }
            parent = parent.parentElement;
          }
          return true;
        });
      if (!items.length) return;
      const index = items.indexOf(document.activeElement);
      e.preventDefault();
      const next = index < 0 ? (e.shiftKey ? items.length - 1 : 0)
        : (index + (e.shiftKey ? -1 : 1) + items.length) % items.length;
      items[next].focus();
    }
  });

  const loadOriginal = app.loadMe.bind(app);
  app.loadMe = async function() {
    const me = await loadOriginal();
    if (me && me.sessionExpired) showExpired();
    else if (me) {
      const box = document.getElementById('sritSessionBanner');
      if (box) box.remove();
    }
    return me;
  };

  const mountOriginal = app.mountHeader.bind(app);
  app.mountHeader = function(activeTool) {
    mountOriginal(activeTool);
    try {
      if (sessionStorage.getItem('srit_guest_transfer_done') === '1') {
        sessionStorage.removeItem('srit_guest_transfer_done');
        banner('sritTransferBanner', 'Your guest work was transferred to your account.', [
          ['Dismiss', () => { const b = document.getElementById('sritTransferBanner'); if (b) b.remove(); }],
        ]);
      }
    } catch (e) {}
    const active = document.querySelector('.tool-nav a.active');
    if (active) active.setAttribute('aria-current', 'page');
    const main = document.querySelector('main');
    if (main && !document.querySelector('.srit-skip-link')) {
      if (!main.id) main.id = 'studentToolsMain';
      const skip = document.createElement('a');
      skip.href = '#' + main.id;
      skip.className = 'srit-skip-link';
      skip.textContent = 'Skip to main content';
      document.body.prepend(skip);
    }
    const email = document.getElementById('accEmail');
    const password = document.getElementById('accPassword');
    if (email) email.autocomplete = 'username';
    if (password) {
      password.autocomplete = 'current-password';
      password.addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); app.login(); }
      });
    }
  };
})();
