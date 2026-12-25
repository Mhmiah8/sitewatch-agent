// Opening the panel from onClicked (instead of openPanelOnActionClick) is what
// grants activeTab, so the panel can read the current page without a
// permission for every site.
chrome.action.onClicked.addListener((tab) => {
  chrome.sidePanel.open({ windowId: tab.windowId });
  // If the panel is already open it needs telling that it may now read this tab.
  chrome.runtime.sendMessage({ type: "tab-allowed", tabId: tab.id }).catch(() => {});
});
