import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from . import config

# ---------- 隐私书签（独立文件，不进 XBEL、不参与 Floccus 同步）----------
def load_private():
    try:
        with open(PRIVATE_FILE, encoding='utf-8') as f: d = json.load(f)
        if not isinstance(d, dict): d = {}
    except Exception:
        d = {}
    for k in ('items', 'trash', 'folders'):
        if not isinstance(d.get(k), list): d[k] = []
    return d

def save_private(d):
    tmp = PRIVATE_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
    os.chmod(tmp, 0o600); os.replace(tmp, PRIVATE_FILE)

def private_pw_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 200000).hex()

# ---------- 场景密码（只读登录，关联一个文件夹） ----------
def load_scenes():
    try:
        with open(SCENE_FILE, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []
def save_scenes(rows):
    tmp = SCENE_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(rows, f, ensure_ascii=False)
    os.replace(tmp, SCENE_FILE)
    try: os.chmod(SCENE_FILE, 0o600)
    except OSError: pass
def scene_folder_ids(e):
    ids = e.get('folder_ids') if isinstance(e.get('folder_ids'), list) else []
    ids = [str(x) for x in ids if str(x)]
    if not ids and e.get('folder_id'): ids = [str(e.get('folder_id'))]
    return list(dict.fromkeys(ids))
def scene_folder_titles(e):
    ts = e.get('folder_titles') if isinstance(e.get('folder_titles'), list) else []
    ts = [str(x) for x in ts if str(x)]
    if not ts and e.get('folder_title'): ts = [str(e.get('folder_title'))]
    return ts
def scene_public(e):
    ids, ts = scene_folder_ids(e), scene_folder_titles(e)
    return {'id': e.get('id'), 'name': e.get('name'),
            'folder_id': ids[0] if ids else None, 'folder_ids': ids,
            'folder_title': '、'.join(ts), 'folder_titles': ts,
            'created': e.get('created')}
def scene_nodes(children, e):
    nodes = []
    for fid in scene_folder_ids(e):
        n = find_folder_node(children, fid)
        if n and n not in nodes: nodes.append(n)
    # 父文件夹已选时去掉其子文件夹，避免只读树里重复出现
    def contains(a, b):
        return any(str(x.get('id')) == str(b.get('id')) for x in [a] ) or \
            any(contains(c, b) for c in (a.get('children') or []) if c.get('type') == 'folder')
    return [n for n in nodes if not any(m is not n and contains(m, n) for m in nodes)]
def find_folder_node(nodes, fid):
    for n in nodes or []:
        if n.get('type') == 'folder':
            if str(n.get('id')) == str(fid): return n
            got = find_folder_node(n.get('children') or [], fid)
            if got: return got
    return None
def subtree_urls(node):
    urls = []
    def walk(n):
        if n.get('type') == 'bookmark': urls.append(n.get('url') or '')
        else:
            for c in n.get('children') or []: walk(c)
    if node: walk(node)
    return urls
def subtree_folder_ids(node):
    ids = []
    def walk(n):
        if n.get('type') == 'folder':
            ids.append(str(n.get('id')))
            for c in n.get('children') or []: walk(c)
    if node: walk(node)
    return ids

def private_configured():
    return os.path.exists(PRIVATE_PW_FILE)

def private_cookie():
    exp = str(int(time.time()) + 600)
    sig = hmac.new(config.SECRET, ('private:' + exp).encode(), hashlib.sha256).hexdigest()
    return f'{exp}.{sig}'


# ---------- 使用记录 ----------
def ua_brief(ua):
    ua = ua or ''
    if 'iPhone' in ua: dev = 'iPhone'
    elif 'iPad' in ua: dev = 'iPad'
    elif 'Android' in ua: dev = 'Android'
    elif 'Windows' in ua: dev = 'Windows'
    elif 'Macintosh' in ua: dev = 'Mac'
    elif 'Linux' in ua: dev = 'Linux'
    else: dev = '未知设备'
    if 'Quark' in ua: br = '夸克'
    elif 'Edg/' in ua: br = 'Edge'
    elif 'Firefox' in ua: br = 'Firefox'
    elif 'Chrome' in ua or 'Chromium' in ua: br = 'Chrome/百分'
    elif 'Safari' in ua: br = 'Safari'
    else: br = '浏览器'
    return f'{dev}·{br}'

def log_activity(handler, kind, desc, private=False):
    try:
        ip = (handler.headers.get('X-Forwarded-For') or '').split(',')[0].strip() \
            or handler.client_address[0]
        try:
            with open(ACTIVITY_FILE, encoding='utf-8') as f: rows = json.load(f)
            if not isinstance(rows, list): rows = []
        except Exception:
            rows = []
        rows.append({'at': int(time.time()), 'kind': kind, 'desc': str(desc)[:200],
                     'ip': ip, 'device': ua_brief(handler.headers.get('User-Agent')),
                     'private': bool(private)})
        rows = rows[-1000:]
        tmp = ACTIVITY_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(rows, f, ensure_ascii=False)
        os.replace(tmp, ACTIVITY_FILE)
    except Exception:
        pass



__all__ = ['load_private', 'save_private', 'private_pw_hash', 'load_scenes', 'save_scenes', 'scene_folder_ids', 'scene_folder_titles', 'scene_public', 'scene_nodes', 'find_folder_node', 'subtree_urls', 'subtree_folder_ids', 'private_configured', 'private_cookie', 'ua_brief', 'log_activity']
