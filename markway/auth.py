import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *
from . import config

# ---------- HTTP ----------
def make_cookie(trusted=False, scene_id=None):
    if scene_id:
        exp = str(int(time.time()) + SESSION_SHORT)
        payload = f'r.{exp}.{config.SESSION_VERSION}.{scene_id}'
    else:
        kind = 't' if trusted else 's'
        exp = str(int(time.time()) + (SESSION_TRUSTED if trusted else SESSION_SHORT))
        payload = f'{kind}.{exp}.{config.SESSION_VERSION}'
    sig = hmac.new(config.SECRET, payload.encode(), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'

def parse_cookie(value):
    """新格式 kind.exp.ver.sig；旧版 30 天会话（exp.ver.sig）一律失效，需重新登录。"""
    try:
        parts = value.split('.')
        if len(parts) == 5 and parts[0] == 'r':
            kind, exp, ver, scene_id, sig = parts
            if int(exp) < time.time() or int(ver) != config.SESSION_VERSION: return None
            payload = f'r.{exp}.{ver}.{scene_id}'
            if not hmac.compare_digest(sig, hmac.new(config.SECRET, payload.encode(), hashlib.sha256).hexdigest()):
                return None
            return {'trusted': False, 'exp': int(exp), 'scene_id': scene_id, 'readonly': True}
        kind, exp, ver, sig = value.split('.', 3)
        if kind not in ('s', 't'): return None
        if int(exp) < time.time() or int(ver) != config.SESSION_VERSION: return None
        payload = f'{kind}.{exp}.{ver}'
        if not hmac.compare_digest(sig, hmac.new(config.SECRET, payload.encode(), hashlib.sha256).hexdigest()):
            return None
        return {'trusted': kind == 't', 'exp': int(exp), 'scene_id': None, 'readonly': False}
    except Exception:
        return None

def valid_cookie(value):
    return parse_cookie(value) is not None

def session_cookie_header(trusted=False, scene_id=None):
    base = f'bm_session={make_cookie(trusted, scene_id)}; Path=/; HttpOnly; Secure; SameSite=Lax'
    # 信任设备：持久 cookie 30 天；默认/场景只读：session cookie（关浏览器失效）+ 服务端 30 分钟过期
    return base + (f'; Max-Age={SESSION_TRUSTED}' if trusted and not scene_id else '')


def make_ext_token():
    exp = str(int(time.time()) + 30 * 86400)
    payload = f'ext.{exp}.{config.SESSION_VERSION}'
    sig = hmac.new(config.SECRET, payload.encode(), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'

def valid_ext_token(value):
    try:
        kind, exp, ver, sig = value.split('.', 3)
        if kind != 'ext' or int(exp) < time.time() or int(ver) != config.SESSION_VERSION: return False
        payload = f'ext.{exp}.{ver}'
        return hmac.compare_digest(sig, hmac.new(config.SECRET, payload.encode(), hashlib.sha256).hexdigest())
    except Exception:
        return False



__all__ = ['make_cookie', 'parse_cookie', 'valid_cookie', 'session_cookie_header', 'make_ext_token', 'valid_ext_token']
