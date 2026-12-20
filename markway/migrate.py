import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from .store import *
from .private import *

def migrate_legacy_trash():
    try:
        with LOCK:
            raw, h, children, highest = read_state()
            moved = []
            removed = False
            for n in list(children):
                if n['type'] == 'folder' and n['title'] == '回收站':
                    def collect(nodes):
                        for x in nodes:
                            if x['type'] == 'bookmark': moved.append(x)
                            else: collect(x['children'])
                    collect(n['children'])
                    # 整夹移除：只清空会留下空「回收站」同步到浏览器书签栏，
                    # 违反零痕迹（回收站只在神秘星球内侧存）
                    children.remove(n); removed = True
            if removed:
                write_state(children, highest, raw, '回收站迁移前')
                d = load_private(); trash = d.setdefault('trash', [])
                for node in moved:
                    trash.append({'id': secrets.token_hex(6), 'title': node['title'],
                                  'url': node['url'], 'orig_path': [],
                                  'deleted_at': int(time.time())})
                save_private(d)
                print(f'migrated {len(moved)} legacy trash bookmarks to private sidecar', flush=True)
    except Exception as e:
        print('legacy trash migration skipped:', e, flush=True)

def migrate_dup_copies():
    # 结构调整：失效待恢复/重复 -> 顶层「重复副本」，与失效待恢复并列（冷宫区）
    try:
        with LOCK:
            raw, h, children, highest = read_state()
            dead = next((n for n in children if n['type'] == 'folder' and n['title'] == '失效待恢复'), None)
            if not dead: return
            sub = next((n for n in dead['children'] if n['type'] == 'folder' and n['title'] == '重复'), None)
            if not sub: return
            dead['children'].remove(sub)
            top = next((n for n in children if n['type'] == 'folder' and n['title'] == '重复副本'), None)
            if top:
                top['children'].extend(sub['children'])
            else:
                sub['title'] = '重复副本'
                children.insert(children.index(dead) + 1, sub)
            write_state(children, highest, raw, '重复副本迁移前')
            print('migrated 失效待恢复/重复 -> 重复副本', flush=True)
    except Exception as e:
        print('dup copies migration skipped:', e, flush=True)

__all__ = ['migrate_legacy_trash', 'migrate_dup_copies']
