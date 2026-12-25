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

  window.AssistantApp = {
    messages: [],
    notices: [],
    abortController: null,
    isSending: false,

    init() {
      window.SRITTools.onIdentityChange = (me) => {
        const panel = document.getElementById('authorNoticePanel');
        if (panel) panel.classList.toggle('hidden', !(me && me.isAuthor));
        this.renderNotices();
      };
      window.SRITTools.mountHeader('assistant');
      this.loadHistory();
      this.loadNotices();
    },

    showAlert(msg) {
      const box = document.getElementById('assistantAlertBox');
      if (!msg) {
        box.classList.add('hidden');
        return;
      }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    useStarter(text) {
      const inp = document.getElementById('chatInput');
      inp.value = text;
      inp.focus();
    },

    onKeyDown(ev) {
      if (ev.key === 'Enter' && (!ev.shiftKey || ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        this.sendMessage(ev);
      }
    },

    copyText(text, btn) {
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(text).then(() => {
        if (!btn) return;
        const orig = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = orig; }, 1400);
      }).catch(() => {});
    },

    copyEl(id, btn) {
      const el = document.getElementById(id);
      if (el) this.copyText(el.textContent || '', btn);
    },

    copyMessage(idx, btn) {
      const m = this.messages[idx];
      if (m && m.content) this.copyText(m.content, btn);
    },

    async loadHistory() {
      try {
        const res = await fetch('/api/tools/assistant/history', {
          credentials: 'same-origin',
          cache: 'no-store',
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not load chat history.');
        this.messages = data.messages || [];
        const pill = document.getElementById('assistantAiStatusPill');
        if (data.ai && data.ai.configured) {
          pill.textContent = `AI Ready (${data.ai.provider})`;
          pill.className = 'pill pill-safe';
        } else {
          pill.textContent = 'Verified Notices Only (AI Key Not Set)';
          pill.className = 'pill pill-warn';
        }
        this.renderMessages();
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    renderMessages() {
      const box = document.getElementById('chatMessages');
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
          return `<div class="chat-msg user">${esc(m.content)}</div>`;
        }
        const sources = Array.isArray(m.sources) ? m.sources : [];
        const srcHtml = sources.length
          ? `<div class="chat-sources">${sources.map((s) => `<span class="pill pill-accent">Source: ${esc(s.title || s.officialSource || 'SRIT Notice')} (${esc(s.noticeDate || '')})</span>`).join('')}</div>`
          : '';
        return (
          `<div class="chat-msg assistant rich-md">` +
            renderMarkdown(m.content) +
            srcHtml +
            `<div class="chat-msg-actions"><button type="button" class="chat-copy-btn" onclick="AssistantApp.copyMessage(${idx}, this)">Copy answer</button></div>` +
          `</div>`
        );
      }).join('');
      box.scrollTop = box.scrollHeight;
    },

    setSending(sending) {
      this.isSending = sending;
      document.getElementById('sendChatBtn').disabled = sending;
      document.getElementById('sendChatBtn').textContent = sending ? 'Thinking...' : 'Send Question';
      document.getElementById('stopChatBtn').classList.toggle('hidden', !sending);
    },

    stopRequest() {
      if (this.abortController) {
        this.abortController.abort();
        this.abortController = null;
      }
      this.setSending(false);
    },

    async sendMessage(ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      if (this.isSending) return;
      const inp = document.getElementById('chatInput');
      const text = inp.value.trim();
      if (!text) return;

      this.showAlert('');
      this.messages.push({ role: 'user', content: text, sources: [] });
      this.renderMessages();
      inp.value = '';

      this.abortController = new AbortController();
      this.setSending(true);
      try {
        const res = await fetch('/api/tools/assistant/chat', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ conversationId: 'default', message: text }),
          signal: this.abortController.signal,
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          const msg = (data.detail && data.detail.message) || data.detail || 'Assistant request failed.';
          throw new Error(msg);
        }
        this.messages.push({
          role: 'assistant',
          content: data.reply || '',
          sources: data.sources || [],
        });
        this.renderMessages();
      } catch (err) {
        if (err.name === 'AbortError') {
          this.messages.push({ role: 'assistant', content: '[Generation stopped by user]', sources: [] });
          this.renderMessages();
        } else {
          this.showAlert(err.message);
          this.messages.pop();
          this.renderMessages();
          inp.value = text;
        }
      } finally {
        this.abortController = null;
        this.setSending(false);
      }
    },

    async clearChat() {
      if (!confirm('Clear your private chat history?')) return;
      try {
        await fetch('/api/tools/assistant/history?conversationId=default', {
          method: 'DELETE',
          credentials: 'same-origin',
        });
        this.messages = [];
        this.renderMessages();
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    async loadNotices() {
      try {
        const res = await fetch('/api/tools/assistant/notices', {
          credentials: 'same-origin',
          cache: 'no-store',
        });
        const data = await res.json().catch(() => ({}));
        this.notices = data.notices || [];
        this.renderNotices();
      } catch (err) {}
    },

    renderNotices() {
      const el = document.getElementById('noticesList');
      const cnt = document.getElementById('noticeCountPill');
      cnt.textContent = String(this.notices.length);
      const isAuthor = !!(window.SRITTools.me && window.SRITTools.me.isAuthor);

      if (!this.notices.length) {
        el.innerHTML = '<div class="field-hint">No official notices published yet.</div>';
        return;
      }

      el.innerHTML = this.notices.map((n) => `
        <article class="notice-card">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <span class="pill pill-accent">${esc(n.category)}</span>
            <span class="mono" style="font-size:0.72rem;color:var(--ink-muted);">${esc(n.noticeDate)}</span>
          </div>
          <div style="font-weight:800;color:var(--ink);">${esc(n.title)}</div>
          <div style="color:var(--ink-secondary);line-height:1.45;">${esc(n.body)}</div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-top:2px;">
            <span style="font-size:0.72rem;color:var(--ink-muted);">Source: ${esc(n.officialSource)}</span>
            ${isAuthor ? `<button type="button" class="btn btn-danger-soft btn-sm" onclick="AssistantApp.deleteNotice('${esc(n.id)}')">Remove</button>` : ''}
          </div>
        </article>`).join('');
    },

    async saveNotice(ev) {
      ev.preventDefault();
      try {
        const res = await fetch('/api/tools/assistant/admin/notices', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: document.getElementById('nTitle').value.trim(),
            category: document.getElementById('nCategory').value.trim() || 'General',
            noticeDate: document.getElementById('nDate').value.trim(),
            officialSource: document.getElementById('nSource').value.trim(),
            body: document.getElementById('nBody').value.trim(),
            isActive: true,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not publish notice.');
        document.getElementById('nTitle').value = '';
        document.getElementById('nBody').value = '';
        await this.loadNotices();
      } catch (err) {
        this.showAlert(err.message);
      }
    },

    async deleteNotice(id) {
      if (!confirm('Remove this official notice?')) return;
      try {
        const res = await fetch(`/api/tools/assistant/admin/notices/${encodeURIComponent(id)}`, {
          method: 'DELETE',
          credentials: 'same-origin',
        });
        if (!res.ok) throw new Error('Could not remove notice.');
        await this.loadNotices();
      } catch (err) {
        this.showAlert(err.message);
      }
    },
  };

  document.addEventListener('DOMContentLoaded', () => window.AssistantApp.init());
})();
