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
      const saved = localStorage.getItem(THEME_KEY);
      if (saved === 'dark' || saved === 'light') return saved;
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
      localStorage.setItem(THEME_KEY, next);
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
      box.classList.remove('hidden');
    },
    async login() {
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
      await fetch('/api/tools/auth/logout', { method: 'POST', credentials: 'same-origin' });
      await this.loadMe();
      this.openAccountModal();
      this._showAccMsg('Signed out.', false);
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
      await fetch('/api/tools/guest/clear', { method: 'POST', credentials: 'same-origin' });
      Object.keys(localStorage).forEach(k => {
        if (k.startsWith('srit_tools_')) localStorage.removeItem(k);
      });
      location.reload();
    },
  };
})();
