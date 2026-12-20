import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from .store import *

ARCHIVE_FILE = os.environ.get('BM_ARCHIVE_FILE', os.path.join(os.path.dirname(DATA_FILE), 'archives.json'))
ARCHIVE_LOCK = threading.Lock()
def load_archives():
    try:
        with open(ARCHIVE_FILE, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}
def save_archives(d):
    try:
        tmp = ARCHIVE_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, ARCHIVE_FILE)
    except OSError:
        pass
def _public_host(host):
    import socket, ipaddress
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception:
        return False
    blocked = [ipaddress.ip_network(n) for n in
        ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8','169.254.0.0/16',
         '100.64.0.0/10','0.0.0.0/8','::1/128','fc00::/7','fe80::/10')]
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
            if any(ip.version == n.version and ip in n for n in blocked):
                return False
        except Exception:
            return False
    return bool(infos)
def fetch_archive_text(url):
    from html.parser import HTMLParser
    u = urlparse(url)
    if u.scheme not in ('http', 'https') or not u.hostname or not _public_host(u.hostname):
        raise ValueError('地址不可抓取')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36'})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read(1024 * 1024)
        ctype = r.headers.get('Content-Type', '')
    m = re.search(r'charset=([\w-]+)', ctype)
    text_html = raw.decode(m.group(1) if m else 'utf-8', 'ignore')
    class P(HTMLParser):
        def __init__(self):
            super().__init__(); self.skip = 0; self.parts = []; self.title = ''; self.in_title = False
        def handle_starttag(self, tag, attrs):
            if tag in ('script', 'style', 'nav', 'header', 'footer', 'aside', 'form', 'noscript', 'svg'):
                self.skip += 1
            if tag == 'title': self.in_title = True
            if tag in ('p', 'br', 'div', 'li', 'h1', 'h2', 'h3', 'tr'): self.parts.append('\n')
        def handle_endtag(self, tag):
            if tag in ('script', 'style', 'nav', 'header', 'footer', 'aside', 'form', 'noscript', 'svg') and self.skip:
                self.skip -= 1
            if tag == 'title': self.in_title = False
        def handle_data(self, data):
            if self.in_title: self.title += data
            elif not self.skip and data.strip(): self.parts.append(data.strip())
    p = P(); p.feed(text_html)
    text = re.sub(r'\n{3,}', '\n\n', '\n'.join(x for x in p.parts if x.strip()))
    return p.title.strip()[:300], text[:100000]
def archive_one(url, force=False):
    with ARCHIVE_LOCK:
        d = load_archives()
        if not force and d.get(url, {}).get('text'):
            return d[url]
    try:
        title, text = fetch_archive_text(url)
        rec = {'text': text, 'title': title, 'at': int(time.time()), 'chars': len(text)} if text else {'error': '没抓到正文', 'at': int(time.time())}
    except Exception as e:
        rec = {'error': str(e)[:200], 'at': int(time.time())}
    with ARCHIVE_LOCK:
        d = load_archives(); d[url] = rec; save_archives(d)
    return rec
def archive_async(url):
    if url and url.startswith('http'):
        threading.Thread(target=archive_one, args=(url,), daemon=True).start()
def archive_backfill():
    try:
        meta = load_meta(); urls = set()
        for u, n in (meta.get('notes') or {}).items():
            if isinstance(n, dict) and n.get('starred'): urls.add(u)
        urls.update((meta.get('reminders') or {}).keys())
        try:
            with open(DATA_FILE, 'rb') as f: children, _ = parse_xbel(f.read())
            def walk(nodes, path):
                for n in nodes:
                    if n.get('type') == 'folder': walk(n.get('children') or [], path + '/' + n.get('title', ''))
                    elif '待看' in path and n.get('url'): urls.add(n['url'])
            walk(children, '')
        except Exception:
            pass
        have = load_archives()
        for u in urls:
            if not have.get(u, {}).get('text'):
                archive_one(u)
    except Exception:
        pass


__all__ = ['ARCHIVE_FILE', 'ARCHIVE_LOCK', 'load_archives', 'save_archives', '_public_host', 'fetch_archive_text', 'archive_one', 'archive_async', 'archive_backfill']
