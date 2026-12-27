(() => {
  const esc = (s) => window.SRITTools.escapeHtml(s);

  function renderInlineMd(raw) {
    let html = esc(raw);
    html = html.replace(/`([^`\n]+)`/g, '<code class="inline-code">$1</code>');
    html = html.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
    return html;
  }

  function renderMarkdown(rawText) {
    const text = String(rawText || '').replace(/\r\n/g, '\n');
    const codeBlocks = [];
    const withPlaceholders = text.replace(/```([a-zA-Z0-9_+#.-]*)\n([\s\S]*?)```/g, (_m, lang, code) => {
      const idx = codeBlocks.length;
      codeBlocks.push({ lang: (lang || 'code').trim(), code: code.replace(/\n$/, '') });
      return `\n@@CODEBLOCK_${idx}@@\n`;
    });

    const lines = withPlaceholders.split('\n');
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();
      if (!trimmed) { i += 1; continue; }

      const cbMatch = trimmed.match(/^@@CODEBLOCK_(\d+)@@$/);
      if (cbMatch) {
        const blk = codeBlocks[Number(cbMatch[1])];
        const bId = `cb_${Math.random().toString(36).slice(2, 9)}`;
        out.push(
          `<div class="md-code-block">` +
            `<div class="md-code-head"><span>${esc(blk.lang)}</span><button type="button" class="md-code-copy" onclick="AssistantApp.copyEl('${bId}', this)">Copy</button></div>` +
            `<pre id="${bId}"><code>${esc(blk.code)}</code></pre>` +
          `</div>`
        );
        i += 1;
        continue;
      }

      // Markdown table
      if (trimmed.includes('|') && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(lines[i + 1])) {
        const splitRow = (rw) => rw.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
        const headers = splitRow(trimmed);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim().includes('|')) {
          rows.push(splitRow(lines[i]));
          i += 1;
        }
        out.push(
          `<div class="md-table-wrap"><table class="md-table">` +
            `<thead><tr>${headers.map((h) => `<th>${renderInlineMd(h)}</th>`).join('')}</tr></thead>` +
            `<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${renderInlineMd(c)}</td>`).join('')}</tr>`).join('')}</tbody>` +
          `</table></div>`
        );
        continue;
      }

      // Headings
      const hMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        const tag = hMatch[1].length <= 3 ? 'h3' : 'h4';
        out.push(`<${tag}>${renderInlineMd(hMatch[2])}</${tag}>`);
        i += 1;
        continue;
      }

      // Unordered list
      if (/^([-*•])\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^([-*•])\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^([-*•])\s+/, ''));
          i += 1;
        }
        out.push(`<ul>${items.map((it) => `<li>${renderInlineMd(it)}</li>`).join('')}</ul>`);
        continue;
      }

      // Ordered list
      if (/^\d+[.)]\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ''));
          i += 1;
        }
        out.push(`<ol>${items.map((it) => `<li>${renderInlineMd(it)}</li>`).join('')}</ol>`);
        continue;
      }

      // Paragraph
      const pLines = [trimmed];
      i += 1;
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(#{1,4}\s+|[-*•]\s+|\d+[.)]\s+|@@CODEBLOCK_\d+@@$)/.test(lines[i].trim()) &&
        !(lines[i].trim().includes('|') && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?/.test(lines[i + 1]))
      ) {
        pLines.push(lines[i].trim());
        i += 1;
      }
      out.push(`<p>${renderInlineMd(pLines.join(' '))}</p>`);
    }

    return `<div class="md-body">${out.join('')}</div>`;
  }

  function errorMessage(data, fallback) {
    const d = data && data.detail;
    if (typeof d === 'string' && d) return d;
    if (d && typeof d.message === 'string') return d.message;
    if (Array.isArray(d) && d.length) return d.map((x) => x.msg || 'Invalid value').join(' ');
    return fallback;
  }

  async function requestJson(url, options = {}) {
    const res = await fetch(url, { credentials: 'same-origin', cache: 'no-store', ...options });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(errorMessage(data, `The request failed (${res.status}). Please try again.`));
      err.status = res.status;
      err.code = (data && data.error && data.error.code) || (data && data.detail && data.detail.code) || '';
      throw err;
    }
    return data;
  }

  const $ = (id) => document.getElementById(id);

  window.AssistantApp = {
    messages: [],
    notices: [],
    abortController: null,
    isSending: false,
    isClearing: false,
    generation: 0,
    historySequence: 0,
    hasMore: false,
    nextBefore: null,
    clearVersion: null,
    retryData: null,
    identityKey: undefined,

    init() {
      window.SRITTools.onIdentityChange = (me) => {
        const panel = $('authorNoticePanel');
        if (panel) panel.classList.toggle('hidden', !(me && me.isAuthor));
        const key = me ? JSON.stringify([!!me.isAuthenticatedUser, me.user && (me.user.id || me.user.email), !!me.isAuthor]) : '';
        if (this.identityKey !== undefined && this.identityKey !== key) {
          this.clearDraft();
          this.invalidateRequests();
          this.messages = [];
          this.retryData = null;
          this.clearVersion = null;
          this.hasMore = false;
          this.nextBefore = null;
          $('chatInput').value = '';
          $('chatTopic').value = '';
          $('retryChatBtn').classList.add('hidden');
          this.showAlert('');
          this.renderMessages();
          this.loadHistory();
        }
        const changedIdentity = this.identityKey !== key;
        const initialIdentity = this.identityKey === undefined;
        this.identityKey = key;
        if (changedIdentity) this.restoreDraft(initialIdentity);
        this.renderNotices();
      };
      const draftFields = ['chatInput', 'chatTopic', 'chatDifficulty', 'chatLanguage', 'chatMarks', 'chatLength'];
      draftFields.forEach(id => {
        const el = $(id);
        if (!el) return;
        el.addEventListener('input', () => this.saveDraft());
        el.addEventListener('change', () => this.saveDraft());
      });
      window.addEventListener('pagehide', () => this.saveDraft());
      window.SRITTools.mountHeader('assistant');
      this.loadHistory();
      this.loadNotices();
      document.addEventListener('visibilitychange', () => {
        if (!document.hidden && !this.isSending && !this.isClearing) this.syncHistory();
      });
      window.addEventListener('focus', () => {
        if (!this.isSending && !this.isClearing) this.syncHistory();
      });
    },

    saveDraft() {
      if (this.identityKey === undefined || window.SRITTools.assistantDraftDiscarded) return;
      try {
        const fields = {};
        ['chatInput', 'chatTopic', 'chatDifficulty', 'chatLanguage', 'chatMarks', 'chatLength'].forEach(id => {
          const el = $(id);
          if (el) fields[id] = el.value;
        });
        if (this.pendingMessage && !fields.chatInput) fields.chatInput = this.pendingMessage.payload.message;
        sessionStorage.setItem('srit_assistant_draft_v1', JSON.stringify({owner:this.identityKey, fields}));
      } catch (e) { /* The current page retains the draft when browser storage is unavailable. */ }
    },

    restoreDraft(initial) {
      try {
        const saved = JSON.parse(sessionStorage.getItem('srit_assistant_draft_v1') || 'null');
        if (!saved || saved.owner !== this.identityKey || !saved.fields) {
          sessionStorage.removeItem('srit_assistant_draft_v1');
          return;
        }
        ['chatInput', 'chatTopic', 'chatDifficulty', 'chatLanguage', 'chatMarks', 'chatLength'].forEach(id => {
          const el = $(id);
          const value = saved.fields[id];
          if (!el || typeof value !== 'string') return;
          if (initial && (id === 'chatInput' || id === 'chatTopic') && el.value) return;
          el.value = value;
        });
      } catch (e) { /* Ignore unavailable or invalid browser storage. */ }
    },

    clearDraft() {
      try { sessionStorage.removeItem('srit_assistant_draft_v1'); } catch (e) {}
    },

    invalidateRequests() {
      this.generation += 1;
      this.historySequence += 1;
      if (this.abortController) this.abortController.abort();
      this.abortController = null;
      this.setSending(false);
    },

    showAlert(msg) {
      const box = $('assistantAlertBox');
      if (!msg) {
        box.classList.add('hidden');
        return;
      }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    useStarter(text) {
      const inp = $('chatInput');
      inp.value = text;
      inp.focus();
    },

    onKeyDown(ev) {
      if (ev.isComposing) return;
      if (ev.key === 'Enter' && (!ev.shiftKey || ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        this.sendMessage(ev);
      }
    },

    copyText(text, btn) {
      if (!navigator.clipboard) {
        this.showAlert('Copying is unavailable in this browser. Select the text and copy it manually.');
        return;
      }
      navigator.clipboard.writeText(text).then(() => {
        if (!btn) return;
        const orig = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = orig; }, 1400);
      }).catch(() => {
        this.showAlert('Could not copy the text. Select the text and copy it manually.');
      });
    },

    copyEl(id, btn) {
      const el = $(id);
      if (el) this.copyText(el.textContent || '', btn);
    },

    copyMessage(idx, btn) {
      const m = this.messages[idx];
      if (m && m.content) this.copyText(m.content, btn);
    },

    applyHistory(data) {
      if (!data || !Array.isArray(data.messages)) throw new Error('The portal returned unreadable chat history.');
      this.messages = data.messages;
      this.hasMore = !!data.hasMore;
      this.nextBefore = data.nextBefore || null;
      this.clearVersion = Number.isInteger(data.clearVersion) ? data.clearVersion : null;
      const pill = $('assistantAiStatusPill');
      if (data.ai && data.ai.configured) {
        pill.textContent = `AI Ready (${data.ai.provider})`;
        pill.className = 'pill pill-safe';
      } else {
        pill.textContent = 'Verified Notices Only (AI Key Not Set)';
        pill.className = 'pill pill-warn';
      }
      this.renderMessages();
    },

    async loadHistory() {
      const sequence = ++this.historySequence;
      const generation = this.generation;
      try {
        const data = await requestJson('/api/tools/assistant/history');
        if (sequence !== this.historySequence || generation !== this.generation) return;
        $('reloadChatBtn').classList.add('hidden');
        this.applyHistory(data);
      } catch (err) {
        if (sequence !== this.historySequence || generation !== this.generation) return;
        this.showAlert(err instanceof TypeError ? 'Could not load your chat history. Check your connection and reload the conversation.' : err.message);
        $('reloadChatBtn').classList.remove('hidden');
        if (!this.messages.length) {
          $('chatMessages').innerHTML = '<div class="field-hint">Your conversation could not be loaded. Use Reload Conversation to try again.</div>';
        }
      }
    },

    async syncHistory() {
      if (this.clearVersion === null) return;
      const sequence = ++this.historySequence;
      const generation = this.generation;
      try {
        const data = await requestJson('/api/tools/assistant/history');
        if (sequence !== this.historySequence || generation !== this.generation || this.isSending || this.isClearing) return;
        if (data.clearVersion !== this.clearVersion) {
          this.retryData = null;
          $('retryChatBtn').classList.add('hidden');
          this.applyHistory(data);
          return;
        }
        const latest = (items) => {
          const saved = items.filter((m) => m.id);
          return saved.length ? saved[saved.length - 1].id : null;
        };
        if (Array.isArray(data.messages) && latest(data.messages) !== latest(this.messages)) {
          this.applyHistory(data);
        }
      } catch {
        // Keep the current conversation if a background refresh fails.
      }
    },

    async loadOlder() {
      if (!this.hasMore || !this.nextBefore || this.loadingOlder || this.isClearing) return;
      this.loadingOlder = true;
      const generation = this.generation;
      const version = this.clearVersion;
      const button = $('loadOlderChatBtn');
      button.disabled = true;
      try {
        const data = await requestJson(`/api/tools/assistant/history?before=${encodeURIComponent(this.nextBefore)}`);
        if (generation !== this.generation) return;
        if (data.clearVersion !== version) {
          await this.loadHistory();
          return;
        }
        if (!Array.isArray(data.messages)) throw new Error('The portal returned unreadable chat history.');
        const box = $('chatMessages');
        const oldHeight = box.scrollHeight;
        const oldTop = box.scrollTop;
        const seen = new Set(this.messages.map((m) => m.id).filter(Boolean));
        this.messages = data.messages.filter((m) => !seen.has(m.id)).concat(this.messages);
        this.hasMore = !!data.hasMore;
        this.nextBefore = data.nextBefore || null;
        this.renderMessages(true);
        box.scrollTop = oldTop + (box.scrollHeight - oldHeight);
      } catch (err) {
        if (generation === this.generation) this.showAlert(err.message || 'Could not load earlier messages.');
      } finally {
        this.loadingOlder = false;
        button.disabled = false;
      }
    },

    renderMessages(preserveScroll = false) {
      const box = $('chatMessages');
      $('loadOlderChatBtn').classList.toggle('hidden', !this.hasMore);
      if (!this.messages.length) {
        box.innerHTML = `
          <div style="text-align:center;color:var(--ink-secondary);font-size:0.84rem;margin:auto;max-width:440px;">
            <div style="font-weight:800;color:var(--ink);margin-bottom:6px;">Start a Private Academic Conversation</div>
            <div>Ask about engineering subjects, 10-mark exam answers, code &amp; algorithms, viva prep, or verified SRIT notices.</div>
          </div>`;
        return;
      }

      box.innerHTML = this.messages.map((m, idx) => {
        if (m.role === 'user') {
          return `<div class="chat-msg user" dir="auto">${esc(m.content)}</div>`;
        }
        const sources = Array.isArray(m.sources) ? m.sources.filter((s) => s && typeof s === 'object') : [];
        const type = m.contentType || 'saved_response';
        const labels = {
          ai_generated: 'AI-generated answer — check important details with your course material',
          official_notice: 'Official SRIT notice',
          unconfirmed: 'Information could not be confirmed',
          status: 'Conversation status',
          saved_response: 'Saved assistant response',
        };
        const srcHtml = sources.length
          ? `<div class="chat-sources">${sources.map((s) => {
              const title = `Official notice: ${s.title || 'SRIT Notice'}`;
              return `<details class="chat-official-source">
                <summary>${esc(title)}</summary>
                <p>${esc(s.officialSource || '')}${s.noticeDate ? ` · ${esc(s.noticeDate)}` : ''}</p>
                ${s.body ? `<p>${esc(s.body)}</p>` : ''}
              </details>`;
            }).join('')}</div>`
          : '';
        const checks = Array.isArray(m.verifiedCalculations) ? m.verifiedCalculations : [];
        const checkHtml = checks.length
          ? `<details class="chat-official-source"><summary>Checked calculations (${checks.length})</summary>
              ${checks.map((c) => `<p class="mono">${esc(c.expression)} = ${esc(c.result)}</p>`).join('')}
              <p class="field-hint">These checks cover the listed arithmetic only.</p></details>`
          : '';
        const content = String(m.content || '');
        let body;
        if (content.length > 12000) {
          let split = content.lastIndexOf('\n\n', 10000);
          if (split < 4000) split = 10000;
          // Avoid splitting a fenced code block between the two sections.
          const fences = (content.slice(0, split).match(/```/g) || []).length;
          if (fences % 2) {
            const close = content.indexOf('```', split);
            split = close >= 0 ? close + 3 : content.length;
          }
          body = renderMarkdown(content.slice(0, split));
          if (split < content.length) {
            body += `<details class="assistant-long-answer"><summary>Show the rest of this answer</summary>${renderMarkdown(content.slice(split))}</details>`;
          }
        } else {
          body = renderMarkdown(content);
        }
        const lang = m.preferences && m.preferences.language;
        const languageCodes = {
          English: 'en', Telugu: 'te', Hindi: 'hi', Tamil: 'ta', Kannada: 'kn',
          Malayalam: 'ml', Marathi: 'mr', Bengali: 'bn', Urdu: 'ur',
        };
        const langAttr = languageCodes[lang] ? `lang="${languageCodes[lang]}"` : '';
        return (
          `<div class="chat-msg assistant rich-md ${type === 'official_notice' ? 'official' : ''}" dir="auto" ${langAttr}>` +
            `<div class="assistant-provenance">${esc(labels[type] || labels.saved_response)}</div>` +
            body +
            checkHtml +
            srcHtml +
            (type === 'status' ? '' : `<div class="chat-msg-actions"><button type="button" class="chat-copy-btn" onclick="AssistantApp.copyMessage(${idx}, this)">Copy answer</button></div>`) +
          `</div>`
        );
      }).join('');
      if (!preserveScroll) box.scrollTop = box.scrollHeight;
    },

    setSending(sending) {
      this.isSending = sending;
      $('sendChatBtn').disabled = sending || this.isClearing;
      $('sendChatBtn').textContent = sending ? 'Thinking...' : 'Send Question';
      $('stopChatBtn').classList.toggle('hidden', !sending);
    },

    stopRequest() {
      if (!this.isSending) return;
      const pending = this.pendingMessage;
      this.invalidateRequests();
      if (pending) {
        this.messages = this.messages.filter((m) => m !== pending.local);
        const inp = $('chatInput');
        if (!inp.value.trim()) inp.value = pending.payload.message;
        this.retryData = pending.payload;
        $('retryChatBtn').classList.remove('hidden');
      }
      this.pendingMessage = null;
      this.renderMessages();
      this.showAlert('Request stopped. Your question has been kept.');
      // The server may have saved the answer just before cancellation.
      this.syncHistory();
    },

    preferences() {
      const marks = $('chatMarks').value;
      return {
        topic: $('chatTopic').value.trim(),
        difficulty: $('chatDifficulty').value,
        language: $('chatLanguage').value,
        examMarks: marks ? Number(marks) : null,
        answerLength: $('chatLength').value,
      };
    },

    retryMessage() {
      if (!this.retryData || this.isSending || this.isClearing) return;
      const payload = { ...this.retryData };
      if (this.clearVersion !== null) payload.clearVersion = this.clearVersion;
      return this.sendMessage(null, payload);
    },

    async sendMessage(ev, retryPayload = null) {
      if (ev && ev.preventDefault) ev.preventDefault();
      if (this.isSending || this.isClearing) return;
      const inp = $('chatInput');
      const text = retryPayload ? retryPayload.message : inp.value.trim();
      if (!text) return;
      if (text.length > 3000) {
        this.showAlert('Your question must be 3000 characters or fewer.');
        return;
      }

      const payload = retryPayload || { conversationId: 'default', message: text, ...this.preferences() };
      if (!retryPayload && this.clearVersion !== null) payload.clearVersion = this.clearVersion;

      this.showAlert('');
      this.historySequence += 1;
      const generation = ++this.generation;
      const local = { role: 'user', content: text, sources: [] };
      this.messages.push(local);
      this.pendingMessage = { local, payload };
      this.renderMessages();
      if (!retryPayload || inp.value.trim() === text) inp.value = '';
      $('retryChatBtn').classList.add('hidden');
      this.retryData = null;

      const controller = new AbortController();
      this.abortController = controller;
      this.setSending(true);
      const timer = setTimeout(() => controller.abort(), 135000);
      try {
        const data = await requestJson('/api/tools/assistant/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
          signal: controller.signal,
        });
        if (generation !== this.generation) return;
        if (!data || typeof data.reply !== 'string' || !data.reply.trim()) {
          throw new Error('The assistant returned an unreadable answer. Please retry.');
        }
        if (data.userMessageId) local.id = data.userMessageId;
        this.messages.push({
          id: data.assistantMessageId,
          role: 'assistant',
          content: data.reply,
          sources: Array.isArray(data.sources) ? data.sources : [],
          contentType: data.contentType || (data.aiUsed ? 'ai_generated' : 'saved_response'),
          verifiedCalculations: data.verifiedCalculations || [],
          preferences: data.preferences,
        });
        if (Number.isInteger(data.clearVersion)) this.clearVersion = data.clearVersion;
        this.renderMessages();
      } catch (err) {
        if (generation !== this.generation) return;
        this.messages = this.messages.filter((m) => m !== local);
        if (!inp.value.trim()) inp.value = text;
        this.retryData = payload;
        $('retryChatBtn').classList.remove('hidden');
        if (err.code === 'ASSISTANT_HISTORY_CLEARED') {
          this.messages = [];
          this.hasMore = false;
          this.nextBefore = null;
          this.clearVersion = null;
          this.renderMessages();
          this.showAlert('This conversation was cleared in another tab or window. Your question has been kept if you want to send it again.');
          await this.loadHistory();
        } else {
          const message = err.name === 'AbortError'
            ? 'The assistant took too long to respond. Your question has been kept.'
            : err instanceof TypeError
              ? 'The connection was interrupted. Your question has been kept.'
              : err.message;
          this.showAlert(message);
          if (err instanceof TypeError || err.name === 'AbortError') {
            $('reloadChatBtn').classList.remove('hidden');
          }
        }
        this.renderMessages();
      } finally {
        clearTimeout(timer);
        if (generation === this.generation) {
          this.abortController = null;
          this.pendingMessage = null;
          this.setSending(false);
          this.saveDraft();
        }
      }
    },

    async clearChat() {
      if (this.isClearing) return;
      if (!confirm('Clear your private chat history?')) return;
      this.isClearing = true;
      this.invalidateRequests();
      this.pendingMessage = null;
      this.setSending(false);
      try {
        const data = await requestJson('/api/tools/assistant/history?conversationId=default', { method: 'DELETE' });
        this.messages = [];
        this.hasMore = false;
        this.nextBefore = null;
        this.clearVersion = Number.isInteger(data.clearVersion) ? data.clearVersion : null;
        this.retryData = null;
        $('chatInput').value = '';
        $('chatTopic').value = '';
        this.clearDraft();
        $('retryChatBtn').classList.add('hidden');
        $('reloadChatBtn').classList.add('hidden');
        this.showAlert('');
        this.renderMessages();
      } catch (err) {
        this.showAlert(err instanceof TypeError
          ? 'Could not confirm that your chat was cleared. Check your connection and reload the conversation.'
          : err.message);
        await this.loadHistory();
      } finally {
        this.isClearing = false;
        this.setSending(false);
      }
    },

    async loadNotices() {
      try {
        const data = await requestJson('/api/tools/assistant/notices');
        if (!Array.isArray(data.notices)) throw new Error('Unreadable notices');
        this.notices = data.notices;
        this.noticesError = false;
        this.renderNotices();
      } catch {
        this.noticesError = true;
        this.renderNotices();
      }
    },

    renderNotices() {
      const el = $('noticesList');
      const cnt = $('noticeCountPill');
      cnt.textContent = String(this.notices.length);
      const isAuthor = !!(window.SRITTools.me && window.SRITTools.me.isAuthor);

      if (this.noticesError) {
        el.innerHTML = '<div class="field-hint" role="alert">Could not load official notices. <button type="button" class="btn btn-secondary btn-sm" onclick="AssistantApp.loadNotices()">Try Again</button></div>';
        return;
      }
      if (!this.notices.length) {
        el.innerHTML = '<div class="field-hint">No official notices published yet.</div>';
        return;
      }

      el.innerHTML = this.notices.map((n, idx) => `
        <article class="notice-card">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <span class="pill pill-accent">Official · ${esc(n.category)}</span>
            <span class="mono" style="font-size:0.72rem;color:var(--ink-muted);">${esc(n.noticeDate)}</span>
          </div>
          <div style="font-weight:800;color:var(--ink);">${esc(n.title)}</div>
          <div style="color:var(--ink-secondary);line-height:1.45;">${esc(n.body)}</div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-top:2px;">
            <span style="font-size:0.72rem;color:var(--ink-muted);">Source: ${esc(n.officialSource)}</span>
            ${isAuthor ? `<button type="button" class="btn btn-danger-soft btn-sm" data-delete-notice="${idx}">Remove</button>` : ''}
          </div>
        </article>`).join('');
      el.querySelectorAll('[data-delete-notice]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const notice = this.notices[Number(btn.getAttribute('data-delete-notice'))];
          if (notice) this.deleteNotice(notice.id);
        });
      });
    },

    async saveNotice(ev) {
      ev.preventDefault();
      try {
        await requestJson('/api/tools/assistant/admin/notices', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: $('nTitle').value.trim(),
            category: $('nCategory').value.trim() || 'General',
            noticeDate: $('nDate').value.trim(),
            officialSource: $('nSource').value.trim(),
            body: $('nBody').value.trim(),
            isActive: true,
          }),
        });
        $('nTitle').value = '';
        $('nBody').value = '';
        await this.loadNotices();
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    async deleteNotice(id) {
      if (!confirm('Remove this official notice?')) return;
      try {
        await requestJson(`/api/tools/assistant/admin/notices/${encodeURIComponent(id)}`, { method: 'DELETE' });
        await this.loadNotices();
      } catch (err) {
        this.showAlert(err.message || 'Could not remove notice.');
      }
    },
  };

  document.addEventListener('DOMContentLoaded', () => window.AssistantApp.init());
})();
