// SARA v8.0 Browser Companion MV3 Service Worker (read-only activeTab relay).
chrome.runtime.onInstalled.addListener(() => {
  // No telemetry, no background cookie access, activeTab only on explicit request.
});
