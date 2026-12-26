import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from .store import *

def load_token():
    t = os.environ.get('BM_CHECK_TOKEN')
    if t: return t.strip()
    try:
        with open(TOKEN_FILE, encoding='utf-8') as f: return f.read().strip()
    except OSError:
        return ''

def merge_status(old, new):
    # 双位置合并：任一正常=活着；一处404一处403（如吾爱删帖+VPS被CF拦）按大概率失效，
    # 不能因被拦截误判恢复；被拦截只优先于连不上。
    pair = {old, new}
    if 'ok' in pair: return 'ok'
    if pair == {'dead'}: return 'dead'
    if 'dead' in pair and pair <= {'dead', 'likely_dead'}:
        return 'dead'  # 两处都是负面证据（404/DNS）才确认失效
    if 'dead' in pair or 'likely_dead' in pair:
        return 'likely_dead'
    if 'blocked' in pair: return 'blocked'
    if 'unreachable' in pair: return 'unreachable'
    return old if old != 'unknown' else new

def _norm_host(url):
    h = (urlparse(url).hostname or '').lower()
    return h[4:] if h.startswith('www.') else h

def infer_same_domain(status_map):
    """同域名推断：同一轮检测里同域名已有正常条，说明站点活着，
    其余被拦截多半是连着请求触发限流/验证码，推断为正常并标注。
    404/410(dead)、likely_dead、unreachable 不推断——帖子真删了是 404，
    不能被同站其他正常条盖掉。返回 (新状态表, 推断 URL 集合)。"""
    ok_hosts = {_norm_host(u) for u, s in status_map.items() if s == 'ok' and _norm_host(u)}
    out, inferred = dict(status_map), set()
    for u, s in status_map.items():
        if s == 'blocked' and _norm_host(u) in ok_hosts:
            out[u] = 'ok'; inferred.add(u)
    return out, inferred

def infer_blocked_by_ok_hosts(cur, override=None):
    """存量/合并后补算：现有合并状态里同站已有正常条时（实测或
    手动标记正常都算站点活着的证据），其余被拦截直接推断正常，
    不等下次检测。手动标记的条本身不被推断标注覆盖；
    dead/likely_dead/unreachable 仍不推断。返回被推断的 URL 集合。"""
    override = override or {}
    probe = {u: s for u, s in cur.items() if s in ('blocked', 'ok')}
    _, inferred = infer_same_domain(probe)
    return inferred - set(override)

def recompute_status_after_override_off(urls, meta, cur):
    """取消手动标记正常后，按各检测来源的最新结果重算这些 URL，
    避免状态表里残留 override 时期的 ok、圆点悬停继续显示旧状态。
    重算后若被拦截且同站有正常条，恢复同域名推断标注。"""
    sources = meta.get('sources') or {}
    ts_map = meta.get('sources_ts') or {}
    inferred_map = meta.get('status_inferred')
    if not isinstance(inferred_map, dict): inferred_map = {}
    for url in urls:
        st = 'unknown'
        for src_name, src_map in sources.items():
            if not isinstance(src_map, dict) or url not in src_map: continue
            if time.time() - (ts_map.get(src_name) or 0) > 14 * 86400: continue
            st = merge_status(st, src_map[url])
        if st == 'unknown':
            cur.pop(url, None); inferred_map.pop(url, None); continue
        cur[url] = st
        inferred_map.pop(url, None)
    retro = infer_blocked_by_ok_hosts(cur, meta.get('status_override') or {})
    for url in urls:
        if url in retro:
            cur[url] = 'ok'
            inferred_map[url] = {'host': _norm_host(url), 'source': 'retroactive',
                                 'at': int(time.time())}
    meta['status_inferred'] = inferred_map
    return cur

def migrate_retroactive_inference():
    """启动补算：推断功能上线前留下的存量被拦截（如吾爱破解 47 条），
    同站已有正常条就改推断正常并标注，刷新即见，不等下次检测。幂等。"""
    try:
        with LOCK:
            cur = load_statuses()
            if not cur: return
            meta = load_meta()
            inferred = infer_blocked_by_ok_hosts(cur, meta.get('status_override') or {})
            if not inferred: return
            for u in inferred: cur[u] = 'ok'
            inferred_map = meta.get('status_inferred')
            if not isinstance(inferred_map, dict): inferred_map = {}
            for u in inferred:
                inferred_map[u] = {'host': _norm_host(u), 'source': 'retroactive',
                                   'at': int(time.time())}
            meta['status_inferred'] = inferred_map
            meta['status_updated_at'] = time.time()
            save_statuses(cur); save_meta(meta)
            print(f'retroactive same-domain inference: {len(inferred)} blocked -> ok', flush=True)
    except Exception as e:
        print('retroactive inference skipped:', e, flush=True)

CHECK_GLOBAL_WORKERS = 4  # 全局低并发，礼貌检测不打站

def estimate_check_seconds(urls):
    """预计时长：同域名串行、间隔 2-3 秒是主要瓶颈（如吾爱破解 80 多条）。"""
    from collections import Counter
    if not urls: return 0
    max_domain = max(Counter(_norm_host(u) for u in urls).values())
    return int(max(max_domain * 2.5, len(urls) * 2.0 / CHECK_GLOBAL_WORKERS))

def run_polite_checks(urls, check_fn, on_done=None, titles=None):
    """礼貌检测调度：全局并发 4、同域名并发 1、同域名两次开始间隔
    2-3 秒随机抖动。周检慢没关系，宁可慢也不把站点打到限流误判。"""
    import random
    from concurrent.futures import ThreadPoolExecutor
    host_locks, host_next, guard = {}, {}, threading.Lock()
    def one(u):
        h = _norm_host(u)
        with guard:
            lock = host_locks.setdefault(h, threading.Lock())
        with lock:  # 同域名并发 1
            wait = host_next.get(h, 0) - time.time()
            if wait > 0:
                time.sleep(wait)
            host_next[h] = time.time() + random.uniform(2, 3)
            st = check_fn(u, (titles or {}).get(u, ''))
        if on_done: on_done()
        if isinstance(st, tuple):
            return {'url': u, 'status': st[0], 'reason': st[1], 'page_title': st[2] if len(st) > 2 else ''}
        return {'url': u, 'status': st}
    with ThreadPoolExecutor(max_workers=CHECK_GLOBAL_WORKERS) as ex:
        return list(ex.map(one, interleave_by_domain(urls)))

def interleave_by_domain(urls):
    """按域名轮询打散顺序，避免同域名几十条连着请求触发限流，
    也避免工作线程全堵在同一域名的限速等待上。"""
    from collections import OrderedDict
    groups = OrderedDict()
    for u in urls:
        groups.setdefault(_norm_host(u), []).append(u)
    out, queues = [], list(groups.values())
    while queues:
        nxt = []
        for q in queues:
            out.append(q.pop(0))
            if q: nxt.append(q)
        queues = nxt
    return out

HISTORY_FILE = os.environ.get('BM_HISTORY_FILE', os.path.join(os.path.dirname(DATA_FILE), 'check_history.json'))
CHECK_PROGRESS = {'running': False, 'done': 0, 'total': 0, 'last_finished': 0,
                  'scope': '全部链接', 'bad': 0, 'started': 0, 'eta_seconds': 0}
CHECK_START_LOCK = threading.Lock()
CHECK_COOLDOWN = 300  # 手动检查冷却秒数，防重复点


FAVCACHE_DIR = os.environ.get('BM_FAVCACHE_DIR', os.path.join(os.path.dirname(DATA_FILE), 'favcache'))
FAV_OK_TTL = 90 * 86400      # 成功图标长缓存
FAV_FAIL_TTL = 7 * 86400     # 失败缓存到下次周检测（约7天），页面直接字母占位不重试
FAV_INFLIGHT = set(); FAV_INFLIGHT_LOCK = threading.Lock()  # 到期后台静默重试去重
GITHUB_TOKEN_FILE = os.environ.get('BM_GITHUB_TOKEN_FILE', os.path.join(os.path.dirname(DATA_FILE), '.github-token'))
def _fetch_bytes(url, timeout=6):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(512000), (r.headers.get('Content-Type') or '')
# Google/DuckDuckGo 对无图标域名返回默认灰地球图（Google 还是 404 带图体），
# 绝不能当成功图标缓存，否则卡片停在灰地球、永不降级彩色字母占位
_GLOBE_MD5={'b8a0bf372c762e966cc99ede8682bc71','ab1fb25b83d4b333ea661a84bd298b2e'}
def _is_globe(data):
    return hashlib.md5(data).hexdigest() in _GLOBE_MD5
def _is_image(data, ctype):
    if not data or len(data) < 70 or _is_globe(data): return False
    if 'image' in ctype or 'icon' in ctype: return True
    return data[:4] in (b'\x00\x00\x01\x00', b'\x89PNG', b'GIF8', b'\xff\xd8\xff\xe0') or data[:5] == b'<?xml' or b'<svg' in data[:200]
def fetch_favicon(origin, force=False):
    """多级兜底：缓存→页面 link icon/apple-touch→/favicon.ico→主域名→DuckDuckGo→Google。返回 (bytes, ctype) 或 None。
    页面声明的图标优先：个别站（如 gov.cn）根目录 favicon.ico 是近白色水印图，浅底看不见，
    页面 link 里声明的才是正常图标。"""
    from urllib.parse import urljoin
    host = urlparse(origin).hostname or ''
    if not host: return None
    os.makedirs(FAVCACHE_DIR, exist_ok=True)
    key = hashlib.sha256(origin.encode()).hexdigest()[:24]
    cache_f = os.path.join(FAVCACHE_DIR, key); meta_f = cache_f + '.json'
    try:
        m = json.load(open(meta_f, encoding='utf-8'))
        if m.get('ok') and _is_globe(open(cache_f, 'rb').read()):
            # 旧缓存里混进的默认灰地球：失效重判，走正常抓取/字母占位
            os.remove(cache_f); os.remove(meta_f); m = {}
        elif m.get('ok') and time.time() - m.get('at', 0) < FAV_OK_TTL:
            return open(cache_f, 'rb').read(), m.get('ctype', 'image/x-icon')
        # 成功图标约90天到期才重拉；重拉失败下方仍回退旧图标，永不被失败覆盖
        if not force and not m.get('ok'):
            if time.time() - m.get('at', 0) < FAV_FAIL_TTL: return None  # 失败缓存7天，周检测时 force 复查
            # 没跑周检测时到期：页面先字母不等待，后台静默重试一次，成功后下次打开显示
            with FAV_INFLIGHT_LOCK:
                if origin in FAV_INFLIGHT: return None
                FAV_INFLIGHT.add(origin)
            def _bg():
                try: fetch_favicon(origin, force=True)
                except Exception: pass
                finally:
                    with FAV_INFLIGHT_LOCK: FAV_INFLIGHT.discard(origin)
            threading.Thread(target=_bg, daemon=True).start()
            return None
    except Exception: pass
    parts = host.split('.')
    # 公共后缀二级域名（gov.cn/com.cn 等）要取三段才是主域名，
    # 否则 std.samr.gov.cn 会误算成 gov.cn，永远试不到 www.samr.gov.cn 的图标
    if len(parts) >= 3 and parts[-2] in ('gov', 'com', 'net', 'org', 'edu', 'ac', 'info', 'mil') and len(parts[-1]) == 2:
        root = '.'.join(parts[-3:])
    elif len(parts) >= 2:
        root = '.'.join(parts[-2:])
    else:
        root = host
    cands = []
    # 页面 link icon / apple-touch-icon（站点声明的图标优先于根目录猜测）
    try:
        html_b, _ = _fetch_bytes(origin + '/', timeout=5)
        html_s = html_b.decode('utf-8', 'ignore')
        for mm in re.finditer(r'<link[^>]+rel=["\'][^"\']*(?:apple-touch-icon|icon)[^"\']*["\'][^>]*>', html_s, re.I):
            hm = re.search(r'href=["\']([^"\']+)', mm.group(0), re.I)
            if hm: cands.append(urljoin(origin + '/', hm.group(1)))
    except Exception: pass
    cands.append(origin + '/favicon.ico')
    if root != host:
        cands.append(f'https://www.{root}/favicon.ico')
        cands.append(f'https://{root}/favicon.ico')
    if not host.startswith('www.'): cands.append(f'https://www.{host}/favicon.ico')
    cands += [f'https://icons.duckduckgo.com/ip3/{host}.ico',
              f'https://www.google.com/s2/favicons?domain={host}&sz=64']
    for u in dict.fromkeys(cands):
        try:
            data, ctype = _fetch_bytes(u, timeout=3)
            if _is_image(data, ctype):
                open(cache_f, 'wb').write(data)
                json.dump({'ok': True, 'ctype': ctype or 'image/x-icon', 'src': u, 'at': int(time.time())}, open(meta_f, 'w'))
                return data, ctype or 'image/x-icon'
        except Exception: continue
    # 已有成功图标永不被失败覆盖：缓存文件还在就继续用旧图标
    if os.path.exists(cache_f) and os.path.getsize(cache_f) > 70 and not _is_globe(open(cache_f, 'rb').read()):
        try:
            old = json.load(open(meta_f, encoding='utf-8'))
            return open(cache_f, 'rb').read(), old.get('ctype', 'image/x-icon')
        except Exception:
            return open(cache_f, 'rb').read(), 'image/x-icon'
    json.dump({'ok': False, 'at': int(time.time())}, open(meta_f, 'w'))
    return None

def refresh_failed_favicons(urls):
    """周检测后顺带复查没图标的站点：只处理失败缓存/无缓存的 origin，成功图标不动。
    礼貌串行（同域名只查一次），返回 {'checked':n,'recovered':n,'still_failed':n}。"""
    origins = []
    for u in urls or []:
        pu = urlparse(str(u))
        if pu.scheme in ('http', 'https') and pu.hostname:
            o = f'{pu.scheme}://{pu.netloc}'
            if o not in origins: origins.append(o)
    checked = recovered = 0
    for o in origins:
        key = hashlib.sha256(o.encode()).hexdigest()[:24]
        meta_f = os.path.join(FAVCACHE_DIR, key + '.json')
        try:
            m = json.load(open(meta_f, encoding='utf-8'))
            if m.get('ok'): continue  # 已有成功图标，长缓存不复查
        except Exception:
            pass  # 无缓存也算没图标，复查一次
        checked += 1
        try:
            if fetch_favicon(o, force=True): recovered += 1
        except Exception:
            pass
    return {'checked': checked, 'recovered': recovered, 'still_failed': checked - recovered}

def load_history():
    try:
        with open(HISTORY_FILE, encoding='utf-8') as f: h = json.load(f)
        return h if isinstance(h, list) else []
    except Exception:
        return []

def save_history(h):
    tmp = HISTORY_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(h[-52:], f, ensure_ascii=False)
    os.replace(tmp, HISTORY_FILE)

def append_history(record):
    h = load_history(); h.append(record); save_history(h)

CHECK_STATE_FILE = os.environ.get('BM_CHECK_STATE_FILE',
    os.path.join(os.path.dirname(DATA_FILE), 'check_state.json'))

def save_check_state():
    try:
        tmp = CHECK_STATE_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(CHECK_PROGRESS, f, ensure_ascii=False)
        os.replace(tmp, CHECK_STATE_FILE)
    except Exception:
        pass

def recover_interrupted_check():
    # 上一进程若在检测中途被重启/杀掉，running 状态会留在磁盘上：
    # 启动时补一条「被中断」记录，绝不让一轮检测静默消失。
    try:
        with open(CHECK_STATE_FILE, encoding='utf-8') as f: st = json.load(f)
    except Exception:
        return
    if not isinstance(st, dict): return
    if st.get('running'):
        append_history({'at': int(time.time()), 'source': 'vps-manual',
            'scope': st.get('scope') or '全部链接', 'total': st.get('total') or 0,
            'counts': {}, 'new_dead': [], 'recovered': [], 'recovered_pending': [],
            'changes': [], 'interrupted': True, 'done': st.get('done') or 0,
            'note': f"⚠️ 这轮检测被中断（服务重启），只跑了 {st.get('done') or 0}/{st.get('total') or '?'} 条，未完成、状态未更新，请重新检测。"})
        CHECK_PROGRESS.update(running=False, done=st.get('done') or 0,
            total=st.get('total') or 0, scope=st.get('scope') or '全部链接',
            bad=0, started=st.get('started') or 0,
            last_finished=0, interrupted=True)  # 中断后可立即重检，不吃冷却
        save_check_state()
    elif st.get('last_finished'):
        CHECK_PROGRESS.update({k: st[k] for k in
            ('done', 'total', 'scope', 'bad', 'started', 'last_finished') if k in st})

# ---- 保守版「内容已变」：域名易主/停放页返回200但内容全变 ----
_GENERIC_TITLE_WORDS = {'首页','官网','官方','网站','主页','登录','登陆','注册','home','official','website','login','sign','welcome','index','page','online','china','中国','官方网站'}
def _is_root_url(url):
    p = urlparse(url)
    return p.path in ('', '/') or re.fullmatch(r'/index\.(html?|php|asp|aspx|jsp)', p.path or '', re.I) is not None
def _title_tokens(s):
    s = re.sub(r'&[a-z]+;|&#\d+;', ' ', (s or '').lower())
    toks = set()
    for w in re.findall(r'[a-z][a-z0-9]{2,}', s):
        if w not in _GENERIC_TITLE_WORDS: toks.add(w)
    for run in re.findall(r'[\u4e00-\u9fff]{2,}', s):
        if run in _GENERIC_TITLE_WORDS: continue
        for i in range(len(run)-1):
            bg = run[i:i+2]
            if bg not in _GENERIC_TITLE_WORDS: toks.add(bg)
    return toks
def content_changed(url, bookmark_title, body, final_url=''):
    """仅根/首页书签：页面title与书签标题零重合才判内容已变。
    登录/验证码/改版标题页、标题太短、跨域跳转一律不判，宁可漏判。"""
    if not bookmark_title or not body or not _is_root_url(url):
        return None
    if final_url and _norm_host(final_url) != _norm_host(url):
        return None  # 跨域跳转多为搬家/登录，不判易主
    m = re.search(r'<title[^>]*>(.*?)</title>', body, re.I | re.S)
    if not m: return None
    import html as _html
    page_title = re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))).strip()
    if len(page_title) < 4: return None
    low = page_title.lower()
    if any(k in low for k in ('cloudflare','just a moment','attention required','验证码','人机验证','安全验证','请登录','用户登录','sign in','log in','403','404','not found','访问被拒绝','access denied')):
        return None
    bt, pt = _title_tokens(bookmark_title), _title_tokens(page_title)
    # 书签标题本身也要有足够信息量（如「回形针手册」），太泛不判
    if len(bt) < 2 or not pt: return None
    # 域名本身出现在页面标题里说明还是原站
    host = _norm_host(url).split('.')[0]
    if host and len(host) >= 4 and host in low: return None
    if bt & pt: return None
    # 两档：标题含博彩等高危词=风险慎点；仅零重合=弱提示，改标题正常站不误伤
    _risk = ('博彩','赌场','真人娱乐','娱乐城','彩票','棋牌','捕鱼','老虎机','百家乐','体育投注','下注','赔率','网投','威尼斯人','凯时','casino','betting','slots')
    level = 'risk' if any(k in low for k in _risk) else 'weak'
    return (page_title[:120], level)

def check_one_url(url, bookmark_title=''):
    """保守判定（成熟 link checker 做法）：只有 404/410 经 GET 二次确认、或域名
    解析失败才算失效；403/401/429/999/5xx/超时=被拦截或连不上，绝不判死。
    HEAD 容易被服务器区别对待（405/403/404 假阳性），任何 HEAD 异常都用
    带完整浏览器头的 GET（Range 只取首字节）复核；重定向手动跟随上限 10 跳。"""
    from urllib.parse import urlparse as _up, urljoin as _uj
    host = _up(url).hostname or ''
    if host.startswith(('192.168.', '10.', '172.')) or host in ('localhost', ''):
        return 'unreachable'
    if not re.match(r'^https?://', url):
        return 'unreachable'
    # lychee 经验：先单独验 DNS，解析失败=域名大概率没了（likely_dead），
    # 与超时/被墙区分开，避免把连不上误报成失效
    import socket as _sock
    try:
        _sock.getaddrinfo(host, None)
    except Exception:
        time.sleep(1)
        try:
            _sock.getaddrinfo(host, None)
        except Exception:
            return 'likely_dead'
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,'
                  'image/webp,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none', 'Upgrade-Insecure-Requests': '1',
    }

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            return None

    opener = urllib.request.build_opener(_NoRedirect)

    def fetch(method):
        """返回 (status_code, final_url, body_snippet)；网络异常抛错。手动跟随重定向。"""
        cur, seen = url, set()
        for _ in range(11):
            if cur in seen:
                return 310, cur, ''  # 重定向环
            seen.add(cur)
            h = dict(headers)
            if method == 'GET':
                h['Range'] = 'bytes=0-16383' if _is_root_url(url) else 'bytes=0-2047'
            req = urllib.request.Request(cur, headers=h, method=method)
            body = ''
            try:
                with opener.open(req, timeout=12) as r:
                    code, loc = r.status, r.headers.get('Location')
                    if method == 'GET':
                        try:
                            raw = r.read(16384); body = raw.decode('utf-8','ignore'); body = body if body.count('\ufffd')<5 else raw.decode('gb18030','ignore')
                        except Exception:
                            pass
            except urllib.error.HTTPError as e:
                code, loc = e.code, e.headers.get('Location') if e.headers else None
                if method == 'GET':
                    try:
                        raw = e.read(16384); body = raw.decode('utf-8','ignore'); body = body if body.count('\ufffd')<5 else raw.decode('gb18030','ignore')
                    except Exception:
                        pass
            if code in (301, 302, 303, 307, 308) and loc:
                cur = _uj(cur, loc)
                if method == 'HEAD' and code == 303:
                    method = 'GET'
                continue
            return code, cur, body
        return 310, cur, ''

    def is_soft404(code, body):
        # 软 404：HTTP 200 但正文只有一句 404（如 s.ip21.cn 返回 96 字节
        # "<h1>404 Not Found</h1>"）。只认极短正文+明确标记，保守归大概率失效。
        if code >= 400 or not body:
            return False
        text = re.sub(r'<[^>]+>', ' ', body).strip()
        if len(text) > 300:
            return False
        low = text.lower()
        return bool(re.search(r'404\s*(not\s*found|error)?\b', low)) and (
            'not found' in low or '页面不存在' in text or '页面未找到' in text
            or '找不到页面' in text)

    def classify(code):
        if code < 400:
            return 'ok'
        if code in (404, 410):
            return 'dead'
        if code in (401, 403, 405, 406, 409, 412, 417, 421, 423, 425, 429, 451,
                    501, 503, 521, 999) or code >= 500:
            return 'blocked'
        return 'blocked'  # 其余 4xx 也保守归被拦截，不判死

    last = 'unreachable'
    for attempt in range(3):
        try:
            code, _, _ = fetch('HEAD')
            verdict = classify(code)
            if verdict == 'ok':
                # HEAD 正常也要 GET 看正文：软 404 的 HEAD/GET 都是 200
                try:
                    code2, final2, body2 = fetch('GET')
                    if is_soft404(code2, body2):
                        return 'likely_dead'
                    _pt = content_changed(url, bookmark_title, body2, final2)
                    if _pt: return ('likely_dead', 'content_changed_risk' if _pt[1]=='risk' else 'content_changed', _pt[0])
                    if code2 in (404, 410):
                        verdict = 'dead'  # HEAD 200 但 GET 404，同样算死
                except Exception:
                    pass  # HEAD 已确认活着，GET 失败不推翻
            else:
                # HEAD 异常一律 GET 复核（很多站 HEAD 403/404 但 GET 正常）
                code2, final2, body2 = fetch('GET')
                verdict = classify(code2)
                if verdict == 'ok' and is_soft404(code2, body2):
                    return 'likely_dead'
                if verdict == 'ok':
                    _pt = content_changed(url, bookmark_title, body2, final2)
                    if _pt: return ('likely_dead', 'content_changed_risk' if _pt[1]=='risk' else 'content_changed', _pt[0])
            if verdict != 'dead':
                return verdict
            last = 'dead'
            # 404/410 再隔一轮复测确认，两次都死才判死
            if attempt == 0:
                time.sleep(1.5)
                continue
            return 'dead'
        except Exception as e:
            reason = str(getattr(e, 'reason', e))
            if any(k in reason for k in ('Name or service not known', 'getaddrinfo failed',
                                         'Name resolution', 'nodename nor servname',
                                         'Temporary failure in name resolution')):
                last = 'likely_dead'
            elif 'CERTIFICATE' in reason.upper() or 'SSL: CERTIFICATE' in reason.upper():
                last = 'blocked'  # 证书校验失败多为站点配置问题，不判死；SSL 握手超时归连不上
            else:
                last = 'unreachable'
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))  # 瞬时故障退避重试
                continue
            return last
    return last

def save_statuses(status_map):
    rows = [{'url': u, 'merged': s} for u, s in sorted(status_map.items())]
    data = json.dumps(rows, ensure_ascii=False).encode()
    try:
        f = open(STATUS_FILE, 'r+b')
    except OSError:
        f = open(STATUS_FILE, 'w+b')
    with f:
        f.seek(0); f.write(data); f.truncate()


__all__ = ['load_token', 'merge_status', '_norm_host', 'infer_same_domain', 'infer_blocked_by_ok_hosts', 'recompute_status_after_override_off', 'migrate_retroactive_inference', 'CHECK_GLOBAL_WORKERS', 'estimate_check_seconds', 'run_polite_checks', 'interleave_by_domain', 'HISTORY_FILE', 'CHECK_PROGRESS', 'CHECK_START_LOCK', 'CHECK_COOLDOWN', 'FAVCACHE_DIR', 'GITHUB_TOKEN_FILE', '_fetch_bytes', '_GLOBE_MD5', '_is_globe', '_is_image', 'fetch_favicon', 'refresh_failed_favicons', 'FAV_OK_TTL', 'FAV_FAIL_TTL', 'load_history', 'save_history', 'append_history', 'CHECK_STATE_FILE', 'save_check_state', 'recover_interrupted_check', '_GENERIC_TITLE_WORDS', '_is_root_url', '_title_tokens', 'content_changed', 'check_one_url', 'save_statuses']
