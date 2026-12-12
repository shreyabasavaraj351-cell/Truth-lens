const DEFAULT_BACKEND = "http://localhost:8000";

const resultArea = document.getElementById("result-area");
const quickText = document.getElementById("quick-text");
const checkBtn = document.getElementById("check-btn");
const backendUrlInput = document.getElementById("backend-url");
const saveUrlBtn = document.getElementById("save-url");
const saveStatus = document.getElementById("save-status");

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderCheck(state) {
  if (!state) return;

  if (state.status === "loading") {
    resultArea.innerHTML = `<p class="muted">Checking ${escapeHtml(state.kind)} with TruthLens...</p>`;
    return;
  }

  if (state.status === "error") {
    resultArea.innerHTML = `<p class="error">${escapeHtml(state.error)}</p>`;
    return;
  }

  if (state.status === "done" && state.result) {
    const r = state.result;
    const cls = r.verdict === "Fake" ? "fake" : r.verdict === "Real" ? "real" : "uncertain";
    const symbol = r.verdict === "Fake" ? "✕" : r.verdict === "Real" ? "✓" : "?";
    const fillColor = r.verdict === "Fake" ? "#ef4444" : r.verdict === "Real" ? "#22c55e" : "#f59e0b";
    const topReasons = (r.reasons || []).slice(0, 4);

    const reasonsHtml = topReasons.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
    const targetHtml = state.target
      ? `<p class="target-preview">${escapeHtml(state.target)}</p>`
      : "";

    resultArea.innerHTML = `
      <div class="verdict-row">
        <span class="badge ${cls}"><span aria-hidden="true">${symbol}</span> ${escapeHtml(r.verdict)}</span>
        <span class="conf">${Number(r.confidence || 0)}% confidence</span>
      </div>
      <div class="bar-track" role="progressbar" aria-valuenow="${Number(r.confidence || 0)}" aria-valuemin="0" aria-valuemax="100">
        <div class="bar-fill" style="width:${Number(r.confidence || 0)}%;background:${fillColor}"></div>
      </div>
      ${targetHtml}
      <ul class="reasons">${reasonsHtml}</ul>
    `;
  }
}

async function init() {
  chrome.action.setBadgeText({ text: "" });
  const sync = await chrome.storage.sync.get({ backendUrl: DEFAULT_BACKEND });
  backendUrlInput.value = sync.backendUrl || DEFAULT_BACKEND;

  const local = await chrome.storage.local.get("lastCheck");
  if (local.lastCheck) {
    renderCheck(local.lastCheck);
  }
}

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.lastCheck) {
    renderCheck(changes.lastCheck.newValue);
  }
});

saveUrlBtn.addEventListener("click", async () => {
  const val = backendUrlInput.value.trim().replace(/\/+$/, "") || DEFAULT_BACKEND;
  backendUrlInput.value = val;
  await chrome.storage.sync.set({ backendUrl: val });
  saveStatus.textContent = "Saved!";
  setTimeout(() => {
    saveStatus.textContent = "";
  }, 2000);
});

checkBtn.addEventListener("click", async () => {
  const text = quickText.value.trim();
  if (text.length < 10) {
    renderCheck({ status: "error", error: "Please enter at least 10 characters." });
    return;
  }

  checkBtn.disabled = true;
  renderCheck({ status: "loading", kind: "text" });
  try {
    const sync = await chrome.storage.sync.get({ backendUrl: DEFAULT_BACKEND });
    const base = (sync.backendUrl || DEFAULT_BACKEND).replace(/\/+$/, "");
    const res = await fetch(`${base}/check-text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Check failed");
    const state = { status: "done", kind: "text", target: text.slice(0, 240), result: data };
    await chrome.storage.local.set({ lastCheck: state });
    renderCheck(state);
  } catch (err) {
    renderCheck({ status: "error", error: err.message || "Could not reach backend." });
  } finally {
    checkBtn.disabled = false;
  }
});

init();
