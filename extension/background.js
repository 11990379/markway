const BASE = 'https://your-domain.example.com';

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: 'save-page', title: '📥 收藏此页到先收着', contexts: ['page'] });
  chrome.contextMenus.create({ id: 'save-link', title: '📥 收藏链接到先收着', contexts: ['link'] });
});

async function badge(text, color) {
  await chrome.action.setBadgeBackgroundColor({ color });
  await chrome.action.setBadgeText({ text });
  setTimeout(() => chrome.action.setBadgeText({ text: '' }), 2500);
}

async function quickSave(title, url) {
  if (!/^https?:\/\//.test(url || '')) { badge('!', '#b45309'); return; }
  const { token } = await chrome.storage.local.get('token');
  if (!token) {
    await chrome.storage.local.set({ pending: { title, url } });
    badge('?', '#b45309');
    chrome.tabs.create({ url: BASE + '/' });
    return;
  }
  try {
    const r = await fetch(BASE + '/api/ext/add', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
      body: JSON.stringify({ title, url, folder_id: 'inbox' })
    });
    if (r.ok) badge('✓', '#15803d');
    else if (r.status === 401) {
      await chrome.storage.local.remove('token');
      await chrome.storage.local.set({ pending: { title, url } });
      badge('?', '#b45309');
      chrome.tabs.create({ url: BASE + '/' });
    } else badge('!', '#dc2626');
  } catch (e) { badge('!', '#dc2626'); }
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === 'save-page') quickSave(tab?.title || '', tab?.url || '');
  if (info.menuItemId === 'save-link') quickSave(info.selectionText || info.linkUrl, info.linkUrl);
});

chrome.commands.onCommand.addListener(async command => {
  if (command !== 'quick-save') return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab) quickSave(tab.title || '', tab.url || '');
});

chrome.runtime.onMessage.addListener(msg => {
  if (msg?.type === 'saved') badge('✓', '#15803d');
});
