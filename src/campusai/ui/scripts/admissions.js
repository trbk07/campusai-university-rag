const byId = (id) => document.getElementById(id);
const [form, question, year, send, stop, welcome, conversation, chat, sidebar, menu, backdrop, status, startupSplash, startupStatus, startupRetry] =
  ["composer", "question", "year", "send", "stop", "welcome", "conversation", "chat", "sidebar", "menu", "backdrop", "service-status", "startup-splash", "startup-status", "startup-retry"].map(byId);
// Static builds set an exact HTTPS API origin; local serving keeps same-origin.
const apiOrigin = document.documentElement.dataset.apiOrigin || "";
const apiUrl = (path) => apiOrigin + path;
const main = document.querySelector("main");
const mobile = window.matchMedia("(max-width: 899px)");
const STORAGE_KEY = "campusai_uet_session_v1";
const SESSIONS_STORAGE_KEY = "campusai_uet_sessions_v2";
const MAX_SAVED_SESSIONS = 50;

const REQUEST_STATES = Object.freeze({
  IDLE: "idle",
  LOADING: "loading",
  RETRYING: "retrying",
  SUCCESS: "success",
  ERROR: "error",
  ABORTED: "aborted",
});
const MAX_MANUAL_RETRIES = 3;

let activeRequest = null;
let requestState = REQUEST_STATES.IDLE;
let requestSeq = 0;
let sessionEpoch = 0;
let userHistory = [];
let turnLog = [];
let savedYear = "";
let activeSessionId = "";
let savedSessions = [];
let lastTurnMeta = null;
let composing = false;
let stagingToken = "";

const makeSessionId = () => "chat_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 7);

function deriveSessionTitle(turns) {
  const first = Array.isArray(turns) ? turns.find((item) => item && typeof item.question === "string" && item.question.trim()) : null;
  if (!first) return "Cuộc trò chuyện mới";
  const clean = first.question.replace(/\s+/g, " ").trim();
  return clean.length > 44 ? clean.slice(0, 44).trimEnd() + "…" : clean;
}

const MAX_QUERY_JSON_BYTES = 14000;

function assistantHistoryText(result) {
  const limit = result.policy_reason === "career_advisory" ? 1200 : 600;
  return result.answer.trim().slice(0, limit);
}

function buildCompactLastTurnMeta(result) {
  if (!result || result.status !== "answered") return null;
  const rawCits = Array.isArray(result.citations) ? result.citations.slice(0, 6) : [];
  const citations = rawCits.map((c) => {
    const out = {};
    if (c?.title) out.title = String(c.title).slice(0, 180);
    if (c?.url) out.url = String(c.url).slice(0, 320);
    if (c?.attachment_url) out.attachment_url = String(c.attachment_url).slice(0, 320);
    if (Number.isInteger(c?.page)) out.page = c.page;
    if (c?.section_id) out.section_id = String(c.section_id).slice(0, 80);
    if (Number.isInteger(c?.admission_year)) out.admission_year = c.admission_year;
    if (c?.status) out.status = String(c.status).slice(0, 40);
    if (c?.excerpt) out.excerpt = String(c.excerpt).slice(0, 180);
    return out;
  });
  return {
    year: result.year ?? null,
    effective_years: Array.isArray(result.effective_years) ? result.effective_years : null,
    year_status: result.year_status || null,
    topic: result.topic || null,
    citations,
  };
}

function buildBoundedQueryBody({question: qText, history, admissionYear, lastTurnMeta: meta}) {
  const hist = Array.isArray(history) ? [...history] : [];
  let compactMeta = meta && typeof meta === "object"
    ? {
        ...meta,
        citations: Array.isArray(meta.citations)
          ? meta.citations.slice(0, 6).map((c) => {
              const out = {...c};
              if (out.fragments) delete out.fragments;
              if (out.excerpts) delete out.excerpts;
              if (out.excerpt) out.excerpt = String(out.excerpt).slice(0, 180);
              return out;
            })
          : [],
      }
    : null;
  const enc = typeof TextEncoder === "function" ? new TextEncoder() : null;
  const byteLen = (s) => (enc ? enc.encode(s).length : s.length * 2);
  const serialize = () => JSON.stringify({
    question: qText,
    history: hist,
    ...(admissionYear ? {admission_year: Number(admissionYear)} : {}),
    ...(compactMeta ? {last_turn_meta: compactMeta} : {}),
  });
  let serialized = serialize();
  while (hist.length > 0 && byteLen(serialized) > MAX_QUERY_JSON_BYTES) {
    hist.shift();
    serialized = serialize();
  }
  if (compactMeta && byteLen(serialized) > MAX_QUERY_JSON_BYTES) {
    compactMeta = {
      ...compactMeta,
      citations: (compactMeta.citations || []).map(({excerpt: _drop, ...rest}) => rest),
    };
    serialized = serialize();
  }
  if (compactMeta && byteLen(serialized) > MAX_QUERY_JSON_BYTES) {
    compactMeta = null;
    serialized = serialize();
  }
  return serialized;
}

function extractLastTurnMeta(turns) {
  if (!Array.isArray(turns)) return null;
  for (let i = turns.length - 1; i >= 0; i -= 1) {
    const entry = turns[i];
    if (entry?.kind === "success" && entry.result && entry.result.status === "answered") {
      return buildCompactLastTurnMeta(entry.result);
    }
  }
  return null;
}

function writeSessionsPayload() {
  const payload = JSON.stringify({
    activeSessionId,
    sessions: savedSessions.slice(0, MAX_SAVED_SESSIONS),
  });
  try {
    localStorage.setItem(SESSIONS_STORAGE_KEY, payload);
  } catch {
    try {
      savedSessions = savedSessions.slice(0, 5);
      localStorage.setItem(SESSIONS_STORAGE_KEY, JSON.stringify({activeSessionId, sessions: savedSessions}));
    } catch {
      // Ignore private-browsing or quota limits gracefully.
    }
  }
}

function apiHeaders(extra = {}) {
  return stagingToken ? {...extra, "X-Staging-Token": stagingToken} : {...extra};
}

function setRequestState(nextState, controller = activeRequest) {
  requestState = Object.values(REQUEST_STATES).includes(nextState) ? nextState : REQUEST_STATES.IDLE;
  activeRequest = (requestState === REQUEST_STATES.LOADING || requestState === REQUEST_STATES.RETRYING)
    ? controller
    : null;
  if (form) form.dataset.requestState = requestState;
  if (document.body) document.body.dataset.requestState = requestState;
  if (stop) stop.hidden = activeRequest === null;
  updateComposerState();
}

function updateComposerState() {
  const busy = activeRequest !== null || requestState === REQUEST_STATES.LOADING || requestState === REQUEST_STATES.RETRYING;
  send.dataset.pending = busy ? "true" : "false";
  send.dataset.requestState = requestState;
  send.dataset.empty = question.value.trim() ? "false" : "true";
  send.disabled = busy;
}

function saveSessionState() {
  const yearSnapshot = year.value || savedYear || "";
  if (!activeSessionId) activeSessionId = makeSessionId();
  if (turnLog.length > 0) {
    const record = {
      id: activeSessionId,
      title: deriveSessionTitle(turnLog),
      updatedAt: Date.now(),
      year: yearSnapshot,
      userHistory: userHistory.slice(-8),
      turns: turnLog,
      lastTurnMeta,
    };
    const idx = savedSessions.findIndex((item) => item && item.id === activeSessionId);
    if (idx >= 0) savedSessions[idx] = record;
    else savedSessions.unshift(record);
    savedSessions = savedSessions
      .filter((item) => item && typeof item.id === "string" && Array.isArray(item.turns) && item.turns.length > 0)
      .sort((a, b) => Number(b.updatedAt || 0) - Number(a.updatedAt || 0))
      .slice(0, MAX_SAVED_SESSIONS);
  }
  writeSessionsPayload();
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
      year: yearSnapshot,
      userHistory,
      turns: turnLog,
    }));
  } catch {
    // Ignore private-browsing or quota storage limits cleanly.
  }
  renderSessionList();
}

function loadSessionState() {
  try {
    const raw = localStorage.getItem(SESSIONS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && Array.isArray(parsed.sessions)) {
        savedSessions = parsed.sessions
          .filter((item) => item && typeof item.id === "string" && Array.isArray(item.turns) && item.turns.length > 0)
          .slice(0, MAX_SAVED_SESSIONS);
        const requestedId = typeof parsed.activeSessionId === "string" ? parsed.activeSessionId : "";
        const active = savedSessions.find((item) => item.id === requestedId) || null;
        if (active) {
          activeSessionId = active.id;
          return active;
        }
        if (requestedId) {
          activeSessionId = requestedId;
          return {id: requestedId, year: "", userHistory: [], turns: [], lastTurnMeta: null};
        }
      }
    }
  } catch {
    // Ignore storage parse/access errors cleanly.
  }
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    return parsed;
  } catch {
    return null;
  }
}

function clearSessionState() {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore storage access errors.
  }
}

function renderSessionList() {
  const box = byId("session-history");
  const list = byId("session-list");
  if (!box || !list) return;
  const visible = savedSessions.filter((item) => item && Array.isArray(item.turns) && item.turns.length > 0);
  box.hidden = visible.length === 0;
  list.replaceChildren();
  for (const session of visible) {
    const row = element("div", session.id === activeSessionId ? "session-item active" : "session-item", "");
    const openBtn = element("button", "session-open", session.title || deriveSessionTitle(session.turns));
    openBtn.type = "button";
    openBtn.title = session.title || "Cuộc trò chuyện đã lưu";
    openBtn.addEventListener("click", () => switchToSession(session.id));
    const delBtn = element("button", "session-del", "×");
    delBtn.type = "button";
    delBtn.setAttribute("aria-label", "Xóa cuộc trò chuyện: " + (session.title || "đã lưu"));
    delBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      savedSessions = savedSessions.filter((item) => item && item.id !== session.id);
      if (session.id === activeSessionId) {
        sessionEpoch += 1;
        requestSeq += 1;
        const controller = activeRequest;
        setRequestState(REQUEST_STATES.IDLE, null);
        controller?.abort("reset");
        activeSessionId = makeSessionId();
        userHistory = [];
        turnLog = [];
        lastTurnMeta = null;
        clearSessionState();
        conversation.replaceChildren();
        conversation.hidden = true;
        welcome.hidden = false;
      }
      writeSessionsPayload();
      renderSessionList();
      status.textContent = "Đã xóa một cuộc trò chuyện khỏi lịch sử.";
    });
    row.append(openBtn, delBtn);
    list.append(row);
  }
}

function renderTurnLog() {
  conversation.replaceChildren();
  if (!turnLog.length) {
    conversation.hidden = true;
    welcome.hidden = false;
    return;
  }
  welcome.hidden = true;
  conversation.hidden = false;
  for (const entry of turnLog) {
    const userNode = element("p", "user", entry.question);
    const turn = element("article", "answer", "");
    conversation.append(userNode, turn);
    if (entry.kind === "success" && entry.result) {
      renderSuccessTurn(turn, entry.result, entry);
    } else if (entry.kind === "error" && entry.error) {
      const remaining = Number.isFinite(Number(entry.error.retryReadyAt)) && Number(entry.error.retryReadyAt) > Date.now()
        ? Math.ceil((Number(entry.error.retryReadyAt) - Date.now()) / 1000)
        : 0;
      renderErrorTurn(turn, entry, {...entry.error, waitSeconds: remaining});
    } else {
      renderErrorTurn(turn, entry, {message: "Yêu cầu trước đó chưa hoàn tất.", waitSeconds: 0, retryReadyAt: 0});
    }
  }
  chat.scrollTop = chat.scrollHeight;
}

function switchToSession(sessionId) {
  const target = savedSessions.find((item) => item && item.id === sessionId);
  if (!target) return;
  if (turnLog.length > 0 && activeSessionId && activeSessionId !== sessionId) {
    saveSessionState();
  }
  sessionEpoch += 1;
  requestSeq += 1;
  const controller = activeRequest;
  setRequestState(REQUEST_STATES.IDLE, null);
  controller?.abort("switch");
  activeSessionId = target.id;
  savedYear = typeof target.year === "string" ? target.year : savedYear;
  if (savedYear && [...year.options].some((opt) => opt.value === savedYear)) {
    year.value = savedYear;
  } else if (!savedYear) {
    year.value = "";
  }
  userHistory = Array.isArray(target.userHistory)
    ? target.userHistory.filter((item) => item && (item.role === "user" || item.role === "assistant") && typeof item.content === "string" && item.content.trim()).slice(-8)
    : [];
  turnLog = Array.isArray(target.turns) ? target.turns.filter((item) => item && typeof item.question === "string") : [];
  lastTurnMeta = target.lastTurnMeta || extractLastTurnMeta(turnLog);
  writeSessionsPayload();
  renderTurnLog();
  renderSessionList();
  showMenu(false);
  status.textContent = "Đã mở lại cuộc trò chuyện đã lưu.";
}

function promptStagingUnlock(container, notice) {
  stagingToken = "";
  container.textContent = notice;
  const formBox = element("form", "staging-unlock", "");
  const input = document.createElement("input");
  input.type = "password";
  input.autocomplete = "off";
  input.placeholder = "Mã xác thực staging";
  input.setAttribute("aria-label", "Mã xác thực staging");
  const submit = element("button", "", "Mở khóa staging");
  submit.type = "submit";
  formBox.append(input, submit);
  formBox.addEventListener("submit", (event) => {
    event.preventDefault();
    const entered = input.value.trim();
    if (!entered) return;
    stagingToken = entered;
    input.value = "";
    loadReadiness(0);
  });
  container.append(formBox);
}

function showMenu(open, restoreFocus = false) {
  open = open && mobile.matches;
  sidebar.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  backdrop.hidden = !open;
  main.inert = open;
  if (open) {
    sidebar.setAttribute("role", "dialog");
    sidebar.setAttribute("aria-modal", "true");
    byId("close-menu").focus();
  } else {
    sidebar.removeAttribute("role");
    sidebar.removeAttribute("aria-modal");
    if (restoreFocus) menu.focus();
  }
}

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function resizeQuestion() {
  question.style.height = "auto";
  question.style.height = Math.min(question.scrollHeight, 144) + "px";
  updateComposerState();
}

const ALLOWED_UET_HOSTS = new Set([
  "uet.vnu.edu.vn",
  "tuyensinh.uet.vnu.edu.vn",
  "handbook.uet.vnu.edu.vn",
  "fit.uet.vnu.edu.vn",
  "fet.uet.vnu.edu.vn",
  "fema.uet.vnu.edu.vn",
  "vnu.edu.vn",
  "www.vnu.edu.vn",
  "css.vnu.edu.vn",
  "2489013871.e.cdneverest.net",
]);
const ALLOWED_MEDIA_HOSTS = new Set([
  ...ALLOWED_UET_HOSTS,
  "2679558515.e.cdneverest.net",
  "2489013871.e.cdneverest.net",
]);

function safeUetUrl(rawUrl, page, sectionId) {
  let url;
  try { url = new URL(rawUrl); } catch { return null; }
  if (url.protocol !== "https:" || url.username || url.password ||
      !ALLOWED_UET_HOSTS.has(url.hostname)) return null;
  if (Number.isInteger(page) && page > 0) url.hash = "page=" + page;
  else if (sectionId) url.hash = sectionId;
  return url;
}

function safeMediaUrl(rawUrl) {
  let url;
  try { url = new URL(rawUrl); } catch { return null; }
  if (url.protocol !== "https:" || url.username || url.password ||
      !ALLOWED_MEDIA_HOSTS.has(url.hostname)) return null;
  return url;
}

function dedupTitleSegments(rawTitle) {
  const parts = String(rawTitle || "Thông báo tuyển sinh UET").split(" / ").map((part) => part.trim()).filter(Boolean);
  const unique = [];
  for (const part of parts) {
    if (!unique.includes(part)) unique.push(part);
  }
  return unique.join(" / ") || "Thông báo tuyển sinh UET";
}

function sourceCard(citation, index) {
  const url = (citation.attachment_url && safeUetUrl(citation.attachment_url, citation.page, citation.section_id))
    || safeUetUrl(citation.url, citation.page, citation.section_id);
  if (!url) return null;
  const card = element("div", "source", "");
  const link = element("a", "source-title", "[" + index + "] " + dedupTitleSegments(citation.title));
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const fragments = Array.isArray(citation.fragments) ? citation.fragments.filter((fragment) =>
    Number.isInteger(fragment.page) && fragment.page > 0 && typeof fragment.content === "string") : [];
  const excerpts = Array.isArray(citation.excerpts) ? citation.excerpts.filter((item) => typeof item === "string" && item.trim()) : [];
  const pages = [...new Set(fragments.map((fragment) => fragment.page))];
  const sourceDate = citation.source_date ? new Date(citation.source_date) : null;
  const details = [url.hostname, citation.admission_year, pages.length ? "Trang " + pages.join(", ") :
    citation.page ? "Trang " + citation.page : "Nguồn HTML",
    sourceDate && !Number.isNaN(sourceDate.valueOf()) ? "Nguồn ghi ngày " + sourceDate.toLocaleDateString("vi-VN") : null,
    citation.status === "provisional" ? "Dự kiến" : null].filter(Boolean).join(" · ");
  card.append(link, element("p", "source-meta", details));
  const excerpt = element("details", "source-excerpt", "");
  excerpt.append(element("summary", "", "Xem đoạn trích"));
  if (fragments.length) {
    for (const fragment of fragments) {
      const pageUrl = new URL(url.href);
      pageUrl.hash = "page=" + fragment.page;
      const pageLink = element("a", "", "Trang " + fragment.page);
      pageLink.href = pageUrl.href;
      pageLink.target = "_blank";
      pageLink.rel = "noopener noreferrer";
      excerpt.append(pageLink, element("p", "", fragment.content));
    }
  } else if (excerpts.length) {
    for (const snippet of excerpts) {
      excerpt.append(element("p", "", snippet));
    }
  } else {
    excerpt.append(element("p", "", citation.excerpt || ""));
  }
  card.append(excerpt);
  return card;
}

function deduplicateCitations(citations) {
  const merged = [];
  const byKey = new Map();
  let origIndex = 0;
  for (const item of citations || []) {
    origIndex += 1;
    const key = [item.attachment_url || item.url || "", item.page || "", item.section_id || ""].join("|");
    if (!byKey.has(key)) {
      const clone = {
        ...item,
        _sourceIndices: [origIndex],
        excerpts: Array.isArray(item.excerpts) ? [...item.excerpts] : (item.excerpt ? [item.excerpt] : []),
        fragments: Array.isArray(item.fragments) ? [...item.fragments] : undefined,
      };
      byKey.set(key, clone);
      merged.push(clone);
    } else {
      const target = byKey.get(key);
      target._sourceIndices.push(origIndex);
      const candidates = Array.isArray(item.excerpts) ? item.excerpts : (item.excerpt ? [item.excerpt] : []);
      for (const snippet of candidates) {
        if (snippet && !target.excerpts.includes(snippet)) {
          target.excerpts.push(snippet);
        }
      }
      target.excerpt = target.excerpts.join("\n\n");
      if (Array.isArray(item.fragments)) {
        target.fragments = target.fragments || [];
        for (const fragment of item.fragments) {
          if (!target.fragments.some((f) => f.page === fragment.page && f.content === fragment.content)) {
            target.fragments.push(fragment);
          }
        }
      }
    }
  }
  return merged;
}

function buildCopyButton(textToCopy, cards) {
  const copy = element("button", "copy", "Sao chép câu trả lời");
  copy.type = "button";
  let resetTimer = null;
  copy.addEventListener("click", async () => {
    try {
      const sources = [...new Set(cards.flatMap((card) => [...card.querySelectorAll("a")].map((link) => link.href)))];
      await navigator.clipboard.writeText([textToCopy, ...sources].join("\n\n"));
      status.textContent = "Đã sao chép câu trả lời và liên kết nguồn.";
      copy.textContent = "Đã sao chép ✓";
      copy.classList.add("copied");
      if (resetTimer) clearTimeout(resetTimer);
      resetTimer = setTimeout(() => {
        copy.textContent = "Sao chép câu trả lời";
        copy.classList.remove("copied");
        resetTimer = null;
      }, 2000);
    } catch {
      status.textContent = "Trình duyệt chưa cho phép sao chép. Bạn có thể chọn văn bản để sao chép.";
    }
  });
  return copy;
}

function attachRetryControl(turn, entry, messageNode, errPayloadOrWait = 0, options = {}) {
  const retriesUsed = Number(entry?.retryCount || 0);
  if (retriesUsed >= MAX_MANUAL_RETRIES) {
    const capNote = element(
      "p",
      "retry-limit-note",
      `Đã đạt giới hạn thử lại (${MAX_MANUAL_RETRIES} lần) cho lượt này. Hãy kiểm tra lại câu hỏi hoặc mở cuộc trò chuyện mới.`
    );
    turn.append(capNote);
    return;
  }

  const actions = options.actions || element("div", "error-actions", "");
  const retryLabel = options.label || "Thử lại";
  const retryBtn = element("button", options.className || "retry", retryLabel);
  retryBtn.type = "button";
  actions.append(retryBtn);
  if (!options.actions) turn.append(actions);

  const epochAtBind = sessionEpoch;
  const requestAtBind = requestSeq;
  const canUpdateStatus = () => requestAtBind === requestSeq && !activeRequest && entry === turnLog.at(-1);
  const initialWait = typeof errPayloadOrWait === "object" && errPayloadOrWait !== null
    ? Number(errPayloadOrWait.waitSeconds || 0) : Number(errPayloadOrWait || 0);
  const explicitReadyAt = typeof errPayloadOrWait === "object" && errPayloadOrWait !== null
    ? Number(errPayloadOrWait.retryReadyAt || 0) : 0;
  const readyAt = Number.isFinite(explicitReadyAt) && explicitReadyAt > 0
    ? explicitReadyAt
    : (Number.isFinite(initialWait) && initialWait > 0 ? Date.now() + Math.ceil(initialWait) * 1000 : 0);
  const computeRemaining = () => (readyAt > Date.now() ? Math.ceil((readyAt - Date.now()) / 1000) : 0);
  let remaining = computeRemaining();

  const baseMessage = String(messageNode?.textContent || "").replace(
    /\s+(?:vui\s+lòng\s+)?thử\s+lại\s+sau\s+\d+\s+giây\.?$/i, ""
  );
  const syncMessageCountdown = () => {
    if (!messageNode || !baseMessage || !readyAt) return;
    messageNode.textContent = remaining > 0
      ? baseMessage + " Thử lại sau " + remaining + " giây."
      : baseMessage + " Bạn có thể bấm " + retryLabel + " ngay bây giờ.";
  };

  const updateButtonLabel = () => {
    if (remaining > 0) {
      retryBtn.disabled = true;
      retryBtn.textContent = "Thử lại sau " + remaining + " giây";
    } else {
      retryBtn.disabled = false;
      retryBtn.textContent = retryLabel;
    }
    syncMessageCountdown();
  };

  updateButtonLabel();
  if (remaining > 0) {
    if (canUpdateStatus()) status.textContent = "Vui lòng chờ " + remaining + " giây trước khi thử lại.";
    const interval = setInterval(() => {
      if (sessionEpoch !== epochAtBind || !turn.isConnected) {
        clearInterval(interval);
        return;
      }
      remaining = computeRemaining();
      updateButtonLabel();
      if (remaining > 0) {
        if (canUpdateStatus()) status.textContent = "Vui lòng chờ " + remaining + " giây trước khi thử lại.";
      } else {
        clearInterval(interval);
        if (canUpdateStatus()) status.textContent = "Đã hết thời gian chờ, bạn có thể bấm " + retryLabel + ".";
      }
    }, 1000);
  }

  retryBtn.addEventListener("click", () => {
    if (retryBtn.disabled || activeRequest || Number(entry?.retryCount || 0) >= MAX_MANUAL_RETRIES) return;
    sendQuestion(entry.question, {
      existingTurn: turn,
      turnEntry: entry,
      historySnapshot: entry.historySnapshot,
      yearSnapshot: entry.yearSnapshot,
      lastTurnMeta: entry.lastTurnMeta,
    });
  });
}

function postProcessResponse(rawText) {
  const input = String(rawText || "").replace(/\r\n/g, "\n").trim();
  if (!input) return "";
  const protectedTokens = [];
  const protect = (match) => {
    const token = `\u0000CAIPROT${protectedTokens.length}\u0000`;
    protectedTokens.push(match);
    return token;
  };
  let work = input
    .replace(/```[\s\S]*?```/g, protect)
    .replace(/\$\$[\s\S]*?\$\$/g, protect)
    .replace(/\\\[[\s\S]*?\\\]/g, protect)
    .replace(/\\\([^\n]+?\\\)/g, protect)
    .replace(/`[^`\n]+?`/g, protect)
    .replace(/https:\/\/[^\s<>)\]]+/g, protect)
    .replace(/\$([^$\n]+?)\$/g, (m, inner) => (
      /^\d[\d.,]*$/.test(inner.trim()) ? m : protect(m)
    ));

  work = work
    .replace(/([\p{Script=Latin}])[\u0370-\u04FF\u4E00-\u9FFF\u3040-\u30FF\uAC00-\uD7AF]+(?=[\p{Script=Latin}\s.,;:!?)\]\u0000]|$)/gu, "$1")
    .replace(/(^|[\s([{\u0000])[\u0370-\u04FF\u4E00-\u9FFF\u3040-\u30FF\uAC00-\uD7AF]+(?=[\p{Script=Latin}])/gu, "$1")
    .replace(/[ \t]+([.,;:!?])/g, (m, p, offset, full) => (
      offset > 0 && full[offset - 1] === "\n" ? m : p
    ))
    .replace(/(\[\d+\])[ \t]+([.,;:!?])/g, "$1$2")
    .replace(/(\[\d+\])([^\s.,;:!?)\]\u0000])/g, "$1 $2")
    .replace(/(\bm)\^?2\b/g, "$1²")
    .replace(/(\bm)\^?3\b/g, "$1³")
    .replace(/(\bkm)\^?2\b/gi, "km²")
    .replace(/([+-]?\d+(?:[.,]\d+)?)\s*(?:°|do|độ)\s*C\b/g, "$1°C");

  const hasVietnamese = /[\u00C0-\u024F\u1E00-\u1EFF]/u.test(work);
  const isEnglish = !hasVietnamese && /\b(?:the|is|are|what|which|for|with|and|program|tuition|admission|admissions|score|scores|university)\b/i.test(work);
  if (!isEnglish) {
    work = work.replace(/(?<![\p{L}\d.])(\d{1,3})\.(\d{1,2})(?![\p{L}\d.])/gu, (m, whole, frac, offset, full) => {
      const prefix = full.slice(Math.max(0, offset - 16), offset);
      if (/(?:ngày|hạn|trước|đến|từ|sáng|chiều|đợt|tháng)\s+$/i.test(prefix)
        && Number(whole) >= 1 && Number(whole) <= 31
        && frac.length === 2 && Number(frac) >= 1 && Number(frac) <= 12) {
        return m;
      }
      return whole + "," + frac;
    });
  }

  work = work
    .replace(/[ \t]{2,}/g, (m, offset, full) => {
      const before = full.slice(Math.max(0, offset - 1), offset);
      return before === "\n" ? m : " ";
    })
    .replace(/\n{3,}/g, "\n\n");

  return work.replace(/\u0000CAIPROT(\d+)\u0000/g, (_, idx) => protectedTokens[Number(idx)] ?? "");
}

const MATH_SYMBOLS = Object.freeze({
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", theta: "θ",
  lambda: "λ", mu: "μ", pi: "π", sigma: "σ", phi: "φ", omega: "ω",
  Gamma: "Γ", Delta: "Δ", Sigma: "Σ", Omega: "Ω",
  times: "×", cdot: "·", div: "÷", pm: "±", mp: "∓",
  le: "≤", leq: "≤", ge: "≥", geq: "≥", ne: "≠", neq: "≠",
  approx: "≈", equiv: "≡", to: "→", rightarrow: "→", Rightarrow: "⇒",
  leftarrow: "←", leftrightarrow: "↔", infty: "∞", sum: "∑", prod: "∏",
  int: "∫", partial: "∂", in: "∈", notin: "∉", subset: "⊂", subseteq: "⊆",
  forall: "∀", exists: "∃", ldots: "…", cdots: "⋯", percent: "%",
});

function readMathGroup(src, pos) {
  let i = pos;
  while (i < src.length && src[i] === " ") i += 1;
  if (i >= src.length) return ["", i];
  if (src[i] === "{") {
    let depth = 1;
    let start = i + 1;
    i += 1;
    while (i < src.length && depth > 0) {
      if (src[i] === "{") depth += 1;
      else if (src[i] === "}") depth -= 1;
      i += 1;
    }
    return [src.slice(start, Math.max(start, i - 1)), i];
  }
  if (src[i] === "\\") {
    const m = src.slice(i).match(/^\\[a-zA-Z]+/);
    if (m) return [m[0], i + m[0].length];
  }
  return [src[i], i + 1];
}

function renderMathInto(parent, tex) {
  const src = String(tex || "").trim();
  let i = 0;
  let textBuf = "";
  const flushText = () => {
    if (textBuf) {
      parent.append(document.createTextNode(textBuf));
      textBuf = "";
    }
  };
  while (i < src.length) {
    const ch = src[i];
    if (ch === "^" || ch === "_") {
      flushText();
      const [grp, nextPos] = readMathGroup(src, i + 1);
      const tag = element(ch === "^" ? "sup" : "sub", "math-script", "");
      renderMathInto(tag, grp);
      parent.append(tag);
      i = nextPos;
    } else if (ch === "\\") {
      if (src.startsWith("\\frac", i)) {
        flushText();
        const [num, p1] = readMathGroup(src, i + 5);
        const [den, p2] = readMathGroup(src, p1);
        const frac = element("span", "math-frac", "");
        const numNode = element("span", "math-num", "");
        const denNode = element("span", "math-den", "");
        renderMathInto(numNode, num);
        renderMathInto(denNode, den);
        frac.append(numNode, denNode);
        parent.append(frac);
        i = p2;
      } else if (src.startsWith("\\sqrt", i)) {
        flushText();
        const [rad, nextPos] = readMathGroup(src, i + 5);
        const root = element("span", "math-sqrt", "");
        root.append(element("span", "math-sqrt-sign", "√"));
        const inner = element("span", "math-rad", "");
        renderMathInto(inner, rad);
        root.append(inner);
        parent.append(root);
        i = nextPos;
      } else if (src.startsWith("\\text", i) || src.startsWith("\\mathrm", i)) {
        flushText();
        const cmdLen = src.startsWith("\\mathrm", i) ? 7 : 5;
        const [txt, nextPos] = readMathGroup(src, i + cmdLen);
        parent.append(element("span", "math-text", txt));
        i = nextPos;
      } else {
        const m = src.slice(i).match(/^\\([a-zA-Z]+|[%$&_])/);
        if (m) {
          const sym = MATH_SYMBOLS[m[1]] ?? (["%", "$", "&", "_"].includes(m[1]) ? m[1] : "");
          if (sym) {
            textBuf += sym;
          } else if (["quad", "qquad", ",", ";"].includes(m[1])) {
            textBuf += " ";
          }
          i += m[0].length;
        } else {
          i += 1;
        }
      }
    } else if (ch === "{" || ch === "}") {
      i += 1;
    } else {
      textBuf += ch;
      i += 1;
    }
  }
  flushText();
}

function renderMathNode(tex, displayMode = false) {
  const clean = String(tex || "").trim();
  const node = element(displayMode ? "div" : "span", displayMode ? "answer-math-block" : "answer-math-inline", "");
  node.setAttribute("role", "math");
  node.setAttribute("aria-label", clean);
  renderMathInto(node, clean);
  return node;
}

function isInlineMathExpr(inner) {
  const s = String(inner || "").trim();
  if (!s || /^\d[\d.,]*$/.test(s)) return false;
  return /[=^_\\{}<>+\-*/]|\\[a-zA-Z]+/.test(s) || /^[a-zA-Z]\d?$/.test(s);
}

function appendInlineFormatted(targetNode, text, onCiteClick) {
  // Whitespace beside an opening or closing delimiter is literal, as in 4 * 6 * 2.
  const tokenRe = /((?<!\*)\*\*(?=\S)[^*\n]+?(?<=\S)\*\*(?!\*)|(?<!\*)\*(?=\S)[^*\n]+?(?<=\S)\*(?!\*)|`[^`\n]+?`|\\\([^\n]+?\\\)|\$[^$\n]+?\$|\[([^\]\n]+)\]\((https:\/\/[^\s<>)]+)\)|\[(\d+)\]|https:\/\/[^\s<>)\]]+)/g;
  let lastIndex = 0;
  let match;
  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIndex) {
      targetNode.append(document.createTextNode(text.slice(lastIndex, match.index)));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**") && token.length > 4) {
      targetNode.append(element("strong", "", token.slice(2, -2)));
    } else if (token.startsWith("*") && token.endsWith("*") && token.length > 2) {
      targetNode.append(element("em", "", token.slice(1, -1)));
    } else if (token.startsWith("`") && token.endsWith("`") && token.length > 2) {
      targetNode.append(element("code", "", token.slice(1, -1)));
    } else if (token.startsWith("\\(") && token.endsWith("\\)") && token.length > 4) {
      targetNode.append(renderMathNode(token.slice(2, -2), false));
    } else if (token.startsWith("$") && token.endsWith("$") && token.length > 2 && isInlineMathExpr(token.slice(1, -1))) {
      targetNode.append(renderMathNode(token.slice(1, -1), false));
    } else if (match[2] && match[3]) {
      const safe = safeUetUrl(match[3], null, null);
      if (safe) {
        const link = element("a", "inline-link", match[2]);
        link.href = safe.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        targetNode.append(link);
      } else {
        targetNode.append(document.createTextNode(match[2] + " (" + match[3] + ")"));
      }
    } else if (match[4]) {
      const idx = Number(match[4]);
      const nextChar = text.slice(tokenRe.lastIndex, tokenRe.lastIndex + 1);
      const hasTightPunct = /^[.,;:!?)\]]$/.test(nextChar);
      const chip = element("button", hasTightPunct ? "cite-chip cite-chip-punct" : "cite-chip", "[" + idx + "]");
      chip.type = "button";
      chip.setAttribute("aria-label", "Mở nguồn tham khảo " + idx);
      chip.addEventListener("click", () => onCiteClick && onCiteClick(idx));
      targetNode.append(chip);
    } else if (token.startsWith("https://")) {
      const cleaned = token.replace(/[.,;:!?]+$/, "");
      const trailing = token.slice(cleaned.length);
      const safe = safeUetUrl(cleaned, null, null);
      if (safe) {
        const link = element("a", "inline-link", cleaned);
        link.href = safe.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        targetNode.append(link);
        if (trailing) targetNode.append(document.createTextNode(trailing));
      } else {
        targetNode.append(document.createTextNode(token));
      }
    } else {
      targetNode.append(document.createTextNode(token));
    }
    lastIndex = tokenRe.lastIndex;
  }
  if (lastIndex < text.length) {
    targetNode.append(document.createTextNode(text.slice(lastIndex)));
  }
}

function parseTableRow(line) {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line) {
  const cells = parseTableRow(line);
  return cells.length >= 2 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function isTableRowLine(line) {
  const trimmed = line.trim();
  return trimmed.includes("|") && parseTableRow(trimmed).length >= 2;
}

function isOrderedListLine(line) {
  const m = line.match(/^\s*(\d{1,2})\.\s+(.+)$/);
  return Boolean(m && Number(m[1]) >= 1 && Number(m[1]) <= 99);
}

function renderFormattedAnswer(container, rawText, onCiteClick) {
  const cleanedText = postProcessResponse(rawText);
  if (!cleanedText) {
    container.append(element("p", "answer-para", String(rawText || "")));
    return;
  }

  const blockTokens = [];
  const holdBlock = (item) => {
    const idx = blockTokens.length;
    blockTokens.push(item);
    return `\n\n\u0000CAIBLK${idx}\u0000\n\n`;
  };

  let chunkedText = cleanedText
    .replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => holdBlock({type: "code", lang: lang || "", content: code.replace(/\n$/, "")}))
    .replace(/\$\$([\s\S]*?)\$\$/g, (_, tex) => holdBlock({type: "math", tex}))
    .replace(/\\\[([\s\S]*?)\\\]/g, (_, tex) => holdBlock({type: "math", tex}));

  const blocks = chunkedText.split(/\n{2,}/);
  for (const rawBlock of blocks) {
    const tokenMatch = rawBlock.trim().match(/^\u0000CAIBLK(\d+)\u0000$/);
    if (tokenMatch) {
      const held = blockTokens[Number(tokenMatch[1])];
      if (held?.type === "code") {
        const pre = element("pre", "answer-code", "");
        if (held.lang) pre.dataset.lang = held.lang;
        const codeNode = element("code", "", held.content);
        pre.append(codeNode);
        container.append(pre);
      } else if (held?.type === "math") {
        container.append(renderMathNode(held.tex, true));
      }
      continue;
    }
    const lines = rawBlock.split("\n").map((l) => l.trimEnd()).filter((l) => l.trim() !== "");
    if (!lines.length) continue;
    let i = 0;
    while (i < lines.length) {
      const headingMatch = lines[i].match(/^\s*(#{1,4})\s+(.+)$/);
      if (headingMatch) {
        const level = headingMatch[1].length <= 2 ? "h3" : "h4";
        const cls = level === "h3" ? "answer-heading" : "answer-subheading";
        const heading = element(level, cls, "");
        appendInlineFormatted(heading, headingMatch[2].trim(), onCiteClick);
        container.append(heading);
        i += 1;
      } else if (i + 1 < lines.length && isTableRowLine(lines[i]) && isTableSeparator(lines[i + 1])) {
        const headers = parseTableRow(lines[i]);
        const wrap = element("div", "answer-table-wrap", "");
        wrap.tabIndex = 0;
        wrap.setAttribute("role", "region");
        wrap.setAttribute("aria-label", "Bảng dữ liệu — vuốt hoặc cuộn ngang để xem thêm cột");
        const table = element("table", "answer-table", "");
        const thead = element("thead", "", "");
        const headRow = element("tr", "", "");
        for (const hCell of headers) {
          const th = element("th", "", "");
          appendInlineFormatted(th, hCell, onCiteClick);
          headRow.append(th);
        }
        thead.append(headRow);
        table.append(thead);
        const tbody = element("tbody", "", "");
        i += 2;
        while (i < lines.length && isTableRowLine(lines[i])) {
          const cells = parseTableRow(lines[i]);
          const tr = element("tr", "", "");
          for (let c = 0; c < headers.length; c += 1) {
            const td = element("td", "", "");
            appendInlineFormatted(td, cells[c] ?? "", onCiteClick);
            tr.append(td);
          }
          tbody.append(tr);
          i += 1;
        }
        table.append(tbody);
        wrap.append(table);
        container.append(wrap);
      } else if (/^\s*>\s+/.test(lines[i])) {
        const quote = element("blockquote", "answer-quote", "");
        const quoteLines = [];
        while (i < lines.length && /^\s*>\s+/.test(lines[i])) {
          quoteLines.push(lines[i].replace(/^\s*>\s+/, ""));
          i += 1;
        }
        appendInlineFormatted(quote, quoteLines.join("\n"), onCiteClick);
        container.append(quote);
      } else if (/^\s*(?:[-•]\s+|\*(?!\*)\s+)/.test(lines[i])) {
        const ul = element("ul", "answer-list", "");
        while (i < lines.length && /^\s*(?:[-•]\s+|\*(?!\*)\s+)/.test(lines[i])) {
          const li = element("li", "", "");
          appendInlineFormatted(li, lines[i].replace(/^\s*(?:[-•]\s+|\*(?!\*)\s+)/, ""), onCiteClick);
          ul.append(li);
          i += 1;
        }
        container.append(ul);
      } else if (isOrderedListLine(lines[i])) {
        const ol = element("ol", "answer-list answer-olist", "");
        const firstMatch = lines[i].match(/^\s*(\d{1,2})\.\s+/);
        if (firstMatch && Number(firstMatch[1]) > 1) {
          ol.start = Number(firstMatch[1]);
        }
        while (i < lines.length && isOrderedListLine(lines[i])) {
          const li = element("li", "", "");
          appendInlineFormatted(li, lines[i].replace(/^\s*\d{1,2}\.\s+/, ""), onCiteClick);
          ol.append(li);
          i += 1;
        }
        container.append(ol);
      } else {
        const paraLines = [];
        while (
          i < lines.length &&
          !/^\s*(?:#{1,4}\s+|[-•]\s+|\*(?!\*)\s+|>\s+)/.test(lines[i]) &&
          !isOrderedListLine(lines[i]) &&
          !(i + 1 < lines.length && isTableRowLine(lines[i]) && isTableSeparator(lines[i + 1]))
        ) {
          paraLines.push(lines[i]);
          i += 1;
        }
        const p = element("p", "answer-para", "");
        appendInlineFormatted(p, paraLines.join("\n"), onCiteClick);
        container.append(p);
      }
    }
  }
  if (!container.childElementCount) {
    container.append(element("p", "answer-para", String(rawText || "")));
  }
}

const [lightbox, lightboxBackdrop, lightboxDialogClose, lightboxImg, lightboxCaption, lightboxSource, lightboxCount, lightboxPrev, lightboxNext] =
  ["media-lightbox", "lightbox-backdrop", "lightbox-close", "lightbox-img", "lightbox-caption", "lightbox-source", "lightbox-count", "lightbox-prev", "lightbox-next"].map(byId);

let lightboxState = {items: [], index: 0, returnFocus: null};

function updateLightboxView() {
  if (!lightbox || !lightboxState.items.length) return;
  const current = lightboxState.items[lightboxState.index];
  lightboxImg.src = current.imageUrl;
  lightboxImg.alt = current.caption || current.title || "Hình ảnh UET";
  lightboxCaption.textContent = current.caption || current.title || "Hình ảnh chính thức VNU-UET";
  if (current.sourceUrl) {
    lightboxSource.href = current.sourceUrl;
    lightboxSource.textContent = "Nguồn: " + (current.sourceTitle || "Cổng thông tin UET") + " ↗";
    lightboxSource.hidden = false;
  } else {
    lightboxSource.hidden = true;
  }
  const total = lightboxState.items.length;
  lightboxCount.textContent = total > 1 ? `Ảnh ${lightboxState.index + 1} / ${total}` : "Hình ảnh thực tế UET";
  lightboxPrev.hidden = total <= 1;
  lightboxNext.hidden = total <= 1;
}

function openLightbox(items, index, trigger) {
  if (!lightbox || !items.length) return;
  lightboxState = {items, index, returnFocus: trigger || document.activeElement};
  updateLightboxView();
  lightbox.hidden = false;
  main.inert = true;
  lightboxDialogClose.focus();
}

function closeLightbox() {
  if (!lightbox || lightbox.hidden) return;
  lightbox.hidden = true;
  lightboxImg.removeAttribute("src");
  main.inert = false;
  lightboxState.returnFocus?.focus?.();
}

lightboxBackdrop?.addEventListener("click", closeLightbox);
lightboxDialogClose?.addEventListener("click", closeLightbox);
lightboxPrev?.addEventListener("click", () => {
  if (lightboxState.items.length <= 1) return;
  lightboxState.index = (lightboxState.index - 1 + lightboxState.items.length) % lightboxState.items.length;
  updateLightboxView();
});
lightboxNext?.addEventListener("click", () => {
  if (lightboxState.items.length <= 1) return;
  lightboxState.index = (lightboxState.index + 1) % lightboxState.items.length;
  updateLightboxView();
});
document.addEventListener("keydown", (event) => {
  if (!lightbox || lightbox.hidden) return;
  if (event.key === "Escape") { event.preventDefault(); closeLightbox(); }
  else if (event.key === "ArrowLeft" && lightboxState.items.length > 1) {
    lightboxState.index = (lightboxState.index - 1 + lightboxState.items.length) % lightboxState.items.length;
    updateLightboxView();
  } else if (event.key === "ArrowRight" && lightboxState.items.length > 1) {
    lightboxState.index = (lightboxState.index + 1) % lightboxState.items.length;
    updateLightboxView();
  }
});

function renderMediaGallery(rawMedia) {
  if (!Array.isArray(rawMedia) || !rawMedia.length) return null;
  const seen = new Set();
  const validItems = [];
  for (const item of rawMedia) {
    if (!item || typeof item.image_url !== "string") continue;
    const imgSafe = safeMediaUrl(item.image_url);
    if (!imgSafe || seen.has(imgSafe.href)) continue;
    seen.add(imgSafe.href);
    const srcSafe = item.source_url ? safeUetUrl(item.source_url, null, null) : null;
    validItems.push({
      imageUrl: imgSafe.href,
      caption: typeof item.caption === "string" && item.caption.trim() ? item.caption.trim() : (item.title || ""),
      title: typeof item.title === "string" ? item.title.trim() : "",
      sourceUrl: srcSafe ? srcSafe.href : null,
      sourceTitle: typeof item.source_title === "string" ? item.source_title.trim() : "",
    });
  }
  if (!validItems.length) return null;

  const section = element("section", "media-gallery", "");
  section.setAttribute("aria-label", "Hình ảnh thực tế VNU-UET");
  const header = element("div", "media-gallery-head", "");
  header.append(element("span", "", validItems.length === 1 ? "Hình ảnh thực tế liên quan" : `Hình ảnh thực tế UET (${validItems.length})`));

  const isCarousel = validItems.length >= 4;
  const wrap = element("div", isCarousel ? "media-carousel" : (validItems.length === 1 ? "" : "media-grid"), "");
  const track = isCarousel ? element("div", "media-track", "") : wrap;
  if (isCarousel) {
    const nav = element("div", "media-carousel-nav", "");
    const prevBtn = element("button", "media-nav-btn", "‹");
    prevBtn.type = "button";
    prevBtn.setAttribute("aria-label", "Cuộn ảnh sang trái");
    const nextBtn = element("button", "media-nav-btn", "›");
    nextBtn.type = "button";
    nextBtn.setAttribute("aria-label", "Cuộn ảnh sang phải");
    prevBtn.addEventListener("click", () => { track.scrollBy({left: -310, behavior: "smooth"}); });
    nextBtn.addEventListener("click", () => { track.scrollBy({left: 310, behavior: "smooth"}); });
    nav.append(prevBtn, nextBtn);
    header.append(nav);
    wrap.append(track);
  }
  section.append(header);

  validItems.forEach((item, idx) => {
    const figure = element("figure", validItems.length === 1 ? "media-card media-single" : "media-card", "");
    const thumbBtn = element("button", "media-thumb-btn", "");
    thumbBtn.type = "button";
    thumbBtn.setAttribute("aria-label", "Phóng to ảnh: " + (item.caption || item.title || idx + 1));
    const img = document.createElement("img");
    img.src = item.imageUrl;
    img.alt = item.caption || item.title || "Hình ảnh UET";
    img.loading = "eager";
    img.decoding = "async";
    img.addEventListener("error", () => {
      figure.remove();
      if (!section.querySelector(".media-card")) section.remove();
    });
    thumbBtn.addEventListener("click", () => openLightbox(validItems, idx, thumbBtn));
    thumbBtn.append(img);

    const capBox = element("figcaption", "media-caption-box", "");
    const capP = element("p", "media-caption", item.caption || item.title);
    capP.title = item.caption || item.title;
    capBox.append(capP);
    if (item.sourceUrl) {
      const link = element("a", "media-source-link", "Nguồn UET ↗");
      link.href = item.sourceUrl;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      capBox.append(link);
    }
    figure.append(thumbBtn, capBox);
    track.append(figure);
  });

  section.append(wrap);
  return section;
}

function formatAnswerYearBadge(result) {
  if (result.status !== "answered") return "";
  const years = Array.isArray(result.effective_years) && result.effective_years.length
    ? [...new Set(result.effective_years.map(Number).filter(Number.isFinite))].sort((a, b) => a - b)
    : (result.year ? [Number(result.year)] : []);
  if (!years.length) return "";
  const isContiguous = years.length >= 2 && years.every((y, idx) => idx === 0 || y === years[idx - 1] + 1);
  const yearLabel = years.length === 1
    ? "Năm áp dụng: " + years[0]
    : (isContiguous ? "Giai đoạn: " + years[0] + "–" + years[years.length - 1] : "Các năm: " + years.join(", "));
  const statusMap = {
    official: "Nguồn UET chính thức",
    provisional: "Nguồn dự kiến",
    historical: "Nguồn lịch sử",
    mixed: "Nguồn chính thức & Dự kiến",
  };
  const tag = result.year_status && statusMap[result.year_status] ? " · " + statusMap[result.year_status] : "";
  return yearLabel + tag;
}

function renderSuccessTurn(turn, result, entry = null) {
  turn.className = "answer";
  const head = element("div", "answer-head", "");
  head.append(element("h2", "", "CampusAI"));
  const badgeText = formatAnswerYearBadge(result);
  if (badgeText) head.append(element("span", "answer-year", badgeText));
  if (result.degraded_fallback) {
    head.append(element("span", "answer-year answer-degraded",
      result.citations.length ? "Trích nguồn dự phòng" : "AI tạm gián đoạn"));
  }
  if (result.year_conflict && result.year_conflict.selected_year && Array.isArray(result.year_conflict.requested_years)) {
    const reqText = result.year_conflict.requested_years.join(", ");
    head.append(element(
      "span",
      "answer-year-conflict",
      `Đang khóa ${result.year_conflict.selected_year} · Ưu tiên ${reqText}`
    ));
  }

  const body = element("div", "answer-body", "");
  if (result.status !== "answered") turn.classList.add("notice");
  if (result.degraded_fallback) turn.classList.add("system-warning");
  const deduped = deduplicateCitations(result.citations);
  const cards = [];
  const cardBySourceIndex = new Map();
  deduped.forEach((citation, index) => {
    const card = sourceCard(citation, index + 1);
    if (!card) return;
    cards.push(card);
    for (const srcIdx of (citation._sourceIndices || [index + 1])) {
      cardBySourceIndex.set(srcIdx, card);
    }
  });

  let sourcesDrawer = null;
  if (cards.length) {
    sourcesDrawer = element("details", "sources-drawer", "");
    const summary = element("summary", "sources-toggle", "Nguồn tham khảo (" + cards.length + ")");
    const list = element("div", "sources-list", "");
    list.append(...cards);
    sourcesDrawer.append(summary, list);
  }

  const openCitation = (index) => {
    if (!sourcesDrawer) return;
    sourcesDrawer.open = true;
    const card = cardBySourceIndex.get(index) || cards[index - 1];
    if (!card) return;
    card.scrollIntoView({behavior: "smooth", block: "nearest"});
    card.classList.remove("source-highlight");
    void card.offsetWidth;
    card.classList.add("source-highlight");
  };

  renderFormattedAnswer(body, result.answer, openCitation);
  const mediaGallery = renderMediaGallery(result.media);
  const actions = element("div", "answer-actions", "");
  actions.append(buildCopyButton(result.answer, cards));
  turn.replaceChildren(head, body);
  if (mediaGallery) turn.append(mediaGallery);
  turn.append(actions);
  if (sourcesDrawer) turn.append(sourcesDrawer);
  if (result.degraded_fallback && entry && entry.question && Number(entry.retryCount || 0) < MAX_MANUAL_RETRIES) {
    const message = element("p", "retry-limit-note", "Phần tổng hợp AI đang tạm gián đoạn.");
    if (entry.retryReadyAt > Date.now()) turn.append(message);
    attachRetryControl(turn, entry, message, {retryReadyAt: entry.retryReadyAt}, {
      actions, label: "Thử tổng hợp lại", className: "copy-btn retry-degraded-btn",
    });
  }
}

function renderErrorTurn(turn, entry, errPayload) {
  turn.className = "answer error";
  turn.replaceChildren(element("h2", "", "CampusAI"));
  const msg = element("p", "", errPayload.message);
  turn.append(msg);
  if (Array.isArray(errPayload.suggestedSources) && errPayload.suggestedSources.length) {
    const box = element("div", "fallback-links", "");
    box.append(element("p", "", "Bạn có thể kiểm tra trực tiếp tại nguồn UET liên quan:"));
    for (const hint of errPayload.suggestedSources) {
      const safe = safeUetUrl(hint.url, hint.page, null);
      if (!safe) continue;
      const pageLabel = Number.isInteger(hint.page) && hint.page > 0 ? " (Trang " + hint.page + ")" : "";
      const link = element("a", "", (hint.title || "Thông báo tuyển sinh UET") + pageLabel);
      link.href = safe.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      box.append(link);
    }
    if (box.querySelector("a")) turn.append(box);
  }
  attachRetryControl(turn, entry, msg, errPayload);
}

function restorePersistedConversation() {
  const saved = loadSessionState();
  if (!activeSessionId) activeSessionId = makeSessionId();
  renderSessionList();
  if (!saved) return;
  if (typeof saved.id === "string" && saved.id) activeSessionId = saved.id;
  if (typeof saved.year === "string") savedYear = saved.year;
  if (Array.isArray(saved.userHistory)) {
    userHistory = saved.userHistory
      .filter((item) => item && (item.role === "user" || item.role === "assistant") && typeof item.content === "string" && item.content.trim())
      .slice(-8);
  }
  if (!Array.isArray(saved.turns) || !saved.turns.length) {
    renderSessionList();
    return;
  }
  turnLog = saved.turns.filter((item) => item && typeof item.question === "string");
  if (!turnLog.length) {
    renderSessionList();
    return;
  }
  lastTurnMeta = saved.lastTurnMeta || extractLastTurnMeta(turnLog);
  renderTurnLog();
  renderSessionList();
}

menu.addEventListener("click", () => showMenu(!sidebar.classList.contains("open")));
byId("close-menu").addEventListener("click", () => showMenu(false, true));
backdrop.addEventListener("click", () => showMenu(false, true));
mobile.addEventListener("change", () => showMenu(false));
document.addEventListener("keydown", (event) => {
  if (!sidebar.classList.contains("open")) return;
  if (event.key === "Escape") showMenu(false, true);
  if (event.key !== "Tab") return;
  const controls = [...sidebar.querySelectorAll("button,a[href]")].filter((node) => node.getClientRects().length);
  const first = controls[0], last = controls.at(-1);
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault(); last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault(); first.focus();
  }
});

question.addEventListener("compositionstart", () => { composing = true; });
question.addEventListener("compositionend", () => { composing = false; resizeQuestion(); });
question.addEventListener("input", resizeQuestion);
question.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229 && !composing) {
    event.preventDefault();
    if (!send.disabled) form.requestSubmit();
  }
});

year.addEventListener("change", () => {
  savedYear = year.value;
  saveSessionState();
});

document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    const preset = button.dataset.question || "";
    question.value = preset;
    resizeQuestion(); showMenu(false); question.focus();
    const placeholder = "[tên hoặc mã ngành]";
    const pos = preset.indexOf(placeholder);
    if (pos !== -1 && typeof question.setSelectionRange === "function") {
      question.setSelectionRange(pos, pos + placeholder.length);
    }
  });
});

byId("new-chat").addEventListener("click", () => {
  if (turnLog.length > 0) saveSessionState();
  sessionEpoch += 1;
  requestSeq += 1;
  const controller = activeRequest;
  setRequestState(REQUEST_STATES.IDLE, null);
  controller?.abort("reset");
  activeSessionId = makeSessionId();
  userHistory = [];
  turnLog = [];
  lastTurnMeta = null;
  clearSessionState();
  writeSessionsPayload();
  renderSessionList();
  conversation.replaceChildren();
  conversation.hidden = true;
  welcome.hidden = false;
  question.value = "";
  resizeQuestion();
  status.textContent = "Đã mở cuộc trò chuyện mới (lịch sử được lưu ở thanh bên).";
  showMenu(false); question.focus();
});

stop.addEventListener("click", () => {
  if (!activeRequest) return;
  const controller = activeRequest;
  requestSeq += 1;
  setRequestState(REQUEST_STATES.ABORTED, null);
  controller.abort("stop");
});

const topics = {cutoff: "điểm chuẩn", tuition: "học phí", scholarships: "học bổng (NĐ 179)", contact: "liên hệ",
  programmes: "ngành/chỉ tiêu", methods: "phương thức",
  entry_threshold: "ngưỡng đầu vào", enrolment: "nhập học", applications: "đăng ký", hsa_exam: "kỳ thi HSA dự kiến",
  cutoff_tiebreak: "tiêu chí phụ", dormitory: "ký túc xá", student_life: "đời sống sinh viên"};

let splashStartedAt = Date.now();
let splashHideTimer = null;

function dismissStartupSplash({focusComposer = false, immediate = false} = {}) {
  if (!startupSplash || startupSplash.hidden) return;
  if (splashHideTimer) {
    clearTimeout(splashHideTimer);
    splashHideTimer = null;
  }
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  startupSplash.setAttribute("aria-hidden", "true");
  startupSplash.classList.add("is-leaving");
  const finish = () => {
    startupSplash.hidden = true;
    if (focusComposer && question && !mobile.matches && !document.activeElement?.closest("input,textarea,select,button")) {
      question.focus();
    }
  };
  if (immediate || reduced) {
    finish();
  } else {
    splashHideTimer = setTimeout(finish, 240);
  }
}

if (startupRetry) {
  startupRetry.addEventListener("click", () => {
    startupRetry.hidden = true;
    splashStartedAt = Date.now();
    if (startupStatus) startupStatus.textContent = "Đang thử kết nối lại dữ liệu tuyển sinh VNU-UET…";
    loadReadiness(0);
  });
}

async function loadReadiness(attempt = 0) {
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const timeout = controller ? setTimeout(() => controller.abort(), 10000) : null;
  try {
    const response = await fetch(apiUrl("/ready"), {
      credentials: "omit",
      cache: "no-store",
      headers: apiHeaders(),
      ...(controller ? {signal: controller.signal} : {}),
    });
    if (response.status === 401 || response.status === 403) {
      status.textContent = "Yêu cầu mã xác thực truy cập staging để kiểm tra dữ liệu.";
      promptStagingUnlock(byId("coverage"), "Phiên kiểm thử này đang khóa truy cập. ");
      dismissStartupSplash({immediate: true});
      return;
    }
    if (!response.ok) throw new Error(response.status >= 500 ? "warming" : "readiness");
    const data = await response.json();
    if (!Array.isArray(data.years)) throw new Error("readiness");
    while (year.options.length > 1) year.remove(1);
    const provisional = data.provisional_years || [];
    for (const value of data.years) {
      const suffix = provisional.includes(value) ? " · Dự kiến" : value === data.latest_official_year ? " · Mới nhất" : " · Lịch sử";
      const option = element("option", "", value + suffix);
      option.value = String(value); year.append(option);
    }
    if (savedYear && [...year.options].some((opt) => opt.value === savedYear)) {
      year.value = savedYear;
    }
    const coverage = byId("coverage");
    coverage.textContent = "Nguồn đã kiểm tra theo năm và chủ đề:";
    for (const [season, covered] of Object.entries(data.coverage || {}).reverse()) {
      coverage.append(element("span", "coverage-row", season + ": " + covered.map((name) => topics[name] || name).join(", ")));
    }
    const built = new Date(data.index_built_at);
    if (data.index_built_at && !Number.isNaN(built.valueOf())) {
      coverage.append(element("span", "coverage-row", "Chỉ mục tạo ngày " + built.toLocaleDateString("vi-VN") + ". Không đồng bộ nguồn trực tiếp."));
    }
    if (attempt > 0) status.textContent = "Máy chủ dữ liệu đã sẵn sàng.";
    dismissStartupSplash({focusComposer: true});
  } catch (error) {
    if (attempt < 24 && (!error || error.message !== "readiness")) {
      const elapsedSec = Math.max(1, Math.round((Date.now() - splashStartedAt) / 1000));
      byId("coverage").textContent = "Đang khởi động lại máy chủ miễn phí từ trạng thái nghỉ…";
      status.textContent = "Đang đánh thức máy chủ (có thể mất 20–45 giây cho lượt đầu)…";
      if (startupStatus) {
        startupStatus.textContent = `Đang đánh thức máy chủ & nạp dữ liệu VNU-UET… (${elapsedSec}s)`;
      }
      setTimeout(() => { loadReadiness(attempt + 1); }, 2500);
      return;
    }
    byId("coverage").textContent = "Chưa đọc được thông tin nguồn. Dịch vụ có thể chưa sẵn sàng.";
    status.textContent = "Không kết nối được thông tin dữ liệu. Vui lòng thử lại sau.";
    if (startupStatus) startupStatus.textContent = "Máy chủ tạm thời chưa phản hồi. Bạn có thể thử kết nối lại.";
    if (startupRetry) startupRetry.hidden = false;
  } finally {
    if (timeout) clearTimeout(timeout);
  }
}

restorePersistedConversation();
updateComposerState();
loadReadiness();

function describeFailure(httpStatus, failure, waitSeconds) {
  const retryHint = Number.isFinite(waitSeconds) && waitSeconds > 0
    ? ""
    : " Bạn có thể bấm Thử lại.";
  if (httpStatus === 401 && failure.error === "staging_auth_required") {
    return {kind: "auth", message: "Phiên staging yêu cầu mã xác thực truy cập hợp lệ ở thanh bên.", statusText: "Yêu cầu mã xác thực staging."};
  }
  if (httpStatus === 502 && failure.error === "answer_validation_failed") {
    return {
      kind: "validation",
      message: "Câu trả lời AI chưa vượt qua kiểm tra nguồn nên chưa được hiển thị.",
      statusText: "Chưa có câu trả lời được kiểm chứng. Không tự động gửi lại yêu cầu.",
      suggestedSources: failure.suggested_sources,
    };
  }
  if (httpStatus === 429) {
    if (failure.error === "provider_rate_limit") {
      return {
        kind: "provider_rate",
        message: "Nhà cung cấp AI đang chạm hạn mức lượt gọi." + retryHint,
        statusText: "Hạn mức từ nhà cung cấp AI. Hãy chờ hết thời gian đếm ngược.",
      };
    }
    if (failure.error === "daily_limit") {
      return {
        kind: "app_limit",
        message: "Ứng dụng đã chạm hạn mức câu hỏi miễn phí trong ngày." + retryHint,
        statusText: "Hạn mức hằng ngày của ứng dụng đã hết.",
      };
    }
    if (failure.error === "busy" || failure.error === "global_rate") {
      return {
        kind: "app_busy",
        message: "Ứng dụng đang có nhiều lượt hỏi cùng lúc." + retryHint,
        statusText: "Hệ thống đang bận xử lý lượt khác.",
      };
    }
    return {
      kind: "app_rate",
      message: "Bạn đang gửi quá nhanh so với hạn mức theo phút của hệ thống (câu hỏi và ngữ cảnh vẫn được giữ nguyên)." + retryHint,
      statusText: "Tạm chạm hạn mức lượt hỏi theo phút.",
    };
  }
  if (failure.error === "admission_unavailable") {
    return {
      kind: "app_quota_store",
      message: "Hệ thống kiểm soát hạn mức của ứng dụng tạm thời gián đoạn." + retryHint,
      statusText: "Không kiểm tra được trạng thái hạn mức ứng dụng.",
    };
  }
  if (httpStatus === 503) {
    const code = failure.error_code;
    const message = code === "provider_overloaded" ? "Nhà cung cấp AI đang quá tải." + retryHint
      : code === "provider_timeout" ? "Nhà cung cấp AI phản hồi quá thời gian chờ." + retryHint
      : "Nhà cung cấp AI hiện chưa khả dụng." + retryHint;
    return {kind: "provider_error", message, statusText: "Lỗi kết nối nhà cung cấp AI, không phải câu trả lời."};
  }
  return {kind: "other", message: "Không thể xử lý yêu cầu." + retryHint, statusText: "Yêu cầu không thành công."};
}

async function sendQuestion(text, options = {}) {
  if (!text || activeRequest) return;
  const controller = new AbortController();
  const mySeq = ++requestSeq;
  const myEpoch = sessionEpoch;
  const isRetry = Boolean(options.existingTurn);
  setRequestState(isRetry ? REQUEST_STATES.RETRYING : REQUEST_STATES.LOADING, controller);
  const historySnapshot = Array.isArray(options.historySnapshot) ? [...options.historySnapshot] : [...userHistory];
  const yearSnapshot = options.yearSnapshot !== undefined ? options.yearSnapshot : year.value;
  const lastMetaSnapshot = options.lastTurnMeta !== undefined ? options.lastTurnMeta : lastTurnMeta;

  const timer = setTimeout(() => controller.abort("timeout"), 75000);
  welcome.hidden = true;
  conversation.hidden = false;
  if (!isRetry) {
    question.value = "";
    resizeQuestion();
  }
  status.textContent = isRetry ? "Đang thử lại câu hỏi…" : "Đang tìm nguồn và xử lý câu hỏi…";

  const turn = options.existingTurn || element("article", "answer", "");
  turn.className = "answer";
  turn.replaceChildren(element("h2", "", "CampusAI"), element("p", "", isRetry ? "Đang thử lại…" : "Đang tìm nguồn…"));
  const entry = options.turnEntry || {
    question: text,
    yearSnapshot,
    historySnapshot,
    lastTurnMeta: lastMetaSnapshot,
    retryCount: 0,
    kind: "pending",
  };
  if (isRetry) {
    entry.retryCount = Number(entry.retryCount || 0) + 1;
  }
  if (!options.turnEntry) {
    turnLog.push(entry);
    conversation.append(element("p", "user", text), turn);
  }
  saveSessionState();
  chat.scrollTop = chat.scrollHeight;

  const reqStartMs = performance.now();
  try {
    const response = await fetch(apiUrl("/api/query"), {
      credentials: "omit", cache: "no-store",
      method: "POST", headers: apiHeaders({"Content-Type": "application/json"}),
      body: buildBoundedQueryBody({
        question: text,
        history: historySnapshot,
        admissionYear: yearSnapshot,
        lastTurnMeta: lastMetaSnapshot,
      }),
      signal: controller.signal,
    });
    if (mySeq !== requestSeq || myEpoch !== sessionEpoch) return;
    if (!response.ok) {
      const failure = await response.json().catch(() => ({}));
      if (mySeq !== requestSeq || myEpoch !== sessionEpoch) return;
      const headerWait = Number(response.headers.get("Retry-After"));
      const bodyWait = Number(failure.retry_after_seconds);
      const waitSeconds = Number.isFinite(headerWait) && headerWait > 0 ? headerWait
        : Number.isFinite(bodyWait) && bodyWait > 0 ? bodyWait : 0;
      const detail = describeFailure(response.status, failure, waitSeconds);
      if (detail.kind === "auth") promptStagingUnlock(byId("coverage"), "Mã staging không khớp hoặc đã hết phiên. ");
      const errPayload = {
        message: detail.message,
        waitSeconds,
        retryReadyAt: waitSeconds > 0 ? Date.now() + waitSeconds * 1000 : 0,
        suggestedSources: detail.suggestedSources,
      };
      entry.kind = "error";
      entry.error = errPayload;
      if (activeRequest === controller) setRequestState(REQUEST_STATES.ERROR, null);
      status.textContent = detail.statusText;
      renderErrorTurn(turn, entry, errPayload);
      saveSessionState();
      return;
    }
    const result = await response.json();
    if (mySeq !== requestSeq || myEpoch !== sessionEpoch) return;
    if (typeof result.answer !== "string" || !Array.isArray(result.citations) ||
        !["answered", "clarification", "insufficient_evidence"].includes(result.status)) {
      throw new Error("invalid_response");
    }
    if ((result.status === "answered" || result.status === "clarification") && result.policy_reason !== "vague_clarify") {
      const nextHist = [...historySnapshot, {role: "user", content: text}];
      const ansClip = assistantHistoryText(result);
      if (ansClip) nextHist.push({role: "assistant", content: ansClip});
      userHistory = nextHist;
      while (userHistory.length > 8 || userHistory.reduce((n, item) => n + item.content.length, 0) > 8000) {
        userHistory.shift();
      }
    }
    if (result.status === "answered") {
      lastTurnMeta = buildCompactLastTurnMeta(result);
    }
    entry.kind = "success";
    entry.result = result;
    delete entry.error;
    const providerWait = Number(result.retry_after_seconds);
    entry.retryReadyAt = result.degraded_fallback && Number.isFinite(providerWait) && providerWait > 0
      ? Date.now() + providerWait * 1000 : 0;
    if (activeRequest === controller) setRequestState(REQUEST_STATES.SUCCESS, null);
    turn.dataset.clientLatencyMs = String(Math.max(0, Math.round(performance.now() - reqStartMs)));
    status.textContent = result.degraded_fallback
      ? (result.citations.length
        ? "Đã hiển thị trích nguồn xác minh (chế độ dự phòng khi hệ thống AI tạm giới hạn)."
        : "AI tạm gián đoạn. Bạn có thể thử lại.")
      : result.status === "answered" ? "Đã nhận câu trả lời."
      : result.status === "clarification" ? "Cần làm rõ câu hỏi." : "Chưa đủ nguồn đã xác minh.";
    renderSuccessTurn(turn, result, entry);
    saveSessionState();
  } catch (error) {
    if (myEpoch !== sessionEpoch) return;
    const isStop = controller.signal.reason === "stop";
    if (!isStop && mySeq !== requestSeq) return;
    const msg = isStop ? "Đã dừng chờ. Yêu cầu có thể vẫn đang xử lý ở máy chủ."
      : controller.signal.reason === "timeout" ? "Quá thời gian chờ. Yêu cầu có thể vẫn đang xử lý ở máy chủ."
      : error.message === "invalid_response" ? "Dịch vụ trả về dữ liệu không hợp lệ. Vui lòng thử lại sau."
      : "Không kết nối được dịch vụ. Kiểm tra kết nối mạng và thử lại sau.";
    const errPayload = {message: msg, waitSeconds: 0};
    entry.kind = "error";
    entry.error = errPayload;
    if (activeRequest === controller) {
      setRequestState(isStop ? REQUEST_STATES.ABORTED : REQUEST_STATES.ERROR, null);
    }
    renderErrorTurn(turn, entry, errPayload);
    status.textContent = msg;
    saveSessionState();
  } finally {
    clearTimeout(timer);
    if (activeRequest === controller) {
      setRequestState(requestState === REQUEST_STATES.LOADING || requestState === REQUEST_STATES.RETRYING ? REQUEST_STATES.IDLE : requestState, null);
    }
    if (myEpoch === sessionEpoch) {
      chat.scrollTop = chat.scrollHeight;
    }
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text || activeRequest) return;
  sendQuestion(text);
});
