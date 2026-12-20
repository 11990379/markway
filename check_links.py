#!/usr/bin/env python3
"""链接检查脚本（单位置，保守分类）。仅标准库，可在 VPS cron 或 GitHub Actions 运行。

用法：
  VPS 本地：python3 check_links.py --xbel ~/bookmarks-webdav/data/bookmarks.xbel \
      --post http://127.0.0.1:3401 --token-file ~/bookmarks-webdav/.check-token --source vps
  GitHub：  python3 check_links.py --fetch https://your-domain.example.com --token "$BM_CHECK_TOKEN" \
      --post https://your-domain.example.com --source github
  干跑：    加 --dry-run 只打印统计不回传。
分类：ok 正常 / blocked 被拦截(403等，站点活着) / dead 两次404确认失效 /
      likely_dead DNS解析失败 / unreachable 超时等连不上（不算失效）。
礼貌检测：同域名并发1、间隔2-3秒随机抖动、全局并发4；同轮同域名有ok时
blocked推断ok（标注inferred），404/likely/dead不推断。
内容已变（保守版）：仅根/首页书签，200但页面title与书签标题零重合标likely_dead+reason。
"""
import argparse, json, os, random, re, sys, threading, time, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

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

def check_one(url, bookmark_title=''):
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
            elif 'CERTIFICATE' in reason.upper() or 'SSL' in reason.upper():
                last = 'blocked'  # 证书问题多为站点配置/拦截，不判死
            else:
                last = 'unreachable'
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))  # 瞬时故障退避重试
                continue
            return last
    return last


def _norm_host(url):
    h = (urlparse(url).hostname or '').lower()
    return h[4:] if h.startswith('www.') else h

def infer_same_domain(status_map):
    """同域名推断：本轮同站有正常条时被拦截推断正常；404/likely/dead 不推断。"""
    ok_hosts = {_norm_host(u) for u, s in status_map.items() if s == 'ok' and _norm_host(u)}
    out, inferred = dict(status_map), set()
    for u, s in status_map.items():
        if s == 'blocked' and _norm_host(u) in ok_hosts:
            out[u] = 'ok'; inferred.add(u)
    return out, inferred

def interleave_by_domain(urls):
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

def run_polite_checks(urls, check_fn, titles=None):
    """礼貌检测：全局并发 4、同域名并发 1、间隔 2-3 秒随机抖动，不打站。"""
    host_locks, host_next, guard = {}, {}, threading.Lock()
    def one(u):
        h = _norm_host(u)
        with guard:
            lock = host_locks.setdefault(h, threading.Lock())
        with lock:
            wait = host_next.get(h, 0) - time.time()
            if wait > 0:
                time.sleep(wait)
            host_next[h] = time.time() + random.uniform(2, 3)
            return check_fn(u, (titles or {}).get(u, ''))
    with ThreadPoolExecutor(max_workers=4) as ex:
        return list(ex.map(one, interleave_by_domain(urls)))


def urls_from_xbel(path):
    root = ET.parse(path).getroot()
    items = {}
    for e in root.iter('bookmark'):
        if e.get('href'):
            t = e.find('title')
            items[e.get('href')] = (t.text or '') if t is not None else ''
    return items


def urls_from_api(base, token):
    req = urllib.request.Request(base.rstrip('/') + '/api/urls',
                                 headers={'X-BM-Token': token})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read())
    if d.get('items'):
        return {i['url']: i.get('title', '') for i in d['items']}
    return {u: '' for u in d['urls']}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xbel')
    ap.add_argument('--fetch', help='管理网页基地址，从 /api/urls 拉 URL 列表')
    ap.add_argument('--post', help='回传基地址（POST /api/status-report）')
    ap.add_argument('--token', default=os.environ.get('BM_CHECK_TOKEN', ''))
    ap.add_argument('--token-file')
    ap.add_argument('--source', default='vps')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    token = (a.token or '').strip()
    if a.token_file:
        token = open(a.token_file, encoding='utf-8').read().strip()
    if a.xbel:
        titles = urls_from_xbel(os.path.expanduser(a.xbel))
    elif a.fetch:
        titles = urls_from_api(a.fetch, token)
    else:
        ap.error('需要 --xbel 或 --fetch')
    urls = sorted(titles)
    if a.limit:
        urls = urls[:a.limit]
    # 礼貌检测：同域名并发1、间隔2-3秒抖动、全局并发4；周检慢没关系
    from collections import Counter as _C
    _max_domain = max(_C(_norm_host(u) for u in urls).values()) if urls else 0
    print(f'预计约 {max(_max_domain * 2.5, len(urls) * 2.0 / 4):.0f} 秒（同域名间隔2-3秒礼貌检测）', flush=True)
    ordered = interleave_by_domain(urls)
    raw = run_polite_checks(urls, check_one, titles=titles)
    statuses = [x[0] if isinstance(x, tuple) else x for x in raw]
    reasons = {u: x for u, x in zip(interleave_by_domain(urls), raw) if isinstance(x, tuple)}
    status_map, inferred = infer_same_domain(dict(zip(ordered, statuses)))
    results = [{'url': u, 'status': status_map[u],
                **({'inferred': True} if u in inferred else {}),
                **({'reason': reasons[u][1], 'page_title': reasons[u][2]} if u in reasons and status_map[u] == 'likely_dead' else {})} for u in urls]
    statuses = [status_map[u] for u in urls]
    if inferred:
        print(f'同域名推断正常 {len(inferred)} 条')
    print(a.source, len(results), dict(Counter(statuses)))
    if a.dry_run or not a.post:
        return
    body = json.dumps({'source': a.source, 'results': results}).encode()
    req = urllib.request.Request(a.post.rstrip('/') + '/api/status-report', data=body,
        headers={'Content-Type': 'application/json', 'X-BM-Token': token})
    with urllib.request.urlopen(req, timeout=30) as r:
        print('回传结果', r.read().decode())


if __name__ == '__main__':
    main()
