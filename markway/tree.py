import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from .store import *
from .check import *
from .private import *

# ---------- 树操作 ----------
def find_parent(children, nid, parent=None):
    for i, n in enumerate(children):
        if str(n['id']) == str(nid): return parent, children, i, n
        if n['type'] == 'folder':
            r = find_parent(n['children'], nid, n)
            if r: return r
    return None

def folder_children(children, fid):
    if fid in (None, '', 'root'): return children
    r = find_parent(children, fid)
    if not r or r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
    return r[3]['children']

def ensure_folder_path(children, path, new_id):
    nodes = children
    for title in path:
        found = next((n for n in nodes if n['type'] == 'folder' and n['title'] == title), None)
        if not found:
            found = {'id': new_id(), 'type': 'folder', 'title': title, 'children': []}
            nodes.append(found)
        nodes = found['children']
    return nodes

def path_of(children, nid, trail=()):
    for n in children:
        if str(n['id']) == str(nid): return trail
        if n['type'] == 'folder':
            r = path_of(n['children'], nid, trail + (n['title'],))
            if r is not None: return r
    return None

_ENTITY_RE = re.compile(r'&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]+);')
def decode_entities(s):
    """HTML 实体解码，含双重编码（如 &amp;#x27; -> &#x27; -> '）：
    反复解到稳定为止，最多 3 轮。抓标题/收藏入库共用这一处。"""
    t = s or ''
    for _ in range(3):
        if not _ENTITY_RE.search(t):
            break
        d = html.unescape(t)
        if d == t:
            break
        t = d
    return t

# ---------- 标题精简（通用规则，不写死站名） ----------
_FIXED_PREFIX = re.compile(r'^\s*[【\[]\s*(新提醒|新回复|新消息|提醒|公告|置顶|精华|推荐)\s*[】\]]\s*')
_DOMAIN_LIKE = re.compile(r'^(www\.)?[\w-]+(\.[\w-]+)*\.[a-z]{2,24}$', re.I)
_GENERIC_TAIL = {'官网', '官方网站', '网站首页', '首页', '论坛', '社区', '博客', '官方博客', '官方论坛', '官方社区', 'powered by discuz!', 'powered by discuz'}
def _host_of(url):
    try:
        return (urlparse(url).hostname or '').lower()
    except Exception:
        return ''
def _split_segs(t):
    return [s.strip() for s in re.split(r'\s+[-_]\s+|\s*\|\s*', t) if s.strip()]
def clean_title(title, url='', peer_titles=None):
    """去掉站点固定前后缀。peer_titles 为同域名其他书签标题，用于找共同前后缀。
    保守：拿不准不砍，砍完太短不砍。"""
    orig = re.sub(r'\s+', ' ', decode_entities(title or '')).strip()
    if len(orig) < 4:
        return orig
    t = orig
    peers = [re.sub(r'\s+', ' ', p or '').strip() for p in (peer_titles or []) if p and p.strip() != orig]
    host = _host_of(url)
    # 固定前缀词，如【新提醒】
    t = _FIXED_PREFIX.sub('', t).strip()
    # 标题里出现的域名本身
    if host:
        for h in sorted({host, 'www.' + host.removeprefix('www.'), host.removeprefix('www.')},
                        key=len, reverse=True):
            e = re.escape(h)
            t = re.sub(r'\s*[-|_]\s*' + e + r'(?=\s*[-|_]|$)', '', t, flags=re.I)
            t = re.sub(e + r'\s*$', '', t, flags=re.I)
            t = re.sub(r'^' + e + r'\s*[-|_]\s*', '', t, flags=re.I)
        t = re.sub(r'\bwww\.\s*(?=[-|_]|$)', '', t, flags=re.I)
        t = re.sub(r'(\s*[-|_]\s*){2,}', ' - ', t).strip(' -|_')
    # 同域名共同后缀/前缀（覆盖率>=60%、至少3个样本、长度>=6、从分隔符处切）
    if len(peers) >= 3:
        best = ''
        for i, ch in enumerate(t):
            if ch in '-|_' and i >= 2:
                cand = t[i - 1:] if i and t[i - 1] == ' ' else t[i:]
                if len(cand) >= 6 and sum(1 for p in peers if p.endswith(cand.strip())) >= max(3, len(peers) * 0.6):
                    if len(cand) > len(best):
                        best = cand
        if best and len(t) - len(best) >= 2:
            t = t[:-len(best)].strip(' -|_')
        best = ''
        for i, ch in enumerate(t):
            if ch in '-|_' and 2 <= i <= len(t) - 3:
                cand = t[:i + 1]
                if len(cand) >= 6 and sum(1 for p in peers if p.startswith(cand.strip())) >= max(3, len(peers) * 0.6):
                    if len(cand) > len(best):
                        best = cand
        if best and len(t) - len(best) >= 2:
            t = t[len(best):].strip(' -|_')
    # 论坛板块段（『原创发布区』之类）及其后都是站点模板，整段截掉
    _segs = _split_segs(t)
    for _i, _seg in enumerate(_segs):
        if _i >= 1 and re.match(r'^[『【][^』】]*(区|论坛|社区|板块)[^』】]*[』】]$', _seg) \
                and len(_segs) - _i >= 2:
            _pos = t.find(_seg)
            _rest = t[:_pos].rstrip(' -|_').strip() if _pos > 0 else ' - '.join(_segs[:_i]).strip()
            if len(_rest) >= 2:
                t = _rest
            break
    # 按分隔符切尾段：域名段 / 同域名高频段 / 板块括号段 / 通用站名段
    peer_seg_sets = [set(_split_segs(p)) for p in peers]
    for _ in range(6):
        segs = _split_segs(t)
        if len(segs) < 2:
            break
        seg = segs[-1]
        drop = False
        if _DOMAIN_LIKE.match(seg) or (host and host.removeprefix('www.') in seg.lower()):
            drop = True
        elif seg.lower() in _GENERIC_TAIL:
            drop = True
        elif len(peers) >= 3 and re.match(r'^[『【].+[』】]$', seg):
            drop = True
        elif len(peers) >= 3 and sum(1 for s in peer_seg_sets if seg in s) >= max(3, len(peers) * 0.5):
            drop = True
        if not drop:
            break
        _idx = t.rfind(seg)
        rest = t[:_idx].rstrip(' -|_').strip() if _idx > 0 else ' - '.join(segs[:-1]).strip()
        if len(rest) < 2:
            break
        t = rest
    t = _FIXED_PREFIX.sub('', t).strip(' -|_')
    return t if len(t) >= 2 else orig
def flat_bookmarks(children, trail=()):
    out = []
    for n in children:
        if n['type'] == 'bookmark':
            out.append({**n, 'path': ' / '.join(trail)})
        elif n['type'] == 'folder':
            out.extend(flat_bookmarks(n['children'], trail + (n['title'],)))
    return out
def title_clean_preview(children, manual=None):
    # 手改过的标题不进精简预览（使用说明承诺）；记录与当前标题一致才豁免，
    # 同步把标题改掉后记录对不上，重新进预览由用户确认
    if manual is None:
        manual = load_meta().get('manual_titles') or {}
    flat = flat_bookmarks(children)
    items = []
    for b in flat:
        if manual.get(norm_url(b['url'])) == b['title']:
            continue
        new = clean_title(b['title'], b['url'], peers_for(children, b['url'], b['id']))
        if new and new != b['title']:
            items.append({'id': b['id'], 'title': b['title'], 'new_title': new,
                          'url': b['url'], 'domain': _host_of(b['url']), 'path': b['path']})
    return items
def peers_for(children, url, exclude_id=None):
    # 收藏/同步新进/存量预览共用：同域名样本口径一致（排除自身）
    host = _host_of(url).removeprefix('www.')
    return [b['title'] for b in flat_bookmarks(children)
            if _host_of(b['url']).removeprefix('www.') == host
            and str(b['id']) != str(exclude_id)]

_SPECIAL_SEGMENTS = {'回收站', '失效待恢复', '重复副本', '神秘星球', '确认失效', '大概率失效'}
def norm_url(u):
    # 与前端 normUrl 同口径：www/裸域、尾斜杠、跟踪参数不算不同链接
    try:
        x = urlparse((u or '').strip())
        host = (x.hostname or '').removeprefix('www.')
        path = x.path.rstrip('/') or '/'
        keep = sorted((k, v) for k, v in parse_qsl(x.query, keep_blank_values=True)
                      if not re.match(r'^(utm_|spm|from|ref|share)', k, re.I))
        return host + path + (('?' + urlencode(keep)) if keep else '')
    except Exception:
        return (u or '').strip()
def find_normal_dup(children, url):
    # 完全重复只看正常区：特殊区（失效/副本/回收站/神秘星球）不拦截、不泄漏
    key = norm_url(url)
    for b in flat_bookmarks(children):
        if any(seg in _SPECIAL_SEGMENTS for seg in b['path'].split(' / ') if seg):
            continue
        if norm_url(b['url']) == key:
            return b
    return None
def fetch_page_title(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36',
        'Accept-Language': 'zh-CN,zh;q=0.9'})
    with urllib.request.urlopen(req, timeout=8) as r:
        raw = r.read(262144); ctype = r.headers.get_content_charset() or 'utf-8'
    text = raw.decode(ctype, errors='replace')
    m = re.search(r'<title[^>]*>(.*?)</title>', text, re.I | re.S)
    return decode_entities(re.sub(r'\s+', ' ', m.group(1))).strip() if m else ''
def title_fetch_error(e):
    # 抓标题失败只说人话，不露 urlopen/Errno 等原始报错
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (401, 403, 429):
            return '这个站把抓取拦下了（可能要登录或过验证码），可手动填写标题'
        if e.code == 404:
            return '这个页面不存在（404），检查下网址，可手动填写标题'
        return f'这个站返回了错误（{e.code}），可手动填写标题'
    s = (str(e) + ' ' + str(getattr(e, 'reason', ''))).lower()
    if 'name does not resolve' in s or 'nodename nor servname' in s or 'name or service not known' in s or 'getaddrinfo' in s or 'errno -2' in s or 'errno -3' in s:
        return '这个域名解析不了，可能还没解析或写错了，可手动填写标题'
    if 'timed out' in s or 'timeout' in s:
        return '这个站响应太慢，抓标题超时了，可手动填写标题'
    if 'certificate' in s or 'ssl' in s:
        return '这个站的证书有问题，抓不到标题，可手动填写标题'
    if 'connection refused' in s or 'connection reset' in s or 'unreachable' in s or 'eof occurred' in s or 'remote end closed' in s:
        return '连不上这个站，可能关了或被墙，可手动填写标题'
    return '抓不到这个站的标题，可手动填写标题'
def backfill_title(url):
    # 保存后异步补标题：连续快速保存时抓标题还没回来就已落盘（标题=网址兜底），
    # 这里抓到后只补「标题仍是网址/为空」的条目，用户手填标题绝不覆盖；
    # 每条独立线程按自己的 url 匹配，连续多条不串。抓不到保持网址兜底。
    try:
        title = fetch_page_title(url)
    except Exception:
        return
    if not title or norm_url(title) == norm_url(url):
        return
    with LOCK:
        try:
            raw, h, children, highest = read_state()
            changed = False
            def walk(nodes, trail):
                nonlocal changed
                for n in nodes:
                    if n['type'] == 'folder':
                        if n['title'] not in _SPECIAL_SEGMENTS:
                            walk(n['children'], trail + (n['title'],))
                    elif norm_url(n['url']) == norm_url(url) and \
                            (not (n['title'] or '').strip() or norm_url(n['title']) == norm_url(n['url'])
                             or (n['title'] or '').strip() == _host_of(n['url'])):
                        n['title'] = clean_title(title, url, peers_for(children, url, n['id']))
                        changed = True
            walk(children, ())
            if changed:
                write_state(children, highest, raw, '补标题前', undo=False)
        except Exception:
            pass
def backfill_title_async(url):
    if url and re.match(r'^https?://', url):
        threading.Thread(target=backfill_title, args=(url,), daemon=True).start()

def _record_manual_title(url, title):
    meta = load_meta(); manual = meta.setdefault('manual_titles', {})
    manual[norm_url(url)] = title; save_meta(meta)

def _mark_pending_deleted(urls):
    # 检测提醒：已删除条目从 new_dead/recovered 移到 deleted，
    # 前端显示「已删除」删除线，不再挂新失效；与前端 pendSplit 同一套判定。
    if not urls: return
    meta = load_meta(); pend = meta.get('pending_changes')
    if not pend: return
    gone = set(urls)
    nd = [u for u in pend.get('new_dead', []) if u not in gone]
    rc = [u for u in pend.get('recovered', []) if u not in gone]
    hit = [u for u in pend.get('new_dead', []) + pend.get('recovered', []) if u in gone]
    if not hit: return
    deleted = sorted(set(pend.get('deleted', [])) | set(hit))
    if nd or rc:
        meta['pending_changes'] = {**pend, 'new_dead': nd, 'recovered': rc, 'deleted': deleted}
    else:
        meta.pop('pending_changes', None)  # 只剩已删除不用处理，不再弹横幅
    save_meta(meta)

def apply_action(children, highest, action, p):
    def new_id():
        nonlocal highest; highest += 1; return str(highest)
    if action == 'add_bookmark':
        title, url = decode_entities((p.get('title') or '').strip()), (p.get('url') or '').strip()
        if not url: raise ValueError('网址不能为空')
        if title and not p.get('keep_title'):
            title = clean_title(title, url, peers_for(children, url))
        folder_children(children, p.get('folder_id')).append(
            {'id': new_id(), 'type': 'bookmark', 'title': title or url, 'url': url})
        if title and p.get('title_manual'):
            _record_manual_title(url, title)
    elif action == 'edit_bookmark':
        r = find_parent(children, p.get('id'))
        if not r or r[3]['type'] != 'bookmark': raise ValueError('书签不存在')
        if not (p.get('url') or '').strip(): raise ValueError('网址不能为空')
        old_title, old_url = r[3]['title'], r[3]['url']
        r[3]['title'] = decode_entities((p.get('title') or '').strip()) or p['url'].strip()
        r[3]['url'] = p['url'].strip()
        if r[3]['title'] != old_title:
            _record_manual_title(r[3]['url'], r[3]['title'])
        elif norm_url(r[3]['url']) != norm_url(old_url):
            meta = load_meta(); manual = meta.get('manual_titles') or {}
            if manual.get(norm_url(old_url)) == old_title:
                manual[norm_url(r[3]['url'])] = old_title
                meta['manual_titles'] = manual; save_meta(meta)
        if 'folder_id' in p:
            dest = folder_children(children, p.get('folder_id'))
            if dest is not r[1]:
                dest.append(r[1].pop(r[2]))
    elif action == 'delete_bookmarks':
        # 删除移入隐私区回收站（private.json 侧存，不进 XBEL、不同步浏览器）
        d = load_private(); trash = d.setdefault('trash', [])
        gone_urls = []
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark':
                orig = list(path_of(children, nid) or ())
                node = r[1].pop(r[2]); gone_urls.append(node['url'])
                if '回收站' not in orig:
                    trash.append({'id': secrets.token_hex(6), 'title': node['title'],
                                  'url': node['url'], 'orig_path': orig,
                                  'deleted_at': int(time.time())})
        save_private(d)
        # 同 URL 若还有其他条目留在书签库，不算已删除
        if gone_urls:
            remaining = set()
            def _collect(nodes):
                for n in nodes:
                    if n['type'] == 'bookmark': remaining.add(n['url'])
                    else: _collect(n['children'])
            _collect(children)
            _mark_pending_deleted([u for u in gone_urls if u not in remaining])
    elif action == 'restore_bookmarks':
        dest = ensure_folder_path(children, ['📥 先收着'], new_id)
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark' and dest is not r[1]:
                dest.append(r[1].pop(r[2]))
    elif action == 'empty_trash':
        d = load_private(); d['trash'] = []; save_private(d)
        # 旧版残留的顶层空「回收站」整夹移除，不同步浏览器（零痕迹）
        children[:] = [n for n in children
                       if not (n['type'] == 'folder' and n['title'] == '回收站')]
    elif action == 'move_to_path':
        path = [str(x) for x in p.get('path', []) if str(x).strip()]
        if not path: raise ValueError('目标路径为空')
        dest = ensure_folder_path(children, path, new_id)
        meta = load_meta(); dead_orig = meta.setdefault('dead_orig', {}); meta_dirty = False
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark' and dest is not r[1]:
                orig = list(path_of(children, nid) or ())
                node = r[1].pop(r[2]); dest.append(node)
                if path[0] == '失效待恢复' and orig and orig[0] != '失效待恢复':
                    dead_orig[node['url']] = orig; meta_dirty = True
                elif path[0] != '失效待恢复' and node['url'] in dead_orig:
                    del dead_orig[node['url']]; meta_dirty = True
        if meta_dirty: save_meta(meta)
    elif action == 'move_bookmarks':
        dest = folder_children(children, p.get('folder_id'))
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark' and dest is not r[1]:
                dest.append(r[1].pop(r[2]))
    elif action == 'reorder_bookmarks':
        # 同文件夹内按 ids 顺序重排书签，文件夹节点位置保持不变
        dest = folder_children(children, p.get('folder_id'))
        order = [str(i) for i in p.get('ids', [])]
        marks = {str(n['id']): n for n in dest if n['type'] == 'bookmark'}
        if set(order) != set(marks) or len(order) != len(marks):
            raise ValueError('排序数据与当前文件夹不一致，请刷新')
        it = iter(marks[i] for i in order)
        for idx, n in enumerate(dest):
            if n['type'] == 'bookmark':
                dest[idx] = next(it)
    elif action == 'reorder_folders':
        # 同级文件夹按 ids 顺序重排；未列出的文件夹（如冷宫区特殊文件夹）保持原槽位，
        # 书签节点位置不变。ids 必须是该父级下真实存在的子文件夹且不重复。
        dest = folder_children(children, p.get('parent_id'))
        order = [str(i) for i in p.get('ids', [])]
        folders = {str(n['id']): n for n in dest if n['type'] == 'folder'}
        if not order or len(order) != len(set(order)) or not set(order) <= set(folders):
            raise ValueError('文件夹排序数据不一致，请刷新')
        if p.get('parent_id') in (None, '', 'root') and any(
                folders[i]['title'] in ('失效待恢复', '重复副本', '回收站') for i in order):
            raise ValueError('冷宫区文件夹不能排序')
        it = iter(folders[i] for i in order)
        for idx, n in enumerate(dest):
            if n['type'] == 'folder' and str(n['id']) in set(order):
                dest[idx] = next(it)
    elif action == 'move_folder':
        # 跨级移动文件夹：mode=into 移入目标文件夹；before/after 移到目标同级的前/后
        # （目标在其他父级时即换父级+定位）。防循环：目标不能是自身或其子孙；
        # 冷宫区（失效待恢复/重复副本/回收站）及其内部不参与。
        src_r = find_parent(children, p.get('id'))
        tgt_r = find_parent(children, p.get('target_id'))
        if not src_r or src_r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
        if not tgt_r or tgt_r[3]['type'] != 'folder': raise ValueError('目标文件夹不存在')
        mode = p.get('mode')
        if mode not in ('into', 'before', 'after'): raise ValueError('移动方式不正确')
        special = ('失效待恢复', '重复副本', '回收站')
        for r in (src_r, tgt_r):
            trail = path_of(children, r[3]['id']) or ()
            if (r[0] is None and r[3]['title'] in special) or (trail and trail[0] in special):
                raise ValueError('冷宫区文件夹不能移动')
        if str(src_r[3]['id']) == str(tgt_r[3]['id']) or \
                find_parent(src_r[3]['children'], tgt_r[3]['id']):
            raise ValueError('不能把文件夹移入它自己或它的子文件夹')
        if mode == 'into' and src_r[0] is tgt_r[3]:
            raise ValueError('已在这个文件夹里，未移动')
        node = src_r[1].pop(src_r[2])
        if mode == 'into':
            tgt_r[3]['children'].append(node)
        else:
            # 摘除源后重新定位目标，避免同列表内下标偏移
            t2 = find_parent(children, tgt_r[3]['id'])
            t2[1].insert(t2[2] + (1 if mode == 'after' else 0), node)
    elif action == 'add_folder':
        title = (p.get('title') or '').strip()
        if not title: raise ValueError('文件夹名不能为空')
        folder_children(children, p.get('parent_id')).append(
            {'id': new_id(), 'type': 'folder', 'title': title, 'children': []})
    elif action == 'rename_folder':
        r = find_parent(children, p.get('id'))
        if not r or r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
        if not (p.get('title') or '').strip(): raise ValueError('文件夹名不能为空')
        r[3]['title'] = p['title'].strip()
    elif action == 'delete_folder':
        r = find_parent(children, p.get('id'))
        if not r or r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
        gone_urls = []
        def _gone(nodes):
            for n in nodes:
                if n['type'] == 'bookmark': gone_urls.append(n['url'])
                else: _gone(n['children'])
        _gone(r[3]['children']); r[1].pop(r[2])
        if gone_urls:
            remaining = set()
            def _collect(nodes):
                for n in nodes:
                    if n['type'] == 'bookmark': remaining.add(n['url'])
                    else: _collect(n['children'])
            _collect(children)
            _mark_pending_deleted([u for u in gone_urls if u not in remaining])
    else:
        raise ValueError('未知操作')
    return highest

def render_netscape(children):
    lines = ['<!DOCTYPE NETSCAPE-Bookmark-file-1>',
             '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
             '<TITLE>Bookmarks</TITLE>', '<H1>Bookmarks</H1>', '<DL><p>']
    def esc(s): return html.escape(s or '', quote=True)
    def emit(nodes, indent):
        pad = '    ' * indent
        for n in nodes:
            if n['type'] == 'bookmark':
                lines.append(f'{pad}<DT><A HREF="{esc(n["url"])}">{esc(n["title"])}</A>')
            else:
                lines.append(f'{pad}<DT><H3>{esc(n["title"])}</H3>')
                lines.append(f'{pad}<DL><p>')
                emit(n['children'], indent + 1)
                lines.append(f'{pad}</DL><p>')
    emit(children, 1)
    lines.append('</DL><p>')
    return '\n'.join(lines) + '\n'

def parse_netscape(text):
    # 解析浏览器导出 HTML：返回根节点 children（文件夹/书签，书签带 add_date）
    root = {'type': 'folder', 'title': '', 'children': []}
    stack = [root]; pending = None
    token_re = re.compile(
        r'<DT>\s*<H3[^>]*>(.*?)</H3>|<DT>\s*<A\s+([^>]*)>(.*?)</A>|<DL[^>]*>|</DL>',
        re.I | re.S)
    for m in token_re.finditer(text):
        tok = m.group(0)
        if m.group(1) is not None:
            pending = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip()
        elif m.group(3) is not None:
            attrs = m.group(2)
            href = re.search(r'HREF\s*=\s*"([^"]*)"', attrs, re.I)
            if not href: continue
            add = re.search(r'ADD_DATE\s*=\s*"(\d+)"', attrs, re.I)
            stack[-1]['children'].append({
                'type': 'bookmark',
                'title': html.unescape(re.sub(r'<[^>]+>', '', m.group(3))).strip(),
                'url': html.unescape(href.group(1)).strip(),
                'add_date': int(add.group(1)) if add else 0})
        elif tok.upper().startswith('</DL'):
            if len(stack) > 1: stack.pop()
        else:  # <DL>
            if pending is not None:
                node = {'type': 'folder', 'title': pending, 'children': []}
                stack[-1]['children'].append(node); stack.append(node); pending = None
    return root['children']

def _iso(ts):
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return None
    if ts <= 0: return None
    import datetime
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')

def _ts_of(v):
    if isinstance(v, (int, float)) and v > 0:
        return int(v / 1000) if v > 10_000_000_000 else int(v)
    if isinstance(v, str) and v.strip():
        t = v.strip()
        if t.isdigit(): return _ts_of(int(t))
        try:
            import datetime
            return int(datetime.datetime.fromisoformat(t.replace('Z', '+00:00')).timestamp())
        except Exception:
            return 0
    return 0

def build_json_export(children):
    """JSON 导出：文件夹层级 + 备注/星标/评分/打开次数/链接状态。
    只含普通书签树（XBEL + meta 侧车），不读取任何单独保管的数据。"""
    meta = load_meta(); statuses = load_statuses()
    notes = meta.get('notes') or {}; opened = meta.get('opened') or {}
    created = meta.get('created') or {}; added = meta.get('added') or {}
    count = 0
    def conv(nodes):
        nonlocal count
        out = []
        for n in nodes:
            if n['type'] == 'folder':
                out.append({'type': 'folder', 'title': n['title'],
                            'children': conv(n['children'])})
            else:
                count += 1
                url = n['url']; nt = notes.get(url) or {}
                op = opened.get(url)
                if isinstance(op, (int, float)):
                    op = {'count': 1, 'last': int(op)}
                if not isinstance(op, dict): op = {}
                ts = created.get(url) or added.get(url) or 0
                out.append({
                    'type': 'bookmark', 'title': n['title'], 'url': url,
                    'created_at': _iso(ts),
                    'note': nt.get('note') or '',
                    'alt_urls': ([str(x).strip() for x in nt['alt_urls'] if str(x).strip()] if isinstance(nt.get('alt_urls'), list) else ([str(nt['alt_url']).strip()] if str(nt.get('alt_url') or '').strip() else [])),
                    'alt_net': ({str(k): v for k, v in nt['alt_net'].items() if v in ('lan', 'wan')} if isinstance(nt.get('alt_net'), dict) else {}),
                    'alt_url': (([str(x).strip() for x in nt['alt_urls'] if str(x).strip()] if isinstance(nt.get('alt_urls'), list) else []) or ([str(nt['alt_url']).strip()] if str(nt.get('alt_url') or '').strip() else ['']))[0],
                    'starred': bool(nt.get('starred')),
                    'rating': max(0, min(5, int(nt.get('rating') or 0))),
                    'open_count': int(op.get('count') or 0),
                    'last_opened_at': _iso(op.get('last') or 0),
                    'status': statuses.get(url, 'unknown'),
                })
        return out
    tree = conv(children)
    return {'format': 'liyp-bookmarks', 'version': 1,
            'exported_at': _iso(time.time()), 'count': count,
            'note': '仅包含普通书签树，不包含其他单独保管的数据',
            'tree': tree}

def parse_json_import(text):
    """解析本工具导出的 JSON（也接受顶层数组），返回与 parse_netscape 相同的节点形状，
    书签额外带 note/starred/rating/open_count/last_opened。格式不对抛 ValueError。"""
    try:
        data = json.loads(text)
    except Exception:
        raise ValueError('没识别出书签，请确认是本工具导出的 JSON 文件')
    if isinstance(data, dict):
        nodes = data.get('tree')
        if nodes is None: nodes = data.get('bookmarks')
    else:
        nodes = data
    if not isinstance(nodes, list):
        raise ValueError('没识别出书签，请确认是本工具导出的 JSON 文件')
    def conv(items, depth=0):
        if depth > 20: raise ValueError('文件夹层级太深')
        out = []
        for n in items:
            if not isinstance(n, dict): continue
            title = str(n.get('title') or '').strip()
            if n.get('type') == 'folder' or isinstance(n.get('children'), list):
                out.append({'type': 'folder', 'title': title or '未命名文件夹',
                            'children': conv(n.get('children') or [], depth + 1)})
            else:
                url = str(n.get('url') or n.get('href') or '').strip()
                if not url: continue
                try: rating = max(0, min(5, int(n.get('rating') or 0)))
                except (TypeError, ValueError): rating = 0
                try: oc = max(0, int(n.get('open_count') or 0))
                except (TypeError, ValueError): oc = 0
                out.append({'type': 'bookmark', 'title': title or url, 'url': url,
                            'add_date': _ts_of(n.get('created_at') or n.get('created') or n.get('add_date')),
                            'note': str(n.get('note') or '')[:2000],
                            'alt_urls': ([str(x).strip()[:2000] for x in n['alt_urls'] if str(x).strip()] if isinstance(n.get('alt_urls'), list) else ([str(n['alt_url']).strip()[:2000]] if str(n.get('alt_url') or '').strip() else []))[:10],
                            'alt_net': ({str(k)[:2000]: v for k, v in n['alt_net'].items() if v in ('lan', 'wan')} if isinstance(n.get('alt_net'), dict) else {}),
                            'alt_url': str(n.get('alt_url') or '').strip()[:2000],
                            'starred': bool(n.get('starred')), 'rating': rating,
                            'open_count': oc,
                            'last_opened': _ts_of(n.get('last_opened_at') or n.get('last_opened'))})
        return out
    result = conv(nodes)
    def has_bm(ns):
        return any(n['type'] == 'bookmark' or has_bm(n.get('children') or []) for n in ns)
    if not has_bm(result):
        raise ValueError('JSON 里没有书签')
    return result

def process_status_report(source, results, scope_label=None, subset_urls=None):
    """合并某位置的检查结果，更新状态、未处理变化与检查历史。调用方需持有 LOCK。"""
    old = load_statuses()
    meta = load_meta()
    sources = meta.setdefault('sources', {})
    if not sources and old:
        sources['github'] = dict(old)
    mine = {}
    flagged_inferred = set(); flagged_changed = {}
    for r in results:
        u, st = r.get('url'), r.get('status') or r.get('merged')
        if u and st in ('ok', 'blocked', 'unreachable', 'likely_dead', 'dead'):
            mine[u] = st
            if r.get('inferred'): flagged_inferred.add(u)
            if r.get('reason') in ('content_changed','content_changed_risk'): flagged_changed[u] = {'page_title': str(r.get('page_title') or '')[:120], 'level': 'risk' if r.get('reason')=='content_changed_risk' else 'weak'}
    # 同域名推断（本轮）：同站有正常条时被拦截推断正常；404/likely/dead 不推断
    mine, inferred_urls = infer_same_domain(mine)
    inferred_urls |= {u for u in flagged_inferred if mine.get(u) == 'ok'}
    prev_mine = sources.get(source, {})
    if subset_urls is not None and prev_mine:
        prev_mine.update(mine); sources[source] = prev_mine  # 子集检测只更新子集，不清其余
    elif prev_mine and len(mine) < len(prev_mine) * 0.5:
        prev_mine.update(mine); sources[source] = prev_mine  # 部分回传只更新，不清掉其余
    else:
        sources[source] = mine
    # 来源新鲜度：旧来源（如未启用的 GitHub 美国）超过 14 天不再参与合并，
    # 否则它当年的 ok 会永远盖住新检测的失效/连不上（s.ip21.cn 绿点根源）。
    ts_map = meta.setdefault('sources_ts', {}); ts_map[source] = int(time.time())
    cur = {}
    for src_name, src_map in sources.items():
        if src_name != source and time.time() - (ts_map.get(src_name) or 0) > 14 * 86400:
            continue
        for u, st in src_map.items():
            cur[u] = merge_status(cur.get(u, 'unknown'), st)
    for u in (meta.get('status_override') or {}):
        cur[u] = 'ok'  # 手动标记正常覆盖自动检查
    # 合并后补算：另一位置/存量已有同站正常条时，本轮被拦截也推断正常；
    # 否则子集检测重算合并状态会把启动补算的结果打回被拦截。
    retro_inferred = infer_blocked_by_ok_hosts(cur, meta.get('status_override') or {})
    for u in retro_inferred: cur[u] = 'ok'
    inferred_urls |= retro_inferred
    # 同域名推断标注：前端圆点悬停/详情显示「正常（同域名推断）」
    inferred_map = meta.get('status_inferred')
    if not isinstance(inferred_map, dict): inferred_map = {}
    for u in inferred_urls:
        inferred_map[u] = {'host': _norm_host(u),
                           'source': source if u in mine else 'retroactive',
                           'at': int(time.time())}
    for u in mine:
        if u not in inferred_urls and mine[u] != 'blocked':
            inferred_map.pop(u, None)  # 本轮实测结果 supersede 旧推断
    for u in list(inferred_map):
        if cur.get(u) != 'ok' or u in (meta.get('status_override') or {}):
            inferred_map.pop(u, None)
    meta['status_inferred'] = inferred_map
    # 内容已变标注：手动标记正常可压制（cur 已被 override 改 ok，下方清理）
    changed_map = meta.get('status_changed')
    if not isinstance(changed_map, dict): changed_map = {}
    for u in mine:
        if u in flagged_changed and mine[u] == 'likely_dead':
            changed_map[u] = {**flagged_changed[u], 'source': source, 'at': int(time.time())}
        elif mine[u] == 'ok':
            changed_map.pop(u, None)
    for u in list(changed_map):
        if cur.get(u) != 'likely_dead' or u in (meta.get('status_override') or {}):
            changed_map.pop(u, None)
    meta['status_changed'] = changed_map
    save_statuses(cur)
    _, _, children, _ = read_state()
    in_dead, outside, titles = set(), set(), {}
    def classify(nodes, trail=()):
        for n in nodes:
            if n['type'] == 'bookmark':
                titles[n['url']] = n['title']
                if trail[:1] == ('失效待恢复',) and '重复' not in trail:
                    in_dead.add(n['url'])
                elif '回收站' not in trail and trail[:1] != ('重复副本',):
                    outside.add(n['url'])
            else:
                classify(n['children'], trail + (n['title'],))
    classify(children)
    if subset_urls is not None:
        _sub = set(subset_urls); outside &= _sub; in_dead &= _sub
    new_dead = sorted(u for u in outside
        if cur.get(u) in ('dead', 'likely_dead') and old.get(u) not in ('dead', 'likely_dead'))
    # 已恢复只认 ok：单位置 403 被拦截（如 VPS 被 52pojie 拦）不得单独判定恢复，
    # 只记为待确认，避免删帖被误判恢复。
    recovered = sorted(u for u in in_dead
        if cur.get(u) == 'ok' and old.get(u) in ('dead', 'likely_dead'))
    recovered_pending = sorted(u for u in in_dead
        if cur.get(u) == 'blocked' and old.get(u) in ('dead', 'likely_dead'))
    pend = meta.get('pending_changes') or {}
    pend_dead = sorted({u for u in pend.get('new_dead', []) + new_dead
                        if u in outside and cur.get(u) in ('dead', 'likely_dead')})
    pend_rec = sorted({u for u in pend.get('recovered', []) + recovered
                       if u in in_dead and cur.get(u) == 'ok'})
    pend_del = sorted({u for u in pend.get('deleted', []) if u not in titles})
    if pend_dead or pend_rec:  # deleted 仅附带展示，只剩 deleted 不生成提醒
        meta['pending_changes'] = {'at': int(time.time()), 'source': source,
            'new_dead': pend_dead, 'recovered': pend_rec, 'deleted': pend_del}
    else:
        meta.pop('pending_changes', None)
    meta['last_check'] = {'at': int(time.time()), 'source': source, 'scope': scope_label or '全部链接'}
    meta['status_updated_at'] = time.time()
    save_meta(meta)
    from collections import Counter
    _scope_urls = [u for u in titles if subset_urls is None or u in set(subset_urls)]
    counts = dict(Counter(cur.get(u, 'unknown') for u in _scope_urls))
    changes = [{'url': u, 'title': titles.get(u, ''), 'from': old.get(u, 'unknown'), 'to': cur[u],
                **({'inferred': True} if u in inferred_urls else {}), **({'reason': 'content_changed_risk' if changed_map[u].get('level')=='risk' else 'content_changed', 'page_title': changed_map[u]['page_title']} if u in changed_map else {})}
               for u in sorted(cur) if u in titles and u in set(_scope_urls) and old.get(u) != cur[u]]
    inferred_list = [{'url': u, 'title': titles.get(u, '')}
                     for u in sorted(inferred_urls)
                     if u in titles and (subset_urls is None or u in set(subset_urls))]
    append_history({'at': int(time.time()), 'source': source, 'scope': scope_label or '全部链接',
        'total': len(_scope_urls),
        'counts': counts, 'new_dead': [{'url': u, 'title': titles.get(u, ''), **({'reason': 'content_changed_risk' if changed_map[u].get('level')=='risk' else 'content_changed', 'page_title': changed_map[u]['page_title']} if u in changed_map else {})} for u in new_dead],
        'recovered': [{'url': u, 'title': titles.get(u, '')} for u in recovered],
        'recovered_pending': [{'url': u, 'title': titles.get(u, '')} for u in recovered_pending],
        'inferred': inferred_list,
        'changes': changes})
    return {'count': len(cur), 'new_dead': len(new_dead), 'recovered': len(recovered),
            'recovered_pending': len(recovered_pending), 'inferred': len(inferred_list)}




CHECK_SCHEDULE_FILE = os.environ.get('BM_CHECK_SCHEDULE_FILE', os.path.join(os.path.dirname(DATA_FILE), '.check-schedule.json'))
def load_check_schedule():
    """定期检测设置：默认开、周五20:00。weekday 0=周一…6=周日。"""
    d = {'enabled': True, 'weekday': 4, 'time': '20:00'}
    try:
        raw = json.load(open(CHECK_SCHEDULE_FILE, encoding='utf-8'))
        if isinstance(raw, dict):
            d['enabled'] = bool(raw.get('enabled', True))
            wd = int(raw.get('weekday', 4)); d['weekday'] = wd if 0 <= wd <= 6 else 4
            t = str(raw.get('time') or '20:00')
            if re.match(r'^([01]\d|2[0-3]):[0-5]\d$', t): d['time'] = t
    except Exception: pass
    if os.environ.get('BM_WEEKLY_CHECK', '1') == '0': d['enabled'] = False
    return d
def save_check_schedule(enabled, weekday, time_text):
    wd = int(weekday)
    if not (0 <= wd <= 6): raise ValueError('星期不对')
    t = str(time_text or '').strip()
    if not re.match(r'^([01]\d|2[0-3]):[0-5]\d$', t): raise ValueError('时间格式不对，用 HH:MM')
    d = {'enabled': bool(enabled), 'weekday': wd, 'time': t}
    os.makedirs(os.path.dirname(CHECK_SCHEDULE_FILE) or '.', exist_ok=True)
    tmp = CHECK_SCHEDULE_FILE + '.tmp'
    json.dump(d, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
    os.chmod(tmp, 0o600); os.replace(tmp, CHECK_SCHEDULE_FILE)
    return load_check_schedule()
WEEKLY_CHECK_FILE = os.environ.get('BM_WEEKLY_CHECK_FILE', os.path.join(os.path.dirname(DATA_FILE), '.weekly-check.json'))
def _weekly_check_due(now=None):
    """后端内置定期检测：默认周五20:00每周一次，设置页可改开关/星期/时间；关机错过则开机后补跑一次，关掉不自动检测。"""
    import datetime as _dt
    cfg = load_check_schedule()
    if not cfg['enabled']: return False
    tz = _dt.timezone(_dt.timedelta(hours=8))
    now = now or _dt.datetime.now(tz)
    hh, mm = (int(x) for x in cfg['time'].split(':'))
    days = (now.weekday() - cfg['weekday']) % 7
    friday = (now - _dt.timedelta(days=days)).replace(hour=hh, minute=mm, second=0, microsecond=0)
    if now < friday: friday -= _dt.timedelta(days=7)
    try:
        st = json.load(open(WEEKLY_CHECK_FILE, encoding='utf-8'))
        if float(st.get('last_run_at') or 0) >= friday.timestamp(): return False
    except Exception: pass
    # 外部定时（如 check_links.py）本周已回传 vps 结果时不重复跑
    try:
        ts = (load_meta().get('sources_ts') or {}).get('vps') or 0
        if float(ts) >= friday.timestamp(): return False
    except Exception: pass
    return True
def run_weekly_check():
    _, _, children, _ = read_state()
    urls, titles = [], {}
    def collect(nodes):
        for n in nodes:
            if n['type'] == 'bookmark': urls.append(n['url']); titles[n['url']] = n.get('title', '')
            else: collect(n.get('children', []))
    collect(children)
    uniq = sorted(set(urls))
    if not uniq: return {'total': 0}
    with CHECK_START_LOCK:
        if CHECK_PROGRESS['running']: return {'running': True}
        CHECK_PROGRESS.update(running=True, done=0, total=len(uniq), scope='每周自动检测',
                              bad=0, started=time.time(), eta_seconds=estimate_check_seconds(uniq), interrupted=False)
        save_check_state()
    try:
        def _done():
            CHECK_PROGRESS['done'] += 1
            if CHECK_PROGRESS['done'] % 10 == 0: save_check_state()
        results = run_polite_checks(uniq, check_one_url, _done, titles=titles)
        with LOCK:
            process_status_report('vps', results, scope_label='每周自动检测')
        CHECK_PROGRESS['bad'] = sum(1 for r in results if r['status'] != 'ok')
        refresh_failed_favicons(uniq)  # 周检测顺带复查失败图标
        tmp = WEEKLY_CHECK_FILE + '.tmp'
        json.dump({'last_run_at': time.time(), 'total': len(uniq)}, open(tmp, 'w'))
        os.replace(tmp, WEEKLY_CHECK_FILE)
        return {'total': len(uniq), 'bad': CHECK_PROGRESS['bad']}
    finally:
        CHECK_PROGRESS.update(running=False, last_finished=time.time()); save_check_state()
def weekly_check_scheduler():
    time.sleep(60)  # 开关在 load_check_schedule 里判，关掉后重新打开无需重启
    while True:
        try:
            if _weekly_check_due(): run_weekly_check()
        except Exception as e:
            print(f'[weekly-check] 调度失败 err={type(e).__name__}: {e}', file=sys.stderr, flush=True)
        time.sleep(1800)

__all__ = ['find_parent', 'folder_children', 'ensure_folder_path', 'path_of', '_FIXED_PREFIX', '_DOMAIN_LIKE', '_GENERIC_TAIL', '_host_of', '_split_segs', 'decode_entities', 'clean_title', 'flat_bookmarks', 'title_clean_preview', 'peers_for', '_SPECIAL_SEGMENTS', 'norm_url', 'find_normal_dup', 'fetch_page_title', 'title_fetch_error', 'backfill_title', 'backfill_title_async', 'apply_action', 'render_netscape', 'parse_netscape', '_iso', '_ts_of', 'build_json_export', 'parse_json_import', 'process_status_report', 'weekly_check_scheduler', 'run_weekly_check', 'load_check_schedule', 'save_check_schedule']
