// chatId changes whenever the chat is reset, so late answers can be discarded.
const state = { documentName: null, conversationId: null, chatId: 0 };
const elements = {
  uploadForm: document.querySelector("#upload-form"), file: document.querySelector("#invoice-file"), fileLabel: document.querySelector("#file-label"), dropZone: document.querySelector("#drop-zone"), analyze: document.querySelector("#analyze-button"), status: document.querySelector("#invoice-status"), empty: document.querySelector("#invoice-empty"), result: document.querySelector("#invoice-result"), metrics: document.querySelector("#metric-grid"), details: document.querySelector("#detail-list"), lineItems: document.querySelector("#line-items"), warnings: document.querySelector("#warnings"), documentSelect: document.querySelector("#document-select"), chat: document.querySelector("#chat-messages"), chatForm: document.querySelector("#chat-form"), question: document.querySelector("#question"), send: document.querySelector("#send-button"), reset: document.querySelector("#new-chat-button")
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
async function request(url, options) { const response = await fetch(url, options); if (!response.ok) { const body = await response.json().catch(() => ({})); const error = new Error(body.detail || "Request failed."); error.status = response.status; throw error; } return response.json(); }
async function loadDocuments(selectedDocument = state.documentName) { try { const data = await request("/api/documents"); elements.documentSelect.innerHTML = '<option value="">Select an indexed document</option>'; data.documents.forEach((documentName) => { const option = new Option(documentName, documentName, false, documentName === selectedDocument); elements.documentSelect.add(option); }); elements.documentSelect.disabled = false; } catch (error) { console.error("Unable to load indexed documents:", error); } }
elements.file.addEventListener("change", () => { const [file] = elements.file.files; elements.fileLabel.textContent = file ? file.name : "Choose an invoice or drop it here"; });
["dragenter", "dragover"].forEach(eventName => elements.dropZone.addEventListener(eventName, event => { event.preventDefault(); elements.dropZone.classList.add("is-dragging"); })); ["dragleave", "drop"].forEach(eventName => elements.dropZone.addEventListener(eventName, event => { event.preventDefault(); elements.dropZone.classList.remove("is-dragging"); })); elements.dropZone.addEventListener("drop", event => { elements.file.files = event.dataTransfer.files; elements.file.dispatchEvent(new Event("change")); });
elements.uploadForm.addEventListener("submit", async event => { event.preventDefault(); const file = elements.file.files[0]; if (!file) return; elements.analyze.disabled = true; setStatus("Analyzing"); try { const form = new FormData(); form.append("file", file); const data = await request("/api/documents/analyze-foundry", { method: "POST", body: form }); state.documentName = data.document_name; state.conversationId = null; elements.question.disabled = false; elements.send.disabled = false; showInvoice(data); clearChat(); await loadDocuments(data.document_name); setStatus("Ready", "ready"); } catch (error) { setStatus("Analysis failed", "error"); alert(error.message); } finally { elements.analyze.disabled = false; } });
elements.documentSelect.addEventListener("change", () => { state.documentName = elements.documentSelect.value || null; state.conversationId = null; elements.question.disabled = !state.documentName; elements.send.disabled = !state.documentName; clearChat(); });
elements.chatForm.addEventListener("submit", async event => { event.preventDefault(); const question = elements.question.value.trim(); if (!question) return; const chatId = state.chatId; addMessage(question, "user"); elements.question.value = ""; elements.send.disabled = true; const processing = addProcessingMessage(); try { const data = await request("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, conversation_id: state.conversationId, document_name: state.documentName }) }); if (chatId !== state.chatId) return; state.conversationId = data.conversation_id; processing.remove(); const answer = data.answer || "No answer returned."; addMessage(answer, "assistant", getCitedSources(answer, data.sources || [])); } catch (error) { if (chatId !== state.chatId) return; if (error.status === 409) state.conversationId = null; processing.remove(); addMessage(`Error: ${error.message}`, "assistant"); } finally { if (chatId === state.chatId) { elements.send.disabled = false; elements.question.focus(); } } });
elements.reset.addEventListener("click", clearChat);
loadDocuments();
lucide.createIcons();
