import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *

# ---------- XBEL 读写 ----------
def parse_xbel(raw: bytes):
    text = raw.decode('utf-8')
    m = re.search(r'highestId\s*:(\d+):', text)
    highest = int(m.group(1)) if m else 0
    # Floccus 写回的 highestId 注释以 ---> 结尾，属非法 XML（注释内含 --），
    # 解析前规范化为标准 <!-- ... -->，防同步一次页面就崩；只动这一条注释。
    normalized = re.sub(rb'<!--+\s*(highestId\s*:\d+:[^>]*?)-+>',
                        rb'<!-- \1 -->', raw, count=1)
    root = ET.fromstring(normalized)
    def _dec(t):
        # 浏览器同步回来的标题可能把实体当字面量（如 Markway&#x27;s），读入即解码，
        # 免得显示错位、又被标题精简反复提醒；正常标题无实体不受影响
        for _ in range(3):
            d = html.unescape(t)
            if d == t: break
            t = d
        return t
    def conv(elem):
        node = {'id': elem.get('id'), 'title': _dec(elem.findtext('title') or '')}
        if elem.tag == 'bookmark':
            node.update(type='bookmark', url=elem.get('href') or '')
        else:
            node.update(type='folder', children=[conv(c) for c in elem if c.tag in ('folder', 'bookmark')])
        return node
    children = [conv(c) for c in root if c.tag in ('folder', 'bookmark')]
    max_id = 0
    def scan(n):
        nonlocal max_id
        try: max_id = max(max_id, int(n['id']))
        except (TypeError, ValueError): pass
        for c in n.get('children', []): scan(c)
    for c in children: scan(c)
    return children, max(highest, max_id)

def render_xbel(children, highest):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<!DOCTYPE xbel PUBLIC "+//IDN python.org//DTD XML Bookmark Exchange Language 1.0//EN//XML" "http://pyxml.sourceforge.net/topics/dtds/xbel.dtd">',
             '<xbel version="1.0">',
             f'<!--- highestId :{highest}: for Floccus bookmark sync browser extension -->', '']
    def esc(s): return html.escape(s or '', quote=True)
    def esc_text(s): return html.escape(s or '', quote=False)  # 标题是文本节点，撇号不转实体，防同步端当字面量
    def emit(n, indent):
        pad = '  ' * indent
        if n['type'] == 'bookmark':
            lines.append(f'{pad}<bookmark href="{esc(n["url"])}" id="{n["id"]}">')
            lines.append(f'{pad}  <title>{esc_text(n["title"])}</title>')
            lines.append(f'{pad}</bookmark>')
        else:
            lines.append(f'{pad}<folder id="{n["id"]}">')
            lines.append(f'{pad}  <title>{esc_text(n["title"])}</title>')
            for c in n['children']: emit(c, indent + 1)
            lines.append(f'{pad}</folder>')
    for c in children: emit(c, 0)
    lines.append('</xbel>')
    return ('\n'.join(lines) + '\n').encode('utf-8')

def ensure_data_file():
    """数据文件不存在时（新部署/演示站每日重置后）自动生成初始书签：
    有 starter.json 用其分类与书签，否则只建「先收着」。ID 分配与演示种子一致。"""
    if os.path.exists(DATA_FILE): return
    children = [{'id': '1', 'title': '📥 先收着', 'type': 'folder', 'children': []}]
    nid = 1
    try:
        cats = json.loads(open(STARTER_FILE, encoding='utf-8').read())
    except Exception:
        cats = {}
    for cat, items in cats.items():
        nid += 1
        folder = {'id': str(nid), 'title': cat, 'type': 'folder', 'children': []}
        for title, url in items:
            nid += 1
            folder['children'].append({'id': str(nid), 'title': title, 'type': 'bookmark', 'url': url})
        children.append(folder)
    os.makedirs(os.path.dirname(DATA_FILE) or '.', exist_ok=True)
    with open(DATA_FILE, 'wb') as f: f.write(render_xbel(children, nid))

def read_state():
    ensure_data_file()
    with open(DATA_FILE, 'rb') as f: raw = f.read()
    children, highest = parse_xbel(raw)
    return raw, hashlib.sha256(raw).hexdigest(), children, highest

BACKUP_INDEX = os.path.join(BACKUP_DIR, 'index.json')
def load_backup_index():
    try:
        with open(BACKUP_INDEX, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}
def save_backup_index(d):
    try:
        tmp = BACKUP_INDEX + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, BACKUP_INDEX)
    except OSError:
        pass
def backup_stamp_at(name):
    m = re.match(r'bookmarks-(\d{8})-(\d{6})', name)
    if not m: return 0
    try:
        return int(time.mktime(time.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S')))
    except Exception:
        return 0
def prune_backups():
    # 分层保留：近7天全留（最多最近50份）；7-30天每日最新一份；
    # 30-90天每周最新一份；90天以上删除。列表因此不会越积越乱。
    try: names = sorted(n for n in os.listdir(BACKUP_DIR)
                        if n.startswith('bookmarks-') and n.endswith('.xbel'))
    except OSError:
        return
    now = time.time(); keep = set(); seen_day = set(); seen_week = set()
    recent = [n for n in names if now - backup_stamp_at(n) <= 7 * 86400]
    keep.update(recent[-50:])
    for n in reversed(names):
        at = backup_stamp_at(n); age = now - at
        if age <= 7 * 86400:
            continue
        if age <= 30 * 86400:
            day = time.strftime('%Y%m%d', time.localtime(at))
            if day not in seen_day:
                seen_day.add(day); keep.add(n)
        elif age <= 90 * 86400:
            wk = time.strftime('%G-%V', time.localtime(at))
            if wk not in seen_week:
                seen_week.add(wk); keep.add(n)
    idx = load_backup_index(); changed = False
    for n in names:
        if n not in keep:
            try: os.remove(os.path.join(BACKUP_DIR, n))
            except OSError: pass
            if idx.pop(n, None) is not None: changed = True
    if changed: save_backup_index(idx)
def make_backup(raw, reason):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S') + f'-{int(time.time()*1000)%1000:03d}'
    name = f'bookmarks-{stamp}.xbel'
    with open(os.path.join(BACKUP_DIR, name), 'wb') as f: f.write(raw)
    try: count = count_xbel_bookmarks(raw)
    except Exception: count = None
    idx = load_backup_index()
    idx[name] = {'reason': reason, 'at': int(time.time()), 'count': count}
    save_backup_index(idx)
    prune_backups()
    return name
def count_xbel_bookmarks(raw):
    children, _ = parse_xbel(raw)
    def cnt(nodes):
        return sum(1 if n['type'] == 'bookmark' else cnt(n['children']) for n in nodes)
    return cnt(children)
def write_state(children, highest, old_raw, reason='自动备份', undo=True):
    make_backup(old_raw, reason)
    if undo:
        try:
            with open(UNDO_FILE, 'wb') as f: f.write(old_raw)
        except OSError:
            pass
    data = render_xbel(children, highest)
    ET.fromstring(data)  # 写前校验可解析
    tmp = DATA_FILE + '.tmp'
    with open(tmp, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, DATA_FILE)
    return hashlib.sha256(data).hexdigest()

def load_statuses():
    try:
        with open(STATUS_FILE, encoding='utf-8') as f: rows = json.load(f)
        return {r['url']: r.get('merged', 'unknown') for r in rows if r.get('url')}
    except Exception:
        return {}

def load_meta():
    try:
        with open(META_FILE, encoding='utf-8') as f: m = json.load(f)
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}

META_SAVE_LOCK = threading.Lock()
def save_meta(m):
    # 一键全开会连发多条打开记录：串行写 + 每线程独立 tmp，避免互相覆盖/写坏 meta
    with META_SAVE_LOCK:
        try:
            tmp = f"{META_FILE}.{threading.get_ident()}.tmp"
            with open(tmp, 'w', encoding='utf-8') as f: json.dump(m, f, ensure_ascii=False)
            os.replace(tmp, META_FILE)
        except OSError:
            pass



__all__ = ['parse_xbel', 'render_xbel', 'ensure_data_file', 'read_state', 'BACKUP_INDEX', 'load_backup_index', 'save_backup_index', 'backup_stamp_at', 'prune_backups', 'make_backup', 'count_xbel_bookmarks', 'write_state', 'load_statuses', 'load_meta', 'META_SAVE_LOCK', 'save_meta']
