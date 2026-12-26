const BASE = 'https://your-domain.example.com';
const $ = id => document.getElementById(id);
try { $('ver').textContent = 'v' + chrome.runtime.getManifest().version; } catch (e) {}
let token = '';
let folderId = 'inbox';
let folderOpts = [{ id: 'inbox', label: '先收着（默认）', depth: 0 }, { id: 'root', label: '未分组（书签栏根目录）', depth: 0 }];
let collapsed = new Set(); // 已折叠的文件夹 id，子级隐藏
function hasKids(i) { const o = folderOpts[i]; return !!o && folderOpts[i + 1] && folderOpts[i + 1].depth > o.depth; }
function visibleOpts() {
  const out = []; let hideBelow = Infinity;
  folderOpts.forEach((o, i) => {
    if (o.depth > hideBelow) return;
    hideBelow = Infinity;
    out.push({ o, i });
    if (collapsed.has(String(o.id)) && hasKids(i)) hideBelow = o.depth;
  });
  return out;
}
function expandAncestors(id) {
  const idx = folderOpts.findIndex(o => String(o.id) === String(id));
  if (idx < 0) return;
  let d = folderOpts[idx].depth;
  for (let i = idx - 1; i >= 0 && d > 0; i--) {
    if (folderOpts[i].depth < d) { collapsed.delete(String(folderOpts[i].id)); d = folderOpts[i].depth; }
  }
}
function renderFolderMenu() {
  folderOpts = folderOpts.filter(o => o && o.id != null && typeof o.label === 'string');
  $('fmenu').innerHTML = visibleOpts().map(({ o, i }) => {
    const kids = hasKids(i), shut = collapsed.has(String(o.id));
    const arrow = kids ? `<span class="csel-arrow" data-arrow="${i}" title="${shut ? '展开' : '收起'}">${shut ? '▸' : '▾'}</span>` : '<span class="csel-arrow empty"></span>';
    return `<div class="csel-opt${String(o.id) === String(folderId) ? ' on' : ''}" data-i="${i}" style="padding-left:${6 + o.depth * 16}px">${arrow}<span class="csel-name">${o.label.replace(/</g, '&lt;')}</span>${String(o.id) === String(folderId) ? '<span class="csel-check">✓</span>' : ''}</div>`;
  }).join('');
  $('fmenu').querySelectorAll('.csel-arrow[data-arrow]').forEach(el => el.onclick = e => {
    e.stopPropagation();
    const o = folderOpts[+el.dataset.arrow];
    if (!o) return;
    const k = String(o.id);
    collapsed.has(k) ? collapsed.delete(k) : collapsed.add(k);
    chrome.storage.local.set({ collapsedFolders: [...collapsed] }).catch(() => {});
    renderFolderMenu();
  });
  $('fmenu').querySelectorAll('.csel-opt').forEach(el => el.onclick = () => {
    const o = folderOpts[+el.dataset.i];
    if (!o) return;
    setFolder(o.id);
    $('fwrap').classList.remove('open');
  });
}
function setFolder(id, remember = true) {
  folderId = id;
  const o = folderOpts.find(x => x && String(x.id) === String(id));
  if (o) $('flabel').textContent = o.label.trim();
  if (remember) chrome.storage.local.set({ lastFolderId: id }).catch(() => {});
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
  let status, d;
  try {
    ({ status, d } = await api('/api/ext/info?url=' + encodeURIComponent($('u').value)));
  } catch (e) {
    $('msg').innerHTML = '<span class="err">连不上服务器，请检查网络</span>';
    return;
  }
  d = d || {};
  if (status === 401) { token = ''; await chrome.storage.local.remove('token'); showLogin('登录已过期，请重新输入密码'); return; }
  folderOpts = [{ id: 'inbox', label: '先收着（默认）', depth: 0 }, { id: 'root', label: '未分组（书签栏根目录）', depth: 0 }];
  for (const f of (Array.isArray(d.folders) ? d.folders : [])) {
    if (!f || f.id == null || typeof f.title !== 'string') continue;
    if (f.title.includes('先收着')) continue;
    folderOpts.push({ id: f.id, label: f.title, depth: Math.max(0, f.depth | 0) });
  }
  const saved = await chrome.storage.local.get(['lastFolderId', 'collapsedFolders']).catch(() => ({}));
  collapsed = new Set(Array.isArray(saved.collapsedFolders) ? saved.collapsedFolders.map(String)
    : folderOpts.filter((o, i) => o.depth === 0 && hasKids(i)).map(o => String(o.id)));
  const last = saved.lastFolderId;
  const target = (last != null && folderOpts.some(o => String(o.id) === String(last))) ? last : 'inbox';
  expandAncestors(target);
  setFolder(target, false);
  const escH = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  if (d.duplicate) {
    $('msg').innerHTML = `<span class="warn">⚠️ 已在「${escH(String(d.duplicate.folder||'未分组').split(' / ').pop())}」，不用再存。</span>`;
  } else if (d.same_site && !d.same_site.ignored) {
    const ss = d.same_site;
    $('msg').innerHTML = `<span class="warn">${ss.count === 1
      ? `⚠️ 本站已收藏 1 条：「${escH(ss.title)}」（在「${escH(ss.folder)}」），确认还要再收藏吗？`
      : `⚠️ 本站已收藏 ${ss.count} 条（多在「${escH(ss.folder)}」），确认还要再收藏吗？`}</span>` +
      ' <a href="#" id="ignoreSite">忽略本站</a>';
    const a = $('ignoreSite');
    if (a) a.onclick = async e => {
      e.preventDefault();
      const { ok } = await api('/api/same-site-ignore', { method: 'POST', body: JSON.stringify({ domain: ss.domain }) });
      $('msg').innerHTML = ok ? '已忽略本站，以后添加这个站不再提醒' : '<span class="err">忽略失败，请重试</span>';
    };
  } else if (d.suggestion && !(d.same_site && d.same_site.ignored)) {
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
init().catch(() => { $('msg').innerHTML = '<span class="err">初始化失败，请关掉重开插件</span>'; });
