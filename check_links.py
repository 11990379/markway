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
"""
import argparse, json, os, re, sys, threading, time, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

def check_one(url):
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
                h['Range'] = 'bytes=0-2047'
            req = urllib.request.Request(cur, headers=h, method=method)
            body = ''
            try:
                with opener.open(req, timeout=12) as r:
                    code, loc = r.status, r.headers.get('Location')
                    if method == 'GET':
                        try:
                            body = r.read(2048).decode('utf-8', 'ignore')
                        except Exception:
                            pass
            except urllib.error.HTTPError as e:
                code, loc = e.code, e.headers.get('Location') if e.headers else None
                if method == 'GET':
                    try:
                        body = e.read(2048).decode('utf-8', 'ignore')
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
                    code2, _, body2 = fetch('GET')
                    if is_soft404(code2, body2):
                        return 'likely_dead'
                    if code2 in (404, 410):
                        verdict = 'dead'  # HEAD 200 但 GET 404，同样算死
                except Exception:
                    pass  # HEAD 已确认活着，GET 失败不推翻
            else:
                # HEAD 异常一律 GET 复核（很多站 HEAD 403/404 但 GET 正常）
                code2, _, body2 = fetch('GET')
                verdict = classify(code2)
                if verdict == 'ok' and is_soft404(code2, body2):
                    return 'likely_dead'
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


def urls_from_xbel(path):
    root = ET.parse(path).getroot()
    return sorted({e.get('href') for e in root.iter('bookmark') if e.get('href')})


def urls_from_api(base, token):
    req = urllib.request.Request(base.rstrip('/') + '/api/urls',
                                 headers={'X-BM-Token': token})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())['urls']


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
        urls = urls_from_xbel(os.path.expanduser(a.xbel))
    elif a.fetch:
        urls = urls_from_api(a.fetch, token)
    else:
        ap.error('需要 --xbel 或 --fetch')
    if a.limit:
        urls = urls[:a.limit]
    _hl = threading.Lock(); _hlast = {}
    def _throttled(u):
        h = urlparse(u).hostname or ''
        with _hl:
            wait = _hlast.get(h, 0) + 0.4 - time.time()
            _hlast[h] = time.time() + max(wait, 0)
        if wait > 0:
            time.sleep(wait)
        return check_one(u)
    with ThreadPoolExecutor(max_workers=8) as ex:
        statuses = list(ex.map(_throttled, urls))
    results = [{'url': u, 'status': s} for u, s in zip(urls, statuses)]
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
