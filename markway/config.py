import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote

DATA_FILE = os.environ.get('BM_DATA_FILE', '/data/bookmarks.xbel')
STATUS_FILE = os.environ.get('BM_STATUS_FILE', '/app/link_status.json')
META_FILE = os.environ.get('BM_META_FILE', os.path.join(os.path.dirname(DATA_FILE), 'meta.json'))
UNDO_FILE = os.environ.get('BM_UNDO_FILE', os.path.join(os.path.dirname(DATA_FILE), '.undo.xbel'))
TOKEN_FILE = os.environ.get('BM_TOKEN_FILE', '/run/secrets/check-token')
PRIVATE_FILE = os.environ.get('BM_PRIVATE_FILE', os.path.join(os.path.dirname(DATA_FILE), 'private.json'))
PRIVATE_PW_FILE = os.environ.get('BM_PRIVATE_PW_FILE', os.path.join(os.path.dirname(DATA_FILE), '.private-password-hash'))
SCENE_FILE = os.environ.get('BM_SCENE_FILE', os.path.join(os.path.dirname(DATA_FILE), 'scene_passwords.json'))
ACTIVITY_FILE = os.environ.get('BM_ACTIVITY_FILE', os.path.join(os.path.dirname(DATA_FILE), 'activity.json'))
BACKUP_DIR = os.environ.get('BM_BACKUP_DIR', os.path.join(os.path.dirname(DATA_FILE), 'backups'))
# 软件收藏页开关：默认开；不需要设 BM_SOFTWARE_ENABLED=0 关闭（入口隐藏、/software 与接口 404）
SOFTWARE_ENABLED = os.environ.get('BM_SOFTWARE_ENABLED', '1').strip().lower() not in ('0', 'false', 'off', 'no')
# 单一版本源：设置页「关于」与字标小字显示，发版时只改这里
VERSION = '1.1.0'
PORT = int(os.environ.get('PORT', '3401'))
EXTENSION_ZIP = os.environ.get('BM_EXTENSION_ZIP', '/app/xianshouzhe-extension.zip')
EXTENSION_CRX = os.environ.get('BM_EXTENSION_CRX', '/app/xianshouzhe-extension.crx')
LUNAR_FILE = os.environ.get('BM_LUNAR_FILE', '/app/lunar.js')
STARTER_FILE = os.environ.get('BM_STARTER_FILE', '/app/starter.json')
WEATHER_CACHE = {}
HOT_CACHE = {}
_CACHE_REFRESHING = set()
_CACHE_REFRESH_LOCK = threading.Lock()
SESSION_SHORT = 1800  # 默认会话 30 分钟（活动续期）
SESSION_TRUSTED = 30 * 86400  # 信任此设备 30 天
LOCK = threading.Lock()

PASSWORD_FILE = os.environ.get('BM_PASSWORD_FILE', '/run/secrets/manager-password')
SESSION_VERSION_FILE = os.environ.get('BM_SESSION_VERSION_FILE',
    os.path.join(os.path.dirname(DATA_FILE), '.session-version'))
PLACEHOLDER_PASSWORDS = {
    'changeme', 'change-me', 'change_me', 'password', '123456',
    '请改成强密码', '请修改密码', 'your-password', 'your_password',
}
def load_password():
    pw = os.environ.get('BM_PASSWORD')
    if not (pw or '').strip():
        # 环境变量为空时沿用密码文件方式，兼容已有部署。
        try:
            with open(PASSWORD_FILE, encoding='utf-8') as f:
                pw = f.read()
        except OSError:
            pw = ''
    pw = pw.strip()
    if not pw or pw.lower() in PLACEHOLDER_PASSWORDS:
        raise SystemExit('管理密码未设置或仍是占位值：请在 .env 的 BM_PASSWORD（或 BM_PASSWORD_FILE）改成自己的强密码后重启。')
    return pw
def load_session_version():
    try:
        return int(open(SESSION_VERSION_FILE, encoding='utf-8').read().strip())
    except Exception:
        return 1
PASSWORD = load_password()
SESSION_VERSION = load_session_version()
def refresh_secret():
    global SECRET
    SECRET = hashlib.sha256(f'bm-session:{PASSWORD}:{SESSION_VERSION}'.encode()).digest()
refresh_secret()

# E2 青绿满幅图标（与插件一致，内嵌单文件；maskable 为安全区版）

__all__ = ['SECRET', 'DATA_FILE', 'STATUS_FILE', 'META_FILE', 'UNDO_FILE', 'TOKEN_FILE', 'PRIVATE_FILE', 'PRIVATE_PW_FILE', 'SCENE_FILE', 'ACTIVITY_FILE', 'BACKUP_DIR', 'SOFTWARE_ENABLED', 'VERSION', 'PORT', 'EXTENSION_ZIP', 'EXTENSION_CRX', 'LUNAR_FILE', 'STARTER_FILE', 'WEATHER_CACHE', 'HOT_CACHE', '_CACHE_REFRESHING', '_CACHE_REFRESH_LOCK', 'SESSION_SHORT', 'SESSION_TRUSTED', 'LOCK', 'PASSWORD_FILE', 'SESSION_VERSION_FILE', 'load_password', 'load_session_version', 'PASSWORD', 'SESSION_VERSION', 'refresh_secret']
