const DEFAULT_BACKEND = "http://localhost:8000";

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "truthlens-text",
      title: "Check with TruthLens",
      contexts: ["selection"],
    });
    chrome.contextMenus.create({
      id: "truthlens-image",
      title: "Check with TruthLens",
      contexts: ["image"],
    });
  });
});

async function getBackendUrl() {
  const data = await chrome.storage.sync.get({ backendUrl: DEFAULT_BACKEND });
  return (data.backendUrl || DEFAULT_BACKEND).replace(/\/+$/, "");
}

function setBadge(text, color) {
  chrome.action.setBadgeText({ text });
  if (color) {
    chrome.action.setBadgeBackgroundColor({ color });
  }
}

async function checkText(text) {
  const base = await getBackendUrl();
  const res = await fetch(`${base}/check-text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail || `Backend returned ${res.status}`);
  return body;
}

async function checkImage(srcUrl) {
  const base = await getBackendUrl();
  const imgRes = await fetch(srcUrl);
  if (!imgRes.ok) throw new Error(`Could not download image (${imgRes.status})`);
  const blob = await imgRes.blob();
  const ext = (blob.type && blob.type.split("/")[1]) || "jpg";
  const form = new FormData();
  form.append("file", blob, `image.${ext}`);
  form.append("caption", "");

  const res = await fetch(`${base}/check-media`, { method: "POST", body: form });
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail || `Backend returned ${res.status}`);
  return body;
}

chrome.contextMenus.onClicked.addListener(async (info) => {
  const isImage = info.menuItemId === "truthlens-image";
  const target = isImage ? info.srcUrl : (info.selectionText || "").trim();
  const kind = isImage ? "image" : "text";

  await chrome.storage.local.set({
    lastCheck: {
      status: "loading",
      kind,
      target: target.slice(0, 240),
      updatedAt: Date.now(),
    },
  });
  setBadge("...", "#D4AF37");

  if (chrome.action && chrome.action.openPopup) {
    chrome.action.openPopup().catch(() => {});
  }

  try {
    const result = isImage ? await checkImage(info.srcUrl) : await checkText(target);
    const badgeColor =
      result.verdict === "Fake" ? "#dc2626" : result.verdict === "Real" ? "#16a34a" : "#d97706";
    const badgeText =
      result.verdict === "Fake" ? "FAKE" : result.verdict === "Real" ? "REAL" : "?";
    setBadge(badgeText, badgeColor);

    await chrome.storage.local.set({
      lastCheck: {
        status: "done",
        kind,
        target: target.slice(0, 240),
        result,
        updatedAt: Date.now(),
      },
    });
  } catch (err) {
    setBadge("ERR", "#D4AF37");
    await chrome.storage.local.set({
      lastCheck: {
        status: "error",
        kind,
        target: target.slice(0, 240),
        error: err.message || "Could not reach TruthLens backend",
        updatedAt: Date.now(),
      },
    });
  }
});
