const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const state = {
  leads: [],
  selectedId: null,
  detail: null,
  filter: "open",
  query: "",
  busy: false,
  provider: document.body.dataset.provider || "llm",
  providerReady: document.body.dataset.providerReady === "true",
};

const els = {
  list: $("#lead-list"),
  empty: $("#queue-empty"),
  queueCount: $("#queue-count"),
  detailEmpty: $("#detail-empty"),
  detail: $("#detail-content"),
  actions: $("#slip-actions"),
  search: $("#search"),
  stats: {
    open: $("#stat-open"),
    high: $("#stat-high"),
    review: $("#stat-review"),
    cleared: $("#stat-cleared"),
  },
  navOpen: $("#nav-open-count"),
  provider: $("#provider-status"),
  providerLabel: $("#provider-label"),
  providerState: $("#provider-state"),
  toast: $("#toast"),
  newModal: $("#new-lead-modal"),
  methodModal: $("#method-modal"),
  newForm: $("#new-lead-form"),
  newError: $("#new-lead-error"),
  analysisBlock: $("#analysis-block"),
  analysisEmpty: $("#analysis-empty"),
  analysisLoading: $("#analysis-loading"),
  analysisError: $("#analysis-error"),
  draftBlock: $("#draft-block"),
  draftError: $("#draft-error"),
  stamp: $("#stamp"),
};

const statusLabels = {
  new: "Needs analysis",
  analyzed: "Analysis ready",
  drafted: "Draft ready",
  approved: "Cleared",
  rejected: "Rejected",
  spam: "Spam",
};

const routeLabels = {
  enterprise: "Enterprise",
  smb: "SMB",
  support: "Support",
  spam: "Spam",
  review: "Review",
};

const sourceLabels = {
  web_form: "Web form",
  email: "Email",
  whatsapp: "WhatsApp",
  other: "Other",
};

const auditLabels = {
  received: "Lead received",
  analyzed: "Model analysis saved",
  draft_generated: "Draft generated",
  draft_edited: "Draft edited",
  decided_approved: "Approved and cleared",
  decided_rejected: "Rejected",
  decided_spam: "Marked spam",
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function titleCase(value) {
  return String(value || "").replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatAge(iso) {
  if (!iso) return "—";
  const ms = Math.max(0, Date.now() - new Date(iso).getTime());
  const minutes = Math.floor(ms / 60000);
  if (minutes < 1) return "now";
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h`;
  return `${Math.floor(hours / 24)}d`;
}

function formatDateTime(iso) {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

function formatTime(iso) {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(iso));
}

function errorText(error) {
  if (!error) return "Something went wrong.";
  const message = error.message || String(error);
  return message.length > 320 ? `${message.slice(0, 317)}...` : message;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "content-type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload?.detail;
    const message = typeof detail === "string" ? detail : detail ? JSON.stringify(detail) : response.statusText;
    throw new Error(message || `Request failed (${response.status})`);
  }
  return payload;
}

function showToast(message, isError = false) {
  els.toast.textContent = message;
  els.toast.classList.toggle("is-error", isError);
  els.toast.hidden = false;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => {
    els.toast.hidden = true;
  }, isError ? 6200 : 3600);
}

function setInlineError(element, message) {
  if (!message) {
    element.hidden = true;
    element.textContent = "";
    return;
  }
  element.textContent = message;
  element.hidden = false;
}

async function loadHealth() {
  try {
    const health = await api("/api/health");
    state.provider = health.provider || state.provider;
    state.providerReady = Boolean(health.configured);
    els.providerLabel.textContent = state.provider;
    els.providerState.textContent = state.providerReady ? "ready" : "not configured";
    els.provider.classList.toggle("is-off", !state.providerReady);
  } catch {
    els.providerLabel.textContent = state.provider;
    els.providerState.textContent = "offline";
    els.provider.classList.add("is-off");
  }
}

async function loadStats() {
  try {
    const stats = await api("/api/stats");
    els.stats.open.textContent = stats.open ?? "—";
    els.stats.high.textContent = stats.high ?? "—";
    els.stats.review.textContent = stats.review ?? "—";
    els.stats.cleared.textContent = stats.cleared_today ?? "—";
    els.navOpen.textContent = stats.open ?? "—";
  } catch {
    Object.values(els.stats).forEach((node) => {
      node.textContent = "—";
    });
  }
}

function renderLeadRow(lead) {
  const intent = lead.analysis?.intent || "unread";
  const priority = lead.priority || "low";
  const priorityLabel = lead.priority || "unranked";
  const route = lead.route || "unassigned";
  const final = ["approved", "rejected", "spam"].includes(lead.status);
  const summary = lead.analysis?.summary || lead.message;
  const owner = route === "unassigned" ? "—" : routeLabels[route] || route;
  return `
    <button class="lead-row${final ? " is-final" : ""}" type="button" role="option"
      aria-selected="${String(lead.id === state.selectedId)}" data-id="${escapeHtml(lead.id)}">
      <span class="lead-main">
        <span class="lead-company">${escapeHtml(lead.company || lead.name)}</span>
        <span class="lead-contact">${escapeHtml(lead.name)}${lead.company ? ` · ${escapeHtml(lead.email)}` : ""}</span>
        <span class="lead-summary">${escapeHtml(summary)}</span>
      </span>
      <span class="lead-signal">
        <span class="intent-tag">${escapeHtml(intent)}</span>
        <span class="priority"><span class="priority-dot ${escapeHtml(priority)}"></span>${escapeHtml(priorityLabel)}</span>
      </span>
      <span class="owner-chip ${escapeHtml(route)}">${escapeHtml(owner)}</span>
      <span class="lead-age">${formatAge(lead.created_at)}</span>
    </button>
  `;
}

function renderList() {
  els.list.innerHTML = state.leads.map(renderLeadRow).join("");
  els.empty.hidden = state.leads.length > 0;
  els.queueCount.textContent = `${state.leads.length} ${state.leads.length === 1 ? "lead" : "leads"}`;
}

async function loadLeads({ selectFirst = true } = {}) {
  const params = new URLSearchParams({ status: state.filter });
  if (state.query.trim()) params.set("q", state.query.trim());
  const payload = await api(`/api/leads?${params}`);
  state.leads = payload.leads || [];
  if (state.selectedId && !state.leads.some((lead) => lead.id === state.selectedId)) {
    state.selectedId = null;
  }
  if (!state.selectedId && selectFirst && state.leads.length) {
    state.selectedId = state.leads[0].id;
  }
  renderList();
  if (state.selectedId) {
    await loadDetail(state.selectedId);
  } else {
    state.detail = null;
    els.detail.hidden = true;
    els.actions.hidden = true;
    els.detailEmpty.hidden = false;
  }
}

function setText(selector, value) {
  const node = $(selector);
  if (node) node.textContent = value ?? "—";
}

function statusClass(lead) {
  if (lead.status === "approved") return "is-approved";
  if (lead.status === "rejected") return "is-rejected";
  if (lead.status === "spam") return "is-spam";
  if (lead.priority === "high") return "is-high";
  return "";
}

function renderEvidence(analysis) {
  const evidence = analysis?.evidence || [];
  return evidence
    .map(
      (item) => `
      <div class="evidence-item">
        <span class="evidence-field">${escapeHtml(item.field)}</span>
        <p class="evidence-quote">${escapeHtml(item.quote)}</p>
      </div>`
    )
    .join("");
}

function renderReasons(triage) {
  return (triage?.reasons || [])
    .map((reason) => `<li>${escapeHtml(reason)}</li>`)
    .join("");
}

function renderAudit(events) {
  const list = events || [];
  $("#audit-count").textContent = `${list.length} ${list.length === 1 ? "event" : "events"}`;
  $("#audit-list").innerHTML = list
    .map(
      (event) => `
      <li class="audit-item${event.type.startsWith("decided_") ? " is-key" : ""}">
        <span class="audit-dot" aria-hidden="true"></span>
        <span class="audit-label">${escapeHtml(auditLabels[event.type] || titleCase(event.type))}</span>
        <time class="audit-time" datetime="${escapeHtml(event.created_at)}">${formatTime(event.created_at)}</time>
      </li>`
    )
    .join("");
}

function renderDetail(lead) {
  state.detail = lead;
  els.detailEmpty.hidden = true;
  els.detail.hidden = false;
  els.actions.hidden = false;
  setInlineError(els.analysisError, "");
  setInlineError(els.draftError, "");
  els.analysisLoading.hidden = true;
  els.stamp.hidden = true;

  setText("#detail-meta", `${sourceLabels[lead.source] || lead.source} · ${formatDateTime(lead.created_at)}`);
  setText("#detail-company", lead.company || lead.name);
  setText("#detail-name", lead.name);
  setText("#detail-email", lead.email);
  setText("#detail-source", sourceLabels[lead.source] || lead.source);
  setText("#detail-message", lead.message);
  setText("#detail-created", formatDateTime(lead.created_at));
  $("#injection-note").hidden = !lead.injection_risk;

  const status = $("#detail-status");
  status.textContent = statusLabels[lead.status] || titleCase(lead.status);
  status.className = `slip-status ${statusClass(lead)}`;

  const hasAnalysis = Boolean(lead.analysis && lead.triage);
  els.analysisEmpty.hidden = hasAnalysis;
  els.draftBlock.hidden = !hasAnalysis;

  if (hasAnalysis) {
    const score = lead.triage.score;
    setText("#score-value", score);
    setText("#triage-intent", lead.analysis.intent);
    setText("#triage-budget", lead.analysis.budget_signal);
    setText("#triage-timeline", lead.analysis.timeline);
    setText("#triage-route", routeLabels[lead.route] || lead.route || "—");
    const scoreStamp = $(".score-stamp");
    scoreStamp.classList.toggle("is-high", score >= 70);
    scoreStamp.classList.toggle("is-low", score < 45);
    const fill = $("#score-fill");
    fill.style.width = `${Math.max(2, score)}%`;
    fill.classList.toggle("is-high", score >= 70);
    fill.classList.toggle("is-low", score < 45);
    $("#reasons").innerHTML = renderReasons(lead.triage);
    $("#evidence").innerHTML = renderEvidence(lead.analysis);
    setText(
      "#model-note",
      `Model: ${state.provider} · ${lead.analysis.evidence.length} quote${lead.analysis.evidence.length === 1 ? "" : "s"} verified against the message.`
    );
  } else {
    setText("#score-value", "—");
    setText("#triage-intent", "—");
    setText("#triage-budget", "—");
    setText("#triage-timeline", "—");
    setText("#triage-route", "—");
    $("#score-fill").style.width = "0";
    $("#reasons").innerHTML = "";
    $("#evidence").innerHTML = "";
    setText("#model-note", "Quotes are checked against the original message.");
  }

  const draft = lead.draft;
  $("#draft-subject").value = draft?.subject || "";
  $("#draft-body").value = draft?.body || "";
  const draftState = $("#draft-state");
  draftState.textContent = draft ? "Draft ready" : "Not drafted";
  draftState.classList.toggle("is-ready", Boolean(draft));
  $("#generate-draft-label").textContent = draft ? "Regenerate draft" : "Generate draft";

  const final = ["approved", "rejected", "spam"].includes(lead.status);
  const approve = $("#approve-button");
  approve.disabled = final || !draft;
  $("#reject-button").disabled = final;
  $("#spam-button").disabled = final;
  $("#analyze-button").disabled = final || state.busy;
  $("#generate-draft-button").disabled = final || !hasAnalysis || state.busy;
  $("#save-draft-button").disabled = final || !hasAnalysis;
  $("#draft-subject").disabled = final;
  $("#draft-body").disabled = final;

  if (final) {
    setText("#action-context", `Decision recorded: ${statusLabels[lead.status].toLowerCase()}. This lead is now read-only.`);
  } else if (!hasAnalysis) {
    setText("#action-context", "Read the message, then analyse. Reject or mark spam without a draft if it is not a real lead.");
  } else if (!draft) {
    setText("#action-context", "Generate a reply or write one, then approve. Nothing sends from this demo.");
  } else {
    setText("#action-context", "Check the evidence and edit the reply. Approve only when both are ready.");
  }

  renderAudit(lead.audit);
  renderList();
}

async function loadDetail(id) {
  const lead = await api(`/api/leads/${encodeURIComponent(id)}`);
  state.selectedId = id;
  renderDetail(lead);
}

async function selectLead(id) {
  if (!id) return;
  if (id === state.selectedId && state.detail) {
    renderList();
    return;
  }
  state.selectedId = id;
  renderList();
  try {
    await loadDetail(id);
    if (window.innerWidth <= 960) {
      els.detail.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (error) {
    showToast(errorText(error), true);
  }
}

function setBusy(busy) {
  state.busy = busy;
  els.detail.classList.toggle("is-busy", busy);
  els.actions.classList.toggle("is-busy", busy);
  els.detail.setAttribute("aria-busy", String(busy));
}

async function analyzeCurrent() {
  if (!state.selectedId || state.busy) return;
  if (!state.providerReady) {
    showToast("The model provider is not configured. Set GEMINI_API_KEY or use LLM_PROVIDER=ollama.", true);
    return;
  }
  setBusy(true);
  setInlineError(els.analysisError, "");
  els.analysisLoading.hidden = false;
  els.analysisEmpty.hidden = true;
  try {
    const lead = await api(`/api/leads/${encodeURIComponent(state.selectedId)}/analyze`, { method: "POST" });
    renderDetail({ ...lead, audit: lead.audit || state.detail?.audit || [] });
    await Promise.all([loadLeads({ selectFirst: false }), loadStats()]);
    showToast("Analysis saved. Check the quotes before drafting.");
  } catch (error) {
    setInlineError(els.analysisError, errorText(error));
    showToast(errorText(error), true);
  } finally {
    els.analysisLoading.hidden = true;
    setBusy(false);
  }
}

async function generateDraft() {
  if (!state.selectedId || state.busy) return;
  if (!state.providerReady) {
    showToast("The model provider is not configured.", true);
    return;
  }
  setBusy(true);
  setInlineError(els.draftError, "");
  const label = $("#generate-draft-label");
  const original = label.textContent;
  label.textContent = "Drafting…";
  try {
    const lead = await api(`/api/leads/${encodeURIComponent(state.selectedId)}/draft`, { method: "POST" });
    renderDetail({ ...lead, audit: lead.audit || state.detail?.audit || [] });
    await Promise.all([loadLeads({ selectFirst: false }), loadStats()]);
    showToast("Draft ready. Edit it before approving.");
  } catch (error) {
    setInlineError(els.draftError, errorText(error));
    showToast(errorText(error), true);
  } finally {
    label.textContent = original;
    setBusy(false);
  }
}

async function saveDraft() {
  if (!state.selectedId || state.busy) return;
  const subject = $("#draft-subject").value.trim();
  const body = $("#draft-body").value.trim();
  if (!subject || !body) {
    setInlineError(els.draftError, "Subject and body are both required.");
    return;
  }
  setBusy(true);
  setInlineError(els.draftError, "");
  try {
    const lead = await api(`/api/leads/${encodeURIComponent(state.selectedId)}/draft`, {
      method: "PATCH",
      body: JSON.stringify({ subject, body }),
    });
    renderDetail({ ...lead, audit: lead.audit || state.detail?.audit || [] });
    await loadLeads({ selectFirst: false });
    showToast("Draft saved.");
  } catch (error) {
    setInlineError(els.draftError, errorText(error));
    showToast(errorText(error), true);
  } finally {
    setBusy(false);
  }
}

function showStamp(lead) {
  els.stamp.hidden = false;
  $("#stamp-time").textContent = formatTime(lead.decided_at || new Date().toISOString());
  clearTimeout(showStamp.timer);
  showStamp.timer = setTimeout(() => {
    els.stamp.hidden = true;
  }, 2600);
}

async function decide(action) {
  if (!state.selectedId || state.busy) return;
  if (action === "approve" && !state.detail?.draft) {
    showToast("Generate or write a reply before approving.", true);
    return;
  }
  if (action !== "approve" && !window.confirm(action === "reject" ? "Reject this lead? This records a final decision." : "Mark this lead as spam? This records a final decision.")) {
    return;
  }
  setBusy(true);
  try {
    const lead = await api(`/api/leads/${encodeURIComponent(state.selectedId)}/decision`, {
      method: "POST",
      body: JSON.stringify({ action, note: null }),
    });
    state.leads = state.leads.filter((item) => item.id !== lead.id);
    renderDetail(lead);
    await loadStats();
    if (action === "approve") {
      showStamp(lead);
      showToast("Cleared. The approval is in the audit trail.");
      setTimeout(async () => {
        await loadLeads();
      }, 1000);
    } else {
      await loadLeads();
      showToast(action === "reject" ? "Lead rejected." : "Lead marked as spam.");
    }
  } catch (error) {
    showToast(errorText(error), true);
  } finally {
    setBusy(false);
  }
}

function openModal(modal, focusSelector) {
  modal.hidden = false;
  const focus = focusSelector ? $(focusSelector, modal) : null;
  if (focus) setTimeout(() => focus.focus(), 0);
}

function closeModal(modal) {
  modal.hidden = true;
}

async function submitNewLead(event) {
  event.preventDefault();
  setInlineError(els.newError, "");
  const data = Object.fromEntries(new FormData(els.newForm).entries());
  if (data.company === "") data.company = null;
  const submit = $('button[type="submit"]', els.newForm);
  submit.disabled = true;
  try {
    const lead = await api("/api/leads", { method: "POST", body: JSON.stringify(data) });
    els.newForm.reset();
    closeModal(els.newModal);
    state.filter = "open";
    $$(".segment").forEach((segment) => {
      const active = segment.dataset.filter === "open";
      segment.classList.toggle("is-active", active);
      segment.setAttribute("aria-selected", String(active));
    });
    state.selectedId = lead.id;
    await Promise.all([loadLeads({ selectFirst: false }), loadStats()]);
    showToast("Lead added to the queue.");
  } catch (error) {
    setInlineError(els.newError, errorText(error));
  } finally {
    submit.disabled = false;
  }
}

function moveSelection(direction) {
  if (!state.leads.length) return;
  const index = state.leads.findIndex((lead) => lead.id === state.selectedId);
  const next = index < 0 ? 0 : Math.min(state.leads.length - 1, Math.max(0, index + direction));
  selectLead(state.leads[next].id);
  const row = $(`.lead-row[data-id="${CSS.escape(state.leads[next].id)}"]`);
  row?.scrollIntoView({ block: "nearest" });
}

function bindEvents() {
  els.list.addEventListener("click", (event) => {
    const row = event.target.closest(".lead-row");
    if (row) selectLead(row.dataset.id);
  });

  $$(".segment").forEach((segment) => {
    segment.addEventListener("click", async () => {
      state.filter = segment.dataset.filter;
      state.selectedId = null;
      $$(".segment").forEach((item) => {
        const active = item === segment;
        item.classList.toggle("is-active", active);
        item.setAttribute("aria-selected", String(active));
      });
      try {
        await loadLeads();
      } catch (error) {
        showToast(errorText(error), true);
      }
    });
  });

  let searchTimer;
  els.search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(async () => {
      state.query = els.search.value;
      state.selectedId = null;
      try {
        await loadLeads();
      } catch (error) {
        showToast(errorText(error), true);
      }
    }, 220);
  });

  $("#analyze-button").addEventListener("click", analyzeCurrent);
  $("#generate-draft-button").addEventListener("click", generateDraft);
  $("#save-draft-button").addEventListener("click", saveDraft);
  $("#approve-button").addEventListener("click", () => decide("approve"));
  $("#reject-button").addEventListener("click", () => decide("reject"));
  $("#spam-button").addEventListener("click", () => decide("spam"));

  $("#new-lead-button").addEventListener("click", () => openModal(els.newModal, 'input[name="name"]'));
  $("#close-modal").addEventListener("click", () => closeModal(els.newModal));
  $("#cancel-modal").addEventListener("click", () => closeModal(els.newModal));
  els.newForm.addEventListener("submit", submitNewLead);

  $("#method-button").addEventListener("click", () => openModal(els.methodModal, "#close-method"));
  $("#close-method").addEventListener("click", () => closeModal(els.methodModal));

  [els.newModal, els.methodModal].forEach((modal) => {
    modal.addEventListener("click", (event) => {
      if (event.target === modal) closeModal(modal);
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (!els.newModal.hidden) closeModal(els.newModal);
      if (!els.methodModal.hidden) closeModal(els.methodModal);
      return;
    }
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
    if (typing || !els.newModal.hidden || !els.methodModal.hidden) return;
    if (event.key === "/") {
      event.preventDefault();
      els.search.focus();
      return;
    }
    if (event.key === "j") {
      event.preventDefault();
      moveSelection(1);
    }
    if (event.key === "k") {
      event.preventDefault();
      moveSelection(-1);
    }
    if (event.key === "a") {
      event.preventDefault();
      analyzeCurrent();
    }
  });
}

async function init() {
  bindEvents();
  await loadHealth();
  try {
    await Promise.all([loadStats(), loadLeads()]);
  } catch (error) {
    showToast(errorText(error), true);
  }
}

init();
