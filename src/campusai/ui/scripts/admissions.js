const byId = (id) => document.getElementById(id);
const [form, question, year, send, welcome, conversation, chat, sidebar, menu] =
  ["composer", "question", "year", "send", "welcome", "conversation", "chat", "sidebar", "menu"].map(byId);
let activeRequest = null;

function showMenu(open) {
  sidebar.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
}

function element(tag, className, content) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = content;
  return node;
}

function sourceLink(citation, index) {
  let url;
  try {
    url = new URL(citation.attachment_url || citation.url);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || !["uet.vnu.edu.vn", "tuyensinh.uet.vnu.edu.vn", "vnu.edu.vn"].includes(url.hostname)) {
    return null;
  }
  if (Number.isInteger(citation.page)) url.hash = "page=" + citation.page;
  else if (citation.section_id) url.hash = citation.section_id;
  const location = citation.page ? " · Trang " + citation.page : "";
  const link = element("a", "source", "[" + index + "] " + url.hostname + location + " ↗");
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

menu.addEventListener("click", () => showMenu(!sidebar.classList.contains("open")));
document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    question.value = button.dataset.question;
    showMenu(false);
    question.focus();
  });
});
byId("new-chat").addEventListener("click", () => {
  activeRequest?.abort();
  activeRequest = null;
  conversation.replaceChildren();
  conversation.hidden = true;
  welcome.hidden = false;
  question.value = "";
  send.disabled = false;
  showMenu(false);
  question.focus();
});

fetch("/ready").then((response) => response.ok ? response.json() : null).then((data) => {
  for (const value of data?.years || []) {
    const option = element("option", "", data.provisional_years.includes(value) ? value + " · Dự kiến" : String(value));
    option.value = String(value);
    year.append(option);
  }
}).catch(() => {});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text || activeRequest) return;
  const controller = new AbortController();
  activeRequest = controller;
  send.disabled = true;
  welcome.hidden = true;
  conversation.hidden = false;
  question.value = "";
  const turn = element("article", "answer", "");
  turn.append(element("h2", "", "CampusAI"));
  const message = element("p", "", "Đang tìm nguồn…");
  turn.append(message);
  conversation.append(element("p", "user", text), turn);
  chat.scrollTop = chat.scrollHeight;
  try {
    const response = await fetch("/api/query", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question: text, ...(year.value ? {admission_year: Number(year.value)} : {})}),
      signal: controller.signal,
    });
    if (!response.ok) {
      message.textContent = response.status === 429 ? "Đang có nhiều yêu cầu. Vui lòng thử lại sau." : "Chưa thể trả lời. Vui lòng thử lại sau.";
      return;
    }
    const result = await response.json();
    message.textContent = result.answer;
    const links = (result.citations || []).map((citation, index) => sourceLink(citation, index + 1)).filter(Boolean);
    if (links.length) turn.append(element("h2", "", "Nguồn tham khảo"), ...links);
  } catch {
    if (!controller.signal.aborted) message.textContent = "Không kết nối được. Vui lòng thử lại.";
  } finally {
    if (activeRequest === controller) {
      activeRequest = null;
      send.disabled = false;
      chat.scrollTop = chat.scrollHeight;
    }
  }
});
