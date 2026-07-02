/* ══════════════════════════════════════════════
   CodeHawk AI — Dashboard App
   ══════════════════════════════════════════════ */

(function () {
  'use strict';

  // ── DOM References ─────────────────────────
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  const homeView         = $('#homeView');
  const reviewView       = $('#reviewView');
  const newReviewBtn     = $('#newReviewBtn');
  const refreshBtn       = $('#refreshBtn');
  const brandLink        = $('#brandLink');
  const modalOverlay     = $('#modalOverlay');
  const modalCloseBtn    = $('#modalCloseBtn');
  const modalCancelBtn   = $('#modalCancelBtn');
  const reviewForm       = $('#reviewForm');
  const prUrlInput       = $('#prUrlInput');
  const submitReviewBtn  = $('#submitReviewBtn');
  const backBtn          = $('#backBtn');
  const historyContainer = $('#historyContainer');
  const toastContainer   = $('#toastContainer');

  // Review view elements
  const prHeader         = $('#prHeader');
  const prTitle          = $('#prTitle');
  const prMeta           = $('#prMeta');
  const prLink           = $('#prLink');
  const verdictBadge     = $('#verdictBadge');
  const progressContainer= $('#progressContainer');
  const progressStatus   = $('#progressStatus');
  const progressPercent  = $('#progressPercent');
  const progressFill     = $('#progressFill');
  const liveLog          = $('#liveLog');
  const liveLogEntries   = $('#liveLogEntries');
  const reviewSummary    = $('#reviewSummary');
  const summaryFiles     = $('#summaryFiles');
  const summaryFindings  = $('#summaryFindings');
  const summarySkipped   = $('#summarySkipped');
  const findingsContainer= $('#findingsContainer');
  const reviewActions    = $('#reviewActions');
  const deleteReviewBtn  = $('#deleteReviewBtn');

  // Stats elements
  const statTotalReviews = $('#statTotalReviews');
  const statTotalFindings= $('#statTotalFindings');
  const statCritical     = $('#statCritical');
  const statApproval     = $('#statApproval');

  // ── State ──────────────────────────────────
  let currentEventSource = null;
  let currentReviewId    = null;

  // ── Init ───────────────────────────────────
  function init() {
    loadStats();
    loadHistory();
    bindEvents();
  }

  // ── Event Binding ──────────────────────────
  function bindEvents() {
    newReviewBtn.addEventListener('click', openModal);
    modalCloseBtn.addEventListener('click', closeModal);
    modalCancelBtn.addEventListener('click', closeModal);
    modalOverlay.addEventListener('click', (e) => {
      if (e.target === modalOverlay) closeModal();
    });

    reviewForm.addEventListener('submit', handleSubmitReview);
    backBtn.addEventListener('click', navigateHome);
    brandLink.addEventListener('click', (e) => { e.preventDefault(); navigateHome(); });
    refreshBtn.addEventListener('click', () => { loadStats(); loadHistory(); });
    deleteReviewBtn.addEventListener('click', handleDeleteReview);

    // Close modal on Escape
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && modalOverlay.classList.contains('active')) {
        closeModal();
      }
    });
  }

  // ── View Switching ─────────────────────────
  function showView(view) {
    homeView.classList.remove('active');
    reviewView.classList.remove('active');
    view.classList.add('active');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function navigateHome() {
    closeEventSource();
    showView(homeView);
    loadStats();
    loadHistory();
  }

  // ── Modal ──────────────────────────────────
  function openModal() {
    modalOverlay.classList.add('active');
    prUrlInput.value = '';
    prUrlInput.focus();
  }

  function closeModal() {
    modalOverlay.classList.remove('active');
  }

  // ── Toast Notifications ────────────────────
  function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast toast--${type}`;
    toast.textContent = message;
    toastContainer.appendChild(toast);

    setTimeout(() => {
      toast.classList.add('removing');
      toast.addEventListener('animationend', () => toast.remove());
    }, 4000);
  }

  // ── Relative Time ──────────────────────────
  function timeAgo(dateStr) {
    if (!dateStr) return '';
    const now = new Date();
    const date = new Date(dateStr);
    const seconds = Math.floor((now - date) / 1000);

    if (seconds < 0) return 'just now';

    const intervals = [
      { label: 'year',   seconds: 31536000 },
      { label: 'month',  seconds: 2592000 },
      { label: 'week',   seconds: 604800 },
      { label: 'day',    seconds: 86400 },
      { label: 'hour',   seconds: 3600 },
      { label: 'minute', seconds: 60 },
    ];

    for (const interval of intervals) {
      const count = Math.floor(seconds / interval.seconds);
      if (count >= 1) {
        return `${count} ${interval.label}${count > 1 ? 's' : ''} ago`;
      }
    }

    return 'just now';
  }

  // ── API Helpers ────────────────────────────
  async function apiGet(url) {
    const res = await fetch(url);
    if (!res.ok) {
      const errText = await res.text().catch(() => 'Unknown error');
      throw new Error(`API error ${res.status}: ${errText}`);
    }
    return res.json();
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const errText = await res.text().catch(() => 'Unknown error');
      throw new Error(`API error ${res.status}: ${errText}`);
    }
    return res.json();
  }

  async function apiDelete(url) {
    const res = await fetch(url, { method: 'DELETE' });
    if (!res.ok) {
      const errText = await res.text().catch(() => 'Unknown error');
      throw new Error(`API error ${res.status}: ${errText}`);
    }
    return res.json();
  }

  // ── Load Stats ─────────────────────────────
  async function loadStats() {
    try {
      const data = await apiGet('/api/stats');
      animateValue(statTotalReviews, data.total_reviews);
      animateValue(statTotalFindings, data.total_findings);
      animateValue(statCritical, data.critical_count);
      statApproval.textContent = `${data.approval_rate ?? 0}%`;
    } catch (err) {
      console.warn('Failed to load stats:', err);
      statTotalReviews.textContent = '0';
      statTotalFindings.textContent = '0';
      statCritical.textContent = '0';
      statApproval.textContent = '0%';
    }
  }

  function animateValue(el, target) {
    const start = parseInt(el.textContent) || 0;
    if (start === target) { el.textContent = target; return; }
    const duration = 600;
    const startTime = performance.now();

    function tick(now) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = Math.round(start + (target - start) * eased);
      if (progress < 1) requestAnimationFrame(tick);
    }

    requestAnimationFrame(tick);
  }

  // ── Load History ───────────────────────────
  async function loadHistory() {
    // Show skeleton
    historyContainer.innerHTML = `
      <div class="skeleton skeleton-row"></div>
      <div class="skeleton skeleton-row"></div>
      <div class="skeleton skeleton-row"></div>
    `;

    try {
      const data = await apiGet('/api/reviews');
      renderHistory(data.reviews || []);
    } catch (err) {
      console.warn('Failed to load reviews:', err);
      renderHistory([]);
    }
  }

  function renderHistory(reviews) {
    if (!reviews.length) {
      historyContainer.innerHTML = `
        <div class="empty-state">
          <div class="empty-state__icon">🦅</div>
          <h3 class="empty-state__title">No reviews yet</h3>
          <p class="empty-state__desc">Click "New Review" to analyze your first pull request with CodeHawk AI.</p>
        </div>
      `;
      return;
    }

    const list = document.createElement('div');
    list.className = 'history-list';

    reviews.forEach((review, i) => {
      const item = document.createElement('div');
      item.className = 'history-item';
      item.style.animationDelay = `${i * 0.06}s`;
      item.addEventListener('click', () => loadReviewDetail(review.id));

      const verdictClass = review.verdict
        ? `verdict-badge--${review.verdict}`
        : 'verdict-badge--pending';

      const verdictLabel = review.verdict
        ? review.verdict.replace('_', ' ')
        : review.status || 'pending';

      item.innerHTML = `
        <div class="history-item__repo">
          ${escapeHtml(review.owner || '')}/${escapeHtml(review.repo || '')}#${review.pr_number || '?'}
          <div class="history-item__title">${escapeHtml(review.pr_title || 'Untitled PR')}</div>
        </div>
        <div class="history-item__meta">
          <span class="verdict-badge ${verdictClass}">${escapeHtml(verdictLabel)}</span>
          <span class="history-item__count">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M12 9v2m0 4h.01M5.07 19h13.86c1.54 0 2.5-1.67 1.73-3L13.73 4.99c-.77-1.33-2.69-1.33-3.46 0L3.34 16c-.77 1.33.19 3 1.73 3z" stroke="currentColor" stroke-width="1.5"/></svg>
            ${review.findings_count ?? 0}
          </span>
          <span class="history-item__time">${timeAgo(review.created_at)}</span>
        </div>
      `;

      list.appendChild(item);
    });

    historyContainer.innerHTML = '';
    historyContainer.appendChild(list);
  }

  // ── Submit New Review ──────────────────────
  async function handleSubmitReview(e) {
    e.preventDefault();
    const url = prUrlInput.value.trim();
    const selectedModel = modelSelect ? modelSelect.value : 'llama3.2';
    if (!url) return;

    // Validate URL pattern
    const ghPattern = /^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d+/i;
    if (!ghPattern.test(url)) {
      showToast('Please enter a valid GitHub PR URL', 'error');
      prUrlInput.focus();
      return;
    }

    submitReviewBtn.disabled = true;
    submitReviewBtn.innerHTML = '<span class="spinner"></span> Starting…';

    try {
      const data = await apiPost('/api/review', { pr_url: url, model: selectedModel });
      closeModal();
      startLiveReview(data.review_id, url);
    } catch (err) {
      showToast(`Failed to start review: ${err.message}`, 'error');
    } finally {
      submitReviewBtn.disabled = false;
      submitReviewBtn.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M5 12h14M12 5l7 7-7 7" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Start Review
      `;
    }
  }

  // ── Live Review (SSE) ──────────────────────
  function startLiveReview(reviewId, prUrl) {
    currentReviewId = reviewId;

    // Reset review view
    prTitle.textContent = 'Reviewing…';
    prMeta.textContent = prUrl;
    prLink.href = prUrl;
    verdictBadge.style.display = 'none';
    progressContainer.style.display = '';
    progressFill.style.width = '0%';
    progressPercent.textContent = '0%';
    progressStatus.textContent = 'Initializing…';
    liveLog.style.display = 'block';
    liveLogEntries.innerHTML = '';
    reviewSummary.style.display = 'none';
    findingsContainer.innerHTML = '';
    reviewActions.style.display = 'none';

    showView(reviewView);
    connectSSE(reviewId);
  }

  function connectSSE(reviewId) {
    closeEventSource();

    const es = new EventSource(`/api/review/${reviewId}/stream`);
    currentEventSource = es;

    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        handleSSEEvent(data, reviewId);
      } catch (err) {
        console.error('Failed to parse SSE data:', err);
      }
    };

    es.onerror = () => {
      console.warn('SSE connection error, closing.');
      closeEventSource();
      // Try loading the final state
      setTimeout(() => loadReviewDetail(reviewId), 1500);
    };
  }

  function handleSSEEvent(data, reviewId) {
    switch (data.type) {
      case 'status':
        progressStatus.textContent = data.message || '';
        updateProgress(data.progress);
        addLogEntry(data.message);
        break;

      case 'file_start':
        progressStatus.textContent = `Reviewing ${data.file} (${data.index}/${data.total})…`;
        updateProgress(data.progress);
        addLogEntry(`Reviewing ${data.file}…`);
        break;

      case 'file_done':
        updateProgress(data.progress);
        addLogEntry(`✓ ${data.file} — ${data.findings_count} finding${data.findings_count !== 1 ? 's' : ''}`, 'done');
        break;

      case 'complete':
        updateProgress(100);
        progressStatus.textContent = 'Review complete!';
        addLogEntry('Review complete!', 'done');
        closeEventSource();
        showToast('Review completed successfully!', 'success');
        // Load full detail after short delay
        setTimeout(() => loadReviewDetail(data.review_id || reviewId), 800);
        break;

      case 'error':
        progressStatus.textContent = 'Error occurred';
        addLogEntry(data.message || 'Unknown error', 'error');
        closeEventSource();
        showToast(data.message || 'Review failed', 'error');
        break;

      default:
        console.log('Unknown SSE event type:', data.type);
    }
  }

  function updateProgress(value) {
    const clamped = Math.min(100, Math.max(0, value || 0));
    progressFill.style.width = `${clamped}%`;
    progressPercent.textContent = `${Math.round(clamped)}%`;
  }

  function addLogEntry(text, type = '') {
    const entry = document.createElement('div');
    entry.className = `live-log__entry${type ? ` live-log__entry--${type}` : ''}`;
    entry.textContent = text;
    liveLogEntries.appendChild(entry);
    liveLog.scrollTop = liveLog.scrollHeight;
  }

  function closeEventSource() {
    if (currentEventSource) {
      currentEventSource.close();
      currentEventSource = null;
    }
  }

  // ── Load Review Detail ─────────────────────
  async function loadReviewDetail(reviewId) {
    currentReviewId = reviewId;
    showView(reviewView);

    // Show loading state
    prTitle.textContent = 'Loading review…';
    prMeta.textContent = '';
    verdictBadge.style.display = 'none';
    progressContainer.style.display = 'none';
    liveLog.style.display = 'none';
    reviewSummary.style.display = 'none';
    findingsContainer.innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';
    reviewActions.style.display = 'none';

    try {
      const data = await apiGet(`/api/reviews/${reviewId}`);
      renderReviewDetail(data);
    } catch (err) {
      showToast(`Failed to load review: ${err.message}`, 'error');
      prTitle.textContent = 'Failed to load review';
      findingsContainer.innerHTML = '';
    }
  }

  function renderReviewDetail(review) {
    // PR Header
    prTitle.textContent = review.pr_title || `PR #${review.pr_number || '?'}`;
    prMeta.textContent = `${review.owner || ''}/${review.repo || ''} #${review.pr_number || ''}`;
    prLink.href = review.pr_url || '#';

    // Verdict badge
    if (review.verdict) {
      verdictBadge.textContent = review.verdict.replace('_', ' ');
      verdictBadge.className = `verdict-badge verdict-badge--${review.verdict}`;
      verdictBadge.style.display = '';
    } else {
      verdictBadge.style.display = 'none';
    }

    // Progress bar hidden for completed
    progressContainer.style.display = 'none';
    liveLog.style.display = 'none';

    // Executive Summary & Risk Level
    const executiveSummaryText = $('#executiveSummaryText');
    const riskLevelBadge = $('#riskLevelBadge');
    if (executiveSummaryText) {
      executiveSummaryText.textContent = review.summary_text || '• Audit complete. See inline findings below.';
    }
    if (riskLevelBadge) {
      const risk = review.risk_level || 'LOW';
      riskLevelBadge.textContent = risk;
      riskLevelBadge.className = `verdict-badge verdict-badge--${risk === 'HIGH' ? 'REQUEST_CHANGES' : risk === 'MEDIUM' ? 'COMMENT' : 'APPROVE'}`;
    }

    // Summary stats
    summaryFiles.textContent = review.files_reviewed ?? 0;
    summaryFindings.textContent = review.findings_count ?? 0;
    summarySkipped.textContent = review.files_skipped ?? 0;
    const summaryHealthScore = $('#summaryHealthScore');
    if (summaryHealthScore) {
      summaryHealthScore.textContent = `${review.health_score ?? 100}/100`;
    }
    reviewSummary.style.display = '';

    // Export buttons
    const exportMarkdownBtn = $('#exportMarkdownBtn');
    const exportPdfBtn = $('#exportPdfBtn');
    if (exportMarkdownBtn) {
      exportMarkdownBtn.href = `/api/reviews/${review.id}/export/markdown`;
    }
    if (exportPdfBtn) {
      exportPdfBtn.href = `/api/reviews/${review.id}/export/pdf?print=1`;
    }

    // Findings
    renderFindings(review.findings || []);

    // Show actions
    reviewActions.style.display = '';
  }

  // ── Render Findings ────────────────────────
  function renderFindings(findings) {
    findingsContainer.innerHTML = '';

    if (!findings.length) {
      findingsContainer.innerHTML = `
        <div class="empty-state" style="padding: 40px 20px;">
          <div class="empty-state__icon">✨</div>
          <h3 class="empty-state__title">No issues found</h3>
          <p class="empty-state__desc">CodeHawk AI didn't find any issues in this pull request. Nice work!</p>
        </div>
      `;
      return;
    }

    // Group by file
    const groups = {};
    findings.forEach((f) => {
      const key = f.file_path || 'unknown';
      if (!groups[key]) groups[key] = [];
      groups[key].push(f);
    });

    let groupIndex = 0;
    for (const [filePath, items] of Object.entries(groups)) {
      const group = document.createElement('div');
      group.className = 'file-group';
      group.style.animationDelay = `${groupIndex * 0.1}s`;

      group.innerHTML = `
        <div class="file-group__header">
          <span class="file-group__icon">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M14 2v6h6M16 13H8M16 17H8M10 9H8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </span>
          <span class="file-group__name">${escapeHtml(filePath)}</span>
          <span class="file-group__count">${items.length} finding${items.length !== 1 ? 's' : ''}</span>
        </div>
      `;

      items.forEach((finding) => {
        group.appendChild(createFindingCard(finding));
      });

      findingsContainer.appendChild(group);
      groupIndex++;
    }
  }

  function createFindingCard(finding) {
    const card = document.createElement('div');
    card.className = 'finding-card open';

    const severity = finding.severity || 'nit';
    const category = finding.category || '';
    const line = finding.line != null ? `L${finding.line}` : '';
    const message = finding.message || '';
    const suggestion = finding.suggestion || '';

    card.innerHTML = `
      <div class="finding-card__header">
        <span class="severity-badge severity-badge--${escapeHtml(severity)}">${escapeHtml(severity)}</span>
        ${category ? `<span class="category-tag">${escapeHtml(category)}</span>` : ''}
        ${line ? `<span class="finding-card__line">${escapeHtml(line)}</span>` : ''}
        <span class="finding-card__message">${escapeHtml(message)}</span>
        <span class="finding-card__chevron">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M6 9l6 6 6-6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </span>
      </div>
      <div class="finding-card__body" style="padding-top: 8px;">
        ${suggestion ? `
          <div class="finding-card__suggestion">
            <strong>Suggested Code Fix:</strong>
            <pre style="background: rgba(0,0,0,0.4); padding: 8px; border-radius: 6px; margin: 8px 0; font-family: monospace;">${escapeHtml(suggestion)}</pre>
            <button class="btn btn-primary btn-sm apply-fix-btn" style="margin-top: 4px;">
              ⚡ Commit AI Fix to GitHub
            </button>
          </div>
        ` : ''}
        
        <!-- Interactive AI Chat Box -->
        <div class="ai-chat-box" style="margin-top: 12px; border-top: 1px solid rgba(255,255,255,0.06); padding-top: 10px;">
          <div class="ai-chat-response" style="font-size: 0.85rem; color: #38bdf8; margin-bottom: 6px; display: none;"></div>
          <div style="display: flex; gap: 8px;">
            <input type="text" class="input chat-input" placeholder="💬 Ask CodeHawk AI about this finding…" style="font-size: 0.85rem; padding: 6px 12px; height: 34px;" />
            <button class="btn btn-ghost btn-sm send-chat-btn" style="height: 34px; min-width: 60px;">Ask</button>
          </div>
        </div>
      </div>
    `;

    // Handlers
    const header = card.querySelector('.finding-card__header');
    const applyBtn = card.querySelector('.apply-fix-btn');
    const chatInput = card.querySelector('.chat-input');
    const sendChatBtn = card.querySelector('.send-chat-btn');
    const chatResponse = card.querySelector('.ai-chat-response');

    header.addEventListener('click', () => {
      card.classList.toggle('open');
    });

    if (applyBtn) {
      applyBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        applyBtn.disabled = true;
        applyBtn.innerHTML = '<span class="spinner"></span> Committing Fix…';

        try {
          await apiPost(`/api/reviews/${currentReviewId}/apply-fix`, {
            file_path: finding.file_path,
            suggestion: finding.suggestion,
          });
          showToast('✓ AI Code Fix committed directly to GitHub!', 'success');
          applyBtn.textContent = '✓ Fix Committed!';
          applyBtn.classList.remove('btn-primary');
          applyBtn.classList.add('btn-ghost');
        } catch (err) {
          showToast(`Failed to commit fix: ${err.message}`, 'error');
          applyBtn.disabled = false;
          applyBtn.innerHTML = '⚡ Commit AI Fix to GitHub';
        }
      });
    }

    if (sendChatBtn && chatInput) {
      sendChatBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const msg = chatInput.value.trim();
        if (!msg) return;

        sendChatBtn.disabled = true;
        sendChatBtn.textContent = '…';

        try {
          const data = await apiPost(`/api/reviews/${currentReviewId}/chat`, {
            message: msg,
            file_path: finding.file_path,
            line: finding.line,
          });
          chatResponse.innerHTML = `<strong>🦅 CodeHawk AI:</strong> ${escapeHtml(data.reply || '')}`;
          chatResponse.style.display = 'block';
          chatInput.value = '';
        } catch (err) {
          showToast(`Chat failed: ${err.message}`, 'error');
        } finally {
          sendChatBtn.disabled = false;
          sendChatBtn.textContent = 'Ask';
        }
      });
    }

    return card;
  }

  // ── Delete Review ──────────────────────────
  async function handleDeleteReview() {
    if (!currentReviewId) return;
    if (!confirm('Are you sure you want to delete this review?')) return;

    deleteReviewBtn.disabled = true;
    deleteReviewBtn.innerHTML = '<span class="spinner"></span> Deleting…';

    try {
      await apiDelete(`/api/reviews/${currentReviewId}`);
      showToast('Review deleted', 'success');
      navigateHome();
    } catch (err) {
      showToast(`Failed to delete: ${err.message}`, 'error');
    } finally {
      deleteReviewBtn.disabled = false;
      deleteReviewBtn.innerHTML = `
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Delete Review
      `;
    }
  }

  // ── Utility ────────────────────────────────
  function escapeHtml(str) {
    if (typeof str !== 'string') return String(str ?? '');
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  // ── Boot ───────────────────────────────────
  document.addEventListener('DOMContentLoaded', init);
})();
