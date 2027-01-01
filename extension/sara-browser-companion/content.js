// SARA v8.0 Browser Companion Content Script (Read-Only DOM + Safe Highlighter).
// Security: Explicitly skips password fields, hidden inputs, and never reads document.cookie.

function extractSafePageSnapshot(doc = document, loc = window.location) {
  const title = String(doc.title || "").trim();
  const url = String(loc?.href || "");
  const headings = [...doc.querySelectorAll("h1, h2, h3")]
    .slice(0, 12)
    .map((el) => (el.textContent || "").trim())
    .filter(Boolean);

  const safeFields = [...doc.querySelectorAll("input, textarea, select")]
    .filter((el) => {
      const t = String(el.getAttribute("type") || "text").toLowerCase();
      return t !== "password" && t !== "hidden";
    })
    .slice(0, 20)
    .map((el) => ({
      tag: el.tagName.toLowerCase(),
      type: String(el.getAttribute("type") || "text").toLowerCase(),
      name: el.getAttribute("name") || el.getAttribute("aria-label") || el.getAttribute("placeholder") || "",
    }));

  // Optional YouTube lecture timestamp extraction when on youtube.com
  const video = doc.querySelector("video");
  const youtubeTimestampSec =
    /youtube\.com/i.test(url) && video && Number.isFinite(video.currentTime)
      ? Math.floor(video.currentTime)
      : null;

  const text = String(doc.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 4000);
  return { title, url, headings, safeFields, youtubeTimestampSec, text, tainted: true };
}

if (typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type === "SARA_READ_PAGE") {
      sendResponse(extractSafePageSnapshot());
      return true;
    }
    return false;
  });
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { extractSafePageSnapshot };
}
