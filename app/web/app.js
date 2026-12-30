// chatId changes whenever the chat is reset, so late answers can be discarded.
const state = { documentName: null, conversationId: null, chatId: 0, shownDocument: null, invoices: [] };
const elements = {
  uploadForm: document.querySelector("#upload-form"), file: document.querySelector("#invoice-file"), fileLabel: document.querySelector("#file-label"), dropZone: document.querySelector("#drop-zone"), analyze: document.querySelector("#analyze-button"), status: document.querySelector("#invoice-status"), empty: document.querySelector("#invoice-empty"), result: document.querySelector("#invoice-result"), metrics: document.querySelector("#metric-grid"), details: document.querySelector("#detail-list"), lineItems: document.querySelector("#line-items"), warnings: document.querySelector("#warnings"), documentSelect: document.querySelector("#document-select"), chat: document.querySelector("#chat-messages"), chatForm: document.querySelector("#chat-form"), question: document.querySelector("#question"), send: document.querySelector("#send-button"), reset: document.querySelector("#new-chat-button"), remove: document.querySelector("#delete-button"), notice: document.querySelector("#upload-notice"), libraryCount: document.querySelector("#library-count"), libraryEmpty: document.querySelector("#library-empty"), libraryScroll: document.querySelector("#library-scroll"), libraryRows: document.querySelector("#library-rows")
};

function currency(value, code) {
  if (value == null) return "Not available";
  try {
    return new Intl.NumberFormat("en-GB", { style: "currency", currency: code, maximumFractionDigits: 2 }).format(value);
  } catch {
    // Missing or unrecognised currency: show the number with whatever text we have.
    const amount = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
    return code ? `${code} ${amount}` : amount;
  }
}
// Invoice text is untrusted, so it is only ever added as text, never as HTML.
function createElement(tag, content = "", className = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...[content].flat());
  return node;
}
function getCitedSources(answer, sources) {
  const cited = new Set((answer.match(/\[Sources?[^\]]*\]/gi) || []).flatMap(citation => citation.match(/\d+/g) || []).map(Number));
  return sources.filter(source => cited.has(source.source));
}
function setStatus(text, mode = "") { elements.status.textContent = text; elements.status.className = `status-pill ${mode}`; }
function addMessage(text, role, sources = []) { const node = document.createElement("article"); node.className = `message ${role}`; node.textContent = text; if (sources.length) { const sourceList = document.createElement("div"); sourceList.className = "sources"; sources.forEach((source) => { const chip = document.createElement("span"); chip.className = "source-chip"; chip.textContent = `Source ${source.source}: ${source.documentName} p.${source.pageNumber}`; sourceList.append(chip); }); node.append(sourceList); } elements.chat.append(node); elements.chat.scrollTop = elements.chat.scrollHeight; return node; }
function addProcessingMessage() { const node = document.createElement("article"); node.className = "message assistant processing"; node.innerHTML = "Searching the document<span class=\"loading-dots\"><i></i><i></i><i></i></span>"; elements.chat.append(node); elements.chat.scrollTop = elements.chat.scrollHeight; return node; }
function clearChat() { state.conversationId = null; state.chatId += 1; elements.send.disabled = !state.documentName; elements.chat.innerHTML = ""; addMessage("New conversation ready. Ask a question about the selected invoice.", "assistant"); }
function showInvoice(data) {
  const invoice = data.invoice;
  const code = invoice.currency;
  elements.empty.hidden = true;
  elements.result.hidden = false;

  const metrics = [["Total", invoice.total], ["Outstanding", invoice.outstanding_balance], ["Paid", invoice.amount_paid]];
  elements.metrics.replaceChildren(...metrics.map(([label, value]) =>
    createElement("div", [createElement("span", label), createElement("strong", currency(value, code))], "metric")));

  const fields = [["Invoice number", invoice.invoice_number], ["Invoice date", invoice.invoice_date], ["Due date", invoice.due_date], ["Vendor", invoice.vendor], ["Customer", invoice.customer], ["Payment status", invoice.payment_status], ["Payment terms", invoice.payment_terms], ["Tax", currency(invoice.tax, code)]];
  elements.details.replaceChildren(...fields.map(([label, value]) =>
    createElement("div", [createElement("dt", label), createElement("dd", value ?? "Not available")])));

  const rows = (invoice.line_items || []).map(item =>
    createElement("tr", [item.description || "-", String(item.quantity ?? "-"), currency(item.amount, code)].map(cell => createElement("td", cell))));
  elements.lineItems.replaceChildren();
  if (rows.length) {
    const header = createElement("tr", ["Description", "Qty", "Amount"].map(label => createElement("th", label)));
    elements.lineItems.append(createElement("h3", "Line items"), createElement("table", [createElement("thead", header), createElement("tbody", rows)], "line-table"));
  }

  elements.warnings.replaceChildren(...(data.validation.warnings || []).map(warning => createElement("p", warning)));
}
function selectDocument(documentName) {
  state.documentName = documentName || null;
  elements.question.disabled = !state.documentName;
  elements.remove.disabled = !state.documentName;
  markSelected();
  clearChat();
}
async function deleteSelectedDocument() {
  const documentName = state.documentName;
  if (!documentName || !confirm(`Delete "${documentName}"?\n\nIts saved details will be permanently removed.`)) return;
  elements.remove.disabled = true;
  try {
    await request(`/api/documents?document_name=${encodeURIComponent(documentName)}`, { method: "DELETE" });
    // Update the list here: the search index can take a moment to catch up.
    state.invoices = state.invoices.filter(invoice => invoice.document_name !== documentName);
    if (state.shownDocument === documentName) {
      state.shownDocument = null;
      elements.result.hidden = true;
      elements.empty.hidden = false;
      setStatus("Waiting for upload");
    }
    if (state.documentName === documentName) selectDocument(null);
    renderInvoices();
  } catch (error) {
    alert(error.message);
  } finally {
    elements.remove.disabled = !state.documentName;
  }
}
async function request(url, options) { const response = await fetch(url, options); if (!response.ok) { const body = await response.json().catch(() => ({})); const error = new Error(body.detail || "Request failed."); error.status = response.status; throw error; } return response.json(); }
function renderInvoices() {
  const count = state.invoices.length;
  elements.libraryCount.textContent = `${count} ${count === 1 ? "invoice" : "invoices"}`;
  elements.libraryEmpty.textContent = "No invoices uploaded yet.";
  elements.libraryEmpty.hidden = count > 0;
  elements.libraryScroll.hidden = count === 0;
  elements.libraryRows.replaceChildren(...state.invoices.map(invoice => {
    const select = createElement("button", invoice.document_name);
    select.type = "button";
    select.addEventListener("click", () => selectDocument(invoice.document_name));
    const cells = [invoice.invoice_number || "-", invoice.vendor || "-", invoice.invoice_date || "-", invoice.total == null ? "-" : currency(invoice.total, invoice.currency), select];
    const row = createElement("tr", cells.map(cell => createElement("td", cell)));
    row.dataset.documentName = invoice.document_name;
    return row;
  }));
  elements.documentSelect.replaceChildren(new Option("Select an indexed document", ""), ...state.invoices.map(invoice => new Option(invoice.document_name, invoice.document_name)));
  elements.documentSelect.disabled = false;
  markSelected();
  updateUploadNotice();
}
function markSelected() {
  elements.documentSelect.value = state.documentName || "";
  [...elements.libraryRows.rows].forEach(row => row.classList.toggle("is-selected", row.dataset.documentName === state.documentName));
}
function updateUploadNotice() {
  const file = elements.file.files[0];
  const isUploaded = Boolean(file) && file.name !== state.shownDocument && state.invoices.some(invoice => invoice.document_name === file.name);
  elements.notice.hidden = !isUploaded;
  elements.notice.textContent = isUploaded ? `"${file.name}" is already uploaded. You can select it in the list below instead.` : "";
}
// The search index can take a moment to catch up after an upload, so the
// invoice that was just uploaded is passed in and added if it is missing.
async function loadInvoices(uploaded = null) {
  try {
    state.invoices = (await request("/api/documents")).invoices;
  } catch (error) {
    console.error("Unable to load uploaded invoices:", error);
    if (!uploaded) {
      elements.libraryCount.textContent = "Unavailable";
      elements.libraryEmpty.textContent = "Your uploaded invoices could not be loaded. Refresh the page to try again.";
      elements.libraryEmpty.hidden = false;
      return;
    }
  }
  if (uploaded) {
    state.invoices = [...state.invoices.filter(invoice => invoice.document_name !== uploaded.document_name), { ...uploaded.invoice, document_name: uploaded.document_name }];
    state.invoices.sort((first, second) => first.document_name.localeCompare(second.document_name));
  }
  renderInvoices();
}
elements.file.addEventListener("change", () => { const [file] = elements.file.files; elements.fileLabel.textContent = file ? file.name : "Choose an invoice or drop it here"; updateUploadNotice(); });
["dragenter", "dragover"].forEach(eventName => elements.dropZone.addEventListener(eventName, event => { event.preventDefault(); elements.dropZone.classList.add("is-dragging"); })); ["dragleave", "drop"].forEach(eventName => elements.dropZone.addEventListener(eventName, event => { event.preventDefault(); elements.dropZone.classList.remove("is-dragging"); })); elements.dropZone.addEventListener("drop", event => { elements.file.files = event.dataTransfer.files; elements.file.dispatchEvent(new Event("change")); });
elements.uploadForm.addEventListener("submit", async event => { event.preventDefault(); const file = elements.file.files[0]; if (!file) return; elements.analyze.disabled = true; setStatus("Analyzing"); try { const form = new FormData(); form.append("file", file); const data = await request("/api/documents/analyze-foundry", { method: "POST", body: form }); state.shownDocument = data.document_name; showInvoice(data); selectDocument(data.document_name); await loadInvoices(data); setStatus("Ready", "ready"); } catch (error) { setStatus("Analysis failed", "error"); alert(error.message); } finally { elements.analyze.disabled = false; } });
elements.documentSelect.addEventListener("change", () => { selectDocument(elements.documentSelect.value); });
elements.chatForm.addEventListener("submit", async event => { event.preventDefault(); const question = elements.question.value.trim(); if (!question) return; const chatId = state.chatId; addMessage(question, "user"); elements.question.value = ""; elements.send.disabled = true; const processing = addProcessingMessage(); try { const data = await request("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, conversation_id: state.conversationId, document_name: state.documentName }) }); if (chatId !== state.chatId) return; state.conversationId = data.conversation_id; processing.remove(); const answer = data.answer || "No answer returned."; addMessage(answer, "assistant", getCitedSources(answer, data.sources || [])); } catch (error) { if (chatId !== state.chatId) return; if (error.status === 409) state.conversationId = null; processing.remove(); addMessage(`Error: ${error.message}`, "assistant"); } finally { if (chatId === state.chatId) { elements.send.disabled = false; elements.question.focus(); } } });
elements.reset.addEventListener("click", clearChat);
elements.remove.addEventListener("click", deleteSelectedDocument);
loadInvoices();
lucide.createIcons();
