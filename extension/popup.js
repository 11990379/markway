const BASE = 'https://your-domain.example.com';
const $ = id => document.getElementById(id);
let token = '';
let folderId = 'inbox';
let folderOpts = [{ id: 'inbox', label: '📥 先收着（默认）' }, { id: 'root', label: '未分组（书签栏根目录）' }];
function renderFolderMenu() {
  $('fmenu').innerHTML = folderOpts.map((o, i) =>
    `<div class="csel-opt${o.id === folderId ? ' on' : ''}" data-i="${i}">${o.label.replace(/</g, '&lt;')}${o.id === folderId ? ' <span style="float:right">✓</span>' : ''}</div>`).join('');
  $('fmenu').querySelectorAll('.csel-opt').forEach(el => el.onclick = () => {
    folderId = folderOpts[+el.dataset.i].id;
    $('flabel').textContent = folderOpts[+el.dataset.i].label.trim();
    $('fwrap').classList.remove('open'); renderFolderMenu();
  });
}
function setFolder(id) {
  folderId = id;
  const o = folderOpts.find(x => x.id === id);
  if (o) $('flabel').textContent = o.label.trim();
  renderFolderMenu();
}
$('fbtn').onclick = e => { e.stopPropagation(); $('fwrap').classList.toggle('open'); };
document.addEventListener('click', e => { if (!e.target.closest('.csel')) $('fwrap').classList.remove('open'); });
renderFolderMenu();

async function api(path, opts = {}) {
  const r = await fetch(BASE + path, {
    ...opts,
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token, ...(opts.headers || {}) }
  });
  const d = await r.json().catch(() => ({}));
  return { status: r.status, ok: r.ok, d };
}

function showLogin(msg) {
  $('login').style.display = 'block';
  $('main').style.display = 'none';
  if (msg) $('loginMsg').textContent = msg;
  $('pw').focus();
}

async function init() {
  const stored = await chrome.storage.local.get(['token', 'pending']);
  token = stored.token || '';
  let title = '', url = '';
  if (stored.pending && stored.pending.url) {
    ({ title, url } = stored.pending);
    await chrome.storage.local.remove('pending');
  } else {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    title = tab?.title || ''; url = tab?.url || '';
  }
  $('t').value = title; $('u').value = url;
  if (!/^https?:\/\//.test(url)) {
    $('msg').innerHTML = '<span class="warn">当前页面不是普通网页，无法收藏。</span>';
    $('save').disabled = true;
  }
  if (!token) { showLogin(); return; }
  await loadInfo();
}

async function loadInfo() {
  $('login').style.display = 'none';
  $('main').style.display = 'block';
  const { status, d } = await api('/api/ext/info?url=' + encodeURIComponent($('u').value));
  if (status === 401) { token = ''; await chrome.storage.local.remove('token'); showLogin('登录已过期，请重新输入密码'); return; }
  folderOpts = [{ id: 'inbox', label: '📥 先收着（默认）' }, { id: 'root', label: '未分组（书签栏根目录）' }];
  for (const f of (d.folders || [])) {
    if (f.title.includes('先收着')) continue;
    folderOpts.push({ id: f.id, label: '　'.repeat(f.depth) + f.title });
  }
  setFolder('inbox');
  if (d.duplicate) {
    $('msg').innerHTML = `<span class="warn">⚠️ 这个链接已收藏在「${d.duplicate.folder}」，再保存会多一份。</span>`;
  } else if (d.suggestion) {
    $('msg').innerHTML = `同域名（${d.suggestion.domain}）已有 ${d.suggestion.count} 条，多在「${d.suggestion.folder}」。` +
      (d.suggestion.folder_id ? ' <a href="#" id="useSug">存到那里</a>' : '');
    const a = $('useSug');
    if (a) a.onclick = e => { e.preventDefault(); setFolder(d.suggestion.folder_id); };
  }
}

$('loginBtn').onclick = async () => {
  $('loginBtn').disabled = true;
  try {
    const r = await fetch(BASE + '/api/ext/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: $('pw').value })
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { $('loginMsg').textContent = d.error || '登录失败'; return; }
    token = d.token;
    await chrome.storage.local.set({ token });
    await loadInfo();
  } catch (e) {
    $('loginMsg').textContent = '连不上服务器，请检查网络';
  } finally { $('loginBtn').disabled = false; }
};
$('pw').addEventListener('keydown', e => { if (e.key === 'Enter') $('loginBtn').click(); });

$('save').onclick = async () => {
  $('save').disabled = true;
  try {
    const { status, ok, d } = await api('/api/ext/add', {
      method: 'POST',
      body: JSON.stringify({ title: $('t').value, url: $('u').value, folder_id: folderId, note: $('note').value })
    });
    if (status === 401) { showLogin('登录已过期，请重新输入密码'); return; }
    if (!ok) { $('msg').innerHTML = `<span class="err">${d.error || '保存失败，请重试'}</span>`; return; }
    $('msg').innerHTML = '<span class="ok">✅ 已保存</span>';
    chrome.runtime.sendMessage({ type: 'saved' }).catch(() => {});
    setTimeout(() => window.close(), 800);
  } catch (e) {
    $('msg').innerHTML = '<span class="err">连不上服务器，请检查网络</span>';
  } finally { $('save').disabled = false; }
};

$('openMgr').onclick = () => chrome.tabs.create({ url: BASE + '/' });
init();
