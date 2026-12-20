const BASE = 'https://your-domain.example.com';

function createMenus() {
  // 标题不带 emoji：浏览器会自动在菜单项前显示扩展图标，
  // 标题再带 emoji 图标就会出现两个图标（Sze 2026-12-14 反馈）。
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: 'save-page', title: '收藏此页到先收着 · 书途同归', contexts: ['page'] });
    chrome.contextMenus.create({ id: 'save-link', title: '收藏链接到先收着 · 书途同归', contexts: ['link'] });
  });
}
chrome.runtime.onInstalled.addListener(createMenus);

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
