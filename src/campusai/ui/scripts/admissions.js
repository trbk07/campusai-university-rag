const byId = (id) => document.getElementById(id);
const [form, question, year, send, stop, welcome, conversation, chat, sidebar, menu, backdrop, status] =
  ["composer", "question", "year", "send", "stop", "welcome", "conversation", "chat", "sidebar", "menu", "backdrop", "service-status"].map(byId);
// Static builds set an exact HTTPS API origin; local serving keeps same-origin.
const apiOrigin = document.documentElement.dataset.apiOrigin || "";
const apiUrl = (path) => apiOrigin + path;
const main = document.querySelector("main");
const mobile = window.matchMedia("(max-width: 899px)");
let activeRequest = null;
let userHistory = [];
let stagingToken = "";

function apiHeaders(extra = {}) {
  return stagingToken ? {...extra, "X-Staging-Token": stagingToken} : {...extra};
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
  node.className = className;
  node.textContent = content;
  return node;
}

function resizeQuestion() {
  question.style.height = "auto";
  question.style.height = Math.min(question.scrollHeight, 144) + "px";
}

function sourceCard(citation, index) {
  let url;
  try { url = new URL(citation.attachment_url || citation.url); } catch { return null; }
  if (url.protocol !== "https:" || url.username || url.password ||
      !["uet.vnu.edu.vn", "tuyensinh.uet.vnu.edu.vn", "vnu.edu.vn"].includes(url.hostname)) return null;
  if (Number.isInteger(citation.page) && citation.page > 0) url.hash = "page=" + citation.page;
  else if (citation.section_id) url.hash = citation.section_id;
  const card = element("div", "source", "");
  const link = element("a", "source-title", "[" + index + "] " + (citation.title || "Thông báo tuyển sinh UET"));
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const fragments = Array.isArray(citation.fragments) ? citation.fragments.filter((fragment) =>
    Number.isInteger(fragment.page) && fragment.page > 0 && typeof fragment.content === "string") : [];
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
  } else excerpt.append(element("p", "", citation.excerpt || ""));
  card.append(excerpt);
  return card;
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
question.addEventListener("input", resizeQuestion);
question.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault(); form.requestSubmit();
  }
});
document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    question.value = button.dataset.question;
    resizeQuestion(); showMenu(false); question.focus();
  });
});
byId("new-chat").addEventListener("click", () => {
  activeRequest?.abort("reset");
  activeRequest = null;
  userHistory = [];
  conversation.replaceChildren();
  conversation.hidden = true;
  welcome.hidden = false;
  question.value = "";
  resizeQuestion();
  send.disabled = false;
  stop.hidden = true;
  status.textContent = "Đã xóa cuộc trò chuyện trong tab này.";
  showMenu(false); question.focus();
});
stop.addEventListener("click", () => activeRequest?.abort("stop"));

const topics = {cutoff: "điểm chuẩn", tuition: "học phí", scholarships: "học bổng", contact: "liên hệ",
  programmes: "ngành/chỉ tiêu", methods: "phương thức",
  entry_threshold: "ngưỡng đầu vào", enrolment: "nhập học", applications: "đăng ký", hsa_exam: "kỳ thi HSA dự kiến"};
async function loadReadiness(attempt = 0) {
  try {
    const response = await fetch(apiUrl("/ready"), {credentials: "omit", cache: "no-store", headers: apiHeaders()});
    if (response.status === 401 || response.status === 403) {
      status.textContent = "Yêu cầu mã xác thực truy cập staging để kiểm tra dữ liệu.";
      promptStagingUnlock(byId("coverage"), "Phiên kiểm thử này đang khóa truy cập. ");
      return;
    }
    if (!response.ok) throw new Error(response.status >= 500 ? "warming" : "readiness");
    const data = await response.json();
    if (!Array.isArray(data.years)) throw new Error("readiness");
    const provisional = data.provisional_years || [];
    for (const value of data.years) {
      const suffix = provisional.includes(value) ? " · Dự kiến" : value === data.latest_official_year ? " · Mới nhất" : " · Lịch sử";
      const option = element("option", "", value + suffix);
      option.value = String(value); year.append(option);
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
  } catch (error) {
    if (attempt < 15 && (!error || error.message !== "readiness")) {
      byId("coverage").textContent = "Đang khởi động lại máy chủ miễn phí từ trạng thái nghỉ…";
      status.textContent = "Đang đánh thức máy chủ (có thể mất 30–60 giây cho lượt đầu)…";
      setTimeout(() => { loadReadiness(attempt + 1); }, 4000);
      return;
    }
    byId("coverage").textContent = "Chưa đọc được thông tin nguồn. Dịch vụ có thể chưa sẵn sàng.";
    status.textContent = "Không kết nối được thông tin dữ liệu. Vui lòng thử lại sau.";
  }
}
loadReadiness();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text || activeRequest) return;
  const controller = new AbortController();
  activeRequest = controller;
  const timer = setTimeout(() => controller.abort("timeout"), 75000);
  send.disabled = true; stop.hidden = false;
  welcome.hidden = true; conversation.hidden = false;
  question.value = ""; resizeQuestion();
  status.textContent = "Đang tìm nguồn và xử lý câu hỏi…";
  const turn = element("article", "answer", "");
  turn.append(element("h2", "", "CampusAI"));
  const message = element("p", "", "Đang tìm nguồn…");
  turn.append(message);
  conversation.append(element("p", "user", text), turn);
  chat.scrollTop = chat.scrollHeight;
  try {
    const response = await fetch(apiUrl("/api/query"), {
      credentials: "omit", cache: "no-store",
      method: "POST", headers: apiHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({question: text, history: userHistory,
        ...(year.value ? {admission_year: Number(year.value)} : {})}),
      signal: controller.signal,
    });
    if (activeRequest !== controller) return;
    if (!response.ok) {
      const failure = await response.json().catch(() => ({}));
      const wait = Number(response.headers.get("Retry-After"));
      const retry = Number.isFinite(wait) && wait > 0 ? " Thử lại sau " + Math.ceil(wait) + " giây." : " Vui lòng thử lại sau.";
      const stagingAuth = response.status === 401 && failure.error === "staging_auth_required";
      const validationFailed = response.status === 502 && failure.error === "answer_validation_failed";
      const overloaded = response.status === 503 && failure.error_code === "provider_overloaded";
      const providerTimeout = response.status === 503 && failure.error_code === "provider_timeout";
      message.textContent = stagingAuth ? "Phiên staging yêu cầu mã xác thực truy cập hợp lệ ở thanh bên." :
        overloaded ? "Nhà cung cấp AI đang quá tải." + retry :
        providerTimeout ? "Nhà cung cấp AI phản hồi quá thời gian chờ." + retry :
        validationFailed ? "Câu trả lời AI chưa vượt qua kiểm tra nguồn nên chưa được hiển thị." :
        response.status === 429 ? "Dịch vụ đang bận hoặc đã chạm hạn mức." + retry :
        failure.error === "admission_unavailable" ? "Hệ thống kiểm soát hạn mức tạm thời không khả dụng." + retry :
        response.status === 503 ? "Nhà cung cấp AI hiện chưa khả dụng." + retry : "Không thể xử lý yêu cầu." + retry;
      if (stagingAuth) promptStagingUnlock(byId("coverage"), "Mã staging không khớp hoặc đã hết phiên. ");
      turn.classList.add("error");
      status.textContent = validationFailed ? "Chưa có câu trả lời được kiểm chứng. Không tự động gửi lại yêu cầu." :
        "Yêu cầu không thành công. Đây là lỗi dịch vụ, không phải câu trả lời.";
      return;
    }
    const result = await response.json();
    if (activeRequest !== controller) return;
    if (typeof result.answer !== "string" || !Array.isArray(result.citations) ||
        !["answered", "clarification", "insufficient_evidence"].includes(result.status)) throw new Error("invalid_response");
    if (result.status === "answered") {
      userHistory.push({role: "user", content: text});
      while (userHistory.length > 4 || userHistory.reduce((n, turn) => n + turn.content.length, 0) > 2500) userHistory.shift();
    }
    message.textContent = result.answer;
    if (result.year) turn.append(element("p", "answer-year", "Năm áp dụng: " + result.year));
    if (result.status !== "answered") turn.classList.add("notice");
    const cards = result.citations.map((citation, index) => sourceCard(citation, index + 1)).filter(Boolean);
    if (cards.length) turn.append(element("h2", "", "Nguồn tham khảo"), ...cards);
    const copy = element("button", "copy", "Sao chép câu trả lời");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try {
        const sources = [...new Set(cards.flatMap((card) => [...card.querySelectorAll("a")].map((link) => link.href)))];
        await navigator.clipboard.writeText([result.answer, ...sources].join("\n\n"));
        status.textContent = "Đã sao chép câu trả lời và liên kết nguồn.";
      } catch {
        status.textContent = "Trình duyệt chưa cho phép sao chép. Bạn có thể chọn văn bản để sao chép.";
      }
    });
    turn.append(copy);
    status.textContent = result.status === "answered" ? "Đã nhận câu trả lời." :
      result.status === "clarification" ? "Cần làm rõ câu hỏi." : "Chưa đủ nguồn đã xác minh.";
  } catch (error) {
    if (activeRequest !== controller) return;
    turn.classList.add("error");
    message.textContent = controller.signal.reason === "stop" ? "Đã dừng chờ. Yêu cầu có thể vẫn đang xử lý ở máy chủ." :
      controller.signal.reason === "timeout" ? "Quá thời gian chờ. Yêu cầu có thể vẫn đang xử lý ở máy chủ." :
      error.message === "invalid_response" ? "Dịch vụ trả về dữ liệu không hợp lệ. Vui lòng thử lại sau." :
      "Không kết nối được dịch vụ. Kiểm tra kết nối mạng và thử lại sau.";
    status.textContent = message.textContent;
  } finally {
    clearTimeout(timer);
    if (activeRequest === controller) {
      activeRequest = null; send.disabled = false; stop.hidden = true;
      chat.scrollTop = chat.scrollHeight;
    }
  }
});
