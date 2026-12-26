import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from .icons import *
from .templates import *
from .store import *
from .mail import *
from .archive import *
from .check import *
from .private import *
from .tree import *
from .auth import *
from .life import *
from .links import *
from .software import *
from . import config

def _login_page():
    try:
        beian = str((load_meta().get('prefs') or {}).get('bm_icp_beian') or '').strip()
    except Exception:
        beian = ''
    if not re.fullmatch(r'[\u4e00-\u9fffA-Za-z0-9-]{1,40}', beian or ''):
        beian = ''
    footer = ''
    if beian:
        footer = ('<footer style="position:fixed;left:0;right:0;bottom:18px;text-align:center;'
                  'font-size:12.5px;color:var(--muted)"><a href="https://beian.miit.gov.cn/" '
                  'target="_blank" rel="noopener" style="color:inherit;text-decoration:none">'
                  + html.escape(beian) + '</a></footer>')
    return LOGIN_PAGE.replace('__ICP_BEIAN_FOOTER__', footer)

def _normalize_alt_url(v):
    v=str(v or '').strip()
    if not v or re.match(r'^[a-z][a-z0-9+.-]*://', v, re.I): return v
    host=re.split(r'[/?#]', v)[0]
    host=re.sub(r':\d+$', '', host).lower()
    priv=bool(v.startswith('[') or re.match(r'^(192\.168\.|10\.|169\.254\.|127\.)', host)
              or re.match(r'^172\.(1[6-9]|2\d|3[01])\.', host)
              or re.match(r'^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.', host)
              or host=='localhost' or re.search(r'\.(local|lan|home|internal|corp|intranet|localdomain)$', host)
              or re.match(r'^\d+\.\d+\.\d+\.\d+$', host)
              or ('.' not in host and re.match(r'^[a-z0-9-]+$', host)))
    return ('http://' if priv else 'https://')+v

def _alt_urls_of(obj):
    """备用地址列表：新 alt_urls 优先，旧 alt_url 自动兼容；去空去重限量。"""
    vals=[]
    if isinstance(obj,dict):
        raw=obj.get('alt_urls')
        if isinstance(raw,list): vals += [str(x).strip()[:2000] for x in raw]
        if obj.get('alt_url'): vals.append(str(obj['alt_url']).strip()[:2000])
    elif isinstance(obj,list):
        vals=[str(x).strip()[:2000] for x in obj]
    elif obj:
        vals=[str(obj).strip()[:2000]]
    out=[]
    for v in vals:
        v=_normalize_alt_url(v)
        if v and v not in out: out.append(v)
    return out[:10]

def _alt_net_of(obj, urls=None):
    """域名备用地址的手动网络标签 {url: 'lan'|'wan'}；自动不存，旧条目无此字段兼容。"""
    out={}
    if isinstance(obj, dict) and isinstance(obj.get('alt_net'), dict):
        for k, v in obj['alt_net'].items():
            u=_normalize_alt_url(str(k).strip()[:2000])
            if u and v in ('lan','wan') and (urls is None or u in urls):
                out[u]=v
    return out

def _set_alt_urls(cur, payload, old=None):
    """payload 带 alt_urls 或 alt_url 时写入新格式，并保留 alt_url=第一条兼容旧版。"""
    if 'alt_urls' in payload or 'alt_url' in payload:
        urls=_alt_urls_of(payload)
    elif old is not None:
        urls=_alt_urls_of(old)
    else:
        return cur
    cur['alt_urls']=urls
    cur['alt_url']=urls[0] if urls else ''
    # alt_net：payload 带了用 payload；没带（旧客户端）保留旧标签并按新地址过滤
    src=payload if (isinstance(payload,dict) and 'alt_net' in payload) else (old if old is not None else cur)
    net=_alt_net_of(src, urls)
    if net: cur['alt_net']=net
    else: cur.pop('alt_net', None)
    return cur


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _extra_headers(self, extra):
        extra = dict(extra or {})
        # 默认短会话活动续期：已登录的普通响应自动把 30 分钟窗口往后滑
        path = urlparse(self.path).path
        if path not in ('/api/login', '/api/logout', '/api/logout-all'):
            sess = self.session_info()
            if sess and not sess['trusted'] and 'Set-Cookie' not in extra:
                extra['Set-Cookie'] = session_cookie_header(False, sess.get('scene_id'))
        return extra
    def _gzip_body(self, body, ctype, extra):
        # Nginx 只 gzip HTML；lunar.js(437KB)/JSON 在应用层压，首开与接口都省流量
        extra = dict(extra or {})
        if (len(body) > 1024 and 'gzip' in (self.headers.get('Accept-Encoding') or '')
                and 'Content-Encoding' not in extra
                and any(t in ctype for t in ('text/', 'json', 'javascript'))):
            body = gzip.compress(body, 6)
            extra['Content-Encoding'] = 'gzip'
            extra.setdefault('Vary', 'Accept-Encoding')
        return body, extra
    def send_json(self, code, obj, extra=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        body, extra = self._gzip_body(body, 'application/json', extra)
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        for k, v in self._extra_headers(extra).items():
            for one in (v if isinstance(v, list) else [v]): self.send_header(k, one)
        self.end_headers(); self.wfile.write(body)
    def session_info(self):
        c = SimpleCookie(self.headers.get('Cookie', ''))
        if 'bm_session' not in c: return None
        sess = parse_cookie(c['bm_session'].value)
        if sess and sess.get('scene_id'):
            # 场景密码被删除后，已登录的只读会话立即失效
            if not any(str(e.get('id')) == str(sess['scene_id']) for e in load_scenes()):
                return None
        return sess
    def authed(self):
        return self.session_info() is not None
    def scene_entry(self):
        sess = self.session_info()
        if not sess or not sess.get('scene_id'): return None
        return next((e for e in load_scenes() if str(e.get('id')) == str(sess['scene_id'])), None)
    def admin_authed(self):
        sess = self.session_info()
        return bool(sess) and not sess.get('scene_id')
    def body_json(self):
        n = int(self.headers.get('Content-Length') or 0)
        return json.loads(self.rfile.read(n) or b'{}')
    def send_body(self, code, body, ctype, extra=None):
        if isinstance(body, str): body = body.encode()
        body, extra = self._gzip_body(body, ctype, extra)
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        for k, v in self._extra_headers(extra).items():
            for one in (v if isinstance(v, list) else [v]): self.send_header(k, one)
        self.end_headers(); self.wfile.write(body)
    def private_authed(self):
        if not self.admin_authed(): return False
        c = SimpleCookie(self.headers.get('Cookie', ''))
        if 'bm_private' not in c: return False
        try:
            exp, sig = c['bm_private'].value.split('.', 1)
            if int(exp) < time.time(): return False
            return hmac.compare_digest(sig, hmac.new(config.SECRET, ('private:' + exp).encode(), hashlib.sha256).hexdigest())
        except Exception:
            return False
    def private_cookie_header(self):
        return {'Set-Cookie': f'bm_private={private_cookie()}; Max-Age=600; Path=/; HttpOnly; Secure; SameSite=Lax'}
    def ext_authed(self):
        auth = self.headers.get('Authorization', '')
        return auth.startswith('Bearer ') and valid_ext_token(auth[7:].strip())
    def token_ok(self):
        t = load_token()
        return bool(t) and secrets.compare_digest(self.headers.get('X-BM-Token', ''), t)
    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path; qs = parse_qs(parsed.query)
        if self.scene_entry() and ((path.startswith('/api/') and path not in ('/api/data', '/api/meta', '/api/session-info', '/api/weather', '/api/ip-loc')) or path == '/quick-add'):
            return self.send_json(403, {'error': '场景密码为只读登录，不能使用此功能'})
        if path == '/manifest.webmanifest':
            return self.send_body(200, json.dumps({
                'name': "书途同归 Markway", 'short_name': '书签', 'id': '/', 'start_url': '/', 'scope': '/',
                'display': 'standalone', 'background_color': '#eefaf4', 'theme_color': '#12806e',
                'icons': [
                    {'src': '/icon-192.png?v=teal2', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
                    {'src': '/icon-512.png?v=teal2', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
                    {'src': '/icon-maskable-192.png?v=teal2', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'maskable'}, {'src': '/icon-maskable-512.png?v=teal2', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}, {'src': '/icon.svg?v=teal2', 'sizes': 'any', 'type': 'image/svg+xml', 'purpose': 'any'}]},
                ensure_ascii=False),
                'application/manifest+json; charset=utf-8')
        if path in ('/icon-192.png', '/icon-512.png', '/favicon.ico',
                    '/icon-maskable-192.png', '/icon-maskable-512.png'):
            key = ('mask512' if 'maskable-512' in path else 'mask192' if 'maskable' in path
                   else 512 if '512' in path else 192)
            return self.send_body(200, icon_png(key), 'image/png',
                                  {'Cache-Control': 'public, max-age=86400'})
        if path == '/icon.svg':
            return self.send_body(200, ICON_SVG, 'image/svg+xml',
                                  {'Cache-Control': 'public, max-age=86400'})
        if path == '/sw.js':
            return self.send_body(200, "const C='bm-shell-v10-teal';"
                "self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(['/icon.svg?v=teal2','/icon-192.png?v=teal2','/icon-512.png?v=teal2','/manifest.webmanifest'])));self.skipWaiting()});"
                "self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>clients.claim())));"
                "self.addEventListener('fetch',e=>{const u=new URL(e.request.url);"
                "if(u.pathname.startsWith('/api/')||u.pathname.startsWith('/dav/'))return;"
                "if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>caches.match('/icon.svg?v=teal2')));return}"
                "e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)))});",
                'application/javascript; charset=utf-8', {'Service-Worker-Allowed': '/'})
        if path == '/lunar.js':
            try:
                with open(LUNAR_FILE, 'rb') as f: data = f.read()
            except OSError:
                try:
                    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lunar.js'), 'rb') as f: data = f.read()
                except OSError:
                    return self.send_body(404, 'not found', 'text/plain')
            return self.send_body(200, data, 'application/javascript; charset=utf-8',
                                  {'Cache-Control': 'public, max-age=2592000, immutable'})
        if path == '/api/ip-loc':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            ip = (self.headers.get('X-Forwarded-For') or '').split(',')[0].strip() or self.client_address[0]
            import ipaddress
            try:
                if not ipaddress.ip_address(ip).is_global: raise ValueError('private')
            except Exception:
                return self.send_json(400, {'error': 'IP定位不可用'})
            for url, pick in [
                ('https://ipwho.is/' + ip + '?lang=zh-CN', lambda d: (d.get('city'), d.get('latitude'), d.get('longitude'), d.get('region')) if d.get('success') else None),
                ('http://ip-api.com/json/' + ip + '?lang=zh-CN&fields=status,city,regionName,lat,lon', lambda d: (d.get('city'), d.get('lat'), d.get('lon'), d.get('regionName')) if d.get('status') == 'success' else None),
            ]:
                try:
                    got = pick(_fetch_json(url, timeout=6))
                    if got and got[0] and got[1] is not None:
                        return self.send_json(200, {'name': got[0], 'lat': got[1], 'lon': got[2], 'admin': got[3] or '', 'src': 'ip', 'approx': True})
                except Exception:
                    pass
            return self.send_json(502, {'error': 'IP定位失败'})
        if path == '/api/hotlist':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            src = (qs.get('source') or ['weibo'])[0]
            _src = src if src in ('weibo','zhihu','baidu','toutiao','ithome') else 'baidu'
            _d = hotlist_payload(_src)
            _age = max(0, int(time.time()) - int(_d.get('fetched_at') or time.time()))
            return self.send_json(200, _d, {'Cache-Control': f'private, max-age={max(0, 600 - _age)}, stale-while-revalidate=300'})
        if path == '/api/weather':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                lat = float((qs.get('lat') or [''])[0]); lon = float((qs.get('lon') or [''])[0])
                assert -90 <= lat <= 90 and -180 <= lon <= 180
            except Exception:
                return self.send_json(400, {'error': '坐标无效'})
            city = (qs.get('city') or [''])[0][:30]; admin = (qs.get('admin') or [''])[0][:30]
            district = (qs.get('district') or [''])[0][:30]
            _d = weather_payload(lat, lon, city, admin, district)
            _age = max(0, int(time.time()) - int(_d.get('fetched_at') or time.time()))
            return self.send_json(200, _d, {'Cache-Control': f'private, max-age={max(0, 1800 - _age)}, stale-while-revalidate=600'})
        if path == '/api/urls':
            if not self.token_ok(): return self.send_json(401, {'error': 'token 无效'})
            _, _, children, _ = read_state()
            items = {}
            def collect(nodes):
                for n in nodes:
                    if n['type'] == 'bookmark': items[n['url']] = n.get('title', '')
                    else: collect(n['children'])
            collect(children)
            return self.send_json(200, {'urls': sorted(items),
                'items': [{'url': u, 'title': items[u]} for u in sorted(items)]})
        if path == '/api/ext/info':
            if not self.ext_authed(): return self.send_json(401, {'error': '未登录'})
            url = (qs.get('url') or [''])[0].strip()
            _, _, children, _ = read_state()
            folders, marks = [], []
            def walk(nodes, trail):
                for n in nodes:
                    if n['type'] == 'folder' and n['title'] == '回收站' and not trail:
                        continue  # 零痕迹：回收站不下发扩展
                    if n['type'] == 'folder':
                        folders.append({'id': n['id'], 'title': n['title'],
                                        'path': ' / '.join(trail + [n['title']]), 'depth': len(trail)})
                        walk(n['children'], trail + [n['title']])
                    else:
                        marks.append({'url': n['url'], 'title': n['title'],
                                      'folder': ' / '.join(trail) or '未分组（根目录）',
                                      'folder_id': None})
            walk(children, [])
            # fill folder_id for marks via second pass
            def walk2(nodes, fid):
                for n in nodes:
                    if n['type'] == 'folder': walk2(n['children'], n['id'])
                    else:
                        for m in marks:
                            if m['url'] == n['url'] and m['folder_id'] is None:
                                m['folder_id'] = fid or 'root'
            walk2(children, 'root')
            # 同站提醒只数正常区：失效待恢复/重复副本/回收站/神秘星球等特殊区不计数、不泄漏
            _special = ('回收站', '失效待恢复', '重复副本', '神秘星球', '确认失效', '大概率失效')
            normal_marks = [m for m in marks
                            if not any(seg in _special for seg in m['folder'].split(' / '))]
            dup = next((m for m in normal_marks if url and m['url'] == url), None)
            suggestion = None
            same_site = None
            try:
                dom = (urlparse(url).hostname or '').removeprefix('www.')
                same = [m for m in normal_marks if (urlparse(m['url']).hostname or '').removeprefix('www.') == dom] if dom else []
                if same:
                    from collections import Counter
                    top = Counter(m['folder'] for m in same).most_common(1)[0]
                    fid = next((m['folder_id'] for m in same if m['folder'] == top[0]), None)
                    suggestion = {'folder': top[0], 'folder_id': fid, 'count': len(same), 'domain': dom}
                    ignored = dom in (load_meta().get('same_site_ignore') or {})
                    same_site = {'domain': dom, 'count': len(same), 'folder': top[0],
                                 'title': same[0]['title'] if len(same) == 1 else '',
                                 'ignored': ignored}
            except Exception:
                pass
            default_id = next((f['id'] for f in folders if '先收着' in f['title']), 'inbox')
            return self.send_json(200, {'folders': folders, 'default_folder_id': default_id,
                                        'duplicate': dup, 'suggestion': suggestion,
                                        'same_site': same_site})
        if path == '/api/session-info':
            sess = self.session_info()
            if not sess: return self.send_json(401, {'error': '未登录'})
            entry = self.scene_entry()
            return self.send_json(200, {'trusted': sess['trusted'], 'expires_at': sess['exp'],
                                        'remaining': max(0, sess['exp'] - int(time.time())),
                                        'readonly': bool(entry),
                                        'scene': scene_public(entry) if entry else None})
        if path == '/api/smtp':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            return self.send_json(200, smtp_public())
        if path == '/api/nas-backup':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            return self.send_json(200, nas_public())
        if path == '/api/check-schedule':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            return self.send_json(200, load_check_schedule())
        if path == '/api/github-token':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            tok = os.environ.get('BM_GITHUB_TOKEN', '').strip()
            if not tok:
                try: tok = open(GITHUB_TOKEN_FILE, encoding='utf-8').read().strip()
                except Exception: tok = ''
            return self.send_json(200, {'configured': bool(tok)})
        if path == '/api/scene-passwords':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            return self.send_json(200, {'scenes': [scene_public(e) for e in load_scenes()]})
        if path == '/api/extension.zip':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                with open(EXTENSION_ZIP, 'rb') as f: blob = f.read()
            except OSError:
                return self.send_json(404, {'error': '插件包不存在'})
            return self.send_body(200, blob, 'application/zip',
                {'Content-Disposition': 'attachment; filename="xianshouzhe-extension.zip"'})
        if path == '/api/extension.crx':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                with open(EXTENSION_CRX, 'rb') as f: blob = f.read()
            except OSError:
                return self.send_json(404, {'error': '插件包不存在'})
            return self.send_body(200, blob, 'application/x-chrome-extension',
                {'Content-Disposition': 'attachment; filename="xianshouzhe-extension.crx"'})
        if path == '/api/meta':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta()
            if (meta.get('last_check') or meta.get('pending_changes')) and not load_history():
                meta.pop('last_check', None); meta.pop('pending_changes', None); save_meta(meta)
            # 最常打开近7/30天（滚动窗口）：历史点击从使用记录补齐 events（仅响应内合并，不落盘）
            try:
                with open(ACTIVITY_FILE, encoding='utf-8') as f: rows = json.load(f)
                opened = meta.setdefault('opened', {})
                _reset_at = int(meta.get('open_reset_at') or 0)
                for r in rows if isinstance(rows, list) else []:
                    if r.get('kind') != 'open': continue
                    if _reset_at and int(r.get('at') or 0) <= _reset_at: continue
                    u = str(r.get('desc', '')).rsplit(' ', 1)[-1]
                    if not u.startswith('http'): continue
                    cur = opened.get(u)
                    if isinstance(cur, (int, float)): cur = {'count': 1, 'last': int(cur)}
                    if not isinstance(cur, dict): cur = {'count': 0, 'last': 0}
                    ev = cur.get('events') if isinstance(cur.get('events'), list) else []
                    if int(r.get('at') or 0) not in ev: ev.append(int(r.get('at') or 0))
                    cur['events'] = sorted(ev)[-300:]; opened[u] = cur
            except Exception:
                pass
            entry = self.scene_entry()
            if entry:
                # 只读场景：meta 只给关联文件夹内书签的备注/打开记录，便签/事项/提醒等一律不给
                try:
                    _, _, _children, _ = read_state()
                    _nodes = scene_nodes(_children, entry)
                except Exception:
                    _nodes = []
                _urls = set(u for n in _nodes for u in subtree_urls(n))
                _fids = set(i for n in _nodes for i in subtree_folder_ids(n))
                def _filt(d):
                    return {k: v for k, v in (d or {}).items() if k in _urls} if isinstance(d, dict) else {}
                meta = {'notes': _filt(meta.get('notes')), 'opened': _filt(meta.get('opened')),
                        'added': _filt(meta.get('added')), 'created': _filt(meta.get('created')),
                        'status_inferred': _filt(meta.get('status_inferred')), 'status_changed': _filt(meta.get('status_changed')),
                        'folder_styles': {k: v for k, v in (meta.get('folder_styles') or {}).items()
                                          if k in _fids or k in ('__home__', '__folders__')},
                        'stickies': [], 'cal_events': [], 'reminders': {}, 'archive_texts': {},
                        'todos': [], 'countdowns': [], 'custom_cards': []}
                return self.send_json(200, meta)
            try:
                meta['archive_texts'] = {u: (r.get('text') or '')[:3000] for u, r in load_archives().items() if r.get('text')}
            except Exception:
                meta['archive_texts'] = {}
            return self.send_json(200, meta)
        if path == '/api/archive':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            u = (parse_qs(urlparse(self.path).query).get('url') or [''])[0]
            return self.send_json(200, load_archives().get(u) or {})
        if path == '/api/wayback':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            url = (qs.get('url') or [''])[0]
            if not url: return self.send_json(400, {'error': '缺少 url'})
            meta = load_meta(); cache = meta.setdefault('wayback', {})
            if url in cache: return self.send_json(200, cache[url])
            result = {'available': False}
            try:
                api = 'https://archive.org/wayback/available?url=' + quote(url, safe='')
                req = urllib.request.Request(api, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=10) as r:
                    snap = json.loads(r.read()).get('archived_snapshots', {}).get('closest', {})
                if snap.get('available'):
                    result = {'available': True, 'url': snap.get('url'), 'timestamp': snap.get('timestamp')}
            except Exception as e:
                return self.send_json(502, {'error': f'Wayback 查询失败：{e}'})
            cache[url] = result; save_meta(meta)
            return self.send_json(200, result)
        if path == '/quick-add':
            if not self.authed():
                return self.send_body(200, _login_page(), 'text/html; charset=utf-8')
            return self.send_body(200, QUICK_ADD_PAGE, 'text/html; charset=utf-8',
                {'Cache-Control': 'no-store'})
        if path == '/api/activity':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                with open(ACTIVITY_FILE, encoding='utf-8') as f: rows = json.load(f)
            except Exception:
                rows = []
            if not self.private_authed():
                rows = [r for r in rows if not r.get('private')]
            return self.send_json(200, {'activity': rows[::-1]})
        if path == '/api/favicon':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            u = (parse_qs(urlparse(self.path).query).get('u') or [''])[0]
            pu = urlparse(u)
            if pu.scheme not in ('http', 'https') or not pu.hostname:
                return self.send_json(400, {'error': 'bad url'})
            got = fetch_favicon(f'{pu.scheme}://{pu.netloc}')
            if not got:
                body=json.dumps({'error':'no favicon'}).encode(); return self.send_body(404,body,'application/json',{'Cache-Control':'private, max-age=86400'})
            # ETag 校验：图标补抓/更换后浏览器能及时拿到新图，不被长缓存钉死旧图
            etag = '"' + hashlib.md5(got[0]).hexdigest() + '"'
            if self.headers.get('If-None-Match') == etag:
                self.send_response(304)
                self.send_header('ETag', etag)
                self.send_header('Cache-Control', 'private, no-cache')
                self.end_headers(); return
            return self.send_body(200, got[0], got[1], {'Cache-Control': 'private, no-cache', 'ETag': etag})
        if path == '/api/check-history':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            return self.send_json(200, {'history': load_history()[::-1], 'progress': CHECK_PROGRESS})
        if path == '/api/check-progress':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            # status_updated_at：外部回传/补算/手动标记都会更新，
            # 前端据此刷新状态，避免圆点悬停文案停留在旧状态
            return self.send_json(200, {**CHECK_PROGRESS,
                'status_updated_at': load_meta().get('status_updated_at') or 0})
        if path == '/api/data':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                _raw, h, children, _highest = read_state()
            except Exception as e:
                return self.send_json(500, {'error': f'读取书签失败：{e}'})
            # 真实新收藏检测：首次建立已知 URL 基线（存量/导入种子不算最近添加），
            # 之后新出现的 URL（浏览器收藏经 Floccus 同步进来等）记 added 时间
            entry = self.scene_entry()
            try:
                if entry: raise RuntimeError('readonly')
                urls = []
                def _collect(nodes):
                    for n in nodes:
                        if n.get('type') == 'bookmark': urls.append(n.get('url') or '')
                        else: _collect(n.get('children') or [])
                _collect(children)
                with LOCK:
                    meta = load_meta(); known = meta.get('known_urls')
                    if not isinstance(known, list):
                        meta['known_urls'] = sorted(set(urls)); save_meta(meta)
                    else:
                        new_urls = [u for u in set(urls) if u and u not in set(known)]
                        if new_urls:
                            added = meta.setdefault('added', {})
                            for u in new_urls: added.setdefault(u, int(time.time()))
                            meta['known_urls'] = sorted(set(known) | set(urls))
                            save_meta(meta)
            except Exception:
                pass
            _st = load_statuses()
            for _u in (load_meta().get('status_override') or {}):
                _st[_u] = 'ok'
            if entry:
                nodes = scene_nodes(children, entry)
                _urls = set(u for n in nodes for u in subtree_urls(n))
                _titles = [n.get('title') for n in nodes] or scene_folder_titles(entry)
                out = {'hash': h, 'tree': nodes,
                       'statuses': {u: v for u, v in _st.items() if u in _urls},
                       'scene': {**scene_public(entry), 'folder_titles': _titles,
                                 'folder_title': '、'.join(_titles),
                                 'folder_missing': not nodes}}
                return self.send_json(200, out)
            # 零痕迹兜底：顶层「回收站」永不下发前端（只在神秘星球内侧存）
            _tree = [n for n in children
                     if not (n.get('type') == 'folder' and n.get('title') == '回收站')]
            out = {'hash': h, 'tree': _tree, 'statuses': _st, 'scene': None}
            if self.private_authed():
                out['trash_count'] = len(load_private().get('trash', []))
            return self.send_json(200, out)
        if path == '/api/export.html':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                _, _, children, _ = read_state()
            except Exception as e:
                return self.send_json(500, {'error': f'读取书签失败：{e}'})
            body = render_netscape(children).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Disposition', 'attachment; filename="bookmarks.html"')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
            return
        if path == '/api/export.json':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                _, _, children, _ = read_state()
            except Exception as e:
                return self.send_json(500, {'error': f'读取书签失败：{e}'})
            body = json.dumps(build_json_export(children),
                              ensure_ascii=False, indent=2).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Disposition',
                'attachment; filename="bookmarks-%s.json"' % time.strftime('%Y%m%d'))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
            return
        if path == '/software':
            if not SOFTWARE_ENABLED: return self.send_json(404, {'error': 'not found'})
            if not self.admin_authed():
                return self.send_body(200, _login_page(), 'text/html; charset=utf-8',
                                      {'Cache-Control': 'no-store'})
            return self.send_body(200, SOFTWARE_PAGE, 'text/html; charset=utf-8',
                                  {'Cache-Control': 'private, no-cache, must-revalidate'})
        if path == '/api/software':
            if not SOFTWARE_ENABLED: return self.send_json(404, {'error': 'not found'})
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            return self.send_json(200, {'items': load_software()})
        if path in ('/', '/index.html'):
            if not self.authed():
                return self.send_body(200, _login_page(), 'text/html; charset=utf-8',
                                      {'Cache-Control': 'no-store'})
            # 首页 517KB：private 缓存 + ETag 每次回源校验，未变回 304 不重下；
            # 部署新版 ETag 必变；登出时 Clear-Site-Data 清缓存，不留公用电脑
            _headers = {'Cache-Control': 'private, no-cache, must-revalidate', 'ETag': APP_ETAG}
            if (self.headers.get('If-None-Match') or '').strip() == APP_ETAG:
                self.send_response(304)
                for k, v in self._extra_headers(_headers).items():
                    for one in (v if isinstance(v, list) else [v]): self.send_header(k, one)
                self.end_headers(); return
            return self.send_body(200, APP_PAGE, 'text/html; charset=utf-8', _headers)
        self.send_json(404, {'error': 'not found'})
    def do_POST(self):
        path = urlparse(self.path).path
        try: p = self.body_json()
        except Exception: return self.send_json(400, {'error': '请求格式错误'})
        if path == '/api/collect-preview':
            # 添加弹窗粘贴多链接预览：拆分+短链解析+逐条标题，不落盘
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            items = collect_preview(str(p.get('text') or ''))
            return self.send_json(200, {'ok': True, 'count': len(items), 'items': items})
        if self.scene_entry() and path not in ('/api/login', '/api/logout'):
            return self.send_json(403, {'error': '场景密码为只读登录，不能修改'})
        if path == '/api/software':
            if not SOFTWARE_ENABLED: return self.send_json(404, {'error': 'not found'})
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            code, out = software_action(p)
            return self.send_json(code, out)
        if path == '/api/dismiss-changes':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta(); meta.pop('pending_changes', None); save_meta(meta)
            return self.send_json(200, {'ok': True})
        if path == '/api/smtp':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = save_smtp_config(p)
            except Exception as e:
                return self.send_json(400, {'error': str(e)[:220], **smtp_public()})
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/smtp/test':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                inner = '<div style="background:#ecfdf5;border:1px solid #a7f3d0;border-radius:10px;padding:14px;font-size:14px;color:#065f46;line-height:1.7">✅ 收到这封邮件，说明邮箱配置可用。<br>将按设置里的备份周期发送周汇报（邮箱备份可在设置里单独勾选）。</div>'
                send_mail('书签管理 · 测试邮件', '这是一封测试邮件，收到说明邮箱配置可用。将按设置里的备份周期发送周汇报（邮箱备份可在设置里单独勾选）。', html_body=_mail_html('书签管理 · 测试邮件', '邮箱配置测试', inner))
            except Exception as e:
                record_smtp_test(False, e)
                return self.send_json(400, {'error': '发送失败：' + str(e)[:200], **smtp_public()})
            record_smtp_test(True)
            return self.send_json(200, {'ok': True, **smtp_public()})
        if path == '/api/nas-backup':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = save_nas_config(p)
            except NasBackupError as e:
                return self.send_json(400, {'error': str(e), **nas_public()})
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/nas-backup/test':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = test_nas_backup()
            except NasBackupError as e:
                return self.send_json(400, {'error': str(e), **nas_public()})
            return self.send_json(200, out)
        if path == '/api/nas-backup/now':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = run_nas_backup()
            except NasBackupError as e:
                return self.send_json(400, {'error': str(e), **nas_public()})
            return self.send_json(200, out)
        if path == '/api/mail/weekly-now':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = send_weekly(force=True)
            except Exception as e:
                return self.send_json(400, {'error': '发送失败：' + str(e)[:200]})
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/status-report':
            if not self.token_ok(): return self.send_json(401, {'error': 'token 无效'})
            _src = str(p.get('source', 'remote'))[:40]
            with LOCK:
                out = process_status_report(_src, p.get('results', []))
            if _src == 'vps':  # 每周检测回传后顺带复查失败图标，后台跑不阻塞回传
                _urls = [r.get('url', '') for r in (p.get('results') or []) if isinstance(r, dict)]
                threading.Thread(target=lambda: refresh_failed_favicons(_urls), daemon=True).start()
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/status-override':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            urls = p.get('urls') if isinstance(p.get('urls'), list) else [p.get('url', '')]
            urls = [str(u).strip() for u in urls if str(u).strip()][:1000]
            if not urls: return self.send_json(400, {'error': '缺少 url'})
            with LOCK:
                meta = load_meta(); ov = meta.setdefault('status_override', {})
                st = load_statuses()
                if p.get('on'):
                    # 手动标记正常 supersede 推断/内容已变标注，清掉旧标注，
                    # 否则圆点悬停还会显示推断/风险等过期文案
                    inferred_map = meta.get('status_inferred')
                    changed_map = meta.get('status_changed')
                    for url in urls:
                        ov[url] = int(time.time()); st[url] = 'ok'
                        if isinstance(inferred_map, dict): inferred_map.pop(url, None)
                        if isinstance(changed_map, dict): changed_map.pop(url, None)
                else:
                    for url in urls:
                        ov.pop(url, None)
                    st = recompute_status_after_override_off(urls, meta, st)
                meta['status_updated_at'] = time.time()
                _su = meta['status_updated_at']
                save_meta(meta)
                save_statuses(st)
            return self.send_json(200, {'ok': True, 'override': bool(p.get('on')),
                'count': len(urls), 'status_updated_at': _su})
        if path == '/api/check-history/delete':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            with LOCK:
                h = load_history()
                if p.get('action') == 'clear_old':
                    removed = max(0, len(h) - 1); h = h[-1:]
                else:
                    at = p.get('at'); removed = 0
                    for i in range(len(h) - 1, -1, -1):
                        if h[i].get('at') == at:
                            h.pop(i); removed = 1; break
                save_history(h)
                if not h:
                    _m = load_meta()
                    if 'last_check' in _m or 'pending_changes' in _m:
                        _m.pop('last_check', None); _m.pop('pending_changes', None); save_meta(_m)
            return self.send_json(200, {'ok': True, 'removed': removed, 'left': len(h)})
        if path == '/api/check-schedule':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = save_check_schedule(p.get('enabled', True), p.get('weekday', 4), p.get('time', '20:00'))
            except Exception as e:
                return self.send_json(400, {'error': str(e)})
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/github-token':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            tok = str(p.get('token') or '').strip()
            if p.get('clear'):
                try: os.remove(GITHUB_TOKEN_FILE)
                except OSError: pass
                return self.send_json(200, {'ok': True, 'configured': False})
            if len(tok) < 20: return self.send_json(400, {'error': '令牌看起来不对，请粘贴完整令牌'})
            os.makedirs(os.path.dirname(GITHUB_TOKEN_FILE), exist_ok=True)
            tmp = GITHUB_TOKEN_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f: f.write(tok)
            os.chmod(tmp, 0o600); os.replace(tmp, GITHUB_TOKEN_FILE)
            try: os.chmod(GITHUB_TOKEN_FILE, 0o600)
            except OSError: pass
            return self.send_json(200, {'ok': True, 'configured': True})
        if path == '/api/github-token/test':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            token = os.environ.get('BM_GITHUB_TOKEN', '').strip()
            if not token:
                try: token = open(GITHUB_TOKEN_FILE, encoding='utf-8').read().strip()
                except Exception: token = ''
            if not token: return self.send_json(200, {'ok': False, 'configured': False, 'msg': '还没保存令牌'})
            try:
                req = urllib.request.Request(
                    'https://api.github.com/repos/11990379/bookmarks-link-check/actions/workflows/link-check.yml',
                    headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                             'User-Agent': 'markway'})
                with urllib.request.urlopen(req, timeout=15) as r:
                    return self.send_json(200, {'ok': r.status == 200, 'configured': True,
                        'msg': '令牌可用，可以触发双端检测' if r.status == 200 else f'GitHub 返回 {r.status}'})
            except Exception as e:
                return self.send_json(200, {'ok': False, 'configured': True, 'msg': f'令牌测试失败：{e}'})
        if path == '/api/check-github':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            token = os.environ.get('BM_GITHUB_TOKEN', '').strip()
            if not token:
                try: token = open(GITHUB_TOKEN_FILE, encoding='utf-8').read().strip()
                except Exception: token = ''
            if not token:
                return self.send_json(200, {'ok': False, 'need_pat': True,
                    'msg': 'GitHub 未触发：缺触发令牌。去设置→双端检测令牌粘贴保存即可。'})
            try:
                req = urllib.request.Request(
                    'https://api.github.com/repos/11990379/bookmarks-link-check/actions/workflows/link-check.yml/dispatches',
                    data=json.dumps({'ref': 'main'}).encode(), method='POST',
                    headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                             'User-Agent': 'markway'})
                with urllib.request.urlopen(req, timeout=15) as r:
                    return self.send_json(200, {'ok': r.status in (201, 204), 'status': r.status,
                        'msg': 'GitHub 国外复查已触发，约 4 分钟后回传合并'})
            except Exception as e:
                return self.send_json(200, {'ok': False, 'msg': f'GitHub 触发失败：{e}'})
        if path == '/api/check-now':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            scope = str(p.get('scope') or 'all')
            # 服务端按范围解析 URL 子集，不信任前端传 URL
            _, _, _children, _ = read_state()
            _urls = []; _titles = {}
            if scope == 'folder':
                r = find_parent(_children, p.get('folder_id'))
                if not r or r[3]['type'] != 'folder':
                    return self.send_json(400, {'error': '文件夹不存在'})
                def _collect(nodes):
                    for n in nodes:
                        if n['type'] == 'bookmark': _urls.append(n['url']); _titles[n['url']] = n.get('title','')
                        else: _collect(n['children'])
                _collect(r[3]['children'])
                scope_label = '分组：' + r[3]['title']
            elif scope == 'selected':
                _ids = {str(x) for x in (p.get('ids') or [])}
                def _collect2(nodes):
                    for n in nodes:
                        if n['type'] == 'bookmark':
                            if str(n['id']) in _ids: _urls.append(n['url']); _titles[n['url']] = n.get('title','')
                        else: _collect2(n['children'])
                _collect2(_children)
                scope_label = f'选中 {len(set(_urls))} 条'
            else:
                scope = 'all'
                def _collect3(nodes):
                    for n in nodes:
                        if n['type'] == 'bookmark': _urls.append(n['url']); _titles[n['url']] = n.get('title','')
                        else: _collect3(n['children'])
                _collect3(_children)
                scope_label = '全部链接'
            uniq = sorted(set(_urls))
            if not uniq:
                return self.send_json(400, {'error': '这个范围里没有书签可检测'})
            with CHECK_START_LOCK:
                if CHECK_PROGRESS['running']:
                    return self.send_json(200, {'ok': True, 'running': True, 'already': True, **CHECK_PROGRESS})
                if scope == 'all' and CHECK_PROGRESS.get('scope') == '全部链接':
                    _cd = CHECK_COOLDOWN - (time.time() - CHECK_PROGRESS.get('last_finished', 0))
                    if _cd > 0:
                        return self.send_json(200, {'ok': False, 'running': False, 'cooldown': int(_cd), **CHECK_PROGRESS})
                CHECK_PROGRESS.update(running=True, done=0, total=len(uniq),
                                      scope=scope_label, bad=0, started=time.time(),
                                      eta_seconds=estimate_check_seconds(uniq),
                                      interrupted=False)
                save_check_state()
            def run_check():
                results = []
                def _done():
                    CHECK_PROGRESS['done'] += 1
                    if CHECK_PROGRESS['done'] % 10 == 0: save_check_state()
                try:
                    results = run_polite_checks(uniq, check_one_url, _done, titles=_titles)
                    with LOCK:
                        process_status_report('vps-manual', results,
                            scope_label=scope_label,
                            subset_urls=None if scope == 'all' else uniq)
                    CHECK_PROGRESS['bad'] = sum(1 for r in results if r['status'] != 'ok')
                    if scope == 'all': refresh_failed_favicons(uniq)  # 全量检测后复查失败图标
                except Exception as e:
                    append_history({'at': int(time.time()), 'source': 'vps-manual',
                        'scope': scope_label, 'total': len(uniq), 'counts': {},
                        'new_dead': [], 'recovered': [], 'recovered_pending': [],
                        'changes': [], 'interrupted': True,
                        'note': f'⚠️ 这轮检测出错中断（{e}），状态未更新，请重新检测。'})
                    CHECK_PROGRESS['interrupted'] = True
                finally:
                    CHECK_PROGRESS.update(running=False, last_finished=time.time())
                    save_check_state()
            log_activity(self, 'check', f'手动触发链接检查（{scope_label}）')
            threading.Thread(target=run_check, daemon=True).start()
            return self.send_json(200, {'ok': True, 'running': True, **CHECK_PROGRESS})
        if path == '/api/ext/login':
            if secrets.compare_digest(str(p.get('password', '')), config.PASSWORD):
                log_activity(self, 'login', '插件登录成功')
                return self.send_json(200, {'ok': True, 'token': make_ext_token()})
            log_activity(self, 'login', '插件登录失败（密码错误）')
            time.sleep(1)
            return self.send_json(401, {'error': '密码不对'})
        if path == '/api/ext/add':
            if not self.ext_authed(): return self.send_json(401, {'error': '未登录'})
            url = str(p.get('url', '')).strip(); title = str(p.get('title', '')).strip()
            if not re.match(r'^https?://', url): return self.send_json(400, {'error': '网址格式不对'})
            with LOCK:
                try:
                    raw, h, children, highest = read_state()
                    _dup = find_normal_dup(children, url)
                    if _dup:
                        return self.send_json(400, {
                            'error': f"已收藏在「{_dup['path'] or '未分组'}」，未重复保存",
                            'duplicate': True})
                    fid = p.get('folder_id')
                    if not fid or fid == 'inbox':
                        def _nid():
                            nonlocal highest; highest += 1; return str(highest)
                        dest = ensure_folder_path(children, ['📥 先收着'], _nid)
                        dest.append({'id': _nid(), 'type': 'bookmark', 'title': clean_title(title, url, peers_for(children, url)) if title else url, 'url': url})
                    else:
                        highest = apply_action(children, highest, 'add_bookmark',
                                               {'title': title, 'url': url, 'folder_id': fid})
                    new_hash = write_state(children, highest, raw, '新增前')
                except ValueError as e:
                    return self.send_json(400, {'error': str(e)})
                except Exception as e:
                    return self.send_json(500, {'error': f'保存失败：{e}'})
            meta = load_meta(); meta.setdefault('added', {})[url] = int(time.time())
            note = str(p.get('note', '')).strip()
            if note:
                notes = meta.setdefault('notes', {}); cur = notes.get(url, {})
                cur['note'] = note[:2000]; cur['updated'] = int(time.time()); notes[url] = cur
            save_meta(meta)
            if not title or norm_url(title) == norm_url(url):
                backfill_title_async(url)
            log_activity(self, 'modify', f'插件收藏 {title[:60]} {url}')
            if p.get('action') in ('move_bookmarks', 'add_bookmark', 'edit_bookmark', 'move_to_path'):
                threading.Thread(target=archive_backfill, daemon=True).start()
            return self.send_json(200, {'ok': True, 'hash': new_hash})
        if path == '/api/login':
            if secrets.compare_digest(str(p.get('password', '')), config.PASSWORD):
                trust = bool(p.get('trust'))
                log_activity(self, 'login', '登录成功（信任此设备 30 天）' if trust else '登录成功（默认 30 分钟）')
                cookie = session_cookie_header(trust)
                return self.send_json(200, {'ok': True}, {'Set-Cookie': cookie})
            _pw = str(p.get('password', ''))
            for entry in load_scenes():
                try:
                    ok = hmac.compare_digest(
                        private_pw_hash(_pw, bytes.fromhex(entry.get('salt') or '')),
                        entry.get('hash') or '')
                except Exception:
                    ok = False
                if ok:
                    log_activity(self, 'login', f"场景密码登录（只读）：{entry.get('name')}")
                    return self.send_json(200, {'ok': True, 'readonly': True},
                        {'Set-Cookie': session_cookie_header(False, entry.get('id'))})
            log_activity(self, 'login', '登录失败（密码错误）')
            time.sleep(1)
            return self.send_json(401, {'error': '密码不对'})
        if path == '/api/scene-passwords':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            action = p.get('action')
            with LOCK:
                rows = load_scenes()
                if action == 'create':
                    name = str(p.get('name', '')).strip()[:30]
                    pw = str(p.get('password', ''))
                    _fids = p.get('folder_ids') if isinstance(p.get('folder_ids'), list) else [p.get('folder_id', '')]
                    fids = list(dict.fromkeys(str(x) for x in _fids if str(x or '')))
                    if not name: return self.send_json(400, {'error': '请填场景名称'})
                    if len(pw) < 4: return self.send_json(400, {'error': '场景密码至少 4 位'})
                    if secrets.compare_digest(pw, config.PASSWORD):
                        return self.send_json(400, {'error': '场景密码不能和登录密码相同'})
                    try:
                        _, _, children, _ = read_state()
                    except Exception as e:
                        return self.send_json(500, {'error': f'读取书签失败：{e}'})
                    if not fids: return self.send_json(400, {'error': '请至少勾选一个关联文件夹'})
                    nodes = [find_folder_node(children, fid) for fid in fids]
                    if any(n is None for n in nodes):
                        return self.send_json(400, {'error': '关联文件夹不存在'})
                    _special = {'回收站', '失效待恢复', '重复副本', '神秘星球', '确认失效', '大概率失效'}
                    def _path_titles(nodes_, fid, trail=()):
                        for n_ in nodes_ or []:
                            if n_.get('type') == 'folder':
                                t = trail + (n_.get('title'),)
                                if str(n_.get('id')) == str(fid): return t
                                got = _path_titles(n_.get('children'), fid, t)
                                if got: return got
                        return None
                    if any(any(t in _special for t in (_path_titles(children, fid) or ())) for fid in fids):
                        return self.send_json(400, {'error': '特殊区域不能关联场景密码'})
                    for e in rows:
                        try:
                            if hmac.compare_digest(private_pw_hash(pw, bytes.fromhex(e.get('salt') or '')), e.get('hash') or ''):
                                return self.send_json(400, {'error': '这个密码已被其他场景使用，换一个'})
                        except Exception:
                            pass
                    salt = secrets.token_bytes(16)
                    entry = {'id': secrets.token_hex(6), 'name': name,
                             'folder_id': str(nodes[0].get('id')),
                             'folder_ids': [str(n.get('id')) for n in nodes],
                             'folder_title': nodes[0].get('title'),
                             'folder_titles': [n.get('title') for n in nodes],
                             'salt': salt.hex(),
                             'hash': private_pw_hash(pw, salt), 'created': int(time.time())}
                    rows.append(entry); save_scenes(rows)
                    log_activity(self, 'modify', f"新建场景密码「{name}」关联文件夹「{'、'.join(n.get('title') or '' for n in nodes)}」（只读）")
                    return self.send_json(200, {'ok': True, 'scenes': [scene_public(e) for e in rows]})
                if action == 'delete':
                    sid = str(p.get('id', ''))
                    gone = [e for e in rows if str(e.get('id')) == sid]
                    rows = [e for e in rows if str(e.get('id')) != sid]
                    save_scenes(rows)
                    if gone: log_activity(self, 'modify', f"删除场景密码「{gone[0].get('name')}」")
                    return self.send_json(200, {'ok': True, 'scenes': [scene_public(e) for e in rows]})
            return self.send_json(400, {'error': '未知操作'})
        if path == '/api/logout':
            return self.send_json(200, {'ok': True},
                {'Set-Cookie': 'bm_session=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax',
                 'Clear-Site-Data': '"cache"'})
        if path == '/api/session/untrust':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            log_activity(self, 'login', '撤销信任此设备，降为 30 分钟会话')
            return self.send_json(200, {'ok': True, 'trusted': False},
                {'Set-Cookie': session_cookie_header(False)})
        if path.startswith('/api/private/') and path != '/api/private/change-password':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            if path == '/api/private/status':
                return self.send_json(200, {'configured': private_configured(),
                                            'unlocked': self.private_authed()})
            if path == '/api/private/unlock':
                pw = str(p.get('password', ''))
                if len(pw) < 4: return self.send_json(400, {'error': '隐私密码至少 4 位'})
                if not private_configured():
                    salt = secrets.token_bytes(16)
                    with open(PRIVATE_PW_FILE, 'w', encoding='utf-8') as f:
                        f.write(salt.hex() + '$' + private_pw_hash(pw, salt))
                    os.chmod(PRIVATE_PW_FILE, 0o600)
                    log_activity(self, 'private', '隐私区首次设置密码并解锁', private=True)
                    return self.send_json(200, {'ok': True, 'setup': True}, self.private_cookie_header())
                try:
                    salt_hex, expect = open(PRIVATE_PW_FILE, encoding='utf-8').read().strip().split('$')
                    ok = hmac.compare_digest(private_pw_hash(pw, bytes.fromhex(salt_hex)), expect)
                except Exception:
                    ok = False
                if not ok:
                    time.sleep(1); return self.send_json(401, {'error': '隐私密码不对'})
                log_activity(self, 'private', '隐私区解锁', private=True)
                return self.send_json(200, {'ok': True}, self.private_cookie_header())
            if path == '/api/private/lock':
                log_activity(self, 'private', '隐私区锁定', private=True)
                return self.send_json(200, {'ok': True},
                    {'Set-Cookie': 'bm_private=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax'})
            if not self.private_authed():
                return self.send_json(403, {'error': '神秘星球已锁定'})
            renew = self.private_cookie_header()  # 活动续期 10 分钟
            if path == '/api/private/list':
                return self.send_json(200, load_private(), renew)
            if path == '/api/private/save':
                d = load_private(); items = d['items']
                old = next((x for x in items if x.get('id') == p.get('id')), {})
                fid = str(p.get('folder_id') or old.get('folder_id') or '')
                if fid and fid not in {str(x.get('id')) for x in d['folders']}: fid = ''
                item = {**old, 'id': str(p.get('id') or secrets.token_hex(6)),
                        'title': str(p.get('title', old.get('title', ''))).strip(),
                        'url': str(p.get('url', old.get('url', ''))).strip(),
                        'note': str(p.get('note', old.get('note', '')))[:2000],
                        'alt_urls': _alt_urls_of(p if ('alt_urls' in p or 'alt_url' in p) else old),
                        'alt_net': _alt_net_of(p if 'alt_net' in p else old, _alt_urls_of(p if ('alt_urls' in p or 'alt_url' in p) else old)),
                        'alt_url': (_alt_urls_of(p if ('alt_urls' in p or 'alt_url' in p) else old) or [''])[0],
                        'folder_id': fid,
                        'rating': max(0, min(5, int(p.get('rating', old.get('rating', 0)) or 0))),
                        'starred': bool(p.get('starred', old.get('starred'))),
                        'created': int(old.get('created') or p.get('created') or time.time())}
                if not item['url']: return self.send_json(400, {'error': '网址不能为空'})
                items[:] = [x for x in items if x.get('id') != item['id']] + [item]
                save_private(d); return self.send_json(200, {'ok': True, 'item': item}, renew)
            if path == '/api/private/folder-save':
                d = load_private(); folders = d['folders']
                old = next((x for x in folders if x.get('id') == p.get('id')), {})
                fid = str(p.get('id') or secrets.token_hex(6))
                parent = str(p.get('parent_id') or '')
                ids = {str(x.get('id')) for x in folders}
                if parent == fid or (parent and parent not in ids): parent = ''
                # 防环：父级不能是自己的后代
                cur, seen = parent, set()
                by_id = {str(x.get('id')): x for x in folders}
                while cur and cur not in seen:
                    if cur == fid: parent = ''; break
                    seen.add(cur); cur = str(by_id.get(cur, {}).get('parent_id') or '')
                title = str(p.get('title', '')).strip()
                if not title: return self.send_json(400, {'error': '文件夹名称不能为空'})
                folder = {**old, 'id': fid, 'title': title[:80], 'parent_id': parent,
                          'created': int(old.get('created') or time.time())}
                folders[:] = [x for x in folders if x.get('id') != fid] + [folder]
                save_private(d); return self.send_json(200, {'ok': True, 'folder': folder}, renew)
            if path == '/api/private/folder-delete':
                d = load_private(); fid = str(p.get('id') or '')
                folder = next((x for x in d['folders'] if x.get('id') == fid), None)
                if not folder: return self.send_json(400, {'error': '文件夹不存在'})
                parent = str(folder.get('parent_id') or '')
                for x in d['folders']:
                    if str(x.get('parent_id') or '') == fid: x['parent_id'] = parent
                for x in d['items']:
                    if str(x.get('folder_id') or '') == fid: x['folder_id'] = parent
                d['folders'] = [x for x in d['folders'] if x.get('id') != fid]
                save_private(d); return self.send_json(200, {'ok': True}, renew)
            if path == '/api/private/opened':
                d = load_private()
                item = next((x for x in d['items'] if x.get('id') == p.get('id')), None)
                if item:
                    item['open_count'] = int(item.get('open_count') or 0) + 1
                    item['last_open'] = int(time.time()); save_private(d)
                return self.send_json(200, {'ok': True}, renew)
            if path == '/api/private/delete':
                d = load_private()
                item = next((x for x in d['items'] if x.get('id') == p.get('id')), None)
                if item:
                    d['items'] = [x for x in d['items'] if x.get('id') != p.get('id')]
                    d['trash'].append({**item, 'kind': 'private', 'deleted_at': int(time.time())})
                    save_private(d)
                return self.send_json(200, {'ok': True}, renew)
            if path == '/api/private/trash-restore':
                with LOCK:
                    d = load_private(); trash = d.setdefault('trash', [])
                    item = next((x for x in trash if x.get('id') == p.get('id')), None)
                    if not item: return self.send_json(400, {'error': '回收站里没有这条'})
                    if item.get('kind') == 'private':
                        restored = {k: v for k, v in item.items()
                                    if k not in ('kind', 'deleted_at', 'orig_path')}
                        if restored.get('folder_id') not in {str(x.get('id')) for x in d['folders']}:
                            restored['folder_id'] = ''
                        d['items'].append(restored)
                        d['trash'] = [x for x in trash if x.get('id') != p.get('id')]
                        save_private(d)
                        return self.send_json(200, {'ok': True, 'private': True}, renew)
                    raw, h, children, highest = read_state()
                    if p.get('hash') != h:
                        return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再试'})
                    orig = [x for x in (item.get('orig_path') or []) if x and x != '回收站']
                    dest = ensure_folder_path(children, orig, lambda: str(highest + 1)) if orig else children
                    highest += 1
                    dest.append({'id': str(highest), 'type': 'bookmark',
                                 'title': item['title'], 'url': item['url']})
                    new_hash = write_state(children, highest, raw, '恢复前')
                    d['trash'] = [x for x in trash if x.get('id') != p.get('id')]
                    save_private(d)
                return self.send_json(200, {'ok': True, 'hash': new_hash}, renew)
            if path == '/api/private/trash-delete':
                d = load_private()
                d['trash'] = [x for x in d.get('trash', []) if x.get('id') != p.get('id')]
                save_private(d); return self.send_json(200, {'ok': True}, renew)
            if path == '/api/private/trash-empty':
                d = load_private(); n = len(d.get('trash', [])); d['trash'] = []
                save_private(d); return self.send_json(200, {'ok': True, 'count': n}, renew)
            if path == '/api/private/move-in':
                with LOCK:
                    raw, h, children, highest = read_state()
                    if p.get('hash') != h:
                        return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再试'})
                    r = find_parent(children, p.get('id'))
                    if not r or r[3]['type'] != 'bookmark':
                        return self.send_json(400, {'error': '书签不存在'})
                    node = r[1].pop(r[2])
                    new_hash = write_state(children, highest, raw, '移动前')
                    d = load_private()
                    _meta = load_meta(); _note = (_meta.get('notes') or {}).get(node['url'], {})
                    d['items'].append({'id': secrets.token_hex(6), 'title': node['title'],
                        'url': node['url'], 'note': _note.get('note', ''),
                        'alt_urls': _alt_urls_of(_note), 'alt_net': _alt_net_of(_note, _alt_urls_of(_note)), 'alt_url': (_alt_urls_of(_note) or [''])[0], 'folder_id': '',
                        'rating': int(_note.get('rating') or 0),
                        'starred': bool(_note.get('starred')),
                        'created': int((_meta.get('created') or {}).get(node['url']) or time.time())})
                    save_private(d)
                    log_activity(self, 'private', f"书签移入隐私区 {node['title']}", private=True)
                return self.send_json(200, {'ok': True, 'hash': new_hash}, renew)
            if path in ('/api/private/move-in-batch', '/api/private/move-in-folder'):
                with LOCK:
                    raw, h, children, highest = read_state()
                    if p.get('hash') != h:
                        return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再试'})
                    _meta = load_meta(); _notes = _meta.get('notes') or {}
                    _created = _meta.get('created') or {}
                    def _mk_item(node, fid):
                        _note = _notes.get(node['url'], {})
                        return {'id': secrets.token_hex(6), 'title': node['title'],
                            'url': node['url'], 'note': _note.get('note', ''),
                            'alt_urls': _alt_urls_of(_note), 'alt_net': _alt_net_of(_note, _alt_urls_of(_note)), 'alt_url': (_alt_urls_of(_note) or [''])[0], 'folder_id': fid,
                            'rating': int(_note.get('rating') or 0),
                            'starred': bool(_note.get('starred')),
                            'created': int(_created.get(node['url']) or time.time())}
                    d = load_private(); moved = 0; groups = 0
                    if path == '/api/private/move-in-batch':
                        _ids = [str(x) for x in (p.get('ids') or [])]
                        _nodes = []
                        for nid in _ids:
                            r = find_parent(children, nid)
                            if r and r[3]['type'] == 'bookmark':
                                _nodes.append(r[1].pop(r[2]))
                        if not _nodes:
                            return self.send_json(400, {'error': '没有可移入的书签'})
                        for node in _nodes:
                            d['items'].append(_mk_item(node, '')); moved += 1
                    else:
                        r = find_parent(children, p.get('folder_id'))
                        if not r or r[3]['type'] != 'folder':
                            return self.send_json(400, {'error': '文件夹不存在'})
                        folder_node = r[1].pop(r[2])
                        def _conv(node, parent_fid):
                            nonlocal moved, groups
                            fid = secrets.token_hex(6); groups += 1
                            d['folders'].append({'id': fid, 'title': node['title'],
                                                 'parent_id': parent_fid})
                            for c in node.get('children') or []:
                                if c['type'] == 'bookmark':
                                    d['items'].append(_mk_item(c, fid)); moved += 1
                                else:
                                    _conv(c, fid)
                        _conv(folder_node, '')
                    new_hash = write_state(children, highest, raw, '移动前')
                    save_private(d)
                    log_activity(self, 'private',
                        f'批量移入神秘星球 {moved} 条' + (f'（含 {groups} 个分组）' if groups else ''),
                        private=True)
                return self.send_json(200, {'ok': True, 'hash': new_hash,
                    'moved': moved, 'groups': groups}, renew)
            if path == '/api/private/move-back-batch':
                with LOCK:
                    d = load_private()
                    _ids = [str(x) for x in (p.get('ids') or [])]
                    items = [x for x in d['items'] if str(x.get('id')) in set(_ids)]
                    if not items:
                        return self.send_json(400, {'error': '没有可移出的书签'})
                    raw, h, children, highest = read_state()
                    if p.get('hash') != h:
                        return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再试'})
                    for item in items:
                        highest = apply_action(children, highest, 'add_bookmark',
                            {'title': item['title'], 'url': item['url'], 'keep_title': True,
                             'folder_id': p.get('folder_id', 'root')})
                    new_hash = write_state(children, highest, raw, '移动前')
                    _idset = {str(x.get('id')) for x in items}
                    d['items'] = [x for x in d['items'] if str(x.get('id')) not in _idset]
                    save_private(d)
                    _meta = load_meta(); _notes = _meta.setdefault('notes', {})
                    for item in items:
                        _notes[item['url']] = {**_notes.get(item['url'], {}),
                            'note': item.get('note', ''), 'alt_urls': _alt_urls_of(item), 'alt_net': _alt_net_of(item, _alt_urls_of(item)), 'alt_url': (_alt_urls_of(item) or [''])[0],
                            'rating': int(item.get('rating') or 0),
                            'starred': bool(item.get('starred')), 'updated': int(time.time())}
                    save_meta(_meta)
                    log_activity(self, 'private', f'批量移出神秘星球 {len(items)} 条', private=True)
                return self.send_json(200, {'ok': True, 'hash': new_hash,
                    'moved': len(items)}, renew)
            if path == '/api/private/move-back':
                with LOCK:
                    d = load_private()
                    item = next((x for x in d['items'] if x.get('id') == p.get('id')), None)
                    if not item: return self.send_json(400, {'error': '隐私书签不存在'})
                    raw, h, children, highest = read_state()
                    if p.get('hash') != h:
                        return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再试'})
                    highest = apply_action(children, highest, 'add_bookmark',
                        {'title': item['title'], 'url': item['url'], 'keep_title': True, 'folder_id': p.get('folder_id', 'root')})
                    new_hash = write_state(children, highest, raw, '移动前')
                    d['items'] = [x for x in d['items'] if x.get('id') != p.get('id')]
                    save_private(d)
                    _meta = load_meta(); _notes = _meta.setdefault('notes', {})
                    _notes[item['url']] = {**_notes.get(item['url'], {}),
                        'note': item.get('note', ''), 'alt_urls': _alt_urls_of(item), 'alt_net': _alt_net_of(item, _alt_urls_of(item)), 'alt_url': (_alt_urls_of(item) or [''])[0],
                        'rating': int(item.get('rating') or 0),
                        'starred': bool(item.get('starred')), 'updated': int(time.time())}
                    save_meta(_meta)
                return self.send_json(200, {'ok': True, 'hash': new_hash}, renew)
            return self.send_json(404, {'error': 'not found'})
        if path in ('/api/title-clean/preview', '/api/title-clean/apply'):
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            if path == '/api/title-clean/preview':
                raw, h, children, highest = read_state()
                items = title_clean_preview(children)
                return self.send_json(200, {'ok': True, 'hash': h, 'count': len(items),
                                            'total': len(flat_bookmarks(children)), 'items': items})
            with LOCK:
                raw, h, children, highest = read_state()
                if p.get('hash') != h:
                    return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后重新预览'})
                want = {str(x) for x in (p.get('ids') or [])}
                if not want: return self.send_json(400, {'error': '没有勾选要精简的条目'})
                plan = {x['id']: x['new_title'] for x in title_clean_preview(children)
                        if str(x['id']) in want}
                changed = 0
                def _apply(nodes):
                    nonlocal changed
                    for n in nodes:
                        if n['type'] == 'bookmark' and str(n['id']) in plan:
                            n['title'] = plan[str(n['id'])]; changed += 1
                        elif n['type'] == 'folder':
                            _apply(n['children'])
                _apply(children)
                if not changed: return self.send_json(400, {'error': '勾选的条目已无需精简，请重新预览'})
                new_hash = write_state(children, highest, raw, '标题精简前')
                log_activity(self, 'modify', f'标题精简 {changed} 条')
            return self.send_json(200, {'ok': True, 'hash': new_hash, 'changed': changed})
        if path == '/api/stale-keep':
            if not self.authed() or self.scene_entry(): return self.send_json(401, {'error': '未登录或只读登录'})
            urls = [str(u).strip() for u in p.get('urls', []) if str(u).strip()][:1000]
            if not urls: return self.send_json(400, {'error': '缺少 urls'})
            with LOCK:
                meta = load_meta(); keep = meta.setdefault('stale_keep', {})
                now = int(time.time())
                for u in urls: keep[u] = now
                save_meta(meta)
            log_activity(self, 'modify', f'久未打开整理保留 {len(urls)} 条')
            return self.send_json(200, {'ok': True, 'count': len(urls), 'at': now})
        if path == '/api/note':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            url = str(p.get('url', '')).strip()
            if not url: return self.send_json(400, {'error': '缺少 url'})
            meta = load_meta(); notes = meta.setdefault('notes', {})
            cur = notes.get(url, {})
            if 'note' in p: cur['note'] = str(p['note'])[:2000]
            if 'rating' in p:
                try: cur['rating'] = max(0, min(5, int(p['rating'])))
                except (TypeError, ValueError): cur['rating'] = 0
            if 'starred' in p: cur['starred'] = bool(p['starred'])
            _set_alt_urls(cur, p)
            if 'source_url' in p:
                # 出处选填：裸 IP/域名自动补 http://，识别不了静默不存，不拦书签保存
                su = str(p['source_url']).strip()[:2000]
                if su and not re.match(r'^https?://', su, re.I):
                    host = re.split(r'[/?#]', su)[0]
                    host = re.sub(r':\d+$', '', host)
                    if not re.search(r'\s', su) and (host == 'localhost'
                            or re.match(r'^\d{1,3}(\.\d{1,3}){3}$', host)
                            or re.match(r'^[\w-]+(\.[\w-]+)+$', host, re.UNICODE)):
                        su = 'http://' + su
                    else:
                        su = ''
                cur['source_url'] = su
            if 'source_follow' in p: cur['source_follow'] = bool(p['source_follow'])
            if 'custom_icon' in p:
                ci = str(p['custom_icon'] or '').strip()
                ok_ci = (not ci or (re.match(r'^https?://', ci) and len(ci) <= 2000)
                         or (re.match(r'^data:image/(png|jpeg|gif|webp|svg\+xml|x-icon|vnd\.microsoft\.icon);base64,[A-Za-z0-9+/=]+$', ci) and len(ci) <= 300000))
                if not ok_ci: return self.send_json(400, {'error': '自定义图标格式不对：填图片链接，或上传图片文件'})
                cur['custom_icon'] = ci
            if p.get('source_seen'): cur['source_last'] = int(time.time())
            cur['updated'] = int(time.time())
            notes[url] = cur; save_meta(meta)
            if cur.get('starred'): archive_async(url)
            return self.send_json(200, {'ok': True, 'note': cur})
        if path in ('/api/opened', '/api/fetch-title'):
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            url = str(p.get('url', '')).strip()
            if path == '/api/opened':
                with LOCK:  # 与 home-data 等写 meta 的路径互斥，防连发打开记录覆盖其他数据
                    meta = load_meta(); opened = meta.setdefault('opened', {})
                    cur = opened.get(url)
                    if isinstance(cur, (int, float)):
                        cur = {'count': 1, 'last': int(cur)}
                    if not isinstance(cur, dict):
                        cur = {'count': 0, 'last': 0}
                    cur['count'] = cur.get('count', 0) + 1
                    cur['last'] = int(time.time())
                    ev = cur.get('events') if isinstance(cur.get('events'), list) else []
                    ev.append(cur['last']); cur['events'] = ev[-300:]
                    opened[url] = cur; save_meta(meta)
                    count = cur['count']
                log_activity(self, 'open', f'打开书签 {urlparse(url).hostname or url} {url}')
                return self.send_json(200, {'ok': True, 'count': count})
            if not re.match(r'^https?://', url): return self.send_json(400, {'error': '网址格式不对'})
            try:
                title = fetch_page_title(url)
                if title:
                    try:
                        _, _, _children, _ = read_state()
                        title = clean_title(title, url, peers_for(_children, url))
                    except Exception:
                        title = clean_title(title, url)
                return self.send_json(200, {'title': title})
            except Exception as e:
                return self.send_json(502, {'error': title_fetch_error(e)})

        if path == '/api/prefs':
            # 界面偏好跨浏览器同步：存 meta.prefs（管理员级），场景只读已在入口拦截
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            PREF_KEYS = {'bm_theme','bm_font','bm_display','bm_display_by','bm_sort','bm_sort_dir','bm_group',
                         'bm_home_modules','bm_home_sizes','bm_home_cols','bm_home_expanded','bm_home_modules_desk','bm_home_modules_mob','bm_home_sizes_desk','bm_home_sizes_mob','bm_home_cols_desk','bm_home_cols_mob','bm_home_expanded_desk','bm_home_expanded_mob','bm_home_tabs_desk','bm_home_tabs_mob','bm_hot_source',
                         'bm_rank_range','bm_weather_loc','bm_daily_mode','bm_show_rating','bm_alt_auto','bm_alt_cache_min','bm_alt_probe_url','bm_alt_probe_urls','bm_icp_beian',
                         'bm_search_include_trash','bm_recent_folders','bm_folder_collapsed','bm_cal_rem_collapsed','bm_check_banner_dismissed'}
            incoming = p.get('prefs') if isinstance(p.get('prefs'), dict) else {}
            with LOCK:
                meta = load_meta(); prefs = meta.get('prefs')
                if not isinstance(prefs, dict): prefs = {}
                for k, v in incoming.items():
                    if k in PREF_KEYS and isinstance(v, str) and len(v) <= 20000:
                        prefs[k] = v
                meta['prefs'] = prefs; save_meta(meta)
            return self.send_json(200, {'ok': True, 'prefs': prefs})
        if path == '/api/dup-ack':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta()
            try: meta['dup_known'] = max(0, int(p.get('count', 0)))
            except (TypeError, ValueError): meta['dup_known'] = 0
            save_meta(meta)
            return self.send_json(200, {'ok': True, 'dup_known': meta['dup_known']})
        if path == '/api/same-site-ignore':
            # 同站提醒忽略名单：Sze 在添加弹窗/插件里点「忽略本站」后存域名（www 与裸域同站），
            # 以后添加该站不再提醒；完全重复提醒不受影响。场景只读已在 do_POST 入口拦截。
            if not (self.admin_authed() or self.ext_authed()):
                return self.send_json(401, {'error': '未登录'})
            dom = str(p.get('domain', '')).strip().lower()
            if '://' in dom: dom = urlparse(dom).hostname or ''
            dom = dom.removeprefix('www.').strip('.')
            if not dom or not re.fullmatch(r'[a-z0-9.-]+', dom) or '.' not in dom:
                return self.send_json(400, {'error': '域名无效'})
            with LOCK:
                meta = load_meta(); ig = meta.get('same_site_ignore')
                if not isinstance(ig, dict): ig = {}
                ig[dom] = int(time.time()); meta['same_site_ignore'] = ig
                save_meta(meta)
            log_activity(self, 'modify', f'同站提醒忽略 {dom}')
            return self.send_json(200, {'ok': True, 'domain': dom})
        if path == '/api/backups':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            prune_backups()
            idx = load_backup_index(); rows = []
            try: names = sorted((n for n in os.listdir(BACKUP_DIR)
                if n.startswith('bookmarks-') and n.endswith('.xbel')), reverse=True)
            except OSError:
                names = []
            for n in names:
                info = idx.get(n, {})
                at = info.get('at') or backup_stamp_at(n)
                count = info.get('count')
                if count is None:
                    try:
                        with open(os.path.join(BACKUP_DIR, n), 'rb') as f:
                            count = count_xbel_bookmarks(f.read())
                    except Exception:
                        count = None
                rows.append({'name': n, 'at': at, 'count': count,
                             'reason': info.get('reason') or '自动备份'})
            return self.send_json(200, {'backups': rows})
        if path == '/api/backup-now':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            with LOCK:
                raw, h, children, highest = read_state()
                name = make_backup(raw, '手动备份')
                log_activity(self, 'modify', '手动备份书签')
            return self.send_json(200, {'ok': True, 'name': name})
        if path in ('/api/backup-preview', '/api/backup-restore'):
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            name = os.path.basename(str(p.get('name', '')))
            bpath = os.path.join(BACKUP_DIR, name)
            if not name.startswith('bookmarks-') or not os.path.exists(bpath):
                return self.send_json(400, {'error': '备份不存在'})
            with open(bpath, 'rb') as f: braw = f.read()
            try: bchildren, bhighest = parse_xbel(braw)
            except Exception as e:
                return self.send_json(400, {'error': f'备份文件损坏：{e}'})
            raw, h, children, highest = read_state()
            def url_counts(nodes, acc=None):
                from collections import Counter
                acc = Counter() if acc is None else acc
                for n in nodes:
                    if n['type'] == 'bookmark': acc[n['url']] += 1
                    else: url_counts(n['children'], acc)
                return acc
            def top_folders(nodes):
                return {n['title']: count_xbel_bookmarks(render_xbel([n], 0))
                        for n in nodes if n['type'] == 'folder'}
            cur_c, bak_c = url_counts(children), url_counts(bchildren)
            more = sum((bak_c - cur_c).values()); fewer = sum((cur_c - bak_c).values())
            cur_top, bak_top = top_folders(children), top_folders(bchildren)
            folder_changes = []
            for t in sorted(set(cur_top) | set(bak_top)):
                if cur_top.get(t, 0) != bak_top.get(t, 0):
                    folder_changes.append({'folder': t, 'from': cur_top.get(t, 0),
                                           'to': bak_top.get(t, 0)})
            if path == '/api/backup-preview':
                return self.send_json(200, {'ok': True, 'more': more, 'fewer': fewer,
                    'current_total': sum(cur_c.values()), 'backup_total': sum(bak_c.values()),
                    'folder_changes': folder_changes})
            with LOCK:
                raw, h, children, highest = read_state()
                if p.get('hash') != h:
                    return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再恢复'})
                make_backup(raw, '恢复前')
                try:
                    with open(UNDO_FILE, 'wb') as f: f.write(raw)
                except OSError:
                    pass
                tmp = DATA_FILE + '.tmp'
                with open(tmp, 'wb') as f: f.write(braw); f.flush(); os.fsync(f.fileno())
                os.replace(tmp, DATA_FILE)
                log_activity(self, 'modify', f'从备份恢复 {name}')
            return self.send_json(200, {'ok': True,
                'hash': hashlib.sha256(braw).hexdigest(), 'more': more, 'fewer': fewer})
        if path == '/api/change-password':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            if not secrets.compare_digest(str(p.get('old', '')), config.PASSWORD):
                time.sleep(1); return self.send_json(401, {'error': '旧密码不对'})
            new_pw = str(p.get('new', '')).strip()
            if len(new_pw) < 4: return self.send_json(400, {'error': '新密码至少 4 位'})
            try:
                # 密码文件是单文件 bind mount，不能 os.replace，原地覆写
                with open(PASSWORD_FILE, 'w', encoding='utf-8') as f:
                    f.write(new_pw + '\n'); f.flush(); os.fsync(f.fileno())
            except OSError as e:
                return self.send_json(500, {'error': f'写入密码文件失败：{e}'})
            _was_trusted = bool((self.session_info() or {}).get('trusted'))
            config.PASSWORD = new_pw; config.SESSION_VERSION += 1
            try:
                with open(SESSION_VERSION_FILE, 'w', encoding='utf-8') as f:
                    f.write(str(config.SESSION_VERSION))
            except OSError:
                pass
            config.refresh_secret()
            log_activity(self, 'login', '修改登录密码（其他设备会话已失效）')
            cookie = session_cookie_header(_was_trusted)
            return self.send_json(200, {'ok': True}, {'Set-Cookie': cookie})
        if path == '/api/logout-all':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            config.SESSION_VERSION += 1
            try:
                with open(SESSION_VERSION_FILE, 'w', encoding='utf-8') as f:
                    f.write(str(config.SESSION_VERSION))
            except OSError:
                pass
            config.refresh_secret()
            log_activity(self, 'login', '退出所有设备登录')
            return self.send_json(200, {'ok': True},
                {'Set-Cookie': 'bm_session=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax'})
        if path == '/api/private/change-password':
            if not self.authed() or not self.private_authed():
                return self.send_json(403, {'error': '未解锁'})
            try:
                salt_hex, expect = open(PRIVATE_PW_FILE, encoding='utf-8').read().strip().split('$')
                ok = hmac.compare_digest(
                    private_pw_hash(str(p.get('old', '')), bytes.fromhex(salt_hex)), expect)
            except Exception:
                ok = False
            if not ok:
                time.sleep(1); return self.send_json(401, {'error': '旧隐私密码不对'})
            new_pw = str(p.get('new', ''))
            if len(new_pw) < 4: return self.send_json(400, {'error': '新隐私密码至少 4 位'})
            salt = secrets.token_bytes(16)
            with open(PRIVATE_PW_FILE, 'w', encoding='utf-8') as f:
                f.write(salt.hex() + '$' + private_pw_hash(new_pw, salt))
            os.chmod(PRIVATE_PW_FILE, 0o600)
            log_activity(self, 'private', '修改隐私密码', private=True)
            return self.send_json(200, {'ok': True}, self.private_cookie_header())
        if path == '/api/folder-style':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            fid = str(p.get('id', ''))
            if not fid: return self.send_json(400, {'error': '缺少文件夹 id'})
            meta = load_meta(); styles = meta.setdefault('folder_styles', {})
            cur = styles.get(fid, {})
            if 'color' in p:
                c = str(p['color'] or '')
                cur['color'] = c if re.match(r'^#[0-9a-fA-F]{6}$', c) else ''
            if 'icon' in p:
                cur['icon'] = str(p['icon'] or '')[:4]
            if 'title' in p:
                cur['title'] = str(p['title'] or '').strip()[:20]
            if cur.get('color') or cur.get('icon') or cur.get('title'):
                styles[fid] = cur
            else:
                styles.pop(fid, None)
            save_meta(meta)
            return self.send_json(200, {'ok': True, 'style': cur})
        if path == '/api/reminder':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            url = str(p.get('url', '')).strip()
            if not url: return self.send_json(400, {'error': '缺少 url'})
            meta = load_meta(); rems = meta.setdefault('reminders', {})
            at = p.get('at')
            if at:
                rems[url] = {'at': int(at), 'created': int(time.time())}
            else:
                rems.pop(url, None)
            save_meta(meta)
            if at: archive_async(url)
            return self.send_json(200, {'ok': True})
        if path == '/api/archive':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            url = str(p.get('url', '')).strip()
            if not url: return self.send_json(400, {'error': '缺少 url'})
            rec = archive_one(url, force=bool(p.get('force')))
            return self.send_json(200, rec)
        if path == '/api/home-data':
            # 待办/倒计时/自定义卡片：数据存服务器 meta，跨设备一致
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            kind = p.get('kind'); act = p.get('action'); now = int(time.time())
            if kind not in ('todos', 'countdowns', 'custom_cards'):
                return self.send_json(400, {'error': '未知数据类型'})
            with LOCK:
                meta = load_meta(); items = meta.setdefault(kind, [])
                if not isinstance(items, list): items = meta[kind] = []
                if kind == 'todos':
                    if act == 'add':
                        text = str(p.get('text', '')).strip()[:200]
                        if not text: return self.send_json(400, {'error': '待办内容为空'})
                        items.insert(0, {'id': secrets.token_hex(6), 'text': text, 'done': False, 'created': now})
                    elif act == 'toggle':
                        for it in items:
                            if it.get('id') == p.get('id'): it['done'] = not it.get('done')
                    elif act == 'delete':
                        items[:] = [it for it in items if it.get('id') != p.get('id')]
                    elif act == 'clear_done':
                        items[:] = [it for it in items if not it.get('done')]
                    items.sort(key=lambda x: (bool(x.get('done')), -x.get('created', 0)))
                elif kind == 'countdowns':
                    if act == 'add':
                        title = str(p.get('title', '')).strip()[:60]
                        date = str(p.get('date', '')).strip()
                        if not title or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
                            return self.send_json(400, {'error': '名称或日期为空'})
                        items.append({'id': secrets.token_hex(6), 'title': title, 'date': date, 'created': now})
                    elif act == 'delete':
                        items[:] = [it for it in items if it.get('id') != p.get('id')]
                    items.sort(key=lambda x: x.get('date', ''))
                else:  # custom_cards
                    if act in ('add', 'update'):
                        name = str(p.get('name', '')).strip()[:30]
                        fids = [str(x) for x in (p.get('folder_ids') or []) if str(x or '')][:50]
                        urls = [str(x)[:2000] for x in (p.get('urls') or []) if str(x or '').startswith('http')][:200]
                        if not name: return self.send_json(400, {'error': '请填卡片名称'})
                        if not fids and not urls:
                            return self.send_json(400, {'error': '请至少选一个文件夹或书签'})
                        try:
                            _, _, children, _ = read_state()
                        except Exception as e:
                            return self.send_json(500, {'error': f'读取书签失败：{e}'})
                        fids = [f for f in dict.fromkeys(fids) if find_folder_node(children, f)]
                        urls = list(dict.fromkeys(urls))
                        sort = p.get('sort') if p.get('sort') in ('freq', 'recent') else 'orig'
                        if act == 'add':
                            items.append({'id': secrets.token_hex(6), 'name': name,
                                          'folder_ids': fids, 'urls': urls, 'sort': sort, 'created': now})
                        else:
                            for it in items:
                                if it.get('id') == p.get('id'):
                                    it.update(name=name, folder_ids=fids, urls=urls, sort=sort)
                    elif act == 'delete':
                        items[:] = [it for it in items if it.get('id') != p.get('id')]
                meta[kind] = items[:200]; save_meta(meta)
                return self.send_json(200, {'ok': True, kind: meta[kind]})
        if path == '/api/stickies':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta(); items = meta.setdefault('stickies', [])
            act = p.get('action'); now = int(time.time())
            if act == 'add':
                text = str(p.get('text', '')).strip()[:5000]
                if text: items.insert(0, {'id': secrets.token_hex(6), 'text': text, 'pinned': False, 'created': now, 'updated': now})
            elif act == 'update':
                for it in items:
                    if it.get('id') == p.get('id'): it['text'] = str(p.get('text', '')).strip()[:5000]; it['updated'] = now
            elif act == 'delete':
                items[:] = [it for it in items if it.get('id') != p.get('id')]
            elif act == 'pin':
                for it in items:
                    if it.get('id') == p.get('id'): it['pinned'] = not it.get('pinned')
            elif act == 'color':
                for it in items:
                    if it.get('id') == p.get('id'):
                        it['color'] = p.get('color') if p.get('color') in ('yellow','green','blue','pink','purple','orange','') else ''
            meta['stickies'] = items[:100]; save_meta(meta)
            return self.send_json(200, {'ok': True, 'stickies': meta['stickies']})
        if path == '/api/cal-events':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta(); items = meta.setdefault('cal_events', [])
            if not isinstance(items, list): items = meta['cal_events'] = []
            act = p.get('action'); now = int(time.time())
            date = str(p.get('date', '')).strip()
            title = str(p.get('title', '')).strip()[:120]
            try: remind = max(0, min(30, int(p.get('remind_days', 0))))
            except (TypeError, ValueError): remind = 0
            import re as _re
            if act == 'add':
                if not _re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not title:
                    return self.send_json(400, {'error': '日期或事项为空'})
                items.append({'id': secrets.token_hex(6), 'date': date, 'title': title,
                              'note': str(p.get('note', '')).strip()[:500],
                              'remind_days': remind, 'done': False, 'created': now})
            elif act == 'update':
                for it in items:
                    if it.get('id') == p.get('id'):
                        if _re.fullmatch(r'\d{4}-\d{2}-\d{2}', date): it['date'] = date
                        if title: it['title'] = title
                        it['note'] = str(p.get('note', '')).strip()[:500]
                        it['remind_days'] = remind
            elif act == 'delete':
                items[:] = [it for it in items if it.get('id') != p.get('id')]
            elif act == 'done':
                for it in items:
                    if it.get('id') == p.get('id'): it['done'] = not it.get('done')
            items.sort(key=lambda x: (x.get('date', ''), x.get('created', 0)))
            meta['cal_events'] = items[:500]; save_meta(meta)
            return self.send_json(200, {'ok': True, 'cal_events': meta['cal_events']})
        if path in ('/api/import/preview', '/api/import/confirm'):
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            text = str(p.get('content') or p.get('html') or '')
            if len(text) > 8 * 1024 * 1024:
                return self.send_json(400, {'error': '文件太大（上限 8MB）'})
            fmt = str(p.get('format') or '').lower()
            if fmt not in ('html', 'json'):
                fmt = 'json' if text.lstrip()[:1] in ('{', '[') else 'html'
            if fmt == 'json':
                try:
                    imported = parse_json_import(text)
                except ValueError as e:
                    return self.send_json(400, {'error': str(e)})
            else:
                if '<A ' not in text.upper() and '<a ' not in text:
                    return self.send_json(400, {'error': '没识别出书签，请确认是浏览器导出的 HTML 文件'})
                imported = parse_netscape(text)
            cats = [n for n in imported if n['type'] == 'folder']
            loose = [n for n in imported if n['type'] == 'bookmark']
            def flat(nodes, acc=None):
                acc = [] if acc is None else acc
                for n in nodes:
                    if n['type'] == 'bookmark': acc.append(n)
                    else: flat(n['children'], acc)
                return acc
            _, _, children, _ = read_state()
            existing_urls = {b['url'] for b in flat(children)}
            existing_titles = {n['title'] for n in children if n['type'] == 'folder'}
            if path == '/api/import/preview':
                seen = set(); dup = 0
                for b in flat(imported):
                    if b['url'] in existing_urls or b['url'] in seen: dup += 1
                    seen.add(b['url'])
                return self.send_json(200, {'ok': True, 'format': fmt,
                    'total': len(flat(imported)), 'duplicates': dup,
                    'loose': len(loose),
                    'categories': [{'name': c['title'], 'count': len(flat([c])),
                                    'exists': c['title'] in existing_titles,
                                    'sample': [b['title'] for b in flat([c])[:3]]}
                                   for c in cats]})
            mapping = p.get('mapping') or {}
            loose_mode = p.get('loose_mode', 'root')
            with LOCK:
                raw, h, children, highest = read_state()
                if p.get('hash') != h:
                    return self.send_json(409, {'error': '书签刚被同步更新过，请刷新后再导入'})
                seen = {b['url'] for b in flat(children)}
                added = skipped = 0; created_meta = {}; import_meta = {}
                def new_id():
                    nonlocal highest; highest += 1; return str(highest)
                def convert(nodes, dest):
                    nonlocal added, skipped
                    for n in nodes:
                        if n['type'] == 'bookmark':
                            if n['url'] in seen:
                                skipped += 1; continue
                            seen.add(n['url'])
                            dest.append({'id': new_id(), 'type': 'bookmark',
                                         'title': n['title'] or n['url'], 'url': n['url']})
                            added += 1
                            if n.get('add_date'):
                                created_meta[n['url']] = n['add_date']
                            if any(n.get(k) for k in ('note', 'starred', 'rating', 'open_count', 'alt_urls', 'alt_url', 'alt_net')):
                                import_meta[n['url']] = n
                        else:
                            sub = ensure_folder_path(dest, [n['title']], new_id)
                            convert(n['children'], sub)
                for c in cats:
                    m = mapping.get(c['title']) or {}
                    mode = m.get('mode') or ('merge' if c['title'] in existing_titles else 'new')
                    if mode == 'skip':
                        skipped += len(flat([c])); continue
                    if mode == 'merge':
                        dest = ensure_folder_path(children, [c['title']], new_id)
                    elif mode == 'map':
                        try: dest = folder_children(children, m.get('target_id'))
                        except ValueError:
                            return self.send_json(400, {'error': '映射目标文件夹不存在'})
                    else:  # new
                        title = c['title']
                        if title in {n['title'] for n in children if n['type'] == 'folder'}:
                            title = title + '（导入）'
                        node = {'id': new_id(), 'type': 'folder', 'title': title, 'children': []}
                        children.append(node); dest = node['children']
                    convert(c['children'], dest)
                if loose:
                    if loose_mode == 'skip':
                        skipped += len(loose)
                    elif loose_mode == 'todo':
                        convert(loose, ensure_folder_path(children, ['📥 先收着'], new_id))
                    else:
                        convert(loose, children)
                new_hash = write_state(children, highest, raw, '导入前')
                if created_meta or import_meta:
                    meta = load_meta(); created = meta.setdefault('created', {})
                    _known = set(meta.get('known_urls') or [])
                    _known.update(created_meta.keys())
                    if _known: meta['known_urls'] = sorted(_known)
                    for u, t in created_meta.items():
                        created.setdefault(u, t)
                    notes = meta.setdefault('notes', {})
                    opened = meta.setdefault('opened', {})
                    for u, n in import_meta.items():
                        if n.get('note') or n.get('starred') or n.get('rating') or _alt_urls_of(n):
                            cur = notes.get(u, {})
                            if n.get('note') and not cur.get('note'):
                                cur['note'] = n['note']
                            if n.get('starred'): cur['starred'] = True
                            if n.get('rating') and not cur.get('rating'):
                                cur['rating'] = n['rating']
                            if _alt_urls_of(n) and not _alt_urls_of(cur):
                                _set_alt_urls(cur, n)
                            cur['updated'] = int(time.time()); notes[u] = cur
                        if n.get('open_count') and u not in opened:
                            opened[u] = {'count': n['open_count'],
                                         'last': n.get('last_opened') or 0}
                    save_meta(meta)
                log_activity(self, 'modify',
                    f"导入书签 {fmt.upper()}：新增 {added}，跳过 {skipped}")
            return self.send_json(200, {'ok': True, 'hash': new_hash,
                                        'added': added, 'skipped': skipped})
        if path == '/api/mutate':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            with LOCK:
                try:
                    raw, h, children, highest = read_state()
                    if p.get('hash') != h:
                        return self.send_json(409, {'error': '书签刚被同步更新过，请刷新页面后再改'})
                    if p.get('action') == 'undo':
                        with open(UNDO_FILE, 'rb') as f: prev = f.read()
                        parse_xbel(prev)
                        with open(UNDO_FILE, 'wb') as f: f.write(raw)
                        tmp = DATA_FILE + '.tmp'
                        with open(tmp, 'wb') as f: f.write(prev); f.flush(); os.fsync(f.fileno())
                        os.replace(tmp, DATA_FILE)
                        return self.send_json(200, {'ok': True, 'hash': hashlib.sha256(prev).hexdigest()})
                    if p.get('action') == 'add_bookmark' and not p.get('allow_dup'):
                        _dup = find_normal_dup(children, str(p.get('url', '')).strip())
                        if _dup:
                            return self.send_json(400, {
                                'error': f"已收藏在「{_dup['path'] or '未分组'}」，未重复保存",
                                'duplicate': True})
                    highest = apply_action(children, highest, p.get('action'), p)
                    _reason = {'delete_bookmarks': '删除前', 'delete_folder': '删除前',
                               'empty_trash': '删除前', 'move_bookmarks': '移动前',
                               'move_to_path': '移动前', 'restore_bookmarks': '移动前',
                               'add_bookmark': '新增前', 'edit_bookmark': '编辑前',
                               }.get(p.get('action'), '修改前')
                    new_hash = write_state(children, highest, raw, _reason)
                    log_activity(self, 'modify', f"{p.get('action')} {str(p.get('title') or p.get('url') or '')[:80]}")
                    if p.get('action') == 'add_bookmark':
                        meta = load_meta()
                        meta.setdefault('added', {})[str(p.get('url', '')).strip()] = int(time.time())
                        save_meta(meta)
                except ValueError as e:
                    return self.send_json(400, {'error': str(e)})
                except Exception as e:
                    return self.send_json(500, {'error': f'保存失败：{e}'})
            if p.get('action') == 'add_bookmark':
                _u = str(p.get('url', '')).strip()
                _t = str(p.get('title', '')).strip()
                if not _t or norm_url(_t) == norm_url(_u):
                    backfill_title_async(_u)
            return self.send_json(200, {'ok': True, 'hash': new_hash})
        self.send_json(404, {'error': 'not found'})


__all__ = ['Handler']
