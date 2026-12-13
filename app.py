#!/usr/bin/env python3
"""书途同归 Markway：轻量书签管理网页：直接读写 Floccus 的 bookmarks.xbel。仅用 Python 标准库。"""
import base64, hashlib, hmac, html, json, os, re, secrets, sys, threading, time
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, quote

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
PORT = int(os.environ.get('PORT', '3401'))
APP_VERSION = '1.0.0'
EXTENSION_ZIP = os.environ.get('BM_EXTENSION_ZIP', '/app/xianshouzhe-extension.zip')
EXTENSION_CRX = os.environ.get('BM_EXTENSION_CRX', '/app/xianshouzhe-extension.crx')
LUNAR_FILE = os.environ.get('BM_LUNAR_FILE', '/app/lunar.js')
WEATHER_CACHE = {}
HOT_CACHE = {}
SESSION_SHORT = 1800  # 默认会话 30 分钟（活动续期）
SESSION_TRUSTED = 30 * 86400  # 信任此设备 30 天
LOCK = threading.Lock()

PASSWORD_FILE = os.environ.get('BM_PASSWORD_FILE', '/run/secrets/manager-password')
SESSION_VERSION_FILE = os.environ.get('BM_SESSION_VERSION_FILE',
    os.path.join(os.path.dirname(DATA_FILE), '.session-version'))
def load_password():
    pw = os.environ.get('BM_PASSWORD')
    if pw:
        return pw.strip()
    with open(PASSWORD_FILE, encoding='utf-8') as f:
        return f.read().strip()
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


# ---- 开源版首次使用：演示书签三选 ----
STARTER_FILE=os.environ.get('BM_STARTER_FILE',os.path.join(os.path.dirname(os.path.abspath(__file__)),'starter.json'))
FIRST_FLAG=os.path.join(os.path.dirname(DATA_FILE),'.first-run-done')
def starter_tree(mode):
    try: cats=json.load(open(STARTER_FILE,encoding='utf-8'))
    except Exception: cats={}
    nid=[0]
    def nxt(): nid[0]+=1; return str(nid[0])
    children=[{'id':nxt(),'type':'folder','title':'📥 先收着','children':[]}]
    if mode!='clear':
        for cat,items in cats.items():
            f={'id':nxt(),'type':'folder','title':cat,'children':[]}
            if mode=='keep':
                for t,u in items: f['children'].append({'id':nxt(),'type':'bookmark','title':t,'url':u})
            children.append(f)
    return children,nid[0]

# ---------- XBEL 读写 ----------
def parse_xbel(raw: bytes):
    text = raw.decode('utf-8')
    m = re.search(r'highestId\s*:(\d+):', text)
    highest = int(m.group(1)) if m else 0
    root = ET.fromstring(raw)
    def conv(elem):
        node = {'id': elem.get('id'), 'title': elem.findtext('title') or ''}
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
    def emit(n, indent):
        pad = '  ' * indent
        if n['type'] == 'bookmark':
            lines.append(f'{pad}<bookmark href="{esc(n["url"])}" id="{n["id"]}">')
            lines.append(f'{pad}  <title>{esc(n["title"])}</title>')
            lines.append(f'{pad}</bookmark>')
        else:
            lines.append(f'{pad}<folder id="{n["id"]}">')
            lines.append(f'{pad}  <title>{esc(n["title"])}</title>')
            for c in n['children']: emit(c, indent + 1)
            lines.append(f'{pad}</folder>')
    for c in children: emit(c, 0)
    lines.append('</xbel>')
    return ('\n'.join(lines) + '\n').encode('utf-8')

def read_state():
    if not os.path.exists(DATA_FILE):
        os.makedirs(os.path.dirname(DATA_FILE) or '.', exist_ok=True)
        ch,hi=starter_tree('keep')
        with open(DATA_FILE,'wb') as f: f.write(render_xbel(ch,hi))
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
def write_state(children, highest, old_raw, reason='自动备份'):
    make_backup(old_raw, reason)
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


# ---------- 邮箱：通用 SMTP + 周备份/周汇报 + 异常报警 ----------
import smtplib, ssl as _ssl, datetime as _dt
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
TZ_SH = _dt.timezone(_dt.timedelta(hours=8), 'Asia/Shanghai')
def now_sh(): return _dt.datetime.now(TZ_SH)
SMTP_FILE = os.environ.get('BM_SMTP_FILE', os.path.join(os.path.dirname(DATA_FILE), '.smtp.json'))
WEEKLY_FILE = os.environ.get('BM_WEEKLY_FILE', os.path.join(os.path.dirname(DATA_FILE), '.weekly-state.json'))
def load_smtp():
    try:
        with open(SMTP_FILE, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}
def save_smtp(d):
    tmp = SMTP_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
    os.chmod(tmp, 0o600); os.replace(tmp, SMTP_FILE)
    try: os.chmod(SMTP_FILE, 0o600)
    except OSError: pass
def smtp_public():
    d = load_smtp()
    return {'host': d.get('host',''), 'port': d.get('port',465), 'user': d.get('user',''),
            'to': d.get('to',''), 'ssl': bool(d.get('ssl', True)), 'has_password': bool(d.get('password')),
            'enabled': bool(d.get('enabled', True)),
            'configured': bool(d.get('host') and d.get('user') and d.get('password') and d.get('to')),
            'last_test_at': d.get('last_test_at',''), 'last_test_ok': d.get('last_test_ok'),
            'last_test_error': str(d.get('last_test_error',''))[:120],
            'last_mail_at': d.get('last_mail_at',''), 'last_mail_error': str(d.get('last_mail_error',''))[:200]}
def record_smtp_test(ok, error=''):
    d = load_smtp()
    d['last_test_at'] = now_sh().isoformat(timespec='seconds')
    d['last_test_ok'] = bool(ok); d['last_test_error'] = str(error)[:200]
    save_smtp(d)
def _mail_html(title, subtitle, inner):
    e = html.escape
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f3f5f7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;color:#1f2937">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f5f7;padding:24px 12px"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;overflow:hidden">
<tr><td style="padding:22px 26px 6px"><div style="font-size:20px;font-weight:700;line-height:1.35">{e(title)}</div>
<div style="font-size:13px;color:#6b7280;margin-top:4px">{e(subtitle)}</div></td></tr>
<tr><td style="padding:14px 26px 24px">{inner}</td></tr>
<tr><td style="padding:12px 26px;background:#f9fafb;border-top:1px solid #eef0f2;font-size:12px;color:#9ca3af">书途同归 Markway 自动发送 · example.com</td></tr>
</table></td></tr></table></body></html>"""
def _mail_section(title, rows, compact=False):
    if not rows: return ''
    m = '2px 0' if compact else '5px 0'; lh = '1.4' if compact else '1.55'
    lis = ''.join(f'<li style="margin:{m};line-height:{lh};word-break:break-all;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{r}</li>' if compact else f'<li style="margin:{m};line-height:{lh};word-break:break-all">{r}</li>' for r in rows)
    return f'<div style="margin-top:18px"><div style="font-size:14px;font-weight:700;margin-bottom:6px">{html.escape(title)}</div><ul style="margin:0;padding-left:18px;font-size:13.5px;color:#374151">{lis}</ul></div>'
def _send_mail_once(d, subject, body, attach, html_body):
    msg = EmailMessage()
    msg['Subject'] = subject; msg['From'] = d['user']; msg['To'] = d['to']
    msg['Date'] = format_datetime(now_sh()); msg['Message-ID'] = make_msgid(domain='example.com')
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype='html')
    if attach:
        name, blob = attach
        msg.add_attachment(blob, maintype='application', subtype='octet-stream', filename=name)
    port = int(d.get('port') or 465)
    if d.get('ssl', True):
        with smtplib.SMTP_SSL(d['host'], port, context=_ssl.create_default_context(), timeout=60) as s:
            s.login(d['user'], d['password']); s.send_message(msg)
    else:
        with smtplib.SMTP(d['host'], port, timeout=60) as s:
            s.starttls(context=_ssl.create_default_context()); s.login(d['user'], d['password']); s.send_message(msg)
def send_mail(subject, body, attach=None, html_body=None):
    d = load_smtp()
    if not (d.get('host') and d.get('user') and d.get('password') and d.get('to')):
        raise ValueError('邮箱未配置完整')
    try:
        _send_mail_once(d, subject, body, attach, html_body)
    except Exception as e:
        print(f'[mail] 发送失败 subject={subject!r} html={bool(html_body)} attach={bool(attach)} '
              f'err={type(e).__name__}: {e}', file=sys.stderr, flush=True)
        if not html_body:
            _record_mail_error(e); raise
        # HTML 版被拒/超时时降级纯文本重试，保证备份邮件能送达
        try:
            _send_mail_once(d, subject, body, attach, None)
            print('[mail] 纯文本降级重试成功', file=sys.stderr, flush=True)
        except Exception as e2:
            print(f'[mail] 纯文本重试也失败 err={type(e2).__name__}: {e2}', file=sys.stderr, flush=True)
            _record_mail_error(e2); raise
    _record_mail_error('')
def _record_mail_error(e):
    try:
        d = load_smtp(); d['last_mail_at'] = now_sh().isoformat(timespec='seconds')
        d['last_mail_error'] = str(e)[:200]; save_smtp(d)
    except Exception:
        pass
def _all_bms(children, path=()):
    out = []
    for n in children:
        if n['type'] == 'bookmark': out.append((n, path))
        else: out += _all_bms(n.get('children', []), path + (n['title'],))
    return out
def load_weekly():
    try:
        with open(WEEKLY_FILE, encoding='utf-8') as f: return json.load(f)
    except Exception:
        return {}
def save_weekly(d):
    tmp = WEEKLY_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, WEEKLY_FILE)
def send_weekly(force=False):
    raw, h, children, _ = read_state()
    bms = _all_bms(children)
    urls = [b['url'] for b, _ in bms]
    st = load_weekly(); prev = set(st.get('urls') or [])
    cur = set(urls)
    added = [b for b, _ in bms if b['url'] not in prev] if prev else []
    deleted = sorted(prev - cur) if prev else []
    meta = load_meta(); opened = meta.get('opened') or {}
    since = time.time() - 7 * 86400; clicks = []
    for b, _ in bms:
        o = opened.get(b['url']); ev = o.get('events', []) if isinstance(o, dict) else []
        n = sum(1 for t in ev if t >= since)
        if n: clicks.append((n, b['title']))
    clicks.sort(reverse=True)
    inbox = sum(1 for b, path in bms if any('先收着' in x for x in path))
    today = now_sh().date()
    changed = st.get('hash') != h
    lines = [f"书签周汇报（周六到周五周期）{today.isoformat()}", '',
             f"总数 {len(urls)} 条；本周新增 {len(added)} 条，删除 {len(deleted)} 条。",
             f"「先收着」积压 {inbox} 条。", '']
    if added: lines += ['新增：'] + [f"- {b['title']} {b['url']}" for b in added[:30]] + ['']
    if deleted: lines += ['删除：'] + [f"- {u}" for u in deleted[:30]] + ['']
    if clicks: lines += ['本周点击较多：'] + [f"- {t}（{n} 次）" for n, t in clicks[:5]] + ['']
    if changed:
        lines.append('附件为本周书签备份（bookmarks.xbel），可用于恢复。')
        attach = (f"bookmarks-{today.isoformat()}.xbel", raw)
    else:
        lines.append('本周无变化，未附备份文件，沿用上周那份。')
        attach = None
    e = html.escape
    cards = ''.join(
        f'<td width="25%" style="padding:4px"><div style="background:#f3f6fb;border:1px solid #e3eaf4;border-radius:10px;padding:12px 6px;text-align:center">'
        f'<div style="font-size:22px;font-weight:700;color:#1d4ed8">{v}</div><div style="font-size:12px;color:#6b7280;margin-top:2px">{k}</div></div></td>'
        for k, v in [('书签总数', len(urls)), ('本周新增', len(added)), ('本周删除', len(deleted)), ('先收着积压', inbox)])
    inner = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cards}</tr></table>'
    inner += _mail_section('新增', [f'{e(b["title"])}<br><span style="color:#6b7280;font-size:12px">{e(b["url"])}</span>' for b in added[:30]])
    inner += _mail_section('删除', [e(u) for u in deleted[:30]])
    inner += _mail_section('本周点击较多（前 5）', [f'{e(t)} <span style="color:#6b7280">（{n} 次）</span>' for n, t in clicks[:5]], compact=True)
    note = '附件为本周书签备份（bookmarks.xbel），可用于恢复。' if changed else '本周无变化，未附备份文件，沿用上周那份。'
    inner += f'<div style="margin-top:18px;background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:11px 14px;font-size:13px;color:#92400e">📎 {e(note)}</div>'
    html_body = _mail_html('书签周汇报', f'周六到周五周期 · {today.isoformat()}', inner)
    send_mail(f"书签备份 {today.isoformat()}", '\n'.join(lines), attach, html_body)
    st.update({'hash': h, 'urls': urls, 'last_weekly': today.isoformat(), 'count': len(urls)})
    save_weekly(st)
    return {'added': len(added), 'deleted': len(deleted), 'changed': changed, 'total': len(urls)}
def _dup_groups(urls):
    from collections import Counter
    def norm(u):
        u = re.sub(r'^https?://(www\.)?', '', u.strip().lower()); return u.rstrip('/')
    return sum(1 for _, c in Counter(norm(u) for u in urls).items() if c > 1)
def anomaly_check():
    raw, h, children, _ = read_state()
    urls = [b['url'] for b, _ in _all_bms(children)]
    st = load_weekly(); base = st.get('anom_count'); base_dup = st.get('anom_dup')
    dup = _dup_groups(urls)
    if base is None:
        st.update({'anom_count': len(urls), 'anom_dup': dup}); save_weekly(st); return
    alerts = []
    if len(urls) - base >= 20: alerts.append(f"书签数量暴增：{base} → {len(urls)}（+{len(urls)-base}）")
    if dup - (base_dup or 0) >= 5: alerts.append(f"新重复组暴增：{base_dup or 0} → {dup} 组")
    if alerts:
        try:
            plain = '\n'.join(alerts) + '\n\n可能是某台浏览器的自带书签同步开着，请检查（只关「书签」一项）。正常小增减不会发此邮件。'
            inner = ''.join(f'<div style="background:#fef2f2;border:1px solid #fecaca;border-radius:10px;padding:12px 14px;margin:8px 0;font-size:14px;color:#991b1b">{html.escape(a)}</div>' for a in alerts)
            inner += '<div style="font-size:13.5px;line-height:1.7;color:#374151;margin-top:12px">可能是某台浏览器的自带书签同步开着，请检查（只关「书签」一项）。正常小增减不会发此邮件。</div>'
            send_mail('⚠️ 书签异常报警', plain, html_body=_mail_html('⚠️ 书签异常报警', '数量或重复出现异常暴增', inner))
        except Exception:
            return
    st.update({'anom_count': len(urls), 'anom_dup': dup}); save_weekly(st)
def mail_scheduler():
    while True:
        try:
            d = load_smtp()
            if d.get('enabled', True) and d.get('host'):
                now = now_sh()
                st = load_weekly()
                if now.weekday() == 4 and now.hour >= 20 and st.get('last_weekly') != now.date().isoformat():
                    send_weekly()
                anomaly_check()
        except Exception as e:
            print(f'[mail] 调度失败 err={type(e).__name__}: {e}', file=sys.stderr, flush=True)
        time.sleep(1800)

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

def load_token():
    t = os.environ.get('BM_CHECK_TOKEN')
    if t: return t.strip()
    try:
        with open(TOKEN_FILE, encoding='utf-8') as f: return f.read().strip()
    except OSError:
        return ''

def merge_status(old, new):
    # 双位置合并：任一正常=活着；一处404一处403按大概率失效，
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

HISTORY_FILE = os.environ.get('BM_HISTORY_FILE', os.path.join(os.path.dirname(DATA_FILE), 'check_history.json'))
CHECK_PROGRESS = {'running': False, 'done': 0, 'total': 0, 'last_finished': 0,
                  'scope': '全部链接', 'bad': 0, 'started': 0}
CHECK_START_LOCK = threading.Lock()
CHECK_COOLDOWN = 300  # 手动检查冷却秒数，防重复点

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
            'changes': [], 'interrupted': True,
            'note': f"⚠️ 这轮检测被中断（服务重启），只跑了 {st.get('done') or 0}/{st.get('total') or '?'} 条，未完成、状态未更新，请重新检测。"})
        CHECK_PROGRESS.update(running=False, done=st.get('done') or 0,
            total=st.get('total') or 0, scope=st.get('scope') or '全部链接',
            bad=0, started=st.get('started') or 0,
            last_finished=0, interrupted=True)  # 中断后可立即重检，不吃冷却
        save_check_state()
    elif st.get('last_finished'):
        CHECK_PROGRESS.update({k: st[k] for k in
            ('done', 'total', 'scope', 'bad', 'started', 'last_finished') if k in st})

def check_one_url(url):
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

# ---------- 树操作 ----------
def find_parent(children, nid, parent=None):
    for i, n in enumerate(children):
        if str(n['id']) == str(nid): return parent, children, i, n
        if n['type'] == 'folder':
            r = find_parent(n['children'], nid, n)
            if r: return r
    return None

def folder_children(children, fid):
    if fid in (None, '', 'root'): return children
    r = find_parent(children, fid)
    if not r or r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
    return r[3]['children']

def ensure_folder_path(children, path, new_id):
    nodes = children
    for title in path:
        found = next((n for n in nodes if n['type'] == 'folder' and n['title'] == title), None)
        if not found:
            found = {'id': new_id(), 'type': 'folder', 'title': title, 'children': []}
            nodes.append(found)
        nodes = found['children']
    return nodes

def path_of(children, nid, trail=()):
    for n in children:
        if str(n['id']) == str(nid): return trail
        if n['type'] == 'folder':
            r = path_of(n['children'], nid, trail + (n['title'],))
            if r is not None: return r
    return None

# ---------- 标题精简（通用规则，不写死站名） ----------
_FIXED_PREFIX = re.compile(r'^\s*[【\[]\s*(新提醒|新回复|新消息|提醒|公告|置顶|精华|推荐)\s*[】\]]\s*')
_DOMAIN_LIKE = re.compile(r'^(www\.)?[\w-]+(\.[\w-]+)*\.[a-z]{2,24}$', re.I)
_GENERIC_TAIL = {'官网', '官方网站', '网站首页', '首页', '论坛', '社区', '博客', '官方博客', '官方论坛', '官方社区', 'powered by discuz!', 'powered by discuz'}
def _host_of(url):
    try:
        return (urlparse(url).hostname or '').lower()
    except Exception:
        return ''
def _split_segs(t):
    return [s.strip() for s in re.split(r'\s+[-_]\s+|\s*\|\s*', t) if s.strip()]
def clean_title(title, url='', peer_titles=None):
    """去掉站点固定前后缀。peer_titles 为同域名其他书签标题，用于找共同前后缀。
    保守：拿不准不砍，砍完太短不砍。"""
    orig = re.sub(r'\s+', ' ', (title or '')).strip()
    if len(orig) < 4:
        return orig
    t = orig
    peers = [re.sub(r'\s+', ' ', p or '').strip() for p in (peer_titles or []) if p and p.strip() != orig]
    host = _host_of(url)
    # 固定前缀词，如【新提醒】
    t = _FIXED_PREFIX.sub('', t).strip()
    # 标题里出现的域名本身
    if host:
        for h in sorted({host, 'www.' + host.removeprefix('www.'), host.removeprefix('www.')},
                        key=len, reverse=True):
            e = re.escape(h)
            t = re.sub(r'\s*[-|_]\s*' + e + r'(?=\s*[-|_]|$)', '', t, flags=re.I)
            t = re.sub(e + r'\s*$', '', t, flags=re.I)
            t = re.sub(r'^' + e + r'\s*[-|_]\s*', '', t, flags=re.I)
        t = re.sub(r'\bwww\.\s*(?=[-|_]|$)', '', t, flags=re.I)
        t = re.sub(r'(\s*[-|_]\s*){2,}', ' - ', t).strip(' -|_')
    # 同域名共同后缀/前缀（覆盖率>=60%、至少3个样本、长度>=6、从分隔符处切）
    if len(peers) >= 3:
        best = ''
        for i, ch in enumerate(t):
            if ch in '-|_' and i >= 2:
                cand = t[i - 1:] if i and t[i - 1] == ' ' else t[i:]
                if len(cand) >= 6 and sum(1 for p in peers if p.endswith(cand.strip())) >= max(3, len(peers) * 0.6):
                    if len(cand) > len(best):
                        best = cand
        if best and len(t) - len(best) >= 2:
            t = t[:-len(best)].strip(' -|_')
        best = ''
        for i, ch in enumerate(t):
            if ch in '-|_' and 2 <= i <= len(t) - 3:
                cand = t[:i + 1]
                if len(cand) >= 6 and sum(1 for p in peers if p.startswith(cand.strip())) >= max(3, len(peers) * 0.6):
                    if len(cand) > len(best):
                        best = cand
        if best and len(t) - len(best) >= 2:
            t = t[len(best):].strip(' -|_')
    # 论坛板块段（『原创发布区』之类）及其后都是站点模板，整段截掉
    _segs = _split_segs(t)
    for _i, _seg in enumerate(_segs):
        if _i >= 1 and re.match(r'^[『【][^』】]*(区|论坛|社区|板块)[^』】]*[』】]$', _seg) \
                and len(_segs) - _i >= 2:
            _pos = t.find(_seg)
            _rest = t[:_pos].rstrip(' -|_').strip() if _pos > 0 else ' - '.join(_segs[:_i]).strip()
            if len(_rest) >= 2:
                t = _rest
            break
    # 按分隔符切尾段：域名段 / 同域名高频段 / 板块括号段 / 通用站名段
    peer_seg_sets = [set(_split_segs(p)) for p in peers]
    for _ in range(6):
        segs = _split_segs(t)
        if len(segs) < 2:
            break
        seg = segs[-1]
        drop = False
        if _DOMAIN_LIKE.match(seg) or (host and host.removeprefix('www.') in seg.lower()):
            drop = True
        elif seg.lower() in _GENERIC_TAIL:
            drop = True
        elif len(peers) >= 3 and re.match(r'^[『【].+[』】]$', seg):
            drop = True
        elif len(peers) >= 3 and sum(1 for s in peer_seg_sets if seg in s) >= max(3, len(peers) * 0.5):
            drop = True
        if not drop:
            break
        _idx = t.rfind(seg)
        rest = t[:_idx].rstrip(' -|_').strip() if _idx > 0 else ' - '.join(segs[:-1]).strip()
        if len(rest) < 2:
            break
        t = rest
    t = _FIXED_PREFIX.sub('', t).strip(' -|_')
    return t if len(t) >= 2 else orig
def flat_bookmarks(children, trail=()):
    out = []
    for n in children:
        if n['type'] == 'bookmark':
            out.append({**n, 'path': ' / '.join(trail)})
        elif n['type'] == 'folder':
            out.extend(flat_bookmarks(n['children'], trail + (n['title'],)))
    return out
def title_clean_preview(children):
    flat = flat_bookmarks(children)
    by_host = {}
    for b in flat:
        by_host.setdefault(_host_of(b['url']).removeprefix('www.'), []).append(b)
    items = []
    for b in flat:
        new = clean_title(b['title'], b['url'], peers_for(children, b['url'], b['id']))
        if new and new != b['title']:
            items.append({'id': b['id'], 'title': b['title'], 'new_title': new,
                          'url': b['url'], 'domain': _host_of(b['url']), 'path': b['path']})
    return items
def peers_for(children, url, exclude_id=None):
    # 收藏/同步新进/存量预览共用：同域名样本口径一致（排除自身）
    host = _host_of(url).removeprefix('www.')
    return [b['title'] for b in flat_bookmarks(children)
            if _host_of(b['url']).removeprefix('www.') == host
            and str(b['id']) != str(exclude_id)]

def apply_action(children, highest, action, p):
    def new_id():
        nonlocal highest; highest += 1; return str(highest)
    if action == 'add_bookmark':
        title, url = (p.get('title') or '').strip(), (p.get('url') or '').strip()
        if not url: raise ValueError('网址不能为空')
        if title and not p.get('keep_title'):
            title = clean_title(title, url, peers_for(children, url))
        folder_children(children, p.get('folder_id')).append(
            {'id': new_id(), 'type': 'bookmark', 'title': title or url, 'url': url})
    elif action == 'edit_bookmark':
        r = find_parent(children, p.get('id'))
        if not r or r[3]['type'] != 'bookmark': raise ValueError('书签不存在')
        if not (p.get('url') or '').strip(): raise ValueError('网址不能为空')
        r[3]['title'] = (p.get('title') or '').strip() or p['url'].strip()
        r[3]['url'] = p['url'].strip()
        if 'folder_id' in p:
            dest = folder_children(children, p.get('folder_id'))
            if dest is not r[1]:
                dest.append(r[1].pop(r[2]))
    elif action == 'delete_bookmarks':
        # 删除移入隐私区回收站（private.json 侧存，不进 XBEL、不同步浏览器）
        d = load_private(); trash = d.setdefault('trash', [])
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark':
                orig = list(path_of(children, nid) or ())
                node = r[1].pop(r[2])
                if '回收站' not in orig:
                    trash.append({'id': secrets.token_hex(6), 'title': node['title'],
                                  'url': node['url'], 'orig_path': orig,
                                  'deleted_at': int(time.time())})
        save_private(d)
    elif action == 'restore_bookmarks':
        dest = ensure_folder_path(children, ['📥 先收着'], new_id)
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark' and dest is not r[1]:
                dest.append(r[1].pop(r[2]))
    elif action == 'empty_trash':
        d = load_private(); d['trash'] = []; save_private(d)
        for n in children:
            if n['type'] == 'folder' and n['title'] == '回收站':
                n['children'].clear()
    elif action == 'move_to_path':
        path = [str(x) for x in p.get('path', []) if str(x).strip()]
        if not path: raise ValueError('目标路径为空')
        dest = ensure_folder_path(children, path, new_id)
        meta = load_meta(); dead_orig = meta.setdefault('dead_orig', {}); meta_dirty = False
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark' and dest is not r[1]:
                orig = list(path_of(children, nid) or ())
                node = r[1].pop(r[2]); dest.append(node)
                if path[0] == '失效待恢复' and orig and orig[0] != '失效待恢复':
                    dead_orig[node['url']] = orig; meta_dirty = True
                elif path[0] != '失效待恢复' and node['url'] in dead_orig:
                    del dead_orig[node['url']]; meta_dirty = True
        if meta_dirty: save_meta(meta)
    elif action == 'move_bookmarks':
        dest = folder_children(children, p.get('folder_id'))
        for nid in p.get('ids', []):
            r = find_parent(children, nid)
            if r and r[3]['type'] == 'bookmark' and dest is not r[1]:
                dest.append(r[1].pop(r[2]))
    elif action == 'reorder_bookmarks':
        # 同文件夹内按 ids 顺序重排书签，文件夹节点位置保持不变
        dest = folder_children(children, p.get('folder_id'))
        order = [str(i) for i in p.get('ids', [])]
        marks = {str(n['id']): n for n in dest if n['type'] == 'bookmark'}
        if set(order) != set(marks) or len(order) != len(marks):
            raise ValueError('排序数据与当前文件夹不一致，请刷新')
        it = iter(marks[i] for i in order)
        for idx, n in enumerate(dest):
            if n['type'] == 'bookmark':
                dest[idx] = next(it)
    elif action == 'add_folder':
        title = (p.get('title') or '').strip()
        if not title: raise ValueError('文件夹名不能为空')
        folder_children(children, p.get('parent_id')).append(
            {'id': new_id(), 'type': 'folder', 'title': title, 'children': []})
    elif action == 'rename_folder':
        r = find_parent(children, p.get('id'))
        if not r or r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
        if not (p.get('title') or '').strip(): raise ValueError('文件夹名不能为空')
        r[3]['title'] = p['title'].strip()
    elif action == 'delete_folder':
        r = find_parent(children, p.get('id'))
        if not r or r[3]['type'] != 'folder': raise ValueError('文件夹不存在')
        r[1].pop(r[2])
    else:
        raise ValueError('未知操作')
    return highest

def render_netscape(children):
    lines = ['<!DOCTYPE NETSCAPE-Bookmark-file-1>',
             '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
             '<TITLE>Bookmarks</TITLE>', '<H1>Bookmarks</H1>', '<DL><p>']
    def esc(s): return html.escape(s or '', quote=True)
    def emit(nodes, indent):
        pad = '    ' * indent
        for n in nodes:
            if n['type'] == 'bookmark':
                lines.append(f'{pad}<DT><A HREF="{esc(n["url"])}">{esc(n["title"])}</A>')
            else:
                lines.append(f'{pad}<DT><H3>{esc(n["title"])}</H3>')
                lines.append(f'{pad}<DL><p>')
                emit(n['children'], indent + 1)
                lines.append(f'{pad}</DL><p>')
    emit(children, 1)
    lines.append('</DL><p>')
    return '\n'.join(lines) + '\n'

def parse_netscape(text):
    # 解析浏览器导出 HTML：返回根节点 children（文件夹/书签，书签带 add_date）
    root = {'type': 'folder', 'title': '', 'children': []}
    stack = [root]; pending = None
    token_re = re.compile(
        r'<DT>\s*<H3[^>]*>(.*?)</H3>|<DT>\s*<A\s+([^>]*)>(.*?)</A>|<DL[^>]*>|</DL>',
        re.I | re.S)
    for m in token_re.finditer(text):
        tok = m.group(0)
        if m.group(1) is not None:
            pending = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip()
        elif m.group(3) is not None:
            attrs = m.group(2)
            href = re.search(r'HREF\s*=\s*"([^"]*)"', attrs, re.I)
            if not href: continue
            add = re.search(r'ADD_DATE\s*=\s*"(\d+)"', attrs, re.I)
            stack[-1]['children'].append({
                'type': 'bookmark',
                'title': html.unescape(re.sub(r'<[^>]+>', '', m.group(3))).strip(),
                'url': html.unescape(href.group(1)).strip(),
                'add_date': int(add.group(1)) if add else 0})
        elif tok.upper().startswith('</DL'):
            if len(stack) > 1: stack.pop()
        else:  # <DL>
            if pending is not None:
                node = {'type': 'folder', 'title': pending, 'children': []}
                stack[-1]['children'].append(node); stack.append(node); pending = None
    return root['children']

def _iso(ts):
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return None
    if ts <= 0: return None
    import datetime
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')

def _ts_of(v):
    if isinstance(v, (int, float)) and v > 0:
        return int(v / 1000) if v > 10_000_000_000 else int(v)
    if isinstance(v, str) and v.strip():
        t = v.strip()
        if t.isdigit(): return _ts_of(int(t))
        try:
            import datetime
            return int(datetime.datetime.fromisoformat(t.replace('Z', '+00:00')).timestamp())
        except Exception:
            return 0
    return 0

def build_json_export(children):
    """JSON 导出：文件夹层级 + 备注/星标/评分/打开次数/链接状态。
    只含普通书签树（XBEL + meta 侧车），不读取任何单独保管的数据。"""
    meta = load_meta(); statuses = load_statuses()
    notes = meta.get('notes') or {}; opened = meta.get('opened') or {}
    created = meta.get('created') or {}; added = meta.get('added') or {}
    count = 0
    def conv(nodes):
        nonlocal count
        out = []
        for n in nodes:
            if n['type'] == 'folder':
                out.append({'type': 'folder', 'title': n['title'],
                            'children': conv(n['children'])})
            else:
                count += 1
                url = n['url']; nt = notes.get(url) or {}
                op = opened.get(url)
                if isinstance(op, (int, float)):
                    op = {'count': 1, 'last': int(op)}
                if not isinstance(op, dict): op = {}
                ts = created.get(url) or added.get(url) or 0
                out.append({
                    'type': 'bookmark', 'title': n['title'], 'url': url,
                    'created_at': _iso(ts),
                    'note': nt.get('note') or '',
                    'starred': bool(nt.get('starred')),
                    'rating': max(0, min(5, int(nt.get('rating') or 0))),
                    'open_count': int(op.get('count') or 0),
                    'last_opened_at': _iso(op.get('last') or 0),
                    'status': statuses.get(url, 'unknown'),
                })
        return out
    tree = conv(children)
    return {'format': 'bookmarks-export', 'version': 1, 'app_version': APP_VERSION,
            'exported_at': _iso(time.time()), 'count': count,
            'note': '仅包含普通书签树，不包含其他单独保管的数据',
            'tree': tree}

def parse_json_import(text):
    """解析本工具导出的 JSON（也接受顶层数组），返回与 parse_netscape 相同的节点形状，
    书签额外带 note/starred/rating/open_count/last_opened。格式不对抛 ValueError。"""
    try:
        data = json.loads(text)
    except Exception:
        raise ValueError('没识别出书签，请确认是本工具导出的 JSON 文件')
    if isinstance(data, dict):
        nodes = data.get('tree')
        if nodes is None: nodes = data.get('bookmarks')
    else:
        nodes = data
    if not isinstance(nodes, list):
        raise ValueError('没识别出书签，请确认是本工具导出的 JSON 文件')
    def conv(items, depth=0):
        if depth > 20: raise ValueError('文件夹层级太深')
        out = []
        for n in items:
            if not isinstance(n, dict): continue
            title = str(n.get('title') or '').strip()
            if n.get('type') == 'folder' or isinstance(n.get('children'), list):
                out.append({'type': 'folder', 'title': title or '未命名文件夹',
                            'children': conv(n.get('children') or [], depth + 1)})
            else:
                url = str(n.get('url') or n.get('href') or '').strip()
                if not url: continue
                try: rating = max(0, min(5, int(n.get('rating') or 0)))
                except (TypeError, ValueError): rating = 0
                try: oc = max(0, int(n.get('open_count') or 0))
                except (TypeError, ValueError): oc = 0
                out.append({'type': 'bookmark', 'title': title or url, 'url': url,
                            'add_date': _ts_of(n.get('created_at') or n.get('created') or n.get('add_date')),
                            'note': str(n.get('note') or '')[:2000],
                            'starred': bool(n.get('starred')), 'rating': rating,
                            'open_count': oc,
                            'last_opened': _ts_of(n.get('last_opened_at') or n.get('last_opened'))})
        return out
    result = conv(nodes)
    def has_bm(ns):
        return any(n['type'] == 'bookmark' or has_bm(n.get('children') or []) for n in ns)
    if not has_bm(result):
        raise ValueError('JSON 里没有书签')
    return result

def process_status_report(source, results, scope_label=None, subset_urls=None):
    """合并某位置的检查结果，更新状态、未处理变化与检查历史。调用方需持有 LOCK。"""
    old = load_statuses()
    meta = load_meta()
    sources = meta.setdefault('sources', {})
    if not sources and old:
        sources['github'] = dict(old)
    mine = {}
    for r in results:
        u, st = r.get('url'), r.get('status') or r.get('merged')
        if u and st in ('ok', 'blocked', 'unreachable', 'likely_dead', 'dead'):
            mine[u] = st
    prev_mine = sources.get(source, {})
    if subset_urls is not None and prev_mine:
        prev_mine.update(mine); sources[source] = prev_mine  # 子集检测只更新子集，不清其余
    elif prev_mine and len(mine) < len(prev_mine) * 0.5:
        prev_mine.update(mine); sources[source] = prev_mine  # 部分回传只更新，不清掉其余
    else:
        sources[source] = mine
    # 来源新鲜度：旧来源（如未启用的 GitHub 美国）超过 14 天不再参与合并，
    # 否则它当年的 ok 会永远盖住新检测的失效/连不上（s.ip21.cn 绿点根源）。
    ts_map = meta.setdefault('sources_ts', {}); ts_map[source] = int(time.time())
    cur = {}
    for src_name, src_map in sources.items():
        if src_name != source and time.time() - (ts_map.get(src_name) or 0) > 14 * 86400:
            continue
        for u, st in src_map.items():
            cur[u] = merge_status(cur.get(u, 'unknown'), st)
    for u in (meta.get('status_override') or {}):
        cur[u] = 'ok'  # 手动标记正常覆盖自动检查
    save_statuses(cur)
    _, _, children, _ = read_state()
    in_dead, outside, titles = set(), set(), {}
    def classify(nodes, trail=()):
        for n in nodes:
            if n['type'] == 'bookmark':
                titles[n['url']] = n['title']
                if trail[:1] == ('失效待恢复',) and '重复' not in trail:
                    in_dead.add(n['url'])
                elif '回收站' not in trail and trail[:1] != ('重复副本',):
                    outside.add(n['url'])
            else:
                classify(n['children'], trail + (n['title'],))
    classify(children)
    if subset_urls is not None:
        _sub = set(subset_urls); outside &= _sub; in_dead &= _sub
    new_dead = sorted(u for u in outside
        if cur.get(u) in ('dead', 'likely_dead') and old.get(u) not in ('dead', 'likely_dead'))
    # 已恢复只认 ok：单位置 403 被拦截不得单独判定恢复，
    # 只记为待确认，避免删帖被误判恢复。
    recovered = sorted(u for u in in_dead
        if cur.get(u) == 'ok' and old.get(u) in ('dead', 'likely_dead'))
    recovered_pending = sorted(u for u in in_dead
        if cur.get(u) == 'blocked' and old.get(u) in ('dead', 'likely_dead'))
    pend = meta.get('pending_changes') or {}
    pend_dead = sorted({u for u in pend.get('new_dead', []) + new_dead
                        if u in outside and cur.get(u) in ('dead', 'likely_dead')})
    pend_rec = sorted({u for u in pend.get('recovered', []) + recovered
                       if u in in_dead and cur.get(u) == 'ok'})
    if pend_dead or pend_rec:
        meta['pending_changes'] = {'at': int(time.time()), 'source': source,
            'new_dead': pend_dead, 'recovered': pend_rec}
    else:
        meta.pop('pending_changes', None)
    meta['last_check'] = {'at': int(time.time()), 'source': source, 'scope': scope_label or '全部链接'}
    save_meta(meta)
    from collections import Counter
    _scope_urls = [u for u in titles if subset_urls is None or u in set(subset_urls)]
    counts = dict(Counter(cur.get(u, 'unknown') for u in _scope_urls))
    changes = [{'url': u, 'title': titles.get(u, ''), 'from': old.get(u, 'unknown'), 'to': cur[u]}
               for u in sorted(cur) if u in titles and u in set(_scope_urls) and old.get(u) != cur[u]]
    append_history({'at': int(time.time()), 'source': source, 'scope': scope_label or '全部链接',
        'total': len(_scope_urls),
        'counts': counts, 'new_dead': [{'url': u, 'title': titles.get(u, '')} for u in new_dead],
        'recovered': [{'url': u, 'title': titles.get(u, '')} for u in recovered],
        'recovered_pending': [{'url': u, 'title': titles.get(u, '')} for u in recovered_pending],
        'changes': changes})
    return {'count': len(cur), 'new_dead': len(new_dead), 'recovered': len(recovered),
            'recovered_pending': len(recovered_pending)}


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
    sig = hmac.new(SECRET, ('private:' + exp).encode(), hashlib.sha256).hexdigest()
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


# ---------- HTTP ----------
def make_cookie(trusted=False, scene_id=None):
    if scene_id:
        exp = str(int(time.time()) + SESSION_SHORT)
        payload = f'r.{exp}.{SESSION_VERSION}.{scene_id}'
    else:
        kind = 't' if trusted else 's'
        exp = str(int(time.time()) + (SESSION_TRUSTED if trusted else SESSION_SHORT))
        payload = f'{kind}.{exp}.{SESSION_VERSION}'
    sig = hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'

def parse_cookie(value):
    """新格式 kind.exp.ver.sig；旧版 30 天会话（exp.ver.sig）一律失效，需重新登录。"""
    try:
        parts = value.split('.')
        if len(parts) == 5 and parts[0] == 'r':
            kind, exp, ver, scene_id, sig = parts
            if int(exp) < time.time() or int(ver) != SESSION_VERSION: return None
            payload = f'r.{exp}.{ver}.{scene_id}'
            if not hmac.compare_digest(sig, hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()):
                return None
            return {'trusted': False, 'exp': int(exp), 'scene_id': scene_id, 'readonly': True}
        kind, exp, ver, sig = value.split('.', 3)
        if kind not in ('s', 't'): return None
        if int(exp) < time.time() or int(ver) != SESSION_VERSION: return None
        payload = f'{kind}.{exp}.{ver}'
        if not hmac.compare_digest(sig, hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()):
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
    payload = f'ext.{exp}.{SESSION_VERSION}'
    sig = hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'

def valid_ext_token(value):
    try:
        kind, exp, ver, sig = value.split('.', 3)
        if kind != 'ext' or int(exp) < time.time() or int(ver) != SESSION_VERSION: return False
        payload = f'ext.{exp}.{ver}'
        return hmac.compare_digest(sig, hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest())
    except Exception:
        return False


def _fetch_json(url, timeout=12, referer='https://www.nmc.cn/'):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36', 'Referer': referer})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))

def weather_payload(lat, lon, city, admin, district=''):
    """天气聚合：Open-Meteo 多模式预报(ECMWF等) + CAMS 空气质量 + 中央气象台官方预警；失败时中央气象台站点备用。"""
    key = (round(lat, 2), round(lon, 2), city, district)
    hit = WEATHER_CACHE.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    out = {'source': 'Open-Meteo 多模式预报 · 中央气象台预警', 'warnings': []}
    try:
        u = ('https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s'
             '&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m,surface_pressure'
             '&hourly=temperature_2m,weather_code,precipitation_probability,precipitation,wind_speed_10m'
             '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max,sunrise,sunset,uv_index_max'
             '&timezone=Asia%%2FShanghai&forecast_days=7' % (lat, lon))
        d = _fetch_json(u)
        out['current'] = d.get('current'); out['hourly'] = d.get('hourly'); out['daily'] = d.get('daily')
    except Exception:
        # 备用：中国气象局 weather.cma.cn 站点实况+7天（无逐时）
        try:
            ac = _fetch_json('https://weather.cma.cn/api/autocomplete?q=' + quote(city or '北京'))
            sid = ac['data'][0].split('|')[0]
            v = _fetch_json('https://weather.cma.cn/api/weather/view?stationid=' + sid)['data']
            now = v.get('now') or {}
            out['source'] = '中国气象局站点（备用源）'
            out['cma_now'] = now
            out['cma_daily'] = v.get('daily') or []
            out['current'] = {'temperature_2m': now.get('temperature'), 'apparent_temperature': now.get('feelst'),
                              'relative_humidity_2m': now.get('humidity'), 'weather_code': None,
                              'wind_speed_10m': None, 'wind_direction_10m': None, 'time': now.get('lastUpdate')}
        except Exception as e:
            out['error'] = '天气源暂不可用'
    try:
        a = _fetch_json('https://air-quality-api.open-meteo.com/v1/air-quality?latitude=%s&longitude=%s'
                        '&current=us_aqi,pm2_5,pm10&timezone=Asia%%2FShanghai' % (lat, lon))
        out['aqi'] = a.get('current')
    except Exception:
        pass
    # 中央气象台全国生效预警，按城市/省名匹配标题
    # 本市预警 + 省级气象台预警（避免同省其他城市误报）
    city_core = (city or '').rstrip('市')
    dist_core = (district or '').rstrip('区县市')
    if names_ok := bool(city_core or dist_core or admin):
        try:
            alarms = []
            for page in (1, 2):
                d = _fetch_json('https://www.nmc.cn/rest/findAlarm?pageNo=%d&pageSize=500' % page)
                lst = ((d.get('data') or {}).get('page') or {}).get('list') or []
                alarms += lst
                if len(lst) < 500:
                    break
            seen = set()
            for a in alarms:
                t = a.get('title') or ''
                if district:
                    # 精确到区县：只留本区县、市级台、省级台的预警，别县市的不刷屏
                    hit = ((dist_core and dist_core in t)
                           or (city_core and (city_core + '市气象台发布' in t or city_core + '气象台发布' in t))
                           or (admin and admin + '气象台发布' in t))
                else:
                    hit = ((city_core and city_core in t)
                           or (admin and admin + '气象台发布' in t))
                if hit and t not in seen:
                    seen.add(t)
                    out['warnings'].append({'title': t, 'time': a.get('issuetime'),
                                            'url': 'https://www.nmc.cn' + (a.get('url') or '')})
                if len(out['warnings']) >= 20:
                    break
        except Exception:
            pass
    WEATHER_CACHE[key] = (time.time(), out)
    return out

def hotlist_payload(source):
    """热榜服务端抓取+缓存10分钟：微博/知乎/百度/头条/IT之家，失败返回 error 不编造。
    部分站点对服务器请求不稳，按锦上添花原则不硬抓。"""
    hit = HOT_CACHE.get(source)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    items, label = [], {'weibo': '微博热搜', 'zhihu': '知乎热榜', 'baidu': '百度热搜',
                        'toutiao': '今日头条', 'ithome': 'IT之家'}.get(source, source)
    def _hot(v):
        try:
            n = float(v)
            return f'{n/10000:.1f}万' if n >= 10000 else str(int(n))
        except Exception:
            return str(v or '')
    try:
        if source == 'weibo':
            d = _fetch_json('https://weibo.com/ajax/side/hotSearch', timeout=10, referer='https://weibo.com/')
            for x in ((d.get('data') or {}).get('realtime') or [])[:30]:
                w = x.get('word') or x.get('note') or ''
                if w: items.append({'title': w, 'hot': x.get('num') or x.get('raw_hot') or '',
                                    'url': 'https://s.weibo.com/weibo?q=' + quote('#' + w + '#')})
        elif source == 'zhihu':
            d = _fetch_json('https://api.zhihu.com/topstory/hot-lists/total?limit=30', timeout=10, referer='https://www.zhihu.com/')
            for x in (d.get('data') or [])[:30]:
                t = (x.get('target') or {}); title = t.get('title') or ''
                if title: items.append({'title': title, 'hot': x.get('detail_text') or '',
                                        'url': 'https://www.zhihu.com/question/' + str(t.get('id') or '')})
        elif source == 'baidu':
            d = _fetch_json('https://top.baidu.com/api/board?platform=wise&tab=realtime', timeout=10, referer='https://top.baidu.com/')
            cards = ((d.get('data') or {}).get('cards') or [])
            def _flat(nodes):
                for x in nodes or []:
                    if isinstance(x, dict) and isinstance(x.get('content'), list):
                        yield from _flat(x['content'])
                    elif isinstance(x, dict):
                        yield x
            for c in cards:
                for x in list(_flat(c.get('content')))[:30]:
                    w = x.get('word') or x.get('query') or ''
                    if w: items.append({'title': w, 'hot': x.get('newHotName') or x.get('labelTagName') or '',
                                        'url': x.get('url') or ('https://www.baidu.com/s?wd=' + quote(w))})
        elif source == 'toutiao':
            d = _fetch_json('https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc',
                            timeout=10, referer='https://www.toutiao.com/')
            for x in (d.get('data') or [])[:30]:
                w = x.get('Title') or ''
                cid = x.get('ClusterIdStr') or x.get('ClusterId') or ''
                if w: items.append({'title': w, 'hot': _hot(x.get('HotValue')),
                                    'url': f'https://www.toutiao.com/trending/{cid}/' if cid else 'https://www.toutiao.com/'})
        elif source == 'ithome':
            req = urllib.request.Request('https://www.ithome.com/rss/', headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36',
                'Referer': 'https://www.ithome.com/'})
            with urllib.request.urlopen(req, timeout=10) as r:
                root = ET.fromstring(r.read())
            for it in root.iter('item'):
                w = (it.findtext('title') or '').strip()
                link = (it.findtext('link') or '').strip()
                pub = (it.findtext('pubDate') or '').strip()
                m = re.search(r'(\d{2}:\d{2})', pub)
                if w and link: items.append({'title': w, 'hot': m.group(1) if m else '', 'url': link})
                if len(items) >= 30: break
        else:
            return {'error': '未知热榜来源', 'items': []}
    except Exception as e:
        now=int(time.time()); out = {'source': label, 'items': [], 'error': f'{label}暂时抓不到，稍后再试', 'fetched_at': now, 'updated': now}
        HOT_CACHE[source] = (time.time() - 540, out)  # 失败只缓存1分钟
        return out
    now=int(time.time()); out = {'source': label, 'items': items[:30], 'fetched_at': now, 'updated': now}
    if not items: out['error'] = f'{label}暂时抓不到，稍后再试'
    HOT_CACHE[source] = (time.time(), out)
    return out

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
    def send_json(self, code, obj, extra=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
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
            return hmac.compare_digest(sig, hmac.new(SECRET, ('private:' + exp).encode(), hashlib.sha256).hexdigest())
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
        if self.scene_entry() and ((path.startswith('/api/') and path not in ('/api/data', '/api/meta', '/api/session-info', '/api/weather', '/api/ip-loc')) or path in ('/share', '/quick-add')):
            return self.send_json(403, {'error': '场景密码为只读登录，不能使用此功能'})
        if path == '/manifest.webmanifest':
            return self.send_body(200, json.dumps({
                'name': "书途同归 Markway", 'short_name': '书途同归', 'start_url': '/',
                'display': 'standalone', 'background_color': '#f3f5fa', 'theme_color': '#2563eb',
                'icons': [{'src': '/icon.svg', 'sizes': 'any', 'type': 'image/svg+xml', 'purpose': 'any'}],
                'share_target': {'action': '/share', 'method': 'GET',
                    'params': {'title': 'title', 'text': 'text', 'url': 'url'}}}, ensure_ascii=False),
                'application/manifest+json; charset=utf-8')
        if path == '/icon.svg':
            return self.send_body(200, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
                '<rect width="100" height="100" rx="20" fill="#2563eb"/>'
                '<path d="M32 18h36v64l-18-14-18 14z" fill="#fff"/></svg>', 'image/svg+xml')
        if path == '/sw.js':
            return self.send_body(200, "const C='bm-shell-v2';"
                "self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(['/icon.svg','/manifest.webmanifest'])));self.skipWaiting()});"
                "self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>clients.claim())));"
                "self.addEventListener('fetch',e=>{const u=new URL(e.request.url);"
                "if(u.pathname.startsWith('/api/')||u.pathname.startsWith('/dav/'))return;"
                "if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>caches.match('/icon.svg')));return}"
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
            return self.send_json(200, hotlist_payload(src if src in ('weibo','zhihu','baidu','toutiao','ithome') else 'baidu'))
        if path == '/api/weather':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            try:
                lat = float((qs.get('lat') or [''])[0]); lon = float((qs.get('lon') or [''])[0])
                assert -90 <= lat <= 90 and -180 <= lon <= 180
            except Exception:
                return self.send_json(400, {'error': '坐标无效'})
            city = (qs.get('city') or [''])[0][:30]; admin = (qs.get('admin') or [''])[0][:30]
            district = (qs.get('district') or [''])[0][:30]
            return self.send_json(200, weather_payload(lat, lon, city, admin, district))
        if path == '/api/urls':
            if not self.token_ok(): return self.send_json(401, {'error': 'token 无效'})
            _, _, children, _ = read_state()
            urls = []
            def collect(nodes):
                for n in nodes:
                    if n['type'] == 'bookmark': urls.append(n['url'])
                    else: collect(n['children'])
            collect(children)
            return self.send_json(200, {'urls': sorted(set(urls))})
        if path == '/api/ext/info':
            if not self.ext_authed(): return self.send_json(401, {'error': '未登录'})
            url = (qs.get('url') or [''])[0].strip()
            _, _, children, _ = read_state()
            folders, marks = [], []
            def walk(nodes, trail):
                for n in nodes:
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
            dup = next((m for m in marks if url and m['url'] == url), None)
            suggestion = None
            try:
                dom = (urlparse(url).hostname or '').removeprefix('www.')
                same = [m for m in marks if (urlparse(m['url']).hostname or '').removeprefix('www.') == dom] if dom else []
                if same:
                    from collections import Counter
                    top = Counter(m['folder'] for m in same).most_common(1)[0]
                    fid = next((m['folder_id'] for m in same if m['folder'] == top[0]), None)
                    suggestion = {'folder': top[0], 'folder_id': fid, 'count': len(same), 'domain': dom}
            except Exception:
                pass
            default_id = next((f['id'] for f in folders if '先收着' in f['title']), 'inbox')
            return self.send_json(200, {'folders': folders, 'default_folder_id': default_id,
                                        'duplicate': dup, 'suggestion': suggestion})
        if path == '/api/session-info':
            sess = self.session_info()
            if not sess: return self.send_json(401, {'error': '未登录'})
            entry = self.scene_entry()
            return self.send_json(200, {'version': APP_VERSION, 'trusted': sess['trusted'], 'expires_at': sess['exp'],
                                        'remaining': max(0, sess['exp'] - int(time.time())),
                                        'readonly': bool(entry),
                                        'scene': scene_public(entry) if entry else None})
        if path == '/api/smtp':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            return self.send_json(200, smtp_public())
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
            # 常用近7/30天（滚动窗口）：历史点击从使用记录补齐 events（仅响应内合并，不落盘）
            try:
                with open(ACTIVITY_FILE, encoding='utf-8') as f: rows = json.load(f)
                opened = meta.setdefault('opened', {})
                for r in rows if isinstance(rows, list) else []:
                    if r.get('kind') != 'open': continue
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
        if path == '/share':
            url = (qs.get('url') or [''])[0]
            text = (qs.get('text') or [''])[0]
            if not url:
                m = re.search(r'https?://\S+', text); url = m.group(0) if m else ''
            title = (qs.get('title') or [''])[0] or text
            if not url: return self.send_body(400, '分享内容里没有链接', 'text/plain; charset=utf-8')
            if not self.authed():
                pend = base64.urlsafe_b64encode(json.dumps({'url': url, 'title': title}).encode()).decode()
                return self.send_body(200, LOGIN_PAGE, 'text/html; charset=utf-8',
                    {'Set-Cookie': f'bm_pending={pend}; Max-Age=600; Path=/; HttpOnly; Secure; SameSite=Lax'})
            with LOCK:
                raw, h, children, highest = read_state()
                def _nid():
                    nonlocal highest; highest += 1; return str(highest)
                dest = ensure_folder_path(children, ['📥 先收着'], _nid)
                dest.append({'id': _nid(), 'type': 'bookmark',
                             'title': title or url, 'url': url})
                write_state(children, highest, raw, '新增前')
            meta = load_meta(); meta.setdefault('added', {})[url] = int(time.time()); save_meta(meta)
            return self.send_body(302, '', 'text/plain', {'Location': '/'})
        if path == '/quick-add':
            if not self.authed():
                return self.send_body(200, LOGIN_PAGE, 'text/html; charset=utf-8')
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
        if path == '/api/check-history':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            return self.send_json(200, {'history': load_history()[::-1], 'progress': CHECK_PROGRESS})
        if path == '/api/check-progress':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            return self.send_json(200, CHECK_PROGRESS)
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
            out = {'hash': h, 'tree': children, 'statuses': _st, 'scene': None}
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
        if path in ('/', '/index.html'):
            page = APP_PAGE if self.authed() else LOGIN_PAGE
            body = page.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers(); self.wfile.write(body)
            return
        self.send_json(404, {'error': 'not found'})
    def do_POST(self):
        global PASSWORD, SESSION_VERSION
        path = urlparse(self.path).path
        try: p = self.body_json()
        except Exception: return self.send_json(400, {'error': '请求格式错误'})
        if self.scene_entry() and path not in ('/api/login', '/api/logout'):
            return self.send_json(403, {'error': '场景密码为只读登录，不能修改'})
        if path == '/api/first-run':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            mode=str(p.get('mode','keep'))
            if mode not in ('keep','categories','clear'): return self.send_json(400,{'error':'mode无效'})
            with LOCK:
                raw,_,_,_=read_state(); ch,hi=starter_tree(mode)
                write_state(ch,hi,raw,'首次使用选择演示书签')
                open(FIRST_FLAG,'w').write(mode)
            return self.send_json(200,{'ok':True})
        if path == '/api/dismiss-changes':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta(); meta.pop('pending_changes', None); save_meta(meta)
            return self.send_json(200, {'ok': True})
        if path == '/api/smtp':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            d = load_smtp()
            for k in ('host','user','to'):
                if k in p: d[k] = str(p[k]).strip()[:200]
            if p.get('port'): d['port'] = max(1, min(65535, int(p['port'])))
            d['ssl'] = bool(p.get('ssl', True)); d['enabled'] = bool(p.get('enabled', True))
            if p.get('password'): d['password'] = str(p['password'])
            save_smtp(d)
            return self.send_json(200, {'ok': True, **smtp_public()})
        if path == '/api/smtp/test':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                inner = '<div style="background:#ecfdf5;border:1px solid #a7f3d0;border-radius:10px;padding:14px;font-size:14px;color:#065f46;line-height:1.7">✅ 收到这封邮件，说明邮箱配置可用。<br>每周五晚上将发送周备份与周汇报。</div>'
                send_mail('书途同归 Markway · 测试邮件', '这是一封测试邮件，收到说明邮箱配置可用。周五晚上将发送周备份与周汇报。', html_body=_mail_html('书途同归 Markway · 测试邮件', '邮箱配置测试', inner))
            except Exception as e:
                record_smtp_test(False, e)
                return self.send_json(400, {'error': '发送失败：' + str(e)[:200], **smtp_public()})
            record_smtp_test(True)
            return self.send_json(200, {'ok': True, **smtp_public()})
        if path == '/api/mail/weekly-now':
            if not self.admin_authed(): return self.send_json(401, {'error': '未登录或无权限'})
            try:
                out = send_weekly(force=True)
            except Exception as e:
                return self.send_json(400, {'error': '发送失败：' + str(e)[:200]})
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/status-report':
            if not self.token_ok(): return self.send_json(401, {'error': 'token 无效'})
            with LOCK:
                out = process_status_report(str(p.get('source', 'remote'))[:40], p.get('results', []))
            return self.send_json(200, {'ok': True, **out})
        if path == '/api/status-override':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            urls = p.get('urls') if isinstance(p.get('urls'), list) else [p.get('url', '')]
            urls = [str(u).strip() for u in urls if str(u).strip()][:1000]
            if not urls: return self.send_json(400, {'error': '缺少 url'})
            with LOCK:
                meta = load_meta(); ov = meta.setdefault('status_override', {})
                st = load_statuses()
                for url in urls:
                    if p.get('on'):
                        ov[url] = int(time.time()); st[url] = 'ok'
                    else:
                        ov.pop(url, None)
                save_meta(meta)
                if p.get('on'): save_statuses(st)
            return self.send_json(200, {'ok': True, 'override': bool(p.get('on')), 'count': len(urls)})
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
            return self.send_json(200, {'ok': True, 'removed': removed, 'left': len(h)})
        if path == '/api/check-now':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            scope = str(p.get('scope') or 'all')
            # 服务端按范围解析 URL 子集，不信任前端传 URL
            _, _, _children, _ = read_state()
            _urls = []
            if scope == 'folder':
                r = find_parent(_children, p.get('folder_id'))
                if not r or r[3]['type'] != 'folder':
                    return self.send_json(400, {'error': '文件夹不存在'})
                def _collect(nodes):
                    for n in nodes:
                        if n['type'] == 'bookmark': _urls.append(n['url'])
                        else: _collect(n['children'])
                _collect(r[3]['children'])
                scope_label = '分组：' + r[3]['title']
            elif scope == 'selected':
                _ids = {str(x) for x in (p.get('ids') or [])}
                def _collect2(nodes):
                    for n in nodes:
                        if n['type'] == 'bookmark':
                            if str(n['id']) in _ids: _urls.append(n['url'])
                        else: _collect2(n['children'])
                _collect2(_children)
                scope_label = f'选中 {len(set(_urls))} 条'
            else:
                scope = 'all'
                def _collect3(nodes):
                    for n in nodes:
                        if n['type'] == 'bookmark': _urls.append(n['url'])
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
                                      interrupted=False)
                save_check_state()
            def run_check():
                from concurrent.futures import ThreadPoolExecutor
                results = []
                _host_lock = threading.Lock(); _host_last = {}
                def one(u):
                    from urllib.parse import urlparse as _up2
                    h = _up2(u).hostname or ''
                    with _host_lock:
                        wait = _host_last.get(h, 0) + 0.4 - time.time()
                        _host_last[h] = time.time() + max(wait, 0)
                    if wait > 0:
                        time.sleep(wait)
                    st = check_one_url(u)
                    CHECK_PROGRESS['done'] += 1
                    if CHECK_PROGRESS['done'] % 10 == 0: save_check_state()
                    return {'url': u, 'status': st}
                try:
                    with ThreadPoolExecutor(max_workers=8) as ex:
                        results = list(ex.map(one, uniq))
                    with LOCK:
                        process_status_report('vps-manual', results,
                            scope_label=scope_label,
                            subset_urls=None if scope == 'all' else uniq)
                    CHECK_PROGRESS['bad'] = sum(1 for r in results if r['status'] != 'ok')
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
            if secrets.compare_digest(str(p.get('password', '')), PASSWORD):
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
            log_activity(self, 'modify', f'插件收藏 {title[:60]} {url}')
            if p.get('action') in ('move_bookmarks', 'add_bookmark', 'edit_bookmark', 'move_to_path'):
                threading.Thread(target=archive_backfill, daemon=True).start()
            return self.send_json(200, {'ok': True, 'hash': new_hash})
        if path == '/api/login':
            if secrets.compare_digest(str(p.get('password', '')), PASSWORD):
                trust = bool(p.get('trust'))
                log_activity(self, 'login', '登录成功（信任此设备 30 天）' if trust else '登录成功（默认 30 分钟）')
                cookie = session_cookie_header(trust)
                c = SimpleCookie(self.headers.get('Cookie', ''))
                if 'bm_pending' in c:
                    try:
                        pend = json.loads(base64.urlsafe_b64decode(c['bm_pending'].value))
                        loc = '/share?url=' + quote(pend.get('url', ''), safe='') + '&title=' + quote(pend.get('title', ''), safe='')
                        return self.send_json(200, {'ok': True, 'redirect': loc}, {'Set-Cookie': cookie})
                    except Exception:
                        pass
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
                    if secrets.compare_digest(pw, PASSWORD):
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
                {'Set-Cookie': 'bm_session=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax'})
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
                        'alt_url': str(p.get('alt_url', old.get('alt_url', ''))).strip()[:2000],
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
                        'alt_url': _note.get('alt_url', ''), 'folder_id': '',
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
                            'alt_url': _note.get('alt_url', ''), 'folder_id': fid,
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
                            'note': item.get('note', ''), 'alt_url': item.get('alt_url', ''),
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
                        'note': item.get('note', ''), 'alt_url': item.get('alt_url', ''),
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
            if 'alt_url' in p: cur['alt_url'] = str(p['alt_url']).strip()[:2000]
            if 'source_url' in p:
                su = str(p['source_url']).strip()[:2000]
                cur['source_url'] = su if (not su or re.match(r'^https?://', su)) else ''
            if 'source_follow' in p: cur['source_follow'] = bool(p['source_follow'])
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
                req = urllib.request.Request(url, headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36',
                    'Accept-Language': 'zh-CN,zh;q=0.9'})
                with urllib.request.urlopen(req, timeout=8) as r:
                    raw = r.read(262144); ctype = r.headers.get_content_charset() or 'utf-8'
                text = raw.decode(ctype, errors='replace')
                m = re.search(r'<title[^>]*>(.*?)</title>', text, re.I | re.S)
                title = html.unescape(re.sub(r'\s+', ' ', m.group(1))).strip() if m else ''
                if title:
                    try:
                        _, _, _children, _ = read_state()
                        title = clean_title(title, url, peers_for(_children, url))
                    except Exception:
                        title = clean_title(title, url)
                return self.send_json(200, {'title': title})
            except Exception as e:
                return self.send_json(502, {'error': f'抓取标题失败，可手动填写（{e}）'})

        if path == '/api/dup-ack':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            meta = load_meta()
            try: meta['dup_known'] = max(0, int(p.get('count', 0)))
            except (TypeError, ValueError): meta['dup_known'] = 0
            save_meta(meta)
            return self.send_json(200, {'ok': True, 'dup_known': meta['dup_known']})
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
            if not secrets.compare_digest(str(p.get('old', '')), PASSWORD):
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
            PASSWORD = new_pw; SESSION_VERSION += 1
            try:
                with open(SESSION_VERSION_FILE, 'w', encoding='utf-8') as f:
                    f.write(str(SESSION_VERSION))
            except OSError:
                pass
            refresh_secret()
            log_activity(self, 'login', '修改登录密码（其他设备会话已失效）')
            cookie = session_cookie_header(_was_trusted)
            return self.send_json(200, {'ok': True}, {'Set-Cookie': cookie})
        if path == '/api/logout-all':
            if not self.authed(): return self.send_json(401, {'error': '未登录'})
            SESSION_VERSION += 1
            try:
                with open(SESSION_VERSION_FILE, 'w', encoding='utf-8') as f:
                    f.write(str(SESSION_VERSION))
            except OSError:
                pass
            refresh_secret()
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
                            if any(n.get(k) for k in ('note', 'starred', 'rating', 'open_count')):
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
                        if n.get('note') or n.get('starred') or n.get('rating'):
                            cur = notes.get(u, {})
                            if n.get('note') and not cur.get('note'):
                                cur['note'] = n['note']
                            if n.get('starred'): cur['starred'] = True
                            if n.get('rating') and not cur.get('rating'):
                                cur['rating'] = n['rating']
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
            return self.send_json(200, {'ok': True, 'hash': new_hash})
        self.send_json(404, {'error': 'not found'})

LOGIN_PAGE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg"><title>书途同归 Markway</title>
<script>try{var _t=localStorage.bm_theme;if(_t==='graphite'){_t='mist';try{localStorage.bm_theme='mist'}catch(e){}}if(_t==='auto'){if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark'}else if(['dark','sepia','mist','forest','clay'].includes(_t))document.documentElement.dataset.theme=_t;
var _f=localStorage.bm_font;if(['small','large'].includes(_f))document.documentElement.dataset.font=_f}catch(e){}</script>
<style>
:root{color-scheme:light;--bg:#f4f6fb;--card:#fff;--text:#1f2937;--muted:#7b8699;--border:#e3e8f0;--accent:#2563eb}
[data-theme=dark]{color-scheme:dark;--bg:#141a24;--card:#1e2735;--text:#e6ecf5;--muted:#9aa8bc;--border:#2e3a4e;--accent:#4f8ff7}
[data-theme=sepia]{color-scheme:light;--bg:#f3ead9;--card:#fdf8ec;--text:#3d3225;--muted:#8a7a63;--border:#e2d5bd;--accent:#a16207}
[data-theme=mist]{color-scheme:light;--bg:#e8eef4;--card:#f7fafc;--text:#243447;--muted:#6b7d90;--border:#cfdce8;--accent:#4a7ca5}
[data-theme=forest]{color-scheme:dark;--bg:#14201a;--card:#1d2d24;--text:#e3efe6;--muted:#9db8a8;--border:#2e4638;--accent:#5cb88a}
[data-theme=clay]{color-scheme:light;--bg:#f4ebe4;--card:#fdf8f3;--text:#40302a;--muted:#8a7163;--border:#e4d2c4;--accent:#b45f3f}
body{font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;background:var(--bg);color:var(--text);display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}
.card{background:var(--card);padding:36px 32px;border-radius:16px;box-shadow:0 8px 30px rgba(0,0,0,.12);width:min(340px,88vw);text-align:center}
h1{font-size:22px;margin:0 0 6px}p{color:var(--muted);font-size:13px;margin:0 0 22px}
input{width:100%;box-sizing:border-box;padding:12px;border:1px solid var(--border);border-radius:10px;font-size:16px;background:var(--card);color:var(--text)}
button{width:100%;margin-top:14px;padding:12px;border:0;border-radius:10px;background:var(--accent);color:#fff;font-size:16px;cursor:pointer}
#err{color:#dc2626;font-size:13px;min-height:18px;margin-top:10px}
.trust{display:flex;align-items:center;gap:8px;justify-content:center;margin-top:14px;font-size:13px;color:var(--muted);cursor:pointer}
.trust input{width:auto;margin:0}</style></head><body>
<div class="card"><h1 id="apptitle" title="书途同归 Markway">🔖 书途同归</h1><p>输入密码进入书途同归<br><span style="font-size:12px">场景密码可只读查看关联文件夹</span></p>
<input id="pw" type="password" placeholder="密码" autofocus>
<label class="trust"><input id="trust" type="checkbox">信任此设备，30 天内免登录</label>
<p style="margin:8px 0 0;font-size:12px">不勾选则 30 分钟无操作后需重新登录，关浏览器即失效</p>
<button onclick="login()">登录</button><div id="err"></div><p style="margin:14px 0 0;font-size:11px;opacity:.75">v1.0.0</p></div>
<script>
async function login(){const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({password:document.getElementById('pw').value,trust:document.getElementById('trust').checked})});
if(r.ok){const d=await r.json().catch(()=>({}));location.href=d.redirect||location.pathname}
else document.getElementById('err').textContent='密码不对，再试试';}
document.getElementById('pw').addEventListener('keydown',e=>{if(e.key==='Enter')login()});
</script></body></html>"""

QUICK_ADD_PAGE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>收藏到书途同归</title>
<style>body{font-family:system-ui,sans-serif;margin:18px;color:#1c2432}label{display:block;font-size:13px;color:#68758a;margin:12px 0 4px}
input{width:100%;box-sizing:border-box;padding:10px;border:1px solid #d5dce8;border-radius:10px;font-size:15px}
button{margin-top:16px;width:100%;padding:12px;border:0;border-radius:10px;background:#2563eb;color:#fff;font-size:16px;cursor:pointer}
.csel{position:relative}.csel-btn{margin-top:0;width:100%;display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px;border:1px solid #d5dce8;border-radius:10px;background:#fff;color:#1c2432;font-size:15px;cursor:pointer;text-align:left}
.csel-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.csel-caret{color:#9aa6ba;font-size:11px;flex:none}
.csel-menu{position:absolute;top:calc(100% + 6px);left:0;right:0;max-height:240px;overflow-y:auto;background:#fff;border:1px solid #d5dce8;border-radius:12px;box-shadow:0 12px 36px rgba(0,0,0,.18);padding:6px;z-index:10;display:none}
.csel.open .csel-menu{display:block}.csel-opt{padding:8px 10px;border-radius:8px;cursor:pointer;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.csel-opt:hover{background:#e8edf6}.csel-opt.on{background:#e3ecfd;color:#2563eb;font-weight:600}
@media(prefers-color-scheme:dark){body{background:#141a24;color:#e6ecf5}label{color:#9aa8bc}
input,.csel-btn,.csel-menu{background:#1e2735;color:#e6ecf5;border-color:#2b3850}
.csel-opt:hover{background:#26334a}.csel-opt.on{background:#24365a;color:#5b9bff}}
#msg{margin-top:10px;font-size:13px;color:#68758a}</style></head><body>
<h3 style="margin:0">🔖 收藏书签</h3>
<label>标题</label><input id="t"><label>网址</label><input id="u">
<label>文件夹</label><div class="csel" id="fwrap"><button type="button" class="csel-btn" id="fbtn"><span class="csel-label" id="flabel">加载中…</span><span class="csel-caret">▾</span></button><div class="csel-menu" id="fmenu"></div></div>
<button onclick="save()">保存</button><div id="msg"></div>
<script>
const q=new URLSearchParams(location.search);let hash='';let folderId='root';let folderOpts=[];
function renderFolderMenu(){fmenu.innerHTML=folderOpts.map((o,i)=>'<div class="csel-opt'+(o.id===folderId?' on':'')+'" data-i="'+i+'">'+o.label.replace(/</g,'&lt;')+(o.id===folderId?' <span style="float:right">✓</span>':'')+'</div>').join('');
fmenu.querySelectorAll('.csel-opt').forEach(el=>el.onclick=()=>{folderId=folderOpts[+el.dataset.i].id;
flabel.textContent=folderOpts[+el.dataset.i].label.trim();fwrap.classList.remove('open');renderFolderMenu()})}
fbtn.onclick=e=>{e.stopPropagation();fwrap.classList.toggle('open')};
document.addEventListener('click',e=>{if(!e.target.closest('.csel'))fwrap.classList.remove('open')});
t.value=q.get('title')||'';u.value=q.get('url')||'';
(async()=>{const r=await fetch('/api/data');const d=await r.json();hash=d.hash;
folderOpts=[{id:'root',label:'未分组（根目录）'}];
(function walk(ns,dep){for(const n of ns)if(n.type==='folder'){
folderOpts.push({id:n.id,label:'　'.repeat(dep)+n.title.replace(/^📥 /,'')});walk(n.children,dep+1)}})(d.tree,0);
const inbox=folderOpts.find(o=>o.label.includes('先收着'));
if(inbox)folderId=inbox.id;
flabel.textContent=(folderOpts.find(o=>o.id===folderId)||folderOpts[0]).label.trim();renderFolderMenu();
const all=[];(function w(ns,path){for(const n of ns){if(n.type==='bookmark')all.push({url:n.url,path:path.join(' / ')||'未分组'});else w(n.children,[...path,n.title])}})(d.tree,[]);
const dup=all.find(b=>b.url===u.value);
if(dup)msg.textContent='⚠️ 这个链接已收藏在「'+dup.path+'」';
else{try{const dom=new URL(u.value).hostname.replace(/^www\./,'');
const same=all.filter(b=>{try{return new URL(b.url).hostname.replace(/^www\./,'')===dom}catch(e){return false}});
if(same.length)msg.textContent='同域名已有 '+same.length+' 条，多在「'+same[0].path+'」'}catch(e){}}
})();
async function save(){const r=await fetch('/api/mutate',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({action:'add_bookmark',hash,title:t.value,url:u.value,folder_id:folderId})});
if(r.ok){msg.textContent='✅ 已保存';setTimeout(()=>window.close(),700)}
else{const d=await r.json().catch(()=>({}));msg.textContent=d.error||'保存失败，请刷新重试'}}
</script></body></html>"""

APP_PAGE = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg"><title>书途同归 Markway</title>
<script>try{var _t=localStorage.bm_theme;if(_t==='graphite'){_t='mist';try{localStorage.bm_theme='mist'}catch(e){}}if(_t==='auto'){if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark'}else if(['dark','sepia','mist','forest','clay'].includes(_t))document.documentElement.dataset.theme=_t;
var _f=localStorage.bm_font;if(['small','large'].includes(_f))document.documentElement.dataset.font=_f}catch(e){}</script>
<style>
:root{color-scheme:light;--bg:#f3f5fa;--side:#eceff6;--card:#fff;--input:#fff;--text:#1c2432;--muted:#68758a;--faint:#9aa6ba;--border:#e0e6f0;
--accent:#2563eb;--folder:#4a7dd4;--accent-soft:#e3ecfd;--hover:#e8edf6;--shadow:0 1px 3px rgba(20,30,55,.06),0 4px 14px rgba(20,30,55,.04);
--bar:#1c2432;--bar-text:#f4f7fc;--danger:#dc2626}
[data-theme=dark]{color-scheme:dark;--bg:#141a24;--side:#171f2c;--card:#1e2735;--input:#232f42;--text:#e6ecf5;--muted:#9aa8bc;--faint:#6b7c94;--border:#2b3850;
--accent:#5b9bff;--folder:#7aa7f0;--accent-soft:#24365a;--hover:#26334a;--shadow:0 1px 3px rgba(0,0,0,.35),0 4px 14px rgba(0,0,0,.25);
--bar:#2a3750;--bar-text:#eef3fb;--danger:#f87171}
[data-theme=sepia]{color-scheme:light;--bg:#f3ead9;--side:#eadfc8;--card:#fdf8ec;--input:#fffdf6;--text:#3d3225;--muted:#7d6c55;--faint:#a89478;--border:#e0d2b6;
--accent:#9a6a12;--folder:#a97c2f;--accent-soft:#f0e2c4;--hover:#eee1c8;--shadow:0 1px 3px rgba(90,70,30,.08),0 4px 14px rgba(90,70,30,.05);
--bar:#3d3225;--bar-text:#fdf6e3;--danger:#b91c1c}
[data-theme=mist]{color-scheme:light;--bg:#e8eef4;--side:#dde7f0;--card:#f7fafc;--input:#fff;--text:#243447;--muted:#5f7387;--faint:#8fa3b5;--border:#cfdce8;
--accent:#4a7ca5;--folder:#5b8ab5;--accent-soft:#d7e6f2;--hover:#e2ecf4;--shadow:0 1px 3px rgba(36,52,71,.07),0 4px 14px rgba(36,52,71,.05);
--bar:#243447;--bar-text:#eef4fa;--danger:#c2413a}
[data-theme=forest]{color-scheme:dark;--bg:#14201a;--side:#17261e;--card:#1d2d24;--input:#24382c;--text:#e3efe6;--muted:#9db8a8;--faint:#6f8f7d;--border:#2e4638;
--accent:#5cb88a;--folder:#7cc79f;--accent-soft:#274434;--hover:#263b2f;--shadow:0 1px 3px rgba(0,0,0,.35),0 4px 14px rgba(0,0,0,.25);
--bar:#0f1a13;--bar-text:#e6f2ea;--danger:#f87171}
[data-theme=clay]{color-scheme:light;--bg:#f4ebe4;--side:#ecddd0;--card:#fdf8f3;--input:#fffdfa;--text:#40302a;--muted:#7d6455;--faint:#a98d7c;--border:#e4d2c4;
--accent:#b45f3f;--folder:#c07a56;--accent-soft:#f3ded0;--hover:#f0e2d6;--shadow:0 1px 3px rgba(80,50,35,.08),0 4px 14px rgba(80,50,35,.05);
--bar:#40302a;--bar-text:#fbf1e8;--danger:#b91c1c}
/* 状态色系（全站统一）：正常绿 / 异常橙 / 失效红 / 被拦截紫 / 重复黄 */
:root{--st-ok:#16a34a;--st-ok-bg:#dcfce7;--st-ok-fg:#166534;
--st-bad:#ea580c;--st-bad-bg:#ffedd5;--st-bad-fg:#9a3412;
--st-dead:#dc2626;--st-dead-bg:#fee2e2;--st-dead-fg:#991b1b;
--st-blocked:#7c3aed;--st-blocked-bg:#ede9fe;--st-blocked-fg:#5b21b6;
--st-dup:#ca8a04;--st-dup-bg:#fef9c3;--st-dup-fg:#854d0e;
--st-likely:#ea580c;--st-likely-bg:#ffedd5;--st-likely-fg:#9a3412;
--st-unreach:#d97706;--st-unreach-bg:#fef3c7;--st-unreach-fg:#92400e}
[data-theme=dark],[data-theme=forest]{--st-ok:#4ade80;--st-ok-bg:#14532d;--st-ok-fg:#bbf7d0;
--st-bad:#fb923c;--st-bad-bg:#431407;--st-bad-fg:#fed7aa;
--st-dead:#f87171;--st-dead-bg:#450a0a;--st-dead-fg:#fecaca;
--st-blocked:#a78bfa;--st-blocked-bg:#2e1065;--st-blocked-fg:#ddd6fe;
--st-dup:#facc15;--st-dup-bg:#422006;--st-dup-fg:#fde68a;
--st-likely:#fb923c;--st-likely-bg:#431407;--st-likely-fg:#fed7aa;
--st-unreach:#fbbf24;--st-unreach-bg:#451a03;--st-unreach-fg:#fde68a}
html{font-size:15px}html[data-font=small]{font-size:13.5px}html[data-font=large]{font-size:17px}
body{font-size:1rem}
*{box-sizing:border-box}html{background:var(--bg)}body{font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;margin:0;background:var(--bg);color:var(--text)}
header{background:var(--card);border-bottom:1px solid var(--border);padding:10px 16px;display:grid;grid-template-columns:1fr minmax(300px,740px) 1fr;gap:12px;align-items:center;position:sticky;top:0;z-index:20}
header h1{justify-self:start}.headright{justify-self:end;display:flex;gap:8px;align-items:center}
.brand{--brand-indent:26px;justify-self:start;display:flex;flex-direction:column;align-items:flex-start;text-align:left;gap:1px;min-width:0}
.brand .brandicon{display:inline-block;width:var(--brand-indent);flex:none}
#clock{font-size:11px;line-height:1.25;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums;text-align:left;padding-left:var(--brand-indent)}
@media(max-width:820px){header{display:flex;flex-wrap:wrap}.searchwrap{order:3;flex:1 1 100%;max-width:none}.headright{margin-left:auto}}
header h1{font-size:1.13rem;margin:0;white-space:nowrap}
header input[type=search]{flex:1;min-width:130px;padding:9px 12px;border:1px solid var(--border);border-radius:10px;font-size:1rem;background:var(--input);color:var(--text)}
select,button{white-space:nowrap;flex:none;padding:8px 11px;border:1px solid var(--border);border-radius:10px;background:var(--card);color:var(--text);font-size:.93rem;cursor:pointer;min-height:38px}
button:hover{background:var(--hover)}button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
button.primary:hover{filter:brightness(1.08)}button.danger{background:var(--danger);color:#fff;border-color:var(--danger)}
.iconbtn{padding:8px 10px;display:inline-flex;align-items:center;justify-content:center}
#themebtn{width:38px;height:38px;border-radius:99px;color:var(--muted)}
#themebtn:hover{color:var(--accent);background:var(--accent-soft)}
#themebtn svg{width:18px;height:18px}
.stats{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-left:auto}
.chip{white-space:nowrap;flex:none;background:var(--card);border:1px solid var(--border);border-radius:99px;padding:6px 14px;font-size:.87rem;cursor:pointer;box-shadow:var(--shadow)}
.chip b{font-size:15px}.chip.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:600}
.layout{display:flex;align-items:stretch;background:var(--bg)}
.railpop{display:none;position:fixed;left:12px;bottom:64px;z-index:46;background:var(--card);color:var(--text);
border:1px solid var(--border);border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.25);padding:8px;min-width:132px}
.railpop.show{display:block}.railpop-t{font-size:12px;color:var(--faint);font-weight:700;margin:2px 6px 6px}
.railpop button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:8px 10px;border-radius:8px;
font-size:14px;color:var(--text);cursor:pointer;min-height:36px}
.railpop button:hover{background:var(--hover)}.railpop button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
aside.viewpanel{background:#f1ebff}
[data-theme=dark] aside.viewpanel{background:#241d3d}
[data-theme=sepia] aside.viewpanel{background:#e7ddf2}
[data-theme=forest] aside.viewpanel{background:#332b45}
aside.viewpanel .folder.smart{border-color:#c9b8f5;color:#4b2fb3;background:rgba(255,255,255,.45)}
[data-theme=dark] aside.viewpanel .folder.smart,[data-theme=forest] aside.viewpanel .folder.smart{color:#d9ccff;background:rgba(255,255,255,.05);border-color:#5b4a8a}
[data-theme=sepia] aside.viewpanel .folder.smart{color:#4b2fb3}
aside.viewpanel .folder.smart.active{background:#7c5cff;color:#fff;border-color:#7c5cff}
aside.viewpanel .sidehead{color:#6d4fc2}
[data-theme=dark] aside.viewpanel .sidehead,[data-theme=forest] aside.viewpanel .sidehead{color:#b79cff}
aside.nopanel{display:none}
#menubtn{display:none}
aside{width:260px;flex:none;padding:0;position:sticky;top:57px;height:calc(100vh - 57px);display:flex;flex-direction:column;background:var(--side);border-right:1px solid var(--border);color:var(--text)}
#sideScroll{flex:1;overflow-y:auto;overflow-x:hidden;padding:12px 8px 8px;min-height:0}
#sideScroll .folder,#sideScroll .sidehead{max-width:100%;min-width:0}
#sideScroll .fname{min-width:0;overflow:hidden}
#sideScroll .ftitle{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sidestats{flex:none;padding:8px 10px 4px;color:var(--faint)}
.statgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.statcard{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:6px 2px 5px;text-align:center;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.statcard b{display:block;font-size:16px;line-height:1.15;color:var(--text);font-variant-numeric:tabular-nums}
.statcard span{font-size:10px;color:var(--muted)}
.statcard.clickable{cursor:pointer}.statcard.clickable:hover{border-color:var(--accent);transform:translateY(-1px)}
.statcard.bad b{color:var(--st-bad-fg)}.statcard.dead b{color:var(--st-dead-fg)}
.statwide{margin-top:6px;background:var(--card);border:1px dashed var(--border);border-radius:10px;padding:5px 8px;font-size:11px;text-align:center;color:var(--muted)}
.statwide b{color:var(--text)}
.sidefoot{flex:none;display:flex;gap:6px;padding:9px 10px;border-top:1px solid var(--border);background:var(--side);position:relative;z-index:2}
.sidefoot button{cursor:pointer}
.sidefoot button{flex:1;height:46px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:4px 2px;font-size:16px;line-height:1.15;min-height:46px;border-radius:10px}
.sidefoot button small{font-size:10px;color:var(--muted)}
.sidefoot button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
.folder.sidenav{font-weight:500}
.folder.sidenav,.sidehead.folderhead,.folder.real.d0{height:30px;min-height:30px;font-size:.9rem;font-weight:500;line-height:1}
.folder.sidenav .fic{color:var(--folder)}
.side-special{margin:12px 2px 4px;padding:4px 2px;border:1.5px dashed var(--faint);border-radius:12px;background:rgba(120,130,150,.14);box-shadow:inset 0 1px 6px rgba(0,0,0,.08)}
.side-special .folder{color:var(--muted)}
.side-special-t{display:flex;align-items:center;gap:7px;padding:5px 9px 3px;color:var(--faint);font-size:11px;font-weight:700;letter-spacing:.14em}
.side-special-t::after{content:'';flex:1;border-top:1px dashed var(--faint);opacity:.55}
.folder.sidenav .cnt{margin-left:auto}
.folder.sidenav.smartnav{color:#6d4fc2}
[data-theme=dark] .folder.sidenav.smartnav,[data-theme=forest] .folder.sidenav.smartnav{color:#b79cff}
#collapseBtn{flex:0 0 44px}
#edgeHover{position:fixed;left:0;top:57px;bottom:0;width:14px;z-index:39;display:none}
aside.preview{display:flex!important;position:fixed;left:0;top:57px;height:calc(100vh - 57px);z-index:43;box-shadow:10px 0 32px rgba(0,0,0,.22)}
#expandBtn{display:flex;position:fixed;left:10px;bottom:9px;z-index:40;width:46px;height:46px;border-radius:10px;box-shadow:var(--shadow);align-items:center;justify-content:center;background:var(--card);border:1px solid var(--border);color:var(--text);font-size:16px;cursor:pointer;opacity:0;transition:opacity .18s ease}
aside:hover~#expandBtn,#edgeHover:hover+#expandBtn,#expandBtn:hover,#expandBtn:focus-visible{opacity:1}
#bottomnav{display:none}
#sideScrim{display:none}
.drawerhead{display:none}
.folder{height:30px;min-height:30px;padding:0 8px 0 4px;margin:0 2px;border-radius:6px;cursor:pointer;font-size:.9rem;line-height:1;border:1px solid transparent;display:flex;align-items:center;gap:3px;position:relative}
.folder .ftitle{min-width:0;overflow:hidden;text-overflow:ellipsis}
.folder .fname{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:flex;align-items:center;gap:5px}
.folder .fic{flex:none;width:18px;height:18px;display:inline-flex;align-items:center;justify-content:center;font-size:14px;line-height:1;text-align:center}
.folder:hover{background:var(--hover)}.folder.active{background:color-mix(in srgb,var(--accent) 20%,var(--card));font-weight:650;color:var(--accent)}
.folder.dragover{border-color:var(--accent);background:var(--accent-soft)}
.folder .cnt{color:var(--faint);font-size:11.5px;font-weight:400;flex:none;margin-left:auto;padding-left:8px;font-variant-numeric:tabular-nums;text-align:right}
.folder:hover .cnt{opacity:0}
/* 操作图标固定占位不抖动；悬停 600ms 后才淡入，选中文件夹直接显示 */
.folder .ops{position:absolute;right:4px;top:50%;transform:translateY(-50%);display:inline-flex;justify-content:flex-end;opacity:0;visibility:hidden;pointer-events:none;transition:opacity .18s ease 0s,visibility 0s .18s;background:var(--hover);border-radius:7px;padding:2px 3px;z-index:2}
.folder.active .ops{background:color-mix(in srgb,var(--accent) 20%,var(--card))}
.folder:hover .ops{opacity:1;visibility:visible;pointer-events:auto;transition:opacity .18s ease .6s,visibility 0s .6s}
.ops span{margin-left:7px;color:var(--muted);padding:2px}
/* 层级：顶层加粗大图标，子级缩进+引导线+颜色稍淡 */
.folder.real.d0{font-weight:650;color:var(--text)}
.folder.real.d0 .fic{color:var(--folder)}
.folder.real.sub{font-weight:400;color:var(--muted);font-size:.88rem}
.folder.real.sub .fic{opacity:.65}
.folder.real.d2{color:var(--faint)}
.folder.real.sub.active{color:var(--accent);font-weight:600}
.folder.real.d0.active{color:var(--accent)}
.folder.real.sub{color:var(--muted);font-weight:400}
.folder.real.sub .fic{opacity:.85}
.folder .guide{position:absolute;top:-1px;bottom:-1px;width:18px;pointer-events:none;z-index:0}
.folder .guide::before{content:'';position:absolute;left:50%;top:0;bottom:0;border-left:1px solid var(--faint);opacity:.5}
.folder .guide.last::before{bottom:50%}
.folder .guide.own::after{content:'';position:absolute;left:50%;top:50%;width:12px;border-top:1px solid var(--faint);opacity:.5}
.folder .arrow,.folder .fname,.folder .cnt{position:relative;z-index:1}
.newfolder{flex:none;margin-left:auto;height:22px;min-height:22px;padding:0 9px;border:1px solid var(--border);border-radius:99px;background:transparent;color:var(--muted);font-size:12px;line-height:1;cursor:pointer;white-space:nowrap}
.newfolder:hover{background:var(--hover);color:var(--accent);border-color:var(--accent)}
.foldbtn{margin-left:4px;padding:0 7px}
.sidehead.folderhead .foldbtn:first-of-type{margin-left:auto}
.sidehead.folderhead .synctag{display:none}
.sidehead.folderhead .fname{flex:none;white-space:nowrap}
.sidehead.folderhead .ftitle{white-space:nowrap}
.sidehead.folderhead button{flex:none}
.sidehead.folderhead .newfolder:not(.foldbtn){margin-left:4px}
.sidehead.folderhead{height:30px;min-height:30px;padding:0 8px 0 4px;margin:0 2px;border-radius:6px;font-size:.9rem;font-weight:500;color:var(--text);letter-spacing:0;border-top:0;display:flex;align-items:center;gap:3px}
.sidehead.folderhead .synctag{font-size:11px;color:var(--faint);font-weight:400;margin-left:2px}
.sidehead.folderhead .fname{display:flex;align-items:center;gap:5px}
.sidehead.folderhead .fic{flex:none;width:18px;height:18px;display:inline-flex;align-items:center;justify-content:center;color:var(--folder)}
.sidehead{font-size:12px;color:var(--muted);font-weight:700;letter-spacing:.06em;padding:10px 10px 5px;display:flex;align-items:center;border-top:1px solid var(--border);margin-top:6px}
.sidehead .synctag{margin-left:auto;font-size:11px;letter-spacing:0}
.folder .arrow,.sidehead.folderhead .arrow{flex:none;width:14px;text-align:center;color:var(--faint);font-size:10px;cursor:pointer}
.folder .arrow:hover{color:var(--accent)}
main{flex:1;padding:14px 16px 90px;min-width:0;background:var(--bg);color:var(--text)}
.toolbar{display:flex;flex-direction:row;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;gap:16px;margin-bottom:10px;font-size:13px;color:var(--muted);padding:2px 1px}
.toolbar::-webkit-scrollbar{display:none}
.toolbar .trow{flex:none;width:auto;display:flex;align-items:center;gap:8px}
.toolbar .tright{margin-left:auto}
#sortDirBtn{min-height:34px;padding:4px 10px;border-radius:9px}
.toolbar select{min-height:34px}
main{overflow-x:clip}
html,body{overflow-x:clip}
.trow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;width:100%}
.tlabel{font-size:.85rem;color:var(--faint);font-weight:650;white-space:nowrap;min-width:30px}
#pagehead:empty{display:none}#pagehead{display:flex;align-items:center;gap:12px;margin:2px 0 10px;flex-wrap:wrap}
#pagehead h2{margin:0;font-size:22px;line-height:1.25}
#pagehead .phcnt{color:var(--muted);font-size:13px}
#pagehead .phsub{width:100%;color:var(--muted);font-size:12.5px}
#pagehead .phsub.warnnote{background:var(--st-likely-bg);color:var(--st-likely-fg);border:1px solid var(--st-likely);border-radius:12px;padding:10px 13px;font-size:13.5px;line-height:1.65;margin-top:6px}
#pagehead .backhome{flex:none;height:32px;min-height:32px;padding:0 13px;border:1px solid var(--border);border-radius:99px;background:var(--card);color:var(--text);cursor:pointer;font-size:13px}
#pagehead .backhome:hover{border-color:var(--accent);color:var(--accent)}
#list{display:flex;flex-direction:column;gap:8px}
#list.cards{display:block;columns:260px;column-gap:12px}
.item{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:11px 13px;display:flex;gap:10px;align-items:center;box-shadow:var(--shadow);position:relative}
#list.cards .item{flex-direction:column;align-items:flex-start;padding:12px 14px;break-inside:avoid;margin-bottom:12px}
.item.sel{border-color:var(--accent);background:var(--accent-soft);box-shadow:0 0 0 1.5px var(--accent),var(--shadow)}
.seltag{position:absolute;top:8px;right:42px;z-index:3;background:var(--accent);color:#fff;font-size:11px;font-weight:700;border-radius:99px;padding:2px 8px;pointer-events:none}
.mode-title .seltag{right:30px;top:6px}
.item.dragging{opacity:.45}.item.drop-before{box-shadow:0 -3px 0 var(--accent)}.item.drop-after{box-shadow:0 3px 0 var(--accent)}
.item input[type=checkbox]{width:18px;height:18px;flex:none;cursor:pointer;opacity:0;transition:opacity .12s}
.item:hover input[type=checkbox],.item.sel input[type=checkbox],.item input[type=checkbox]:focus-visible{opacity:1}
@media(hover:none){.item input[type=checkbox]{opacity:.55}}
.starbtn{flex:none;border:0;background:transparent;cursor:pointer;padding:2px 1px;font-size:17px;line-height:1;color:var(--faint);min-height:0;opacity:0;transition:opacity .15s}
.starbtn.on,.item:hover .starbtn,.item:focus-within .starbtn{opacity:1}
.starbtn:hover{color:#f59e0b;transform:scale(1.15)}
.starbtn.on{color:#f59e0b}
#list.cards .item input[type=checkbox]{position:absolute;top:13px;left:40px;z-index:2}
#list.cards .starbtn{position:absolute;top:9px;left:11px;z-index:2;font-size:19px}
#list.cards .item:has(.starbtn) .fav,#list.cards .item:has(.starbtn) .favletter{margin-top:24px}
.grip{cursor:grab;color:var(--faint);flex:none;padding:4px 2px;user-select:none}
.fav{width:26px;height:26px;flex:none;border-radius:7px;object-fit:contain;background:var(--hover)}
.favletter{width:26px;height:26px;flex:none;border-radius:7px;background:var(--accent-soft);color:var(--accent);
display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px;text-transform:uppercase}
#list.cards .fav,#list.cards .favletter{width:34px;height:34px;font-size:17px}
.item .info{flex:1;min-width:0;width:100%}
.item a{color:color-mix(in srgb,var(--accent) 52%,var(--text));text-decoration:none;font-weight:600;word-break:break-all;line-height:1.35}
.item a:hover{color:var(--accent);text-decoration:underline;text-underline-offset:3px}
.item .meta{color:var(--muted);font-size:.8rem;margin-top:3px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.item .domain{font-weight:600}
.badge{font-size:11px;padding:2px 7px;border-radius:99px;white-space:nowrap}
.b-dead{background:var(--st-dead-bg);color:var(--st-dead-fg)}
.b-likely_dead{background:var(--st-likely-bg);color:var(--st-likely-fg)}
.b-unreachable{background:var(--st-unreach-bg);color:var(--st-unreach-fg)}
.b-blocked{background:var(--st-blocked-bg);color:var(--st-blocked-fg)}
.b-ok{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.b-dup{background:var(--st-dup-bg);color:var(--st-dup-fg)}
.acts{display:flex;gap:4px;flex:none;opacity:0;transition:opacity .12s}
.item:hover .acts,.item:focus-within .acts{opacity:1}
@media(hover:none){.acts{opacity:1}}
.acts button{padding:6px 8px;font-size:13px;min-height:34px}
.grouphead{font-size:13px;color:var(--muted);margin:14px 2px 2px;font-weight:600;word-break:break-all}
.dupwrap{display:flex;flex-direction:column;gap:14px}
.dupgroup{border:1px solid var(--border);border-radius:16px;padding:12px 14px;background:var(--card);box-shadow:var(--shadow)}
.dupgroup.alt{background:var(--hover)}
.duphead{display:flex;align-items:center;gap:9px;margin-bottom:10px;min-width:0}
.duphead .t{flex:1;min-width:0;font-weight:700;font-size:14.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.duphead .n{color:var(--muted);font-size:12.5px;white-space:nowrap}
.duphead button{flex:none}
.duprow{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:10px;align-items:stretch}
.dupcell{position:relative;min-width:0}
.dupcell .item{height:100%}
.dupcell.keep .item{border-color:var(--st-ok);box-shadow:0 0 0 1.5px var(--st-ok),var(--shadow)}
.dupcell.extra .item{border-style:dashed;opacity:.78}
.duptag{position:absolute;top:-9px;right:10px;z-index:3;font-size:11px;font-weight:700;
padding:2px 9px;border-radius:99px;color:#fff}
.duptag.keep{background:var(--st-ok);color:#fff}.duptag.extra{background:var(--st-dup);color:#422006}
#batchbar{display:none;position:fixed;left:50%;transform:translateX(-50%);bottom:18px;z-index:30;
background:var(--bar);color:var(--bar-text);border-radius:16px;padding:9px 12px;gap:8px;align-items:center;flex-wrap:wrap;
box-shadow:0 10px 34px rgba(0,0,0,.28);max-width:94vw;justify-content:center;font-size:13.5px}
#batchbar button{height:36px;min-height:36px;padding:0 14px;border-radius:10px;font-size:13.5px;line-height:1;display:inline-flex;align-items:center;gap:6px;background:transparent;color:var(--bar-text);border:1px solid color-mix(in srgb,var(--bar-text) 35%,transparent)}
#batchbar button:hover{background:color-mix(in srgb,var(--bar-text) 14%,transparent)}
#batchbar button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
#batchbar button.primary:hover{filter:brightness(1.1)}
#batchbar button.danger{background:transparent;color:#fca5a5;border-color:rgba(252,165,165,.45)}
#batchbar button.danger:hover{background:rgba(220,38,38,.18);color:#fecaca}
[data-theme=sepia] #batchbar button.danger{color:#fca5a5}
#batchinfo{font-weight:650;padding:0 4px;white-space:nowrap}
.movewrap{position:relative;display:inline-flex}
#moveBtn{max-width:200px}
#moveLabel{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.movecaret{font-size:11px;opacity:.75;flex:none}
#moveMenu{display:none;position:absolute;left:0;bottom:calc(100% + 8px);z-index:31;min-width:210px;max-width:280px;max-height:min(46vh,340px);overflow:auto;background:var(--card);color:var(--text);border:1px solid var(--border);border-radius:12px;box-shadow:0 14px 36px rgba(0,0,0,.28);padding:6px}
#moveMenu.show{display:block}
#moveMenu .mvitem{display:flex;align-items:center;gap:7px;padding:8px 10px;border-radius:8px;font-size:13.5px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#moveMenu .mvitem:hover{background:var(--hover)}
#moveMenu .mvitem.on{background:var(--accent-soft);color:var(--accent);font-weight:650}
#moveMenu .mvitem .fsvg{width:15px;height:15px;flex:none;color:var(--folder)}
.empty{color:var(--faint);text-align:center;padding:48px 0}
#banner:empty{display:none}
#banner .checkline{flex-basis:100%;display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12.5px;color:var(--muted)}
#banner .checkline button{min-height:26px;padding:2px 10px;font-size:12px}
#checkbtn.checking{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:750;animation:checkpulse 1.2s ease-in-out infinite}
@keyframes checkpulse{0%,100%{opacity:1}50%{opacity:.72}}
#checkhint.checking{color:var(--accent);font-weight:700}
#checkbar{height:10px!important}
#checkbarFill{background:repeating-linear-gradient(45deg,var(--accent) 0 12px,color-mix(in srgb,var(--accent) 72%,#fff) 12px 24px)!important}
.checknote-head{display:flex;align-items:center;gap:8px}
.checknote-head button{margin-left:auto;min-height:26px;padding:2px 10px;font-size:12px}#banner{margin:12px 16px 0;background:var(--accent-soft);border:1px solid var(--accent);
border-radius:12px;padding:10px 14px;font-size:14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.b-recovered{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.toast button{margin-left:10px;padding:3px 10px;min-height:28px}
.hist{cursor:pointer}.hist:hover{border-color:var(--accent)}
.sidehead{font-size:12px;color:var(--muted);font-weight:700;margin:6px 0 2px;letter-spacing:.06em}
#dash:empty{display:none}#dash{margin-bottom:14px}
.dashgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr));column-gap:12px;row-gap:0;grid-auto-rows:8px;align-items:start;grid-auto-flow:dense}
.dashcard.size-lg{grid-column:span 2}
@media(max-width:760px){.dashgrid{grid-template-columns:1fr}.dashcard.size-lg{grid-column:auto}}
.hmsize{display:inline-flex;flex:none;border:1px solid var(--border);border-radius:99px;overflow:hidden}
.hmsize button{min-height:26px;padding:2px 10px;border:0;border-radius:0;background:transparent;color:var(--muted);font-size:12.5px;cursor:pointer}
.hmsize button.on{background:var(--accent-soft);color:var(--accent);font-weight:650}
/* 神秘星球：与真实文件夹明显区分 */
.planet-nav{margin:10px 2px 4px;border:1.5px dashed #a78bfa!important;background:linear-gradient(135deg,rgba(124,58,237,.14),rgba(219,39,119,.08))!important;border-radius:12px}
.planet-nav .ftitle{font-weight:750;color:#7c3aed}[data-theme=dark] .planet-nav .ftitle,[data-theme=forest] .planet-nav .ftitle{color:#c4b5fd}
.planet-tag{flex:none;font-size:10px;color:#7c3aed;border:1px solid #c4b5fd;border-radius:99px;padding:0 6px;line-height:17px}
.planet-hero{grid-column:1/-1;border-radius:16px;padding:16px 18px;color:#fff;background:radial-gradient(2px 2px at 18% 30%,#fff 50%,transparent 51%),radial-gradient(1.5px 1.5px at 72% 22%,#fff 50%,transparent 51%),radial-gradient(2px 2px at 86% 62%,#fde68a 50%,transparent 51%),radial-gradient(1.5px 1.5px at 42% 74%,#fff 50%,transparent 51%),linear-gradient(135deg,#312e81,#6d28d9 58%,#be185d);box-shadow:0 10px 26px rgba(109,40,217,.32)}
.planet-hero h3{margin:0;font-size:1.25rem;letter-spacing:.04em}.planet-hero p{margin:5px 0 0;opacity:.88;font-size:.86rem}
.planet-hero .ph-acts{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.planet-hero button{background:rgba(255,255,255,.16);border-color:rgba(255,255,255,.4);color:#fff;backdrop-filter:blur(4px)}
.planet-hero button:hover{background:rgba(255,255,255,.28)}
.planet-folder{border-left:4px solid #8b5cf6!important;background:linear-gradient(90deg,rgba(139,92,246,.13),transparent 65%)!important;font-size:1rem!important}
.planet-folder .cnt{color:#7c3aed;font-weight:700}
.trash-head{opacity:.75;cursor:pointer}.trash-head:hover{opacity:1}
.hmpreview{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;grid-auto-flow:dense;background:var(--hover);border:1px dashed var(--border);border-radius:12px;padding:8px;margin:8px 0 12px;min-height:44px}
.hmtile{background:var(--card);border:1.5px solid var(--border);border-radius:9px;padding:8px 6px;font-size:12px;text-align:center;cursor:grab;user-select:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hmtile.lg{grid-column:span 2;border-color:var(--accent);background:var(--accent-soft);font-weight:650}
.hmtile.dragging{opacity:.45}
#dlgTitle{cursor:move;user-select:none}

.dashcard{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:14px;box-shadow:var(--shadow);min-width:0;overflow:hidden;height:100%;box-sizing:border-box}
.dashcard.empty{padding:11px 14px;align-self:start;height:auto}.dashcard.empty h4{margin-bottom:2px}
.dashcard h4{margin:0 0 8px;font-size:14px}.dashcard div{font-size:13px;margin:5px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashcard a{color:var(--text);text-decoration:none}.dashcard a:hover{color:var(--accent)}
.dashhead{display:flex;align-items:center;margin-bottom:12px}
#checkFloat{position:fixed;right:18px;bottom:114px;z-index:42;display:none;max-width:min(320px,calc(100vw - 24px))}
#checkFloat .cf-pill{display:flex;align-items:center;gap:7px;border-radius:99px;padding:9px 14px;box-shadow:0 8px 24px rgba(0,0,0,.25);background:var(--card);border:1px solid var(--accent);color:var(--text);cursor:pointer;font-size:13.5px;font-weight:600;white-space:nowrap}
#checkFloat .cf-x{border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:14px;padding:2px 2px 2px 6px;min-height:0}
#checkFloat .cf-panel{display:none;margin-bottom:8px;background:var(--card);border:1px solid var(--border);border-radius:14px;box-shadow:0 12px 32px rgba(0,0,0,.28);padding:12px 14px;font-size:13px;line-height:1.7}
#checkFloat.open .cf-panel{display:block}
#checkFloat .cf-bar{height:6px;border-radius:99px;background:var(--hover);overflow:hidden;margin:6px 0}
#checkFloat .cf-bar i{display:block;height:100%;background:var(--accent);border-radius:99px;transition:width .4s ease}
@media(max-width:700px){#checkFloat{right:12px;bottom:166px}}
#homeModBtn{position:fixed;right:18px;bottom:18px;z-index:41;white-space:nowrap;width:auto;border-radius:99px;padding:9px 15px;box-shadow:0 8px 24px rgba(0,0,0,.22);background:var(--card);border:1px solid var(--border);color:var(--text);cursor:pointer;font-size:13.5px}
#homeModBtn:hover{border-color:var(--accent);color:var(--accent)}
@media(max-width:700px){#homeModBtn{bottom:70px;right:12px}}
.dashhead .bigsearch{margin-bottom:0}
.dashcard h4{display:flex;align-items:center;gap:6px;flex-wrap:wrap;row-gap:2px}
.dashcard h4 .more{margin-left:auto;font-size:12px;color:var(--accent);cursor:pointer;font-weight:500;white-space:nowrap;flex:none}
.dashcard h4 .more+.more{margin-left:0}
.ranktoggle{display:inline-flex;margin-left:auto;border:1px solid var(--border);border-radius:99px;overflow:hidden;flex:none}
.ranktoggle button{border:0;background:transparent;color:var(--muted);padding:2px 10px;font-size:12px;min-height:0;cursor:pointer}
.ranktoggle button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
.hotselwrap{margin-left:auto;flex:none}
.dashcard h4 .hotselwrap+.more,.dashcard h4 .ranktoggle+.more{margin-left:8px}
.hotsel{padding:2px 6px;font-size:12px;min-height:0;height:24px;border-radius:99px;color:var(--muted);background:var(--card)}
.hotselwrap .csel-btn{min-height:24px;padding:2px 8px;font-size:12px;border-radius:99px;color:var(--muted);background:var(--card)}
.freqmore{display:block;width:100%;margin-top:8px;min-height:32px;padding:5px 10px;border:0;border-radius:9px;background:transparent;color:var(--accent);font-size:12.5px;font-weight:600;cursor:pointer}
.freqmore:hover{background:var(--accent-soft)}
.iconwall a .tiletitle{flex:1 1 auto;min-width:0;text-align:left}
.iconwall a{justify-content:flex-start;text-align:left}
.srcicon{flex:none;color:#0891b2!important;text-decoration:none;font-size:.98em;line-height:1;padding:0 2px;border-radius:5px;vertical-align:baseline;font-weight:700}
[data-theme=dark] .srcicon,[data-theme=forest] .srcicon{color:#22d3ee}
[data-theme=dark] .notesum,[data-theme=forest] .notesum{color:#fb923c}
.srcfold summary{font-size:.88em;color:var(--muted);opacity:.85}
.srcfold[open] summary{color:#0891b2;opacity:1}
.srcfold{border:1px dashed color-mix(in srgb,var(--border) 80%,transparent);border-radius:9px;padding:6px 10px;background:color-mix(in srgb,var(--surface) 60%,transparent)}
.srcicon:hover{color:#0e7490;background:color-mix(in srgb,#0891b2 14%,transparent)}
.notesum{font-size:.84rem;color:#c2410c;text-decoration:none;border-bottom:none;font-style:italic;font-weight:650;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:1px;line-height:1.35}
.notemark{flex:none;font-size:.85em;cursor:help}
.mode-cards .item a{min-height:0!important}
.mode-cards .info{display:flex;flex-direction:column;gap:1px}
.rankrow{position:relative;display:flex;align-items:center;gap:8px;padding:5px 6px;font-size:13.5px;min-width:0;border-radius:7px;overflow:hidden}
.rankrow .rankbar{position:absolute;left:0;top:0;bottom:0;background:var(--accent-soft);opacity:.55;z-index:0}
.rankrow>*{position:relative;z-index:1}
.rankno{flex:none;width:20px;text-align:center;font-weight:800;font-size:13px;color:var(--faint);font-variant-numeric:tabular-nums}
.rankno.r1{color:#d97706}.rankno.r2{color:#94a3b8}.rankno.r3{color:#b45309}
.rankrow .fav,.rankrow .favletter{width:20px;height:20px;font-size:11px;border-radius:5px}
.rankrow a{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rankcnt{flex:none;color:var(--muted);font-size:12.5px;font-weight:700;font-variant-numeric:tabular-nums}
.dashrow{display:flex;align-items:center;gap:8px;padding:5px 0;font-size:13.5px;min-width:0}
.dashrow .fav,.dashrow .favletter{width:20px;height:20px;font-size:11px;border-radius:5px}
.dashrow a{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashrow .dom{color:var(--faint);font-size:12px;white-space:nowrap;flex:0 1 auto;max-width:26%;overflow:hidden;text-overflow:ellipsis}
.domchips{display:flex;flex-wrap:wrap;gap:7px;min-width:0}
.domchips span{border:1px dashed var(--border);border-radius:99px;padding:5px 11px;font-size:13px;cursor:pointer;color:var(--muted);max-width:100%;box-sizing:border-box;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.domchips span:hover{border-color:var(--accent);color:var(--accent)}
.dashcard .cnt{color:var(--faint);font-size:12px}
.iconwall{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(265px,100%),1fr));gap:10px}
.iconwall a{display:flex;align-items:center;gap:7px;padding:9px 9px;min-height:46px;border-radius:9px;background:var(--hover);
font-size:.94rem;color:var(--text);text-decoration:none;transition:background .15s,transform .15s,box-shadow .15s}
.iconwall a:hover{background:var(--accent-soft);transform:translateY(-1px);box-shadow:var(--shadow)}
.iconwall a span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.iconwall .fav,.iconwall .favletter{width:20px;height:20px;border-radius:5px;font-size:11px;background:transparent}
.iconwall .freqcnt{margin-left:1px;flex:none;font-size:11px;color:var(--faint);font-weight:400;white-space:nowrap}
.bigsearch{width:100%;padding:15px 18px;font-size:17px;border:1px solid var(--border);border-radius:14px;
background:var(--input);color:var(--text);margin-bottom:14px;box-shadow:var(--shadow)}
.seghead{display:flex;align-items:center;gap:9px;margin:20px 0 10px;cursor:pointer;font-weight:700;font-size:15px}
.segbar{width:5px;height:20px;border-radius:3px;background:var(--accent)}
.seghead .cnt{color:var(--faint);font-size:12px;font-weight:400}
.seglist{display:flex;flex-direction:column}
.mode-cards{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(min(250px,100%),1fr));gap:12px;align-items:stretch}
.mode-cards .item{flex-direction:column;align-items:flex-start;padding:12px 14px;margin:0;gap:5px;height:100%}
.mode-cards .grip{position:absolute;top:34px;right:10px;z-index:2}
.item .meta{flex-direction:column;align-items:flex-start;gap:2px}
.metaline{display:flex;gap:8px;flex-wrap:wrap;align-items:center;min-width:0}
.metaline .mpath{word-break:break-all}
.mode-cards .item input[type=checkbox]{position:absolute;top:13px;left:40px;z-index:2}
.mode-cards .starbtn{position:absolute;top:9px;left:11px;z-index:2;font-size:19px}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:24px}
.mode-cards .acts{position:absolute;top:8px;right:8px;z-index:2}
.acts button{width:26px;height:26px;min-height:26px;padding:0;border-radius:7px;font-size:15px;color:var(--muted);background:transparent;border-color:transparent}
.acts button:hover{background:var(--hover);color:var(--text)}
.item{transition:box-shadow .15s,border-color .15s}.item:hover{box-shadow:0 2px 6px rgba(20,30,55,.08),0 8px 20px rgba(20,30,55,.06)}
.mode-cards .fav,.mode-cards .favletter{width:28px;height:28px;font-size:15px}
.mode-cards .item a{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;line-height:1.35;min-height:2.7em}
.mode-list{gap:8px}.mode-list .acts{opacity:1}
/* 左侧收紧：星标/多选悬浮在固定窄槽里，悬停只淡入不挤布局 */
.mode-list .item,.mode-compact .item{padding-left:46px;gap:8px}
.mode-list .starbtn,.mode-compact .starbtn{position:absolute;left:7px;top:50%;transform:translateY(-50%);z-index:2;width:18px;text-align:center}
.mode-list .starbtn:hover,.mode-compact .starbtn:hover{transform:translateY(-50%) scale(1.15)}
.mode-list .item input[type=checkbox],.mode-compact .item input[type=checkbox]{position:absolute;left:27px;top:50%;transform:translateY(-50%);z-index:2;width:16px;height:16px;margin:0}
.mode-list .grip{position:absolute;right:38px;top:50%;transform:translateY(-50%);z-index:2}
.mode-cards .item{padding:10px 12px}
.mode-cards .starbtn{top:7px;left:9px}
.mode-cards .item input[type=checkbox]{top:10px;left:35px;width:16px;height:16px}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:19px}
.mode-compact{gap:4px}.mode-compact .item{padding:6px 10px;border-radius:9px;min-height:0}
.mode-compact .fav,.mode-compact .favletter{width:18px;height:18px;font-size:11px;border-radius:5px}
.mode-compact .item a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;font-weight:500}
.mode-compact .acts button{padding:3px 6px;min-height:28px}
.mode-title{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(min(265px,100%),1fr));gap:10px}
.mode-title .item{padding:11px 13px;border:1px solid var(--border);box-shadow:none;background:var(--card);border-radius:9px;min-height:46px;gap:9px;cursor:pointer;transition:background .15s,transform .15s,box-shadow .15s}
.mode-title .item:hover{background:var(--accent-soft);transform:translateY(-1px);box-shadow:var(--shadow)}
.mode-title .item.sel{border-color:var(--accent);background:var(--accent-soft)}
.mode-title .fav,.mode-title .favletter{width:20px;height:20px;font-size:11px;border-radius:5px;background:transparent}
.mode-title .item a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;font-weight:500;font-size:.94rem;line-height:1.4}
.mode-title .starbtn{position:absolute;top:1px;left:3px;z-index:2;font-size:13px;padding:1px}
.mode-title .item:has(.starbtn) .fav,.mode-title .item:has(.starbtn) .favletter{margin-left:13px}
.mode-title input[type=checkbox]{position:absolute;top:7px;right:7px;z-index:2;width:16px;height:16px;background:var(--card)}
.statusdot{width:9px;height:9px;border-radius:99px;flex:none}
.sd-dead{background:var(--st-dead)}.sd-likely_dead{background:var(--st-likely)}.sd-unreachable{background:var(--st-unreach)}.sd-blocked{background:var(--st-blocked)}.sd-ok{background:var(--st-ok)}.sd-dup{background:var(--st-dup)}
.modebtns{display:inline-flex;border:1px solid var(--border);border-radius:10px;overflow:hidden}
.modebtns button{border:0;border-radius:0;min-height:36px;padding:7px 10px;background:var(--card)}
.modebtns button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
dialog{border:0;border-radius:16px;padding:24px;width:min(430px,92vw);background:var(--card);color:var(--text)}
dialog::backdrop{background:rgba(10,16,28,.45)}
dialog label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
dialog input,dialog select{width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;font-size:15px;background:var(--input);color:var(--text)}
dialog .row{display:flex;gap:10px;justify-content:flex-end;margin-top:20px}
#ctxmenu{display:none;position:fixed;z-index:50;background:var(--card);border:1px solid var(--border);border-radius:12px;
box-shadow:0 12px 36px rgba(0,0,0,.22);padding:6px;min-width:168px;max-height:calc(100vh - 16px);overflow-y:auto;scrollbar-width:thin}
#ctxmenu div{padding:9px 12px;border-radius:8px;cursor:pointer;font-size:14px}
#ctxmenu div:hover{background:var(--hover)}#ctxmenu .danger{color:var(--danger)}
#toasts{position:fixed;bottom:20px;right:20px;z-index:60;display:flex;flex-direction:column;gap:8px}
.toast{background:var(--bar);color:var(--bar-text);padding:11px 16px;border-radius:11px;font-size:14px;
box-shadow:0 8px 26px rgba(0,0,0,.25);animation:tin .18s ease-out;max-width:86vw}
.toast.err{background:var(--danger);color:#fff}
@keyframes tin{from{opacity:0;transform:translateY(8px)}to{opacity:1}}
kbd{background:var(--hover);border:1px solid var(--border);border-radius:5px;padding:0 5px;font-size:11px}
.sidehead.acc{cursor:pointer;user-select:none;display:flex;align-items:center;gap:4px;padding:4px 2px;border-radius:6px}
.sidehead.acc:hover{background:var(--hover)}
.sidehead .arrow{font-size:10px;color:var(--faint)}
.smartgrid{display:grid;grid-template-columns:1fr 1fr;gap:5px;padding:2px 6px}
.smartgrid .folder.smart{margin:0;padding:7px 6px;font-size:.82rem;text-align:center;white-space:normal;line-height:1.35}
.smartgrid .cnt{font-size:11px}
.cnt{font-size:11px}
.sidehead .synctag{font-size:10px;color:var(--faint);font-weight:400;margin-left:4px}
.folder.smart{border:1px dashed var(--border);background:transparent;margin:2px 6px;border-radius:8px;color:var(--muted)}
.folder.smart.active{background:var(--accent-soft);color:var(--text);border-color:var(--accent)}
.folder.real{font-weight:500}
.folder.inbox{background:transparent;border-color:transparent}
.folder .fname{position:relative}.folder .fdot{position:absolute;left:13px;top:1px;z-index:2;width:7px;height:7px;border-radius:50%;box-shadow:0 0 0 1.5px var(--side)}
:root{--r:12px;--r-sm:8px}
.folder .fic{width:17px;height:17px;font-size:13px;color:var(--folder);opacity:.92}
.folder.real.sub .fic{opacity:.7}
.folder.active .fic,.folder:hover .fic{opacity:1}
.fsvg{width:17px;height:17px;display:block;flex:none}
.mpath{display:inline-flex;align-items:center;gap:4px;min-width:0}
.mpath .fsvg{width:13px;height:13px;color:var(--folder)}
.seghead .fsvg{width:18px;height:18px;color:var(--folder)}
#ctxmenu div{display:flex;align-items:center;gap:8px}
#ctxmenu .fsvg{width:16px;height:16px;color:var(--folder)}
.emojipick span{display:inline-flex;align-items:center;justify-content:center;min-width:38px;min-height:38px}
.emojipick .fsvg{width:24px;height:24px;color:var(--folder)}
#menubtn .fsvg{width:19px;height:19px;color:var(--folder)}
#bottomnav .fsvg{width:20px;height:20px}
#pagehead h2 .fsvg{display:inline-block;vertical-align:-3px;width:22px;height:22px;color:var(--folder);margin-right:4px}
.item,.dashcard,.dupgroup{border-radius:var(--r)}
select,button,header input[type=search]{border-radius:9px}
.chip{box-shadow:none;padding:5px 12px}
.dashcard{padding:13px 14px}.dashcard h4{font-size:.93rem;font-weight:650}
.item a{font-weight:550}.seghead{font-size:.97rem}
.toolbar select{min-height:34px;padding:5px 9px;font-size:.87rem}
.sidefoot button{border-radius:9px}
.fchips{display:inline-flex;gap:4px;flex-wrap:wrap}
.fchips button{min-height:30px;padding:4px 12px;border-radius:99px;font-size:.85rem;color:var(--muted);display:inline-flex;align-items:center;gap:6px}
.fchips button::before{content:'';width:7px;height:7px;border-radius:99px;background:var(--faint);flex:none}
.fchips button[data-v=all]::before{background:var(--accent)}
.fchips button[data-v=ok]::before{background:var(--st-ok)}
.fchips button[data-v=bad]::before{background:var(--st-bad)}
.fchips button[data-v=dead]::before{background:var(--st-dead)}
.fchips button[data-v=blocked]::before{background:var(--st-blocked)}
.fchips button[data-v=dup]::before{background:var(--st-dup)}
.fchips button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:650}
.sortchips{display:inline-flex;gap:4px;flex-wrap:wrap;align-items:center}
.sortchips .sl{font-size:.85rem;color:var(--muted);white-space:nowrap}
.sortchips button{min-height:30px;padding:4px 11px;border-radius:99px;font-size:.85rem;color:var(--muted)}
.sortchips button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:650}
.sortchips button .arr{font-size:11px;margin-left:2px}
.fchips button[data-v=ok].on{background:var(--st-ok-bg);border-color:var(--st-ok);color:var(--st-ok-fg)}
.fchips button[data-v=bad].on{background:var(--st-bad-bg);border-color:var(--st-bad);color:var(--st-bad-fg)}
.fchips button[data-v=dead].on{background:var(--st-dead-bg);border-color:var(--st-dead);color:var(--st-dead-fg)}
.fchips button[data-v=blocked].on{background:var(--st-blocked-bg);border-color:var(--st-blocked);color:var(--st-blocked-fg)}
.fchips button[data-v=dup].on{background:var(--st-dup-bg);border-color:var(--st-dup);color:var(--st-dup-fg)}
.toolbar select{appearance:none;-webkit-appearance:none;padding-right:28px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%23888' fill='none' stroke-width='1.5'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 10px center}
.overview{font-size:.85rem;color:var(--muted);white-space:nowrap}.overview b{color:var(--text);font-variant-numeric:tabular-nums}
.overview a{cursor:pointer;color:var(--muted);text-decoration:none}
.overview .ov-bad,.overview .ov-bad b{color:var(--st-bad-fg)}
.overview .ov-dead,.overview .ov-dead b{color:var(--st-dead-fg)}
.overview .ov-dup,.overview .ov-dup b{color:var(--st-dup-fg)}
.overview .ov-ok,.overview .ov-ok b{color:var(--st-ok-fg)}
.overview a:hover{text-decoration:underline}
.stickyrow{display:flex;gap:6px;padding:6px 2px;border-bottom:1px dashed var(--border);font-size:.92rem;align-items:flex-start}
.stickyops{flex:none;display:inline-flex;gap:7px}.stickyops a{cursor:pointer;opacity:.55;font-size:13px}.stickyops a:hover{opacity:1}
.calgrid{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center}
.calhead{font-size:11px;color:var(--faint);padding:2px 0}
.calcell{display:flex;flex-direction:column;padding:3px 0;border-radius:7px;font-size:13px}
.calcell small{font-size:10px;color:var(--faint)}
.calcell.today{background:var(--accent-soft);color:var(--accent)}
.dashcard.wide{grid-column:1/-1}
.dashcard.expanded{height:auto}
.dashcard.expanded .modlist{max-height:372px;overflow-y:auto;scrollbar-width:thin;padding-right:4px}
.dashcard.expanded .iconwall{max-height:372px;overflow-y:auto;scrollbar-width:thin;padding-right:4px}
.dashcard.expanded .domchips{max-height:372px;overflow-y:auto;scrollbar-width:thin}
.dashcard.expanded .rankrow{max-width:720px}
.dashcard.expanded[data-mod=stickies],.dashcard.expanded[data-mod=weather_today],.dashcard.expanded[data-mod=weather_forecast],.dashcard.expanded[data-mod=calendar]{max-height:460px;overflow-y:auto;scrollbar-width:thin}
.dashcard[data-mod=weather_today],.dashcard[data-mod=weather_forecast]{height:auto;align-self:start}
.dashcard[data-mod=weather_forecast] .wxday{padding:4px 2px}
.dashcard[data-mod=weather_today] .wx-hero{margin-bottom:2px}
.dashcard[data-mod=weather_today] .wx-src,.dashcard[data-mod=weather_forecast] .wx-src{margin-top:4px}
.wxwarn{background:#fef3c7;color:#92400e;border-radius:8px;padding:6px 9px;font-size:12.5px!important;white-space:normal!important;line-height:1.5;margin-bottom:8px}
.wxwarn a{color:inherit;text-decoration:none}.wxwarn a:hover{text-decoration:underline}
.wxresult{display:flex;justify-content:space-between;gap:10px;width:100%;text-align:left;margin-top:6px;padding:10px 12px;border-radius:10px}
.wxresult small{color:var(--muted)}
.csel{position:relative;display:inline-block;vertical-align:middle}
dialog .csel,.viewcard .csel,td .csel{display:block;width:100%}
.csel>select{display:none!important}
.csel-btn{width:100%;display:flex;align-items:center;gap:8px;justify-content:space-between;text-align:left;background:var(--input);padding:10px;font-size:15px}
.toolbar .csel-btn{background:var(--card);min-height:34px;padding:5px 9px;font-size:.87rem}
td .csel-btn{padding:6px 8px;font-size:13.5px;min-height:34px}
.csel-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.csel-caret{flex:none;color:var(--faint);font-size:11px;transition:transform .15s}
.csel.open .csel-caret{transform:rotate(180deg)}
.csel.open .csel-btn{border-color:var(--accent)}
.csel-btn:disabled{opacity:.5;cursor:not-allowed}
.csel-menu{position:absolute;top:calc(100% + 6px);left:0;min-width:100%;width:max-content;max-width:min(360px,86vw);max-height:264px;overflow-y:auto;background:var(--card);border:1px solid var(--border);border-radius:12px;box-shadow:0 12px 36px rgba(0,0,0,.22);padding:6px;z-index:200;display:none;scrollbar-width:thin}
.csel.up .csel-menu{top:auto;bottom:calc(100% + 6px)}
.hotselwrap .csel-menu{left:auto;right:0}
.dashcard{overflow:visible}
.csel.open .csel-menu{display:block}
.csel-opt{padding:8px 10px;border-radius:8px;cursor:pointer;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--text)}
.csel-opt:hover,.csel-opt.hl{background:var(--hover)}
.csel-opt.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
dialog textarea{width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;font-size:15px;background:var(--input);color:var(--text);font-family:inherit;resize:vertical;box-sizing:border-box}
input[type=checkbox]{accent-color:var(--accent)}
input[type=date]{color-scheme:inherit}
input[type=file]::file-selector-button{border:1px solid var(--border);border-radius:8px;background:var(--accent-soft);color:var(--accent);padding:6px 12px;margin-right:10px;cursor:pointer;font-family:inherit;font-weight:600}
#cfm{width:min(400px,92vw)}#cfmBody{font-size:14px;line-height:1.7;color:var(--muted);white-space:pre-line;margin-top:10px}
[data-theme=dark] .wxwarn,[data-theme=forest] .wxwarn{background:#451a03;color:#fcd34d}
.wxhour{display:flex;gap:6px;overflow-x:auto;padding:4px 0 8px;scrollbar-width:thin}
.wxhour span{flex:none;text-align:center;background:var(--hover);border-radius:9px;padding:6px 8px;font-size:12px;line-height:1.5;min-width:52px}
.wxhour b{display:block;font-size:13px}
.dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(185,28,28,.06),transparent 55%),linear-gradient(160deg,#fffaf0,#fdf3dc 55%,#faecd2);border-color:#e3cf9f;box-shadow:inset 0 0 0 1px rgba(255,255,255,.6),inset 0 3px 0 -1px rgba(180,83,9,.35),var(--shadow)}
.dashcard[data-mod=calendar] h4{color:#991b1b;letter-spacing:.02em}
.hl-date{font-size:1.02rem;font-weight:650;color:#57534e}
.hl-lunar{font-size:1.3rem;font-weight:800;margin:2px 0;color:#991b1b;letter-spacing:.06em}
.dashcard[data-mod=calendar] .hl-meta{color:#78716c}.dashcard[data-mod=calendar] .hl-meta b{color:#44403c}
.dashcard[data-mod=calendar] .calcell.today{background:#fee2e2;color:#991b1b}
.dashcard[data-mod=calendar] .calcell.sel{outline-color:#b45309;background:rgba(245,158,11,.14)}
[data-theme=sepia] .dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(185,28,28,.08),transparent 55%),linear-gradient(160deg,#fdf6e0,#f7ead0 55%,#f1dfba);border-color:#d6bd85}
[data-theme=dark] .dashcard[data-mod=calendar],[data-theme=forest] .dashcard[data-mod=calendar]{background:radial-gradient(120% 90% at 50% 0%,rgba(248,113,113,.10),transparent 55%),linear-gradient(160deg,#2b2118,#241a14 55%,#1f1611);border-color:#6b4f2a;box-shadow:inset 0 3px 0 -1px rgba(217,119,6,.45),var(--shadow)}
[data-theme=dark] .dashcard[data-mod=calendar] h4,[data-theme=forest] .dashcard[data-mod=calendar] h4{color:#fca5a5}
[data-theme=dark] .hl-date,[data-theme=forest] .hl-date{color:#d6c7b2}
[data-theme=dark] .hl-lunar,[data-theme=forest] .hl-lunar{color:#f87171}
[data-theme=dark] .dashcard[data-mod=calendar] .hl-meta,[data-theme=forest] .dashcard[data-mod=calendar] .hl-meta{color:#b8a88f}
[data-theme=dark] .dashcard[data-mod=calendar] .hl-meta b,[data-theme=forest] .dashcard[data-mod=calendar] .hl-meta b{color:#e7dcc8}
[data-theme=dark] .dashcard[data-mod=calendar] .calcell.today,[data-theme=forest] .dashcard[data-mod=calendar] .calcell.today{background:#450a0a;color:#fca5a5}
.hl-yi,.hl-ji{display:flex;gap:7px;align-items:flex-start;white-space:normal!important;line-height:1.55;margin:6px 0}
.hl-tag{flex:none;font-weight:800;border-radius:6px;padding:0 7px;font-size:12px;line-height:20px}
.hl-yi .hl-tag{background:#dcfce7;color:#15803d}.hl-ji .hl-tag{background:#fee2e2;color:#b91c1c}
/* 天气（借鉴苹果天气：大细温度/逐时横滑/温度胶囊条） */
.wx-top{display:flex;align-items:center;gap:16px;white-space:normal}
.wx-temp{font-size:3.1rem;font-weight:200;line-height:1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.wx-cond{min-width:0;flex:1}
.wx-cond b{font-size:1.02rem;font-weight:650}
.wx-range{color:var(--muted);font-size:.88rem;margin-top:2px}
.wx-detail{color:var(--muted);font-size:.83rem;margin-top:5px;line-height:1.55}
.wx-loc{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:.8rem;margin-bottom:2px;white-space:normal}
.wx-loc a{cursor:pointer;color:var(--accent);text-decoration:none}
.wx-src{color:var(--faint);font-size:11px;margin-top:8px;white-space:normal}
.dashcard .wx-temp{font-size:3.1rem;margin:0;white-space:nowrap;overflow:visible}
.dashcard .wx-top,.dashcard .wx-cond,.dashcard .wx-loc,.dashcard .wx-src{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard .wx-cond div{white-space:normal;overflow:visible;text-overflow:clip;margin:2px 0}
.dashcard .hl-chong,.dashcard .hl-detail,.dashcard .hl-core,.dashcard .hl-src{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard .stickycard div{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard .wxhour .wh{margin:0;white-space:normal;overflow:visible}
.dashcard .wxday{white-space:nowrap;overflow:visible}
.wxhour{display:flex;gap:2px;overflow-x:auto;padding:10px 2px 8px;scrollbar-width:none;cursor:grab;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch}
.wxhour::-webkit-scrollbar{display:none}
.wxhour.dragging{cursor:grabbing;scroll-snap-type:none}
.wxhour .wh{flex:0 0 54px;scroll-snap-align:start;text-align:center;padding:7px 0 6px;border-radius:12px;font-size:11.5px;color:var(--muted);line-height:1.45;user-select:none}
.wxhour .wh:hover{background:var(--hover)}
.wxhour .wh .ic{font-size:17px;line-height:1.5}
.wxhour .wh b{display:block;font-size:14px;color:var(--text);font-weight:650}
.wxhour .wh .pp{color:#38bdf8;font-size:11px}
.wxday{display:flex;align-items:center;gap:9px;padding:6px 2px;border-top:1px solid var(--border);font-size:.9rem;white-space:nowrap}
.wxday .wd{flex:0 0 52px;font-weight:600}
.wxday .wi{flex:0 0 26px;text-align:center}
.wxday .wp{flex:0 0 44px;color:#38bdf8;font-size:11.5px}
.wxday .wl,.wxday .wh2{flex:0 0 34px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
.wxday .wh2{color:var(--text);font-weight:650}
.wxbar{flex:1;height:6px;border-radius:99px;background:var(--hover);position:relative;min-width:40px}
.wxbar i{position:absolute;top:0;bottom:0;border-radius:99px;background:linear-gradient(90deg,#22d3ee,#a3e635,#facc15,#fb923c)}
/* 老黄历精简层级 */
.hl-core{text-align:center;white-space:normal}
.hl-yiji{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0 4px}
.hl-yiji .hl-yi,.hl-yiji .hl-ji{margin:0;padding:8px 10px;border-radius:10px;background:rgba(22,163,74,.07)}
.hl-yiji .hl-ji{background:rgba(220,38,38,.06)}
.hl-tag{border-radius:99px!important;width:22px;height:22px;line-height:22px!important;text-align:center;padding:0!important}
.hl-chong{text-align:center;color:var(--muted);font-size:.86rem;margin-top:7px;white-space:normal}
.hl-chong b{color:var(--text)}
.hl-detail{margin-top:10px;padding-top:9px;border-top:1px dashed var(--border);color:var(--muted);font-size:.85rem;line-height:1.75;white-space:normal}
.hl-src{color:var(--faint);font-size:11px;margin-top:8px;text-align:center}
/* 天气/黄历二版：渐变hero+chips / 大日期+药丸宜忌 */
.wx-hero{border-radius:16px;padding:9px 13px 9px;color:#fff;background:linear-gradient(135deg,#3b82c4,#5aa7d6 55%,#8fc3e4);box-shadow:0 6px 18px rgba(59,130,196,.28);margin-bottom:4px}
[data-theme=dark] .wx-hero,[data-theme=forest] .wx-hero{background:linear-gradient(135deg,#1e3a5f,#2c5f8a 60%,#3d7cae)}
.wx-hero .wx-loc{color:rgba(255,255,255,.88);margin-bottom:4px;flex-wrap:nowrap}
.wx-hero .wx-loc>span:first-child{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.wx-hero .wx-loc>span:last-child{flex:none;white-space:nowrap}
.wx-hero .wx-loc a{color:#fff;text-decoration:underline;text-underline-offset:2px}
.wx-hero .wx-temp{font-size:2.75rem;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.15)}
.wx-hero .wx-cond b{font-size:1.15rem;color:#fff}
.wx-hero .wx-range{color:rgba(255,255,255,.9)}
.wx-chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:8px}
.wx-chip{background:rgba(255,255,255,.22);backdrop-filter:blur(4px);border-radius:99px;padding:2px 8px;font-size:.75rem;color:#fff;white-space:nowrap}
.wxhour{background:var(--hover);border-radius:14px;padding:8px 6px;margin-top:8px}
.wxhour .wh{flex:0 0 calc((100% - 10px)/6)}
.wxhour .wh:hover{background:var(--card)}
.wxbar i{min-width:14px}
.hl-core{display:flex;gap:14px;align-items:center;text-align:left;padding:4px 2px 2px}
.hl-big{flex:none;text-align:center;background:linear-gradient(160deg,#b91c1c,#dc2626);color:#fff;border-radius:14px;padding:9px 11px 7px;max-width:104px;box-shadow:0 6px 16px rgba(185,28,28,.3)}
.hl-daynum{font-size:2.2rem;font-weight:750;line-height:1;font-variant-numeric:tabular-nums}
.hl-bigsub{font-size:.7rem;opacity:.92;margin-top:4px;line-height:1.45}
.hl-right{min-width:0;flex:1}
.hl-lunar{font-size:1.18rem;font-weight:750;color:#b91c1c}
[data-theme=dark] .hl-lunar,[data-theme=forest] .hl-lunar{color:#fca5a5}
.hl-zodiac{font-size:.78rem;font-weight:500;color:var(--muted)}
.hl-meta{color:var(--muted);font-size:.85rem;line-height:1.65;margin-top:3px}
.hl-pills{display:flex;flex-wrap:wrap;gap:5px}
.hl-pills i{font-style:normal;background:var(--card);border:1px solid var(--border);border-radius:99px;padding:1px 9px;font-size:.85rem;line-height:1.6}
.hl-yiji .hl-yi,.hl-yiji .hl-ji{align-items:center;border-radius:12px}
.hl-chong{text-align:left;background:var(--hover);border-radius:10px;padding:7px 11px}
.dashcard .hl-bigsub,.dashcard .hl-meta,.dashcard .hl-lunar{white-space:normal;overflow:visible;text-overflow:clip}
@media(max-width:520px){.hl-core{gap:10px}.hl-daynum{font-size:2rem}.wx-hero .wx-temp{font-size:3rem}}
/* 天气/黄历紧凑：默认高度自适应不内滚，展开随内容增高 */
.dashcard[data-mod=weather_today],.dashcard[data-mod=weather_forecast],.dashcard[data-mod=calendar]{height:auto;align-self:start;padding:10px 12px;overflow:visible}
.dashcard[data-mod=weather_today] h4,.dashcard[data-mod=weather_forecast] h4,.dashcard[data-mod=calendar] h4{margin-bottom:5px}
.dashcard.expanded[data-mod=weather_forecast],.dashcard.expanded[data-mod=calendar]{max-height:460px;overflow-y:auto;scrollbar-width:thin}
.wx-hero{padding:7px 11px;border-radius:13px}
.wx-hero .wx-temp{font-size:2.25rem}
.wx-hero .wx-cond b{font-size:1rem}
.wx-chips{margin-top:5px;gap:4px}.wx-chip{padding:1px 7px;font-size:.72rem}
.wxhour{padding:5px 4px;margin-top:6px}.wxhour .wh{padding:4px 0 3px}
.wxday{padding:3px 2px;font-size:.86rem}
.wx-src{margin-top:4px}
.hl-core{gap:10px;padding:2px 0 0}
.hl-big{padding:6px 9px 5px;border-radius:11px}
.hl-daynum{font-size:1.8rem}
.hl-lunar{font-size:1.05rem}
.hl-meta{font-size:.8rem;line-height:1.5}
.hl-yiji{gap:6px;margin:6px 0 2px}
.hl-yiji .hl-yi,.hl-yiji .hl-ji{padding:5px 8px}
.hl-chong{padding:5px 9px;margin-top:5px;font-size:.82rem}
.hl-detail{margin-top:6px;padding-top:6px;line-height:1.6}
.hl-src{margin-top:5px}
.dashcard .hl-bigsub{white-space:nowrap;font-size:.68rem}
.hl-chong .seg{white-space:nowrap}
.dashcard.expanded[data-mod=calendar]{max-height:520px}
.dashcard.expanded[data-mod=calendar] .hl-core{gap:9px;padding:0}
.dashcard.expanded[data-mod=calendar] .hl-big{padding:5px 8px 4px}
.dashcard.expanded[data-mod=calendar] .hl-daynum{font-size:1.6rem}
.dashcard.expanded[data-mod=calendar] .hl-meta{line-height:1.42}
.dashcard.expanded[data-mod=calendar] .hl-yiji{margin:5px 0 0;gap:5px}
.dashcard.expanded[data-mod=calendar] .hl-yiji .hl-yi,.dashcard.expanded[data-mod=calendar] .hl-yiji .hl-ji{padding:4px 7px}
.dashcard.expanded[data-mod=calendar] .hl-pills{gap:4px}
.dashcard.expanded[data-mod=calendar] .hl-pills i{padding:0 7px;font-size:.8rem;line-height:1.5}
.dashcard.expanded[data-mod=calendar] .hl-chong{margin-top:4px;padding:4px 8px;line-height:1.45}
.dashcard.expanded[data-mod=calendar] .hl-detail{margin-top:5px;padding-top:5px;line-height:1.5;font-size:.82rem}
.dashcard.expanded[data-mod=calendar] .hl-src{margin-top:4px}
/* 天气大卡横向充实：hero 拉开、chips 均布、逐时条填满；老黄历小卡紧凑、展开占大卡 */
.dashcard.size-lg[data-mod=weather_today] .wx-hero{padding:10px 16px}
.dashcard.size-lg[data-mod=weather_today] .wx-top{gap:22px}
.dashcard.size-lg[data-mod=weather_today] .wx-temp{font-size:2.9rem}
.dashcard.size-lg[data-mod=weather_today] .wx-chips{justify-content:space-between;gap:6px}
.dashcard.size-lg[data-mod=weather_today] .wx-chip{flex:1;text-align:center;padding:3px 6px}
.dashcard.size-lg[data-mod=weather_today] .wxhour .wh{flex:1 0 54px}
.dashcard.size-sm[data-mod=calendar]{padding:9px 11px}
.dashcard.size-sm[data-mod=calendar] .hl-daynum{font-size:1.55rem}
.dashcard.size-sm[data-mod=calendar] .hl-lunar{font-size:.98rem}
.dashcard.size-sm[data-mod=calendar] .hl-meta{font-size:.76rem}
.dashcard.size-sm[data-mod=calendar] .hl-pills i{padding:0 7px;font-size:.8rem}
/* 展开不改变列宽：黄历留在原档位列宽内 */
/* 成熟卡片范式：天气左 hero 主数 + 右指标格 + 下逐时条；黄历小卡左日期右宜忌，展开双列详情 */
.wx-metrics{display:none}
.dashcard.size-lg[data-mod=weather_today] .wx-chips{display:none}
.dashcard.size-lg[data-mod=weather_today] .wx-metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;flex:1;min-width:280px}
.wx-metric{background:rgba(255,255,255,.18);border-radius:10px;padding:5px 9px;color:#fff}
.wx-metric small{display:block;font-size:.68rem;opacity:.85}
.wx-metric b{font-size:.92rem;font-weight:650;white-space:nowrap}
.dashcard.size-lg[data-mod=weather_today] .wx-cond{flex:none;min-width:150px}
.hl-wrap{display:block}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-wrap{display:grid;grid-template-columns:1.15fr 1fr;gap:6px 12px;align-items:start}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-yiji{grid-template-columns:1fr;margin:0}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-chong,.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-src{grid-column:1/-1}
.dashcard.expanded.size-lg[data-mod=calendar] .hl-detail{display:grid;grid-template-columns:1fr 1fr;gap:2px 18px}
.dashcard.expanded.size-sm[data-mod=calendar] .hl-detail{display:block}
@media(max-width:760px){.dashcard.size-lg[data-mod=weather_today] .wx-metrics{grid-template-columns:repeat(2,1fr);min-width:0}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-wrap{grid-template-columns:1fr}
.dashcard.expanded[data-mod=calendar] .hl-detail{grid-template-columns:1fr}}

/* 月历事项 + 天气建议 + 排行等宽 */
.dashcard[data-mod=monthcal]{height:auto;align-self:start;padding:10px 12px}
.calcell{position:relative}
.calcell .evdot{position:absolute;top:2px;right:4px;width:6px;height:6px;border-radius:50%;background:#dc2626}
.calcell.hasev b{display:inline-flex;align-items:center;justify-content:center;min-width:24px;height:24px;border:1.8px solid #dc2626;border-radius:50%;margin:0 auto;padding:0 2px}
.calcell.hasev.doneev b{border-color:var(--faint);color:var(--faint)}
.cal-evlist{margin-top:8px;border-top:1px dashed var(--border);padding-top:7px}
.cal-ev{display:flex;gap:7px;align-items:flex-start;padding:5px 2px;font-size:.9rem}
.cal-ev .t{flex:1;min-width:0;white-space:normal;word-break:break-word}
.cal-ev.done .t{color:var(--faint);text-decoration:line-through}
.cal-ev button{flex:none;min-height:26px;padding:1px 8px;font-size:.8rem}
.cal-add{width:100%;margin-top:7px;border-style:dashed}
.wx-advice{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-top:8px}
.wx-advice>div{background:var(--hover);border-radius:11px;padding:7px 10px;font-size:.86rem;line-height:1.55;white-space:normal}
.wx-advice b{display:block;font-size:.78rem;color:var(--muted);margin-bottom:1px}
.wx-precip{margin-top:8px;background:var(--hover);border-radius:11px;padding:7px 10px}
.wx-precip .ph{display:flex;justify-content:space-between;font-size:.82rem;color:var(--muted);margin-bottom:5px}
.wx-precip .bars{display:flex;align-items:flex-end;gap:3px;height:38px}
.wx-precip .bar{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
.wx-precip .bar i{display:block;width:100%;max-width:22px;background:linear-gradient(180deg,#38bdf8,#2563eb);border-radius:3px 3px 0 0;min-height:2px}
.wx-precip .bar small{font-size:9.5px;color:var(--faint);margin-top:2px}
@media(max-width:520px){.wx-advice{grid-template-columns:1fr}}
.rankrow{width:100%;box-sizing:border-box}
.rankrow .rankbar{pointer-events:none}
.rankcnt{width:52px;text-align:right}
.dashcard.expanded .rankrow{max-width:none}

/* 小卡适配：天气/黄历不溢出不截断、换行自然 */
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-wrap{display:block}
.dashcard.size-sm[data-mod=calendar] .hl-core{display:flex;gap:11px;align-items:center}
.dashcard.size-sm[data-mod=calendar] .hl-big{flex:none;max-width:92px}
.dashcard.size-sm[data-mod=calendar] .hl-right{flex:1;min-width:0}
.dashcard.size-sm[data-mod=calendar] .hl-lunar{white-space:normal;line-height:1.35}
.dashcard.size-sm[data-mod=calendar] .hl-meta{white-space:normal;line-height:1.55;word-break:break-word}
.dashcard.size-sm[data-mod=calendar]:not(.expanded) .hl-yiji{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px}
.dashcard.size-sm[data-mod=calendar] .hl-yi,.dashcard.size-sm[data-mod=calendar] .hl-ji{display:flex;gap:6px;align-items:flex-start;min-width:0}
.dashcard.size-sm[data-mod=calendar] .hl-pills{min-width:0}
.dashcard.size-sm[data-mod=calendar] .hl-chong{white-space:normal;line-height:1.55}
.dashcard.size-sm[data-mod=weather_today] .wx-hero{padding:9px 11px}
.dashcard.size-sm[data-mod=weather_today] .wx-loc{flex-wrap:wrap}
.dashcard.size-sm[data-mod=weather_today] .wx-hero .wx-loc>span:first-child{white-space:normal;overflow:visible;text-overflow:clip}
.dashcard.size-sm[data-mod=weather_today] .wx-top{gap:11px;flex-wrap:wrap}
.dashcard.size-sm[data-mod=weather_today] .wx-temp{font-size:2.1rem;flex:none}
.dashcard.size-sm[data-mod=weather_today] .wx-cond{flex:1;min-width:130px}
.dashcard.size-sm[data-mod=weather_today] .wx-cond b{white-space:normal}
.dashcard.size-sm[data-mod=weather_today] .wx-range{white-space:normal;line-height:1.5}
.dashcard.size-sm[data-mod=weather_today] .wx-chips{flex-wrap:wrap}
.dashcard.size-sm[data-mod=weather_today] .wx-chip{white-space:normal;max-width:100%;box-sizing:border-box}
.dashcard.size-sm[data-mod=weather_today] .wxhour{overflow-x:auto}
.dashcard[data-mod=weather_today],.dashcard[data-mod=calendar]{min-width:0;overflow:hidden}
/* 便签（借鉴 Keep：彩色卡片/置顶/悬停操作） */
.stickynew{display:flex;gap:6px;margin-bottom:9px}
.stickynew input{flex:1;padding:9px 12px;border:1px solid var(--border);border-radius:12px;background:var(--input);color:var(--text);box-shadow:var(--shadow);min-width:0}
.stickycard{--sc:var(--accent);position:relative;border:1px solid var(--border);border-left:3.5px solid var(--sc);
background:color-mix(in srgb,var(--sc) 9%,var(--card));border-radius:10px;padding:7px 10px;margin-bottom:6px;white-space:normal;display:flex;align-items:flex-start;gap:8px;height:auto;min-height:0}
.stickycard .st-t{font-weight:650;line-height:1.4;word-break:break-word;margin:0}
.stickycard.pinned{padding-left:27px}
.stickycard .st-b{white-space:pre-wrap;word-break:break-word;line-height:1.55;font-size:.93rem;margin-top:2px}
.stickycard .st-main{flex:1;min-width:0}
.stickycard .st-time{flex:none;margin-left:auto;margin-top:3px;color:var(--faint);font-size:10px;font-weight:400;white-space:nowrap;opacity:.62}

.stickycard .stickyops{position:absolute;right:8px;top:5px;background:color-mix(in srgb,var(--card) 88%,transparent);border-radius:8px;padding:1px 5px}
.stickycard .stickyops{opacity:0;transition:opacity .15s}
.stickycard:hover .stickyops{opacity:1}
@media(hover:none){.stickycard .stickyops{opacity:.75}.stickycard .st-time{margin-right:122px}}
.stickycard .pinmark{position:absolute;left:7px;top:7px;font-size:11px;line-height:1}
/* 首页模块悬浮按钮淡化 */
#homeModBtn{opacity:.38;transition:opacity .2s ease,transform .2s ease}
#homeModBtn:hover,#homeModBtn:focus-visible{opacity:1}

/* 全模块大小档位定版：每档单独适配内容，不拉伸不留大空白 */
.dashcard{height:auto;align-self:start}
.dashcard.size-sm[data-mod=frequent] .iconwall,.dashcard[data-mod=frequent] .iconwall{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.dashcard[data-mod=frequent] .iconwall a{padding:8px 8px;min-height:42px;min-width:0}
.freqph{min-height:42px;border-radius:9px;visibility:hidden}
.freqempty{position:relative}.freqempty .cnt{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;padding:16px}
@media(min-width:761px){.dashcard.size-lg[data-mod=frequent] .iconwall{grid-template-columns:repeat(3,minmax(0,1fr))}}
.dashcard.size-lg .modlist{display:grid;grid-template-columns:1fr 1fr;column-gap:20px}
.dashcard.size-lg[data-mod=ranking] .modlist{grid-template-columns:1fr 1fr}
.dashcard.size-lg[data-mod=todo] .dashrow{display:inline-flex;width:calc(50% - 12px);box-sizing:border-box;vertical-align:top;margin-right:8px}
.dashcard.size-lg[data-mod=stickies]{display:grid;grid-template-columns:1fr 1fr;gap:8px;align-content:start}
.dashcard.size-lg[data-mod=stickies] h4,.dashcard.size-lg[data-mod=stickies] .stickynew{grid-column:1/-1}
.dashcard.size-lg[data-mod=stickies] .stickycard{margin-bottom:0}
.dashcard.size-lg[data-mod=monthcal]{display:grid;grid-template-columns:1.15fr 1fr;gap:4px 18px;align-content:start}
.dashcard.size-lg[data-mod=monthcal] h4,.dashcard.size-lg[data-mod=monthcal]>div:first-of-type{grid-column:1/-1}
.dashcard.size-lg[data-mod=monthcal] .cal-evlist{margin-top:0;border-top:0;border-left:1px dashed var(--border);padding:0 0 0 14px}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-wrap{display:grid;grid-template-columns:1.1fr 1fr;gap:6px 16px;align-items:start}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-yiji{grid-template-columns:1fr;margin:0}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-chong,.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-src{grid-column:1/-1}
.dashcard.size-lg[data-mod=weather_forecast] #weatherForecastBody{display:grid;grid-template-columns:1fr 1fr;column-gap:22px}
.dashcard.size-lg[data-mod=weather_forecast] .wx-loc,.dashcard.size-lg[data-mod=weather_forecast] .wx-detail,.dashcard.size-lg[data-mod=weather_forecast] .wx-src{grid-column:1/-1}
.dashcard.expanded .wxwarn{max-height:110px;overflow-y:auto;scrollbar-width:thin}
@media(max-width:760px){
.dashcard.size-lg .modlist{grid-template-columns:1fr}
.dashcard.size-lg[data-mod=todo] .dashrow{display:flex;width:auto;margin-right:0}
.dashcard.size-lg[data-mod=stickies],.dashcard.size-lg[data-mod=monthcal]{display:block}
.dashcard.size-lg[data-mod=monthcal] .cal-evlist{border-left:0;border-top:1px dashed var(--border);padding:7px 0 0;margin-top:8px}
.dashcard.size-lg[data-mod=calendar]:not(.expanded) .hl-wrap{display:block}
.dashcard.size-lg[data-mod=weather_forecast] #weatherForecastBody{display:block}
}

.dashcard.expanded[data-mod=weather_today]{max-height:640px;overflow-y:auto;scrollbar-width:thin}
/* 内容自适应高度：同行不等高拉伸，避免大空白；空模块由 JS 隐藏 */
.dashgrid{align-items:start}
.dashcard{height:auto;align-self:start;display:flex;flex-direction:column}
.dashcard[data-mod=weather_today],.dashcard[data-mod=weather_forecast],.dashcard[data-mod=calendar],.dashcard[data-mod=monthcal]{height:auto;align-self:start}
.dashcard h4{flex:none}
.dashcard .modlist{min-height:0}
.dashcard>.cnt{padding-top:6px}
/* 便签展开留在原档位列宽内：小卡一列、大卡两列，限高内滚，不占整行 */
.dashcard.expanded[data-mod=stickies]{max-height:460px;overflow-y:auto;scrollbar-width:thin}
.dashcard.expanded.size-lg[data-mod=stickies]{display:grid;grid-template-columns:1fr 1fr;gap:8px;align-content:start}
.dashcard.expanded.size-lg[data-mod=stickies] h4,.dashcard.expanded.size-lg[data-mod=stickies] .stickynew{grid-column:1/-1}
.dashcard.expanded.size-lg[data-mod=stickies] .stickycard{margin-bottom:0}
@media(max-width:760px){.dashcard.expanded.size-lg[data-mod=stickies]{display:block}}
/* 展开限高内滚时子项不得被 flex 压缩（便签曾被压成空白横条） */
.dashcard>*{flex:none}
.dashcard.expanded[data-mod=stickies]{display:block}
.dashcard.expanded.size-lg[data-mod=stickies]{display:grid}
@media(max-width:760px){.dashcard.expanded.size-lg[data-mod=stickies]{display:block}}
.dashcard[data-mod=stickies] .stickycard:last-child{margin-bottom:0}
/* 月历高度自适应完整显示：网格+选中日+圈这天+提醒全部露出，不限高、不内滚、不截断 */
.dashcard[data-mod=monthcal] .cal-evlist{max-height:none;overflow:visible}
.dashcard.expanded[data-mod=monthcal]{max-height:none;overflow:visible}
.dashcard[data-mod=monthcal] .calcell{padding:2px 0;line-height:1.25}
.dashcard[data-mod=monthcal] .cal-ev{padding:4px 2px}
.dashcard[data-mod=monthcal] .cal-add{margin-top:6px}
/* 即将到期置顶：标题下、网格上方紧凑常显，不沉底不进滚动区 */
.cal-up-top{border:1px dashed color-mix(in srgb,var(--accent) 45%,transparent);background:color-mix(in srgb,var(--accent) 6%,transparent);border-radius:11px;padding:7px 10px;margin:0 0 8px}
.cal-up-top .cd-head{font-weight:700;font-size:.9rem;margin-bottom:2px}
.cal-up-top .cal-ev{padding:3px 0;align-items:center}
.cal-up-top .cal-ev .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dashcard.size-lg[data-mod=monthcal] .cal-up-top{grid-column:1/-1}
.dashcard[data-mod=monthcal]{position:relative}
.cal-due-overlay{position:absolute;left:8px;right:8px;bottom:8px;z-index:5;max-height:46%;overflow-y:auto;scrollbar-width:thin;
background:color-mix(in srgb,var(--card) 86%,transparent);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);
border:1px solid var(--accent);border-radius:12px;box-shadow:0 -8px 24px rgba(0,0,0,.18);padding:8px 11px}
.cal-due-overlay .cd-head{display:flex;align-items:center;gap:8px;font-weight:700;font-size:.92rem;margin-bottom:4px}
.cal-due-overlay .cd-close{margin-left:auto;flex:none;width:26px;height:26px;min-height:26px;padding:0;border-radius:50%;line-height:1}
.cal-due-overlay .cal-ev{white-space:normal}
/* 月历提醒置顶：卡片顶部常显，不折叠、不关闭、不进滚动区 */
.cal-due-top{border:1px solid color-mix(in srgb,var(--accent) 50%,transparent);background:color-mix(in srgb,var(--accent) 9%,transparent);border-radius:11px;padding:8px 10px;margin:0 0 9px}
/* 月历底色淡一档：半透明浅底，各主题都不压文字（选中/今天靠描边区分） */
.dashcard[data-mod=monthcal] .calcell.sel{background:color-mix(in srgb,var(--accent) 10%,transparent);outline:1.5px solid color-mix(in srgb,var(--accent) 65%,transparent)}
.dashcard[data-mod=monthcal] .calcell.today{background:color-mix(in srgb,var(--accent) 8%,transparent);color:var(--accent)}
.dashcard[data-mod=monthcal] .calcell.today.sel{background:color-mix(in srgb,var(--accent) 12%,transparent)}
.cal-due-top .cd-head{font-weight:700;font-size:.92rem;margin-bottom:3px}
.cal-due-top .cal-ev{white-space:normal;padding:3px 0}
.dashcard.size-lg[data-mod=monthcal] .cal-due-top,.dashcard.size-lg[data-mod=monthcal] .cal-nav{grid-column:1/-1}
/* 月历提醒限高去重：顶部合并区默认 3 条，展开区内滚动封顶；行紧凑单行 */
.dashcard[data-mod=monthcal] .cal-ev{align-items:center;padding:3px 0}
.dashcard[data-mod=monthcal] .cal-ev .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cal-rem-list.open{max-height:168px;overflow-y:auto;scrollbar-width:thin;padding-right:2px}
.dashcard[data-mod=monthcal] .cal-due-top{background:color-mix(in srgb,var(--accent) 3%,transparent);border-color:color-mix(in srgb,var(--accent) 28%,transparent)}
.cal-due-top .cd-head{display:flex;align-items:center;gap:6px}
.cal-wrap{position:relative}
.dashcard[data-mod=monthcal] .cal-due-top{position:absolute;left:0;right:0;bottom:0;top:40px;z-index:5;margin:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;
background:color-mix(in srgb,var(--card) 62%,transparent);backdrop-filter:blur(1px);-webkit-backdrop-filter:blur(1px)}
.cal-rem-pill{position:absolute;top:0;right:0;z-index:5;min-height:26px;padding:2px 10px;border-radius:99px;font-size:.82rem;
color:var(--text);background:color-mix(in srgb,var(--card) 88%,transparent);border:1px solid color-mix(in srgb,var(--accent) 45%,transparent);cursor:pointer;box-shadow:var(--shadow)}
.cal-rem-toggle{margin-left:auto;flex:none;min-height:24px;padding:1px 9px;font-size:.8rem;color:var(--muted);background:transparent;border:1px solid var(--border);border-radius:8px;cursor:pointer}
.cal-rem-toggle:hover{color:var(--text)}
.cal-more{width:100%;margin-top:4px;min-height:26px;padding:2px 8px;font-size:.82rem;color:var(--muted);background:transparent;border:1px dashed var(--border);border-radius:8px;cursor:pointer}
.cal-more:hover{color:var(--text)}
.fixed-note{font-size:11px;color:var(--faint);font-weight:400;white-space:nowrap;padding:0 4px}
.checklist,.cdlist{max-height:308px;overflow-y:auto;scrollbar-width:thin}
.checkrow,.cdrow{display:flex;align-items:center;gap:8px;padding:6px 4px;border-bottom:1px dashed var(--border);min-width:0}
.checkrow:last-child,.cdrow:last-child{border-bottom:0}
.checkrow input{width:auto;flex:none;accent-color:var(--accent)}
.checkrow .t,.cdrow .t{flex:1;min-width:0;word-break:break-word}
.checkrow.done .t{color:var(--faint);text-decoration:line-through}
.rowdel{flex:none;border:0;background:transparent;color:var(--faint);cursor:pointer;padding:2px 6px;min-height:0}
.rowdel:hover{color:var(--danger)}
.cddays{flex:none;font-weight:750;color:var(--accent);white-space:nowrap}
.cddays.past{color:var(--faint);font-weight:400}
.cdadd{display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap}
.cdadd input{flex:1;min-width:110px;padding:8px 10px;border:1px solid var(--border);border-radius:10px;background:var(--input);color:var(--text)}
.cdadd input[type=date]{flex:none}
.hotrow{display:flex;gap:8px;align-items:baseline;padding:5px 6px 5px 4px;min-width:0;box-sizing:border-box}
.dashcard[data-mod=hotlist] .modlist{padding-right:4px;scrollbar-width:thin}
.hotrow .no{flex:none;width:20px;text-align:center;font-weight:750;color:var(--faint)}
.hotrow:nth-child(-n+3) .no{color:var(--danger)}
.hotrow a{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hotrow .hot{flex:none;margin-left:auto;padding-left:6px;font-size:11px;color:var(--faint);white-space:nowrap}
.helpq{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;
border:1px solid var(--border);color:var(--faint);font-size:11px;font-weight:400;cursor:pointer;vertical-align:2px;margin-left:5px;flex:none}
.helpq:hover{color:var(--accent);border-color:var(--accent)}
.helpbody{font-size:13.5px;line-height:1.85;color:var(--text)}
.helpbody b{color:var(--accent)}
.guide details{border-bottom:1px dashed var(--border);padding:8px 2px}
.guide details:last-child{border-bottom:0}
.guide summary{cursor:pointer;font-weight:650}
.guide .gbody{font-size:13px;color:var(--muted);line-height:1.85;padding:6px 2px 2px}
.hmtile .fixed-note{font-size:10px;padding:0}
#addBmBtn{position:fixed;right:18px;bottom:66px;z-index:41;white-space:nowrap;width:auto;border-radius:99px;padding:9px 15px;box-shadow:0 8px 24px rgba(0,0,0,.22);background:var(--card);border:1px solid var(--border);color:var(--text);cursor:pointer;font-size:13.5px;opacity:.38;transition:opacity .2s ease,border-color .2s ease,color .2s ease}
#addBmBtn:hover,#addBmBtn:focus-visible{opacity:1;border-color:var(--accent);color:var(--accent)}
@media(max-width:700px){#addBmBtn{bottom:118px;right:12px}}
/* 场景密码只读登录：隐藏一切编辑/管理入口 */
body.readonly #settingsBtn,body.readonly .newfolder,body.readonly .folder .ops,body.readonly .side-special,
body.readonly .folder[data-fid="root"],body.readonly #addBmBtn,body.readonly .headright .primary,
body.readonly #stats,body.readonly .starbtn,body.readonly .item input[type=checkbox],body.readonly .acts,
body.readonly .grip,body.readonly #batchbar,body.readonly #draghint,body.readonly .synctag,
body.readonly .dashcard[data-mod=stickies],body.readonly .dashcard[data-mod=todo],body.readonly .dashcard[data-mod=checklist],body.readonly .dashcard[data-mod=countdown],body.readonly .dashcard[data-mod=hotlist],body.readonly .dashcard[data-mod^="custom:"],
body.readonly #bottomnav button[data-panel=settings],body.readonly .toolbar>label{display:none!important}
.scenebadge{font-size:11px;color:var(--accent);border:1px solid var(--accent);border-radius:99px;padding:1px 8px;margin-left:8px;vertical-align:2px;white-space:nowrap}
.dashcard.size-lg[data-mod=weather_today] .wxwarn{white-space:normal;line-height:1.55}
@media(max-width:760px){.dashcard.size-lg[data-mod=ranking] .modlist{grid-template-columns:1fr}}
@media(max-width:760px){.dashcard.size-lg[data-mod=weather_today] .wx-metrics{display:none}.dashcard.size-lg[data-mod=weather_today] .wx-chips{display:flex}}
/* 首页模块弹窗拖动 */
.hm_row{transition:box-shadow .15s ease,border-color .15s ease,opacity .15s ease;cursor:grab}
.hm_row:hover{border-color:var(--accent)}
.hm_row.dragging{opacity:.5;box-shadow:0 8px 22px rgba(0,0,0,.18);border-color:var(--accent)}
.hm_row .hmgrip{cursor:grab;color:var(--faint);display:inline-flex;padding:6px 4px;margin:-6px 0}
.hm_row:active{cursor:grabbing}
/* 命令面板 */
#palette{position:fixed;inset:0;z-index:120;display:none;background:rgba(10,16,28,.45);backdrop-filter:blur(3px)}
#palette.open{display:block}
#paletteBox{width:min(640px,92vw);margin:11vh auto 0;background:var(--card);color:var(--text);border:1px solid var(--border);
border-radius:16px;box-shadow:0 24px 64px rgba(0,0,0,.32);overflow:hidden}
#paletteInput{width:100%;box-sizing:border-box;border:0;outline:0;background:transparent;color:var(--text);
font-size:17px;padding:16px 18px;border-bottom:1px solid var(--border)}
#paletteList{max-height:min(52vh,460px);overflow-y:auto;padding:6px;scrollbar-width:thin}
.pal-group{font-size:11px;color:var(--faint);font-weight:700;letter-spacing:.06em;padding:9px 10px 4px}
.pal-item{display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:10px;cursor:pointer;min-width:0}
.pal-item.on{background:var(--accent-soft)}
.pal-item .pt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:550}
.pal-item .ps{color:var(--muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:42%}
.pal-item .pk{flex:none;color:var(--faint);font-size:11px;border:1px solid var(--border);border-radius:5px;padding:1px 5px}
.pal-empty{padding:26px;text-align:center;color:var(--muted)}
#paletteFoot{display:flex;gap:14px;padding:9px 16px;border-top:1px solid var(--border);color:var(--faint);font-size:11.5px;flex-wrap:wrap}
/* 搜索框下引擎小按钮 */
#engines{display:flex;position:absolute;top:calc(100% + 5px);left:0;gap:5px;z-index:30;opacity:0;transform:translateY(-3px);pointer-events:none;transition:opacity .18s ease,transform .18s ease}
#engines.show{opacity:1;transform:none;pointer-events:auto}
#engines button{min-height:27px;padding:3px 11px;border-radius:99px;font-size:12.5px;color:var(--muted);background:var(--card);box-shadow:var(--shadow)}
#engines button.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:650}
#inclDeadWrap{display:inline-flex;align-items:center;gap:4px;font-size:12.5px;color:var(--muted);cursor:pointer;padding:3px 10px;border:1px solid var(--border);border-radius:99px;background:var(--card);box-shadow:var(--shadow);min-height:27px;box-sizing:border-box}
#inclDeadWrap input{accent-color:var(--accent);margin:0}
#searchHist{top:calc(100% + 40px)!important}
[data-theme=dark] .hl-yi .hl-tag,[data-theme=forest] .hl-yi .hl-tag{background:#14532d;color:#86efac}
[data-theme=dark] .hl-ji .hl-tag,[data-theme=forest] .hl-ji .hl-tag{background:#450a0a;color:#fca5a5}
.hl-meta{white-space:normal!important;line-height:1.65;color:var(--muted);font-size:12.5px!important}
.hl-meta b{color:var(--text);font-weight:600}
.calcell{cursor:pointer}.calcell.sel{background:var(--accent-soft);outline:1.5px solid var(--accent)}
.calcell .off{color:#16a34a;font-weight:700}.calcell .work{color:#d97706;font-weight:700}

.viewnote{font-size:12px;color:var(--muted);border:1px dashed var(--border);border-radius:8px;padding:8px 12px;margin-bottom:10px;overflow-wrap:anywhere}
.searchwrap{width:100%;min-width:0;position:relative;display:flex;justify-self:center}
.searchwrap input{flex:1}
#searchHist{display:none;position:absolute;top:calc(100% + 4px);left:0;right:0;background:var(--card);
border:1px solid var(--border);border-radius:10px;box-shadow:0 12px 32px rgba(0,0,0,.18);z-index:40;padding:6px}
#searchHist div{padding:8px 10px;border-radius:8px;cursor:pointer;font-size:14px;display:flex;justify-content:space-between}
#searchHist div:hover{background:var(--hover)}
#searchHist .sh-del{opacity:0;color:var(--muted);padding:0 4px;border-radius:6px}
#searchHist div:hover .sh-del{opacity:1}
@media(hover:none){#searchHist .sh-del{opacity:.55}}
.viewcard{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:16px;margin-bottom:12px;box-shadow:var(--shadow)}
.viewcard h4{margin:0 0 10px}
.viewcard label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
.viewcard input,.viewcard select{width:100%;max-width:320px;box-sizing:border-box;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--input);color:var(--text);font-size:15px}
.setlayout{display:block;max-width:1240px;margin:0 auto;padding-right:176px;box-sizing:border-box}
.setwrap{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;min-width:0;align-items:stretch}
.setnav{position:fixed;right:22px;top:50%;transform:translateY(-50%);z-index:40;width:150px;box-sizing:border-box;display:flex;flex-direction:column;gap:2px;padding:10px 0 10px 22px;background:transparent;border:0;box-shadow:none}
.setnav::before{content:'';position:absolute;left:7px;top:14px;bottom:14px;width:2px;border-radius:99px;background:linear-gradient(180deg,transparent,var(--border) 18%,var(--border) 82%,transparent)}
.setnav button{text-align:left;background:none;border:0;border-radius:9px;padding:7px 10px;font-size:13px;color:var(--muted);cursor:pointer;white-space:nowrap;position:relative;transition:background .15s,color .15s}
.setnav button::before{content:'';position:absolute;left:-19px;top:50%;width:7px;height:7px;border-radius:50%;background:var(--bg);border:2px solid var(--border);transform:translateY(-50%);transition:all .18s}
.setnav button:hover{color:var(--text);background:linear-gradient(90deg,color-mix(in srgb,var(--hover) 65%,transparent),transparent)}
.setnav button:hover::before{border-color:var(--accent)}
.setnav button.on{color:var(--accent);background:linear-gradient(90deg,color-mix(in srgb,var(--accent-soft) 85%,transparent),transparent);font-weight:650}
.setnav button.on::before{background:var(--accent);border-color:var(--accent);box-shadow:0 0 0 4px color-mix(in srgb,var(--accent) 18%,transparent),0 0 14px color-mix(in srgb,var(--accent) 75%,transparent)}
.addprev{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--border);border-radius:12px;background:color-mix(in srgb,var(--accent-soft) 45%,transparent);margin-bottom:4px}
.addprev img{width:28px;height:28px;border-radius:8px;flex:none;background:var(--card)}
.addprev .dom{font-weight:650}
.addprev .cnt{font-size:12px}
#f_hint:not(:empty){display:inline-block;margin-top:8px;padding:4px 10px;border-radius:99px;background:var(--hover);font-size:12.5px}
.submodal{position:fixed;inset:0;z-index:60;background:rgba(15,23,42,.42);display:flex;align-items:center;justify-content:center;padding:18px;box-sizing:border-box}
.submodal-box{background:var(--bg);border:1px solid var(--border);border-radius:18px;box-shadow:0 24px 64px rgba(0,0,0,.28);width:min(880px,96vw);max-height:88vh;display:flex;flex-direction:column;overflow:hidden}
.submodal-head{display:flex;align-items:center;gap:10px;padding:14px 18px 10px}
.submodal-head h3{margin:0;font-size:1.05rem;flex:1}
.submodal-body{overflow-y:auto;padding:4px 18px 18px;min-height:0}
.submodal-body .acts button{white-space:nowrap}
.submodal-body .item .info{min-width:0}
@media(max-width:640px){.submodal{padding:8px}.submodal-box{max-height:94vh}.submodal-body{padding:4px 12px 14px}}
.setgroup{scroll-margin-top:84px}
.setwrap .viewcard{padding:16px 18px;margin:0;min-width:0;width:100%;height:100%;box-sizing:border-box}
.setwrap .setwide{grid-column:1/-1}
.setwrap .setgroup{grid-column:1/-1}
.setwrap .viewcard input{max-width:none}
.setwrap .setwide input[type=text],.setwrap .setwide input:not([type]){max-width:560px}
.setwrap .viewcard label{margin:10px 0 4px}
.setwrap .viewcard p{margin:6px 0}
.setgroup{margin:14px 2px -2px}
.setgroup:first-child{margin-top:0}
.setgroup h3{margin:0;font-size:1.02rem;display:flex;align-items:center;gap:8px}
.setgroup p{margin:3px 0 0;font-size:12.5px;color:var(--muted)}
.setrow{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:9px 0;border-top:1px solid var(--border)}
.setrow:first-of-type{border-top:0;padding-top:2px}
.setrow button{margin-left:auto}
.setbtns{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px;margin-top:10px}
.setbtns button{margin:0!important;width:100%}
.setwrap .guide{columns:2;column-gap:28px}
.setwrap .guide details{break-inside:avoid}
.scenefolders{max-height:148px;overflow-y:auto;border:1px solid var(--border);border-radius:10px;padding:4px;scrollbar-width:thin;background:var(--input)}
.scenefolders label{display:flex!important;align-items:center;gap:8px;margin:0!important;padding:3px 8px;border-radius:8px;cursor:pointer;color:var(--text)!important;font-size:13px!important;line-height:1.5}
.scenefolders label:hover{background:var(--hover)}
.scenefolders input{width:auto!important;max-width:none!important;flex:none;accent-color:var(--accent)}
.scenerow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;border:1px solid var(--border);border-radius:10px;padding:6px 10px;margin-bottom:6px;background:var(--input)}
.scenerow .danger{margin-left:auto;flex:none}
@media(max-width:1100px){.setlayout{display:flex;flex-direction:column;padding-right:0;min-width:0;max-width:100%}.setlayout>*{min-width:0;max-width:100%}.setwrap{width:100%}.setnav{position:sticky;order:-1;width:auto;flex-direction:row;overflow-x:auto;top:8px;right:auto;transform:none;z-index:30;margin-bottom:12px;padding:6px;background:color-mix(in srgb,var(--card) 72%,transparent);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);border:1px solid color-mix(in srgb,var(--border) 70%,transparent);border-radius:14px}.setnav::before{display:none}.setnav button{padding:5px 11px}.setnav button::before{display:none}}
@media(max-width:820px){.setwrap{grid-template-columns:minmax(0,1fr)}.setwrap .guide{columns:1}}
.swatches{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.swatches span{width:30px;height:30px;border-radius:50%;cursor:pointer;border:3px solid transparent;display:inline-block}
.swatches span.on{border-color:var(--text)}
.emojipick{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
.emojipick span{font-size:22px;cursor:pointer;padding:4px 6px;border-radius:8px;border:2px solid transparent}
.emojipick span.on{border-color:var(--accent);background:var(--accent-soft)}
table.imptable{width:100%;border-collapse:collapse;font-size:14px}
table.imptable td,table.imptable th{padding:8px 6px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
table.imptable select{padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--input);color:var(--text)}
.histwrap{width:100%;max-width:1100px;margin:0 auto;min-width:0}
.histcard{cursor:pointer;position:relative}
.histdel{position:absolute;top:10px;right:10px;border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:14px;padding:4px 8px;border-radius:8px;opacity:0;transition:opacity .15s}
.histcard:hover .histdel,.histdel:focus{opacity:1}
.histdel:hover{color:var(--danger,#e5484d);background:var(--hover)}
@media(hover:none){.histdel{opacity:.55}}
.histcard:hover{border-color:var(--accent);transform:translateY(-1px);box-shadow:var(--shadow)}
.histcard .histchev{position:absolute;right:44px;top:50%;transform:translateY(-50%);color:var(--faint);font-size:20px;transition:all .15s}
.histcard:hover .histchev{color:var(--accent);right:40px}
.checknote-head{cursor:pointer}
.cntchip{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;margin:2px 4px 2px 0;background:var(--hover)}
.cntchip.ok,.cntchip.rec{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.cntchip.blocked{background:var(--st-blocked-bg);color:var(--st-blocked-fg)}
.cntchip.unreachable{background:var(--st-unreach-bg);color:var(--st-unreach-fg)}
.cntchip.likely{background:var(--st-likely-bg);color:var(--st-likely-fg)}
.cntchip.dead{background:var(--st-dead-bg);color:var(--st-dead-fg)}
.cntchip.bad{background:var(--st-bad-bg);color:var(--st-bad-fg)}
.cntchip.dup{background:var(--st-dup-bg);color:var(--st-dup-fg)}
dialog.wide{width:min(680px,94vw)}
.chgwrap{max-height:58vh;overflow-y:auto;overflow-x:hidden;padding-right:2px}
.chggroup{font-weight:700;margin:14px 0 6px;font-size:14px}
.chgitem{display:flex;align-items:center;gap:8px;background:var(--bg);border:1px solid var(--border);
border-radius:10px;padding:8px 10px;margin:6px 0;min-width:0}
.chgitem .t{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px}
.chgitem .t a{color:var(--text);text-decoration:none}
.chgitem .t a:hover{color:var(--accent);text-decoration:underline}
.chgitem .dom{color:var(--muted);font-size:12px;white-space:nowrap}
.chgitem button{padding:4px 8px;min-height:28px;font-size:12px;flex:none}
.stbadge{flex:none;font-size:11px;padding:2px 8px;border-radius:99px;background:var(--hover);white-space:nowrap}
@media(max-width:700px){
#bottomnav{position:fixed;left:0;right:0;bottom:0;height:58px;display:flex;flex-direction:row;
justify-content:space-around;padding:4px 6px calc(4px + env(safe-area-inset-bottom));z-index:45;
background:var(--card);border-top:1px solid var(--border);box-shadow:0 -4px 18px rgba(0,0,0,.18)}
#bottomnav button{flex:1;height:48px;border:0;background:transparent;cursor:pointer;color:var(--muted);
font-size:17px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px}
#bottomnav button small{font-size:9.5px;line-height:1}
#bottomnav button.on{color:var(--accent);font-weight:700}
#bottomnav button.onv{color:#7c5cff;font-weight:700}
#collapseBtn{display:none}#expandBtn{display:none!important}.railpop{left:auto;right:8px;bottom:66px}
aside{display:flex;width:min(76vw,292px);position:fixed;left:0;top:0;bottom:58px;z-index:44;
height:auto;box-shadow:8px 0 28px rgba(0,0,0,.22);transform:translateX(-105%);visibility:hidden;
transition:transform .22s ease,visibility 0s .22s}
aside.show{transform:none;visibility:visible;transition:transform .22s ease}
aside.nopanel{display:none}
#sideScrim{display:block;position:fixed;inset:0;bottom:58px;z-index:43;background:rgba(10,14,22,.38);
opacity:0;pointer-events:none;transition:opacity .22s ease}
aside.show~#sideScrim{opacity:1;pointer-events:auto}
.drawerhead{display:flex;align-items:center;justify-content:space-between;flex:none;
padding:10px 8px 2px 16px;font-weight:700;font-size:15px}
.drawerhead button{width:40px;height:40px;border:0;border-radius:10px;background:var(--hover);
color:var(--text);font-size:17px;cursor:pointer}
#sideScroll{padding-top:4px}
.folder,.folder.sidenav,.sidehead.folderhead,.folder.real.d0{height:42px;min-height:42px;font-size:.95rem}
.folder .cnt{font-size:12px}
.sidestats{padding:6px 8px 2px}
.statgrid{gap:4px}
.statcard{padding:4px 1px 3px;border-radius:8px}
.statcard b{font-size:14px}
.statcard span{font-size:9px}
.statwide{margin-top:4px;padding:4px 6px}
.sidefoot{gap:6px;padding:6px 8px}
.sidefoot button{height:40px;min-height:40px;font-size:14px}
#settingsBtn{display:none}
.layout{flex-direction:row}main{width:100%;padding:12px 12px 110px}
#batchbar{bottom:70px;left:8px;right:8px;max-width:none}
.grip{display:none}.item{padding:13px}.acts button{min-height:40px;min-width:40px;padding:8px 10px}
header h1{font-size:15px}.brand{--brand-indent:23px}.stats{padding:10px 12px 0}
/* 手机做减法：查找/添加优先，顶栏紧凑，次要入口藏起 */
header{padding:8px 12px;gap:8px}
header .stats,header .modebtns{display:none!important}
.headright{margin-left:auto}
.headright .primary{min-height:40px;padding:8px 14px}
.searchwrap{flex:1 1 100%}
header input[type=search]{min-height:44px;font-size:16px}
input,select,textarea{font-size:16px}
#banner{margin:10px 12px 0;padding:8px 12px;font-size:13px}
.dashgrid{display:flex;flex-direction:column;gap:12px;align-items:stretch}
.dashcard{height:auto;width:100%;box-sizing:border-box;align-self:stretch}
.freqph{display:none}
#banner{flex-wrap:nowrap;font-size:12.5px}
#banner .checkline{flex:none}
.mode-cards .item a{min-height:0}
.item{padding:10px 12px}
.dashcard.mobfold>*:not(h4){display:none!important}
.dashcard.mobfold{padding:12px 14px}
.dashcard.mobfold h4{margin:0;min-height:32px;cursor:pointer}
.dashcard.mobfold h4 .more,.dashcard.mobfold h4 .ranktoggle,.dashcard.mobfold h4 .hotselwrap{display:none!important}
.dashcard.mobfold h4::after{content:'展开 ▸';margin-left:auto;font-size:12px;color:var(--accent);font-weight:500;flex:none}
#addBmBtn,#homeModBtn{opacity:.95}
#draghint{display:none!important}
.toolbar .trow{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}
.toolbar .trow::-webkit-scrollbar{display:none}
.toolbar .trow>span[style*="visibility:hidden"]{display:none}
.fchips,.sortchips{flex-wrap:nowrap}
.fchips button,.sortchips button{min-height:36px;flex:none}
.starbtn{opacity:.55;min-width:36px;min-height:36px;padding:6px}
.item input[type=checkbox]{width:20px;height:20px;flex:none}
.folder{height:42px;min-height:42px}
dialog{width:calc(100vw - 24px);max-width:calc(100vw - 24px);max-height:88dvh;overflow-y:auto}
.hm_move{display:inline-flex!important;min-width:36px;min-height:36px;align-items:center;justify-content:center;padding:4px}
#ctxmenu div{min-height:42px}
/* 手机文件夹列表简化：标题/数量/返回清楚，筛选排序一行，批量不常驻，卡片紧凑行 */
#banner .checkline{display:none}
#banner:has(>.checkline:only-child){display:none}
#pagehead{gap:8px;margin:0 0 8px}
#pagehead h2{font-size:18px}
#pagehead .phsub:not(.warnnote){display:none}
#pagehead .backhome{height:30px;min-height:30px;padding:0 11px}
.toolbar{flex-direction:row;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;gap:14px;margin-bottom:8px;padding-bottom:2px}
.toolbar::-webkit-scrollbar{display:none}
.toolbar .trow{flex:none;width:auto;overflow:visible}
.toolbar .tlabel{display:none}
.fchips button,.sortchips button{min-height:32px;padding:4px 11px;font-size:12.5px}
body:not(:has(.item.sel)) .toolbar .trow:first-child>label{display:none}
#list:not(:has(.item.sel)) .item input[type=checkbox]{display:none}
.item .starbtn:not(.on){display:none}
.mode-cards{grid-template-columns:1fr;gap:8px}
.mode-cards .item{flex-direction:row;align-items:center;padding:10px 12px;height:auto;gap:10px}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:0}

.mode-cards .acts{position:static;flex:none;margin-left:auto}
.mode-cards .item a{-webkit-line-clamp:1}
.item .info{flex:1;min-width:0}
.item .meta .metaline:last-child{display:none}
.mode-list .item,.mode-compact .item{padding-left:12px;gap:6px}
.mode-list .starbtn,.mode-compact .starbtn{position:static;transform:none;width:auto;flex:none}
.mode-list .starbtn:hover,.mode-compact .starbtn:hover{transform:scale(1.15)}
.mode-list .item input[type=checkbox],.mode-compact .item input[type=checkbox]{position:static;transform:none;flex:none;margin:0}
main{padding-bottom:calc(84px + env(safe-area-inset-bottom))}}
.hm_move{display:none}
/* 展开不跳：展开时卡高锁定为展开前高度（JS 内联 height），多出的内容在卡内滚动，
   其他卡片位置/DOM 不动；未锁定时仍按原 max-height 限高 */
.dashcard.expanded{display:flex;flex-direction:column}
.dashcard.expanded>*{flex-shrink:0}
.dashcard.expanded .modlist,.dashcard.expanded .iconwall,.dashcard.expanded .domchips{flex:1 1 auto;min-height:0;overflow-y:auto;align-content:start}
.dashcard.expanded #hotBody{flex:1 1 auto;min-height:0;display:flex;flex-direction:column}
.dashcard.expanded[data-mod=weather_today] #weatherTodayBody{flex:1 1 auto;min-height:0;overflow-y:auto;scrollbar-width:thin}
.dashcard.expanded[data-mod=calendar],.dashcard.expanded[data-mod=stickies]{overflow-y:auto;scrollbar-width:thin}
/* 紧凑/列表行首只保留一套控件：星标+选择框在流内排布，不与图标标题重叠 */
.mode-list .item,.mode-compact .item{padding-left:12px;gap:6px}
.mode-list .starbtn,.mode-compact .starbtn{position:static;transform:none;width:auto;flex:none}
.mode-list .starbtn:hover,.mode-compact .starbtn:hover{transform:scale(1.15)}
.mode-list .item input[type=checkbox],.mode-compact .item input[type=checkbox]{position:static;transform:none;flex:none;margin:0}
.mode-cards{align-items:stretch}
.mode-cards .item:has(.starbtn) .fav,.mode-cards .item:has(.starbtn) .favletter{margin-top:27px}
.mode-cards .item{height:100%;box-sizing:border-box}
/* 卡片横向版：左图标列固定宽，右标题/备注/域名路径；星标/选择/⋯悬浮角落不占行。
   长标题最多2行省略（悬停title看全名），不撑高、不挤备注域名；右上角由⋯占位不再空。 */
@media(min-width:701px){
.mode-cards .item{flex-direction:row;align-items:stretch;gap:10px;padding:10px 12px;height:100%}
.mode-cards .fav,.mode-cards .favletter{width:32px;height:32px;flex:none;margin-top:1px!important;font-size:16px}
.mode-cards .info{flex:1;min-width:0;width:auto;padding-right:26px;display:flex;flex-direction:column}
.mode-cards .item a{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.7em!important;line-height:1.35;word-break:break-word}
.mode-cards .starbtn{position:absolute;top:0;left:1px;z-index:3;font-size:15px;padding:1px;line-height:1;background:var(--card);border-radius:99px}
.mode-cards .item input[type=checkbox]{position:absolute;top:auto;bottom:4px;left:4px;z-index:3;width:15px;height:15px;margin:0}
.mode-cards .acts{position:absolute;top:6px;right:6px;z-index:3}
.mode-cards .grip{position:absolute;top:auto;bottom:4px;right:8px;z-index:2;padding:0}
.mode-cards .seltag{top:auto;bottom:6px;right:30px}
.mode-cards .meta{margin-top:auto;padding-top:2px}
.mode-cards .metaline{flex-wrap:nowrap;max-width:100%}
.mode-cards .metaline .mpath{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.mode-cards .notesum{max-width:100%}
}
.sideversion{text-align:center;color:var(--muted);font-size:11px;padding:2px 0 8px;opacity:.8}
</style></head><body>
<header>
<div class="brand"><h1 id="apptitle" title="书途同归 Markway"><span class="brandicon">🔖</span>书途同归</h1><div id="clock" aria-label="当前时间"></div></div>
<button id="menubtn" class="iconbtn" title="文件夹"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg></button>
<span class="searchwrap"><input type="search" id="q" name="bm-search-q" readonly onfocus="this.removeAttribute('readonly')" placeholder="搜索书签 · Ctrl+K" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" title="布尔：工具 not 失效、邮箱 or 邮件；前缀：/g Google、/b 百度、/gh GitHub；domain:/status:/folder: 组合" autocomplete="off"><div id="engines">
<button data-eng="bm" class="on" title="在书签里搜">🔖 书签</button><button data-eng="/g" title="Google 搜">Google</button><button data-eng="/b" title="百度搜">百度</button><button data-eng="/gh" title="GitHub 搜">GitHub</button><span id="inclTrashSlot"></span></div><div id="searchHist"></div></span>
<div id="palette"><div id="paletteBox"><input id="paletteInput" placeholder="搜书签、文件夹、功能…（拼音首字母也行）" autocomplete="off">
<div id="paletteList"></div><div id="paletteFoot"><span>↑↓ 选择</span><span>Enter 打开</span><span>Esc 关闭</span><span>Ctrl+K 唤出</span></div></div></div>
<div class="headright"><div class="stats" id="stats"></div>
<span class="modebtns" id="modebtns" title="显示方式：卡片 / 列表 / 紧凑 / 导航（全局可用，按页面记住）">
<button data-mode="cards" title="卡片">▦</button><button data-mode="list" title="列表">☰</button>
<button data-mode="compact" title="紧凑">≡</button><button data-mode="title" title="导航">🧭</button></span>
<button class="primary" onclick="openAdd()">+ 书签</button></div>
</header>
<div id="banner"></div>
<div class="layout"><aside id="side"><div class="drawerhead"><span>文件夹</span><button onclick="$('side').classList.remove('show')" aria-label="关闭文件夹">✕</button></div><div id="sideScroll"></div>
<div class="sidestats" id="sideStats"></div>
<div class="sidefoot">
<button id="fontBtn" onclick="railPop('fontPop',event)" title="字号"><span style="font-weight:700">A</span><small>字号</small></button>
<button id="themeBtn" onclick="railPop('themePop',event)" title="主题颜色">🎨<small>主题</small></button>
<button id="settingsBtn" onclick="pick('settings')" title="设置">⚙️<small>设置</small></button>
<button id="collapseBtn" onclick="togglePanel()" title="折叠侧边栏">⮜<small>折叠</small></button>
</div>
<div class="sideversion" title="当前版本">v1.0.0</div>
<div class="railpop" id="fontPop"><div class="railpop-t">字号</div>
<button data-font="small" onclick="setFont('small')">小</button>
<button data-font="medium" onclick="setFont('medium')">中</button>
<button data-font="large" onclick="setFont('large')">大</button></div>
<div class="railpop" id="themePop"><div class="railpop-t">主题颜色</div>
<button data-theme="auto" onclick="setTheme('auto')">🌓 跟随系统</button>
<button data-theme="light" onclick="setTheme('light')">☀️ 浅色</button>
<button data-theme="dark" onclick="setTheme('dark')">🌙 深色</button>
<button data-theme="sepia" onclick="setTheme('sepia')">📜 纸质米色</button>
<button data-theme="mist" onclick="setTheme('mist')">🌫 雾蓝</button>
<button data-theme="forest" onclick="setTheme('forest')">🌲 墨绿</button>
<button data-theme="clay" onclick="setTheme('clay')">🏺 暖陶</button></div>
</aside>
<div id="sideScrim" onclick="$('side').classList.remove('show')"></div>
<div id="edgeHover"></div><button id="expandBtn" onclick="togglePanel()" title="折叠侧边栏">⮜</button>
<nav id="bottomnav">
<button data-panel="home" onclick="railGo('home')"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3 10.5 9-7.5 9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/><path d="M9.5 21v-6h5v6"/></svg><small>首页</small></button>
<button data-panel="folders" onclick="railGo('folders')"><svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg><small>文件夹</small></button>
<button data-panel="settings" onclick="railGo('settings')">⚙️<small>设置</small></button>
</nav><main>
<div id="pagehead"></div>
<div class="toolbar" id="toolbar"><div class="trow"><label style="cursor:pointer;white-space:nowrap"><input type="checkbox" id="selall"> 全选</label>
<span id="listinfo" style="display:none"></span>
<input type="hidden" id="statusFilter" value="all"><span class="fchips" id="fchips">
<button data-v="all" onclick="chipFilter('all')">全部</button><button data-v="ok" onclick="chipFilter('ok')">正常</button>
<button data-v="bad" onclick="chipFilter('bad')">异常</button><button data-v="dead" onclick="chipFilter('dead')">失效</button>
<button data-v="blocked" onclick="chipFilter('blocked')">被拦截</button><button data-v="dup" onclick="chipFilter('dup')">重复</button><button data-v="noted" onclick="chipFilter('noted')">💬 有备注</button></span></div>
<div class="trow tright"><input type="hidden" id="sortSel" value="default">
<select id="sortPick" title="排序方式" onchange="pickSort(this.value)">
<option value="default">手动排序</option><option value="title">按名称</option>
<option value="created">按添加时间</option><option value="open_count">按打开次数</option></select>
<button id="sortDirBtn" title="切换升序/降序" onclick="pickSort($('sortSel').value)">↓</button>
<select id="groupSel" title="分组维度"><option value="folder">按文件夹分组</option>
<option value="time">按时间分组</option><option value="domain">按域名分组</option>
<option value="none">不分组</option></select>
<span id="draghint" style="display:none"></span></div></div>
<div id="dash"></div><div id="list"></div></main></div>
<div id="batchbar"><span id="batchinfo"></span>
<span class="movewrap" id="moveWrap"><button type="button" id="moveBtn" onclick="toggleMoveMenu(event)" title="选择移动到的文件夹"><span id="moveLabel">选择文件夹</span><span class="movecaret">▾</span></button><span id="moveMenu"></span></span><select id="moveTarget" style="display:none"></select><button class="primary" id="batchMoveBtn" onclick="batchMove()">移动到</button>
<button id="batchBack" onclick="batchMoveBackOrig()" style="display:none">↩ 移回原分组</button>
<button id="batchOk" onclick="batchMarkNormal()" title="把选中的异常书签手动标注为正常，后续检查不再判失效">✅ 标注正常</button>
<button id="batchCheck" onclick="checkSelected()">🩺 检测选中</button>
<button id="batchToPrivate" onclick="batchMoveToPrivate()" style="display:none">🪐 移入神秘星球</button>
<button id="batchFromPrivate" onclick="batchMoveFromPrivate()" style="display:none">↩ 移出神秘星球</button>
<button id="batchOpenBtn" onclick="batchOpen()">↗ 批量打开</button>
<button class="danger" id="batchDelBtn" onclick="batchDelete()">批量删除</button>
<button onclick="clearSel()">取消选择</button></div>
<div id="checkFloat"><div class="cf-panel" id="cfPanel"></div>
<button type="button" class="cf-pill" id="cfPill" onclick="cfPillClick()"><span id="cfText">🩺 检测中</span><span class="cf-x" title="关闭" onclick="event.stopPropagation();closeCheckFloat()">✕</span></button></div>
<div id="ctxmenu"></div><div id="toasts"></div>
<dialog id="dlg"><h3 id="dlgTitle" style="margin:0"></h3><div id="dlgBody"></div>
<div class="row"><button id="dlgCancel" onclick="closeDlg()">取消</button>
<button class="primary" id="dlgOk">保存</button></div></dialog>
<dialog id="cfm"><h3 id="cfmTitle" style="margin:0">确认</h3><div id="cfmBody"></div>
<div class="row"><button id="cfmCancel" onclick="cfmDone(false)">取消</button>
<button class="primary" id="cfmOk" onclick="cfmDone(true)">确定</button></div></dialog>
<script>
let privateUnlocked=false,privateItems=[],privateTrash=[],privateFolders=[],privateTimer=null,titleClicks=0;
let tree=[],hash='',statuses={},meta={},curFolder='all',selected=new Set(),lastSelIdx=null,dragId=null,randomIds=null,reviewSkip=new Set();
let sceneMode=null;
const MODES=['cards','list','compact','title'];
function displayMode(){let by={};try{by=JSON.parse(localStorage.bm_display_by||'{}')}catch(e){}
const m=by[curFolder]||localStorage.bm_display||localStorage.bm_density||localStorage.bm_view||'cards';
return MODES.includes(m)?m:'cards'}
function setDisplay(m){let by={};try{by=JSON.parse(localStorage.bm_display_by||'{}')}catch(e){}
by[curFolder]=m;localStorage.bm_display_by=JSON.stringify(by);localStorage.bm_display=m;render()}
function syncModeBtns(){const m=displayMode();document.querySelectorAll('#modebtns button').forEach(b=>b.classList.toggle('on',b.dataset.mode===m))}
let collapsed=new Set(JSON.parse(localStorage.bm_collapsed||'["失效待恢复","回收站"]'));
const $=id=>document.getElementById(id), dlg=$('dlg');
const BADGE={dead:['失效','b-dead'],likely_dead:['大概率失效','b-likely_dead'],
unreachable:['连不上','b-unreachable'],blocked:['被拦截','b-blocked']};
function esc(s){return (s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
// ===== 文件夹图标：统一 SVG（展开/闭合两态，颜色随主题；自定义 emoji/颜色保留）=====
const FOLDER_PATH_CLOSED='M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z';
const FOLDER_PATH_OPEN='m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v2';
function folderSvg(open,color){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${color?` style="color:${color}"`:''}><path d="${open?FOLDER_PATH_OPEN:FOLDER_PATH_CLOSED}"/></svg>`}
function inboxSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></svg>`}
function trashSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6M14 11v6"/></svg>`}
function homeSvg(color){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"${color?` style="color:${color}"`:''}><path d="m3 10.5 9-7.5 9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/><path d="M9.5 21v-6h5v6"/></svg>`}
function allSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/></svg>`}
function pinSvg(){return `<svg class="fsvg" viewBox="0 0 24 24" fill="currentColor" fill-opacity=".13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 3h6l1 7 3 3H5l3-3z"/><path d="M12 13v8"/></svg>`}

function toast(msg,err){const box=$('toasts');
[...box.children].forEach(x=>{if(x.dataset.msg===msg){clearTimeout(x._timer);x.remove()}});
while(box.children.length>=3)box.firstChild.remove();
const t=document.createElement('div');t.className='toast'+(err?' err':'');t.dataset.msg=msg;
t.textContent=msg;
if(!err&&/已|顺序/.test(msg)){const b=document.createElement('button');b.textContent='撤销';
b.onclick=async()=>{t.remove();if(await mutate('undo',{}))toast('已撤销')};t.appendChild(b)}
box.appendChild(t);t._timer=setTimeout(()=>t.remove(),6000)}
function domainOf(url){try{return new URL(url).hostname}catch(e){return ''}}
function faviconHtml(b){const d=domainOf(b.url);let origin='';
try{origin=new URL(b.url).origin}catch(e){}
const letter=esc((d||b.title||'?').replace(/^www\./,'').charAt(0)||'?');
if(!origin||!/^https?:/.test(b.url))return `<span class="favletter">${letter}</span>`;
return `<img class="fav" src="${esc(origin)}/favicon.ico" alt="" loading="lazy"
onerror="this.outerHTML='<span class=\\'favletter\\'>${letter}</span>'">`}
function tickClock(){const el=$('clock');if(!el)return;const d=new Date(),p=n=>String(n).padStart(2,'0');
el.textContent=`${d.getMonth()+1}月${d.getDate()}日 周${'日一二三四五六'[d.getDay()]} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`}
tickClock();setInterval(tickClock,1000);
async function load(){const r=await fetch('/api/data');if(r.status===401){location.reload();return}
const d=await r.json();tree=d.tree;hash=d.hash;statuses=d.statuses||{};window._trashCount=(privateUnlocked&&typeof d.trash_count==='number')?d.trash_count:0;
sceneMode=d.scene||null;document.body.classList.toggle('readonly',!!sceneMode);
if(sceneMode){const t=$('apptitle');if(t&&!t.querySelector('.scenebadge'))t.insertAdjacentHTML('beforeend',`<span class="scenebadge">👀 只读 · ${esc(sceneMode.name||'')} / ${esc(sceneMode.folder_title||'')}</span>`)}
try{meta=await (await fetch('/api/meta')).json()}catch(e){meta={}}
const dg=dupUrls().size;
if(!sceneMode&&(meta.dup_known===undefined||dg<meta.dup_known)){meta.dup_known=dg;
fetch('/api/dup-ack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({count:dg})})}
// 刷新恢复的视图若已不存在/只读模式不允许，回首页
const _specialViews=['all','root','settings','history','activity','backups','import','starred','frequent','never_opened','recent_add','recent_open','random','source_follow'];
if(curFolder!=='private'&&!_specialViews.includes(curFolder)&&!curFolder.startsWith('domain:')&&!findFolder(curFolder)){homeMode=true;curFolder='all'}
if(sceneMode&&['settings','history','activity','backups','import','private'].includes(curFolder)){homeMode=true;curFolder='all'}
render()}
function folders(){const out=[{id:'root',title:'未分组（根目录）',depth:0,path:[]}];
(function walk(nodes,depth,path){for(const n of nodes)if(n.type==='folder'){
out.push({id:n.id,title:n.title,depth:depth+1,path:[...path,n.title]});walk(n.children,depth+1,[...path,n.title])}})(tree,0,[]);return out}
const SPECIAL_FOLDERS=['回收站','失效待恢复','重复副本','神秘星球','确认失效','大概率失效'];
function normalFolders(){return folders().filter(f=>f.id!=='root'&&!f.path.some(t=>SPECIAL_FOLDERS.includes(t)))}
function noTrashFolders(){return folders().filter(f=>!f.path.includes('回收站'))}
function countBookmarks(nodes){let n=0;for(const x of nodes){if(x.type==='bookmark')n++;else n+=countBookmarks(x.children)}return n}
function allBookmarks(){const out=[];(function walk(nodes,path,fid){for(const n of nodes){
if(n.type==='bookmark')out.push({...n,path:path.join(' / '),folderId:fid});
else walk(n.children,[...path,n.title],n.id)}})(tree,[],'root');return out}
function normUrl(u){try{const x=new URL(u);let host=x.hostname.replace(/^www\./,'');
let path=x.pathname.replace(/\/+$/,'')||'/';
const keep=[...x.searchParams].filter(([k])=>!/^(utm_|spm|from|ref|share)/i.test(k)).sort();
return host+path+(keep.length?'?'+new URLSearchParams(keep):'')}catch(e){return u}}
function isBadPath(b){return b.path.startsWith('失效待恢复')||b.path.startsWith('重复副本')||b.path.startsWith('回收站')}
function dupUrls(){const c={};for(const b of allBookmarks()){if(isBadPath(b))continue;const k=normUrl(b.url);c[k]=(c[k]||0)+1}
return new Set(Object.keys(c).filter(u=>c[u]>1))}
function renderStats(){const allAll=allBookmarks(),dups=dupUrls();
const dupN=allAll.filter(b=>b.path.startsWith('重复副本')).length;
const all=allAll.filter(b=>!b.path.startsWith('重复副本'));
const ok=all.filter(b=>statuses[b.url]==='ok').length;
const bad=all.filter(b=>BADGE[statuses[b.url]]).length;
const dupCount=all.filter(b=>!isBadPath(b)&&dups.has(normUrl(b.url))).length;
const sf=$('statusFilter').value;
const chip=(v,label,n)=>`<span class="chip ${sf===v?'on':''}" onclick="setFilter('${v}')">${label} <b>${n}</b></span>`;
const pend=meta.pending_changes;const pendN=pend?(pend.new_dead||[]).length+(pend.recovered||[]).length:0;
const cats=tree.filter(n=>n.type==='folder'&&n.title!=='重复副本').length;
const dead=all.filter(b=>statuses[b.url]==='dead').length;
const deadZone=all.filter(b=>b.path.startsWith('失效待恢复')).length;
const normalN=all.length-deadZone;
$('sideStats').innerHTML=`<div class="statgrid" title="共 ${all.length} 条（不含重复副本 ${dupN} 条）">
<div class="statcard"><b>${all.length}</b><span>书签</span></div>
<div class="statcard"><b>${cats}</b><span>分类</span></div>
<div class="statcard bad clickable" onclick="setFilter('bad')" title="点击查看异常"><b>${bad}</b><span>异常</span></div>
<div class="statcard dead clickable" onclick="setFilter('dead')" title="点击查看失效"><b>${dead}</b><span>死链</span></div></div>
${dupCount?`<div class="statwide clickable" onclick="setFilter('dup')" title="点击查看重复">🔁 待处理重复 <b>${dupCount}</b></div>`:''}
${dupN?`<div class="statwide" title="重复的多余副本，原分类已保留一份，不计入总数">🔁 重复副本 <b>${dupN}</b> 条 · 不计总数</div>`:''}
${privateUnlocked&&curFolder==='private'?`<div class="statwide">🗑 回收站 <b>${privateTrash.length}</b> 条</div>`:''}`;
$('stats').innerHTML=`<span class="chip ${curFolder==='history'?'on':''}" onclick="pick('history')" title="定期链接检查记录">🩺 检查${pendN?` <span class="badge b-likely_dead">${pendN} 待处理</span>`:''}</span>`}
function chipFilter(v){lastSelIdx=null;selected.clear();$('statusFilter').value=v;
if(v==='dup'){homeMode=false;curFolder='all'}render()}
function syncSelAll(items){const el=$('selall');if(!el)return;
const n=items.filter(b=>selected.has(b.id)).length;
el.checked=items.length>0&&n===items.length;
el.indeterminate=n>0&&n<items.length;
el.title=items.length?`全选当前筛选结果（${items.length} 条）`:'当前没有可选项'}
function syncChips(){const v=$('statusFilter').value;document.querySelectorAll('#fchips button').forEach(b=>b.classList.toggle('on',b.dataset.v===v))}
function setFilter(v){$('statusFilter').value=v;homeMode=false;curFolder='all';render()}
function filterByStatus(st){if(dlg.open){dlg._snap=undefined;dlg.close()}setFilter(st)}
function sideOpen(){try{return {smart:true,folders:true,domains:false,more:false,
...JSON.parse(localStorage.bm_side_open||'{}')}}catch(e){
return {smart:true,folders:true,domains:false,more:false}}}
function toggleSide(k){const o=sideOpen();o[k]=!o[k];
localStorage.bm_side_open=JSON.stringify(o);renderSide()}
let panel='folders'; // 侧边栏内容：folders=真实文件夹树 / views=智能视图+按域名
let homeMode=true; // true=仪表盘首页；点文件夹/视图后切到对应列表，面板保持
let panelCollapsed=localStorage.bm_panel_collapsed==='1'; // 手动折叠，记住状态，默认展开
function setPanel(p){panel=p;localStorage.bm_panel=p}
function togglePanel(){if(window.innerWidth<=700){$('side').classList.toggle('show');return}
panelCollapsed=!panelCollapsed;
localStorage.bm_panel_collapsed=panelCollapsed?'1':'0';renderSide()}
function clearSearchState(){$('q').value='';$('statusFilter').value='all';selected.clear();lastSelIdx=null;
const sh=$('searchHist');if(sh)sh.style.display='none';
const en=$('engines');if(en)en.classList.remove('show');
if(document.activeElement===$('q'))$('q').blur();hideMoveMenu()}
function goHome(){homeMode=true;curFolder='all';setPanel('folders');
clearSearchState();
$('side').classList.remove('show');window.scrollTo(0,0);render()}
function showViews(){goHome()}
function showFolders(){setPanel('folders');panelCollapsed=false;
localStorage.bm_panel_collapsed='0';
if(window.innerWidth<=700)$('side').classList.add('show');renderSide()}
function railGo(p){ // 移动端底部导航
if(p==='home')goHome();
else if(p==='settings')pick('settings');
else if(p==='folders'){if(window.innerWidth<=700&&$('side').classList.contains('show'))$('side').classList.remove('show');else showFolders()}
else if(p==='views')showViews()}
function renderSide(){const dupNode=tree.find(n=>n.type==='folder'&&n.title==='重复副本');const total=countBookmarks(tree)-(dupNode?countBookmarks(dupNode.children):0);
const rootCount=tree.filter(n=>n.type==='bookmark').length;
const pend=meta.pending_changes;const pendN=pend?(pend.new_dead||[]).length+(pend.recovered||[]).length:0;
const open=sideOpen();
const inboxNode=tree.find(n=>n.type==='folder'&&n.title==='📥 先收着');
const inboxN=inboxNode?countBookmarks(inboxNode.children):0;
const smart=(id,label)=>`<div class="folder smart ${curFolder===id?'active':''}" onclick="pick('${id}')">✦ ${label}</div>`;
const head=(k,title,tag)=>`<div class="sidehead acc" onclick="toggleSide('${k}')" title="点击展开/收起">
<span class="arrow">${open[k]?'▾':'▸'}</span>${title}<span class="synctag">${tag}</span></div>`;
const hs=folderStyle('__home__'),fs2=folderStyle('__folders__');
let h=`<div class="folder sidenav ${homeMode?'active':''}" onclick="goHome()" oncontextmenu="return navCtx(event,'__home__')" title="智能视图聚合页（右键可改名/颜色/图标）"><span class="arrow"></span><span class="fname"><span class="fic">${hs.icon?esc(hs.icon):homeSvg(hs.color)}</span><span class="ftitle">${esc(hs.title||'首页')}</span></span></div>`;
h+=`<div class="folder sidenav ${!homeMode&&curFolder==='all'?'active':''}" onclick="pick('all')" title="全部书签（不含重复副本）"><span class="arrow"></span><span class="fname"><span class="fic">${allSvg()}</span><span class="ftitle">全部书签</span></span><span class="cnt">${total}</span></div>`;
h+=`<div class="sidehead folderhead" oncontextmenu="return navCtx(event,'__folders__')" title="真实文件夹（右键可改颜色）"><span class="arrow"></span><span class="fname"><span class="fic">${folderSvg(true,fs2.color)}</span><span class="ftitle">文件夹</span></span><span class="synctag">同步书签栏</span>${(()=>{let c={};try{c=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(e){}
const anyCol=Object.values(c).some(Boolean);
return `<button class="newfolder foldbtn" onclick="event.stopPropagation();expandAllFolders(${anyCol?'false':'true'})" title="${anyCol?'展开全部文件夹':'收起全部子文件夹（只留一级）'}">${anyCol?'展开':'收起'}</button>`})()}<button class="newfolder" onclick="openAddFolder()" title="新建文件夹">＋ 新建</button></div>`;
if(rootCount>0||(!homeMode&&curFolder==='root'))h+=`<div class="folder real d0 ${!homeMode&&curFolder==='root'?'active':''}" data-fid="root" title="直接放在书签栏根目录、没进文件夹的书签" onclick="pick('root')"><span class="arrow"></span><span class="fname"><span class="fic" style="color:var(--muted)">${pinSvg()}</span> 未分组（根目录）</span><span class="cnt">${rootCount}</span><span class="ops"></span></div>`;
const collapsed=(()=>{try{return JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(e){return{}}})();
const walk=(nodes,depth,ancLast=[])=>{const sibs=nodes.filter(n=>n.type==='folder');sibs.forEach((n,idx)=>{
const isLast=idx===sibs.length-1;
const st=folderStyle(n.id),isInbox=n.title==='📥 先收着',isTrash=n.title==='回收站';const dispTitle=isInbox?'先收着':n.title;
const stateColor={'失效待恢复':'var(--st-dead)','重复副本':'var(--st-dup)','回收站':'var(--faint)','待看':'var(--st-unreach)'}[n.title];
const hasSub=n.children.some(c=>c.type==='folder'),isCol=!!collapsed[n.id];
const dispIcon=st.icon?esc(st.icon):isInbox?inboxSvg():isTrash?trashSvg():folderSvg((hasSub&&!isCol)||(!homeMode&&curFolder===n.id),st.color);
const dotColor=stateColor||(st.icon?st.color:'');
let guides='';for(let i=0;i<depth;i++){const own=i===depth-1;const last=own?isLast:ancLast[i];
if(own||!last)guides+=`<span class="guide ${own?'own':''} ${last?'last':''}" style="left:${21+i*18}px"></span>`}
h+=`<div class="folder real d${Math.min(depth,2)} ${depth?'sub':''} ${isInbox?'inbox':''} ${!homeMode&&curFolder===n.id?'active':''}" data-fid="${n.id}" style="--d:${depth};padding-left:${4+depth*18}px" onclick="pick('${n.id}')" oncontextmenu="return folderCtx(event,'${n.id}')" title="${esc(n.title)}（真实文件夹，同步书签栏；右键可新建子文件夹/颜色/图标）">${guides}
<span class="arrow" ${hasSub?`onclick="event.stopPropagation();toggleFolder('${n.id}')" title="${isCol?'展开子文件夹':'折叠子文件夹'}"`:''}>${hasSub?(isCol?'▸':'▾'):''}</span><span class="fname">${dotColor?`<span class="fdot" style="background:${dotColor}"></span>`:''}<span class="fic"${isTrash&&!st.icon?' style="color:var(--muted)"':''}>${dispIcon}</span><span class="ftitle">${esc(dispTitle)}</span></span><span class="cnt">${countBookmarks(n.children)}</span><span class="ops"><span title="删除文件夹（改名/颜色请右键）" onclick="event.stopPropagation();delFolder('${n.id}')">🗑</span></span></div>`;
if(!isCol)walk(n.children,depth+1,[...ancLast,isLast])})};
const SPECIAL=['失效待恢复','重复副本','回收站'];
walk(tree.filter(n=>!SPECIAL.includes(n.title)),0);
if(privateUnlocked)h+=`<div class="folder d0 planet-nav ${curFolder==='private'?'active':''}" onclick="enterPrivate()" title="神秘星球（解锁期内可随时回来，不同步浏览器）"><span class="arrow"></span><span class="fname"><span class="fic">🪐</span><span class="ftitle">神秘星球</span></span><span class="planet-tag">不同步</span><span class="cnt">${privateItems.length}</span><span class="ops"></span></div>`;
h+='<div class="side-special"><div class="side-special-t">❄ 冷宫区</div>';
walk(tree.filter(n=>n.title==='失效待恢复'),0);
walk(tree.filter(n=>n.title==='重复副本'),0);
h+='</div>';
$('sideScroll').innerHTML=h;
document.querySelectorAll('.folder[data-fid]').forEach(el=>{
el.addEventListener('dragover',e=>{if(dragId){e.preventDefault();el.classList.add('dragover')}});
el.addEventListener('dragleave',()=>el.classList.remove('dragover'));
el.addEventListener('drop',async e=>{e.preventDefault();el.classList.remove('dragover');
if(dragId&&await mutate('move_bookmarks',{ids:[dragId],folder_id:el.dataset.fid}))toast(el.dataset.fid==='root'?'已移到未分组':'已移动到该文件夹')})});
document.querySelectorAll('.folder.smart:not([data-fid])').forEach(el=>{
el.addEventListener('dragover',e=>{if(dragId)e.preventDefault()});
el.addEventListener('drop',e=>{e.preventDefault();
if(dragId)toast('这是网页视图，不能放书签；请切到左侧文件夹再拖放',true)})});
const sideEl=$('side');
sideEl.classList.remove('viewpanel');
sideEl.classList.toggle('nopanel',panelCollapsed);
const eb=$('expandBtn');if(eb){eb.textContent='⮞';eb.title='展开侧边栏';eb.style.display=(panelCollapsed||window.innerWidth<=700)?'flex':'none'}
const sb=$('settingsBtn');if(sb)sb.classList.toggle('on',curFolder==='settings');
document.querySelectorAll('#bottomnav button[data-panel]').forEach(b=>{
const p=b.dataset.panel;
const on=p==='home'?homeMode:p==='settings'?curFolder==='settings':(panel===p&&!homeMode);
b.className=on?(p==='views'?'onv':'on'):''});
const _prevMove=$('moveTarget').value;
$('moveTarget').innerHTML=noTrashFolders().map(f=>`<option value="${f.id}">${'　'.repeat(f.depth)}${esc(f.title)}</option>`).join('');
if([...$('moveTarget').options].some(o=>o.value===_prevMove))$('moveTarget').value=_prevMove;
renderMoveMenu();
const _hb=document.querySelector('#bottomnav button[data-panel=home] small');if(_hb)_hb.textContent=folderStyle('__home__').title||'首页';
const _eh=$('edgeHover');if(_eh)_eh.style.display=(panelCollapsed&&window.innerWidth>700)?'block':'none'}
function toggleFolder(id){let c={};try{c=JSON.parse(localStorage.bm_folder_collapsed||'{}')}catch(e){}
c[id]=!c[id];localStorage.bm_folder_collapsed=JSON.stringify(c);renderSide()}
function expandAllFolders(collapse){const c={};
if(collapse){(function walk(nodes){for(const n of nodes){if(n.type!=='folder')continue;
if(n.children.some(x=>x.type==='folder'))c[n.id]=true;walk(n.children)}})(tree)}
localStorage.bm_folder_collapsed=JSON.stringify(c);renderSide()}
let _subModal=null;
function subEl(){return _subModal||$('list')}
function openSubModal(kind,title){closeSubModal();const ov=document.createElement('div');ov.className='submodal';ov.id='subModalOv';
ov.innerHTML=`<div class="submodal-box" role="dialog" aria-modal="true"><div class="submodal-head"><h3>${title}</h3><button onclick="closeSubModal()" title="关闭，回到设置">✕ 关闭</button></div><div class="submodal-body" id="subModalBody"></div></div>`;
ov.addEventListener('mousedown',e=>{if(e.target===ov)closeSubModal()});document.body.appendChild(ov);
_subModal=$('subModalBody');
({backups:renderBackups,activity:renderActivity,import:renderImport,history:renderHistory}[kind]||(()=>{}))()}
function closeSubModal(){const ov=$('subModalOv');if(ov)ov.remove();_subModal=null}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeSubModal()});
function pick(id){if(sceneMode&&['settings','history','activity','backups','import','private'].includes(id)){toast('只读登录，不能使用此功能',true);return}
if(curFolder==='settings'&&['backups','activity','import','history'].includes(id)){openSubModal(id,{backups:'💾 备份与恢复',activity:'📜 使用记录',import:'📥 导入书签',history:'🩺 检查记录'}[id]);return}homeMode=false;curFolder=id;lastSelIdx=null;clearSearchState();
if(isSmartView())setPanel('views');
else if(findFolder(id)||id==='root')setPanel('folders');
$('side').classList.remove('show');window.scrollTo(0,0);render()}
function folderStyle(id){return (meta.folder_styles||{})[id]||{}}
const SMART_VIEWS=['all','starred','frequent','never_opened','recent_add','recent_open','random','activity','history','source_follow'];
function isSmartView(){return SMART_VIEWS.includes(curFolder)||curFolder.startsWith('domain:')}
function openInfo(b){const o=(meta.opened||{})[b.url];
return typeof o==='number'?{count:1,last:o,events:[o]}:(o?{count:o.count||0,last:o.last||0,events:o.events||[]}:{count:0,last:0,events:[]})}
function createdOf(b){return (meta.created||{})[b.url]||(meta.added||{})[b.url]||0}
function addedOf(b){return (meta.added||{})[b.url]||0} // 真实新收藏时间（导入种子时间不算）

// ===== 搜索：布尔 not/or + 前缀路由 =====
const STATUS_WORDS={'失效':'dead','大概率失效':'likely_dead','连不上':'unreachable','被拦截':'blocked','正常':'ok','异常':'bad'};
function matchToken(b,t){
if(t.startsWith('domain:'))return domainOf(b.url).includes(t.slice(7));
if(t.startsWith('status:')){const v=t.slice(7);const st=statuses[b.url];
return STATUS_WORDS[v]==='bad'?!!BADGE[st]:st===(STATUS_WORDS[v]||v)}
if(t.startsWith('folder:'))return b.path.toLowerCase().includes(t.slice(7));
if(STATUS_WORDS[t]){const st=statuses[b.url];return STATUS_WORDS[t]==='bad'?!!BADGE[st]:st===STATUS_WORDS[t]}
return (b.title+' '+b.url+' '+b.path+' '+(noteOf(b).note||'')+' '+((meta.archive_texts||{})[b.url]||'')).toLowerCase().includes(t)||pinyinInitials(b.title).includes(t)}
function matchQuery(b,q){ // or 分组，组内 AND，not/- 排除下一词
return q.split(/\s+or\s+|\|\|/i).some(group=>{const toks=group.trim().split(/\s+/).filter(Boolean);
let neg=false;for(const raw of toks){const t=raw.toLowerCase();
if(t==='and')continue;
if(t==='not'||t==='-'){neg=true;continue}
const isNeg=neg||t.startsWith('-');neg=false;
const term=t.startsWith('-')?t.slice(1):t;if(!term)continue;
const hit=matchToken(b,term);if(isNeg?hit:!hit)return false}
return true})}
const ROUTES={'/g':q=>'https://www.google.com/search?q='+encodeURIComponent(q),
'/b':q=>'https://www.baidu.com/s?wd='+encodeURIComponent(q),
'/gh':q=>'https://github.com/search?q='+encodeURIComponent(q)};
function routeOf(raw){const m=(raw||'').trim().match(/^(\/gh|\/g|\/b)(?:\s+(.*))?$/i);
return m?{prefix:m[1].toLowerCase(),query:(m[2]||'').trim()}:null}
function searchEnter(raw){const q=(raw||'').trim();if(!q)return;
saveSearchHist(q);const sh=$('searchHist');if(sh)sh.style.display='none';
const r=routeOf(q);
if(r){const home={'/g':'https://www.google.com','/b':'https://www.baidu.com','/gh':'https://github.com'}[r.prefix];
window.open(r.query?ROUTES[r.prefix](r.query):home,'_blank','noopener');return}
$('q').value=q;const first=visible()[0];
if(first){markOpened(first.url);window.open(first.url,'_blank','noopener')}
else toast('没有匹配的书签',true)}
function visible(){let items=allBookmarks();
if(curFolder==='recent_add'){items=items.filter(b=>addedOf(b)).sort((a,b)=>addedOf(b)-addedOf(a))}
else if(curFolder==='recent_open'){items=items.filter(b=>openInfo(b).last).sort((a,b)=>openInfo(b).last-openInfo(a).last)}
else if(curFolder==='starred'){items=items.filter(b=>noteOf(b).starred)}
else if(curFolder==='source_follow'){items=items.filter(b=>{const n=noteOf(b);return n.source_url&&n.source_follow&&(!n.source_last||Date.now()/1000-n.source_last>30*86400)})}
else if(curFolder==='frequent'){items=items.filter(b=>openInfo(b).count).sort((a,b)=>openInfo(b).count-openInfo(a).count||openInfo(b).last-openInfo(a).last)}
else if(curFolder==='never_opened'){items=items.filter(b=>!openInfo(b).count&&!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'))}
else if(curFolder.startsWith('domain:')){const d=curFolder.slice(7);items=items.filter(b=>domainOf(b.url)===d)}
else if(curFolder==='random'){items=items.filter(b=>(randomIds||[]).includes(b.id))}
else if(curFolder==='history'){items=[]}
else if(curFolder!=='all'){const f=findFolder(curFolder);
if(f){const ids=new Set([String(f.id)]);(function collect(n){for(const c of n.children)if(c.type==='folder'){ids.add(String(c.id));collect(c)}})(f);
items=items.filter(b=>ids.has(String(b.folderId)))}
else items=items.filter(b=>String(b.folderId)===String(curFolder))}
const q=$('q').value.trim().toLowerCase();
if(q&&!routeOf(q)){items=items.filter(b=>matchQuery(b,q));
if(privateUnlocked&&localStorage.bm_search_include_trash==='1'&&$('statusFilter').value==='all'){
const trashHits=privateTrash.map(b=>({...b,id:'trash:'+b.id,trashId:b.id,path:'回收站',folderId:'__trash__'}))
.filter(b=>matchQuery(b,q));items=items.concat(trashHits)}
else items=items.filter(b=>!b.path.startsWith('回收站'))}
const sf=$('statusFilter').value;
if(sf==='bad')items=items.filter(b=>BADGE[statuses[b.url]]);
else if(sf==='dup'){const d=dupUrls();items=items.filter(b=>!isBadPath(b)&&d.has(normUrl(b.url)))}
else if(sf==='noted')items=items.filter(b=>(noteOf(b).note||'').trim());
else if(sf!=='all')items=items.filter(b=>(statuses[b.url]||'unknown')===sf);
const sort=$('sortSel').value,dir=sortDir()==='asc'?1:-1;
const cmp={
title:(a,b)=>a.title.localeCompare(b.title,'zh'),
domain:(a,b)=>domainOf(a.url).localeCompare(domainOf(b.url))||a.title.localeCompare(b.title,'zh'),
created:(a,b)=>(createdOf(a)||0)-(createdOf(b)||0),
recent_open:(a,b)=>openInfo(a).last-openInfo(b).last,
open_count:(a,b)=>openInfo(a).count-openInfo(b).count||openInfo(a).last-openInfo(b).last}[sort];
if(cmp)items=[...items].sort((a,b)=>dir*cmp(a,b));
return items}
function sortDir(){return localStorage.bm_sort_dir==='asc'?'asc':'desc'}
function syncSortChips(){const cur=$('sortSel').value;
const pick=$('sortPick');if(pick&&pick.value!==cur)pick.value=cur;
const db=$('sortDirBtn');if(db){db.textContent=sortDir()==='asc'?'↑':'↓';
db.style.display=cur==='default'?'none':''}
syncCustomSelects()}
function pickSort(v){const cur=$('sortSel').value;
if(v===cur&&v!=='default'){localStorage.bm_sort_dir=sortDir()==='asc'?'desc':'asc'}
else{$('sortSel').value=v;localStorage.bm_sort=v;
localStorage.bm_sort_dir=['title','domain'].includes(v)?'asc':'desc'}
syncSortChips();render()}
function canDrag(){const m=displayMode();
return (m==='cards'||m==='list')&&(curFolder==='root'||!!findFolder(curFolder))
&&!$('q').value.trim()&&$('statusFilter').value==='all'&&$('sortSel').value==='default'}
function itemHtml(b,idx,forceMode){const st=statuses[b.url],bd=BADGE[st],d=domainOf(b.url),m=forceMode||displayMode(),n=noteOf(b);
if(b.trashId)return `<div class="item">${faviconHtml(b)}<div class="info">
<a href="${esc(b.url)}" target="_blank" rel="noopener" title="${esc(b.title)}">${esc(b.title)||esc(b.url)}</a>
<div class="meta"><span class="domain">${esc(d)}</span><span>回收站</span></div></div>
<div class="acts" style="opacity:1"><button onclick="restoreTrash('${b.trashId}')">↩ 恢复</button>
<button onclick="delTrash('${b.trashId}')">🗑</button></div></div>`;
const titleLink=`<a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(b.url)}')" title="${esc(b.title)}">${esc(b.title)||esc(b.url)}</a>`;
const starBtn=`<button type="button" class="starbtn ${n.starred?'on':''}" title="${n.starred?'取消星标':'星标收藏'}" onclick="event.stopPropagation();toggleStar('${b.id}')">${n.starred?'★':'☆'}</button>`;
const cb=`<input type="checkbox" title="选择（Shift 连选）" ${selected.has(b.id)?'checked':''} onclick="toggleSel(event,'${b.id}',${idx})">`;
const acts=`<div class="acts"><button title="更多操作" onclick="ctxMenu(event,'${b.id}')">⋯</button></div>`;
const seltag=selected.has(b.id)?'<span class="seltag">✓ 已选</span>':'';
const grip=canDrag()?'<span class="grip" title="拖拽排序，或拖到左侧文件夹">⠿</span>':'';
const open=`<div class="item ${selected.has(b.id)?'sel':''}" data-id="${b.id}" data-idx="${idx}"
${canDrag()?'draggable="true"':''} onclick="cardClick(event,'${b.id}',${idx})" oncontextmenu="return ctxMenu(event,'${b.id}')">`;
const noteMark=n.note?`<span class="notemark" title="备注：${esc(n.note)}">💬</span>`:'';
if(m==='title')return `${open}${seltag}${starBtn}${cb}${faviconHtml(b)}<div class="info">${titleLink}</div>${noteMark}</div>`;
if(m==='compact')return `${open}${seltag}${starBtn}${cb}${faviconHtml(b)}
<div class="info">${titleLink}</div>${noteMark}
${d?`<span class="domain" style="color:var(--muted);font-size:.8rem;white-space:nowrap">${esc(d)}</span>`:''}
${bd||st==='ok'?`<span class="statusdot sd-${st}" title="${bd?bd[0]:'正常'}"></span>`:''}
<div class="acts"><button title="更多" onclick="ctxMenu(event,'${b.id}')">⋯</button></div></div>`;
const rating=(showRating()&&n.rating)?` <span style="color:#f59e0b" title="评分 ${n.rating}/5">${'★'.repeat(n.rating)}</span>`:'';
const note=n.note?`<div class="notesum" title="${esc(n.note)}">💬 ${esc(n.note)}</div>`:'';
const metaHtml=`<div class="meta"><span class="metaline">${d?`<span class="domain">${esc(d)}</span>`:''}${m==='cards'?sourceIconHtml(b):''}
${bd?`<span class="badge ${bd[1]}">${bd[0]}</span>`:''}
${b.path.startsWith('失效待恢复')&&(st==='ok'||st==='blocked')?'<span class="badge b-recovered">已恢复</span>':''}
${$('sortSel').value==='open_count'&&openInfo(b).count?`<span title="仅统计管理网页内点击">👀 ${openInfo(b).count} 次</span>`:''}</span>
<span class="metaline"><span class="mpath">${b.path?folderSvg(false)+esc(b.path.replace(/^📥 /,'')):pinSvg()+'未分组'}</span>
${createdOf(b)?`<span title="收藏时间">🕐 ${new Date(createdOf(b)*1000).toLocaleDateString('zh-CN')}</span>`:''}
${(meta.reminders||{})[b.url]?`<span title="待看提醒">⏰ ${new Date(meta.reminders[b.url].at*1000).toLocaleDateString('zh-CN')}</span>`:''}</span></div>`;
return `${open}${seltag}${starBtn}${cb}${grip}${faviconHtml(b)}
<div class="info">${titleLink}${m==='list'?sourceIconHtml(b):''}${rating}${note}${metaHtml}</div>${acts}</div>`}
const HOME_MODULES=[
{id:'frequent',title:'⭐ 常用',view:'frequent'},
{id:'starred',title:'⭐ 星标收藏',view:'starred'},
{id:'recent_open',title:'🕐 最近打开',view:'recent_open'},
{id:'recent_add',title:'🆕 最近添加',view:'recent_add'},
{id:'never_opened',title:'💤 从未打开',view:'never_opened'},
{id:'random',title:'🎲 随机翻旧账',view:'random'},
{id:'todo',title:'📌 待处理',view:null},
{id:'domains',title:'🌐 按域名',view:null},
{id:'stickies',title:'📝 便签',view:null},
{id:'weather_today',title:'🌤 今日天气',view:null},
{id:'weather_forecast',title:'📆 近日预报',view:null},
{id:'calendar',title:'📅 今日黄历',view:null},
{id:'monthcal',title:'🗓 月历',view:null},
{id:'checklist',title:'✅ 待办',view:null},
{id:'countdown',title:'⏳ 倒计时',view:null},
{id:'hotlist',title:'🔥 热榜',view:null}];
function customCards(){return Array.isArray(meta.custom_cards)?meta.custom_cards:[]}
function allHomeModules(){return [...HOME_MODULES,...customCards().map(c=>({id:'custom:'+c.id,title:'🧩 '+c.name,view:null,custom:c}))]}
function homeModules(){try{const v=JSON.parse(localStorage.bm_home_modules||'null');
if(Array.isArray(v)){let ids=[];
for(const id of v){if(id==='ranking'){if(!ids.includes('frequent')&&!v.includes('frequent'))ids.push('frequent')}
else if(id==='weather')ids.push('weather_today','weather_forecast');
else if(HOME_MODULES.some(m=>m.id===id)||id.startsWith('custom:'))ids.push(id)}
ids=[...new Set(ids)];
if(!localStorage.bm_home_v2){localStorage.bm_home_v2='1';if(!ids.includes('stickies'))ids.push('stickies')}
if(!localStorage.bm_monthcal1){localStorage.bm_monthcal1='1';const ci=ids.indexOf('calendar');if(ci>=0&&!ids.includes('monthcal'))ids.splice(ci+1,0,'monthcal')}
if(JSON.stringify(ids)!==JSON.stringify(v))localStorage.bm_home_modules=JSON.stringify(ids);
return ids}}catch(e){}
return ['frequent','recent_add','todo','starred','stickies']}
const HOME_SIZE_DEFAULT={weather_today:'lg'}; /* 常用默认小卡，可在首页模块里改大卡 */
// 按小组件调研定档：大小只在能多一层信息时才可选；内容固定/拉宽无增益的模块固定小卡
// 随机(固定5条)/待处理(几行)/按域名(chips换行)/近日预报(7天单列) 拉宽只是拉伸，故固定
const HOME_SIZE_FIXED={random:'sm',todo:'sm',domains:'sm',weather_forecast:'sm'};
function homeSizes(){try{if(!localStorage.bm_freq_small1){localStorage.bm_freq_small1='1';
const vf=JSON.parse(localStorage.bm_home_sizes||'{}');if(vf&&typeof vf==='object'&&vf.frequent==='lg'){delete vf.frequent;localStorage.bm_home_sizes=JSON.stringify(vf)}}
if(!localStorage.bm_hl_small1){localStorage.bm_hl_small1='1';
const v0=JSON.parse(localStorage.bm_home_sizes||'{}');if(v0&&typeof v0==='object'&&'calendar' in v0){delete v0.calendar;localStorage.bm_home_sizes=JSON.stringify(v0)}}
const v=JSON.parse(localStorage.bm_home_sizes||'{}');return v&&typeof v==='object'?v:{}}catch(e){return{}}}
function modSize(id){if(HOME_SIZE_FIXED[id])return HOME_SIZE_FIXED[id];const v=homeSizes()[id];return v==='lg'||v==='sm'?v:(HOME_SIZE_DEFAULT[id]||'sm')}
function openHomeCustomize(){const cur=homeModules(),curSet=new Set(cur);
const ALLMOD=allHomeModules();const ordered=[...cur.map(id=>ALLMOD.find(m=>m.id===id)).filter(Boolean),...ALLMOD.filter(m=>!curSet.has(m.id))];
showDlg('🏠 自定义首页模块',`<p style="font-size:13px;color:var(--muted);line-height:1.7">勾选显示、拖动排顺序；适合的模块可选小卡（1列）或大卡（2列），内容固定的模块为固定小卡。${helpBtn('首页模块','<b>小卡</b>占 1 列、<b>大卡</b>占 2 列，每种大小单独排内容，不是拉伸。<br><b>固定小卡</b>：内容固定、拉宽没增益，所以不能改大小。<br>待办/倒计时/热榜默认关，勾选才显示；数据存在服务器，换设备一致。<br><b>自定义卡片</b>：自己起名，选文件夹或单条书签拼一张卡，默认显示 6 条，展开在卡内滚动。')}下方预览可拖放排序、点按切换大小；弹窗标题可拖动。</p><p><button type="button" onclick="closeDlg().then(()=>editCustomCard())">＋ 新建自定义卡片（名称+选书签/文件夹）</button></p>
<div class="hmpreview" id="hmPreview"></div>
<div id="hmList">${ordered.map(m=>`<div class="hm_row" draggable="true" data-id="${m.id}" style="display:flex;gap:9px;align-items:center;font-size:15px;margin:6px 0;padding:5px 8px;border:1px solid var(--border);border-radius:9px;background:var(--card)">
<span class="hmgrip" title="拖动排序">${ICO_GRIP}</span>
<label style="flex:1;display:flex;gap:9px;align-items:center;cursor:pointer;min-width:0"><input type="checkbox" class="hm_mod" value="${m.id}" ${curSet.has(m.id)?'checked':''} style="width:auto"> ${m.title}</label><button type="button" class="hm_move" data-dir="-1" title="上移">↑</button><button type="button" class="hm_move" data-dir="1" title="下移">↓</button>${HOME_SIZE_FIXED[m.id]?`<span class="hmsize" data-size="sm"><span class="fixed-note" title="内容固定，拉宽无增益">固定小卡</span></span>`:`<span class="hmsize" data-size="${modSize(m.id)}"><button type="button" data-v="sm" class="${modSize(m.id)==='sm'?'on':''}">小</button><button type="button" data-v="lg" class="${modSize(m.id)==='lg'?'on':''}">大</button></span>`}</div>`).join('')}</div>`,
async()=>{const rows=[...document.querySelectorAll('.hm_row')];const ids=rows.filter(r=>r.querySelector('.hm_mod').checked).map(r=>r.dataset.id);
const sizes={};rows.forEach(r=>sizes[r.dataset.id]=r.querySelector('.hmsize').dataset.size);
localStorage.bm_home_modules=JSON.stringify(ids);localStorage.bm_home_sizes=JSON.stringify(sizes);render();return true});
document.querySelectorAll('.hmsize button').forEach(b=>b.onclick=e=>{e.preventDefault();e.stopPropagation();const w=b.parentNode;w.dataset.size=b.dataset.v;w.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b))});
$('dlgOk').textContent='保存';
const renderPreview=()=>{const pv=$('hmPreview');if(!pv)return;
pv.innerHTML=[...document.querySelectorAll('.hm_row')].filter(r=>r.querySelector('.hm_mod').checked).map(r=>{
const m=allHomeModules().find(x=>x.id===r.dataset.id)||{id:r.dataset.id,title:r.dataset.id};const sz=r.querySelector('.hmsize').dataset.size;
return `<div class="hmtile ${sz==='lg'?'lg':''}" draggable="true" data-id="${r.dataset.id}" title="${HOME_SIZE_FIXED[m.id]?'拖动排序 · 固定小卡':'拖动排序 · 点按切换大小'}">${m.title} · ${HOME_SIZE_FIXED[m.id]?'<span class="fixed-note">固定小</span>':sz==='lg'?'大':'小'}</div>`}).join('')||'<div class="cnt" style="grid-column:1/-1;text-align:center">未勾选模块</div>';
let dragTile=null;pv.querySelectorAll('.hmtile').forEach(t=>{
t.onclick=()=>{if(HOME_SIZE_FIXED[t.dataset.id])return;const row=document.querySelector(`.hm_row[data-id="${t.dataset.id}"]`);
row.querySelector(`.hmsize button[data-v="${row.querySelector('.hmsize').dataset.size==='lg'?'sm':'lg'}"]`).click();renderPreview()};
t.addEventListener('dragstart',e=>{dragTile=t;requestAnimationFrame(()=>t.classList.add('dragging'));try{e.dataTransfer.setData('text/plain',t.dataset.id)}catch(_){}});
t.addEventListener('dragend',()=>{t.classList.remove('dragging');
const list=$('hmList');[...pv.querySelectorAll('.hmtile')].forEach(x=>{const row=list.querySelector(`.hm_row[data-id="${x.dataset.id}"]`);if(row)list.appendChild(row)});
[...list.querySelectorAll('.hm_row')].filter(r=>!r.querySelector('.hm_mod').checked).forEach(r=>list.appendChild(r));dragTile=null});
t.addEventListener('dragover',e=>{if(!dragTile||dragTile===t)return;e.preventDefault();
const r=t.getBoundingClientRect();t.parentNode.insertBefore(dragTile,e.clientX<r.left+r.width/2?t:t.nextSibling)})})};
renderPreview();
document.querySelectorAll('.hm_mod').forEach(c=>c.onchange=renderPreview);
document.querySelectorAll('.hm_move').forEach(b=>b.onclick=e=>{e.preventDefault();e.stopPropagation();
const row=b.closest('.hm_row'),dir=+b.dataset.dir,sib=dir<0?row.previousElementSibling:row.nextElementSibling;
if(!sib)return;row.parentNode.insertBefore(row,dir<0?sib:sib.nextSibling);renderPreview()});
document.querySelectorAll('.hmsize button').forEach(b=>b.addEventListener('click',()=>setTimeout(renderPreview,0)));
(function(){const title=$('dlgTitle');let sx,sy,ox,oy,drag=false;
title.onpointerdown=e=>{const r=dlg.getBoundingClientRect();drag=true;sx=e.clientX;sy=e.clientY;ox=r.left;oy=r.top;
dlg.style.position='fixed';dlg.style.margin='0';dlg.style.left=ox+'px';dlg.style.top=oy+'px';title.setPointerCapture(e.pointerId)};
title.onpointermove=e=>{if(!drag)return;dlg.style.left=Math.max(0,ox+e.clientX-sx)+'px';dlg.style.top=Math.max(0,oy+e.clientY-sy)+'px'};
title.onpointerup=()=>drag=false})();
let dragRow=null;document.querySelectorAll('.hm_row').forEach(row=>{
row.addEventListener('dragstart',e=>{if(e.target.closest('.hmsize')){e.preventDefault();return}dragRow=row;requestAnimationFrame(()=>row.classList.add('dragging'));
e.dataTransfer.effectAllowed='move';try{e.dataTransfer.setData('text/plain',row.dataset.id)}catch(_){}});
row.addEventListener('dragend',()=>{row.classList.remove('dragging');dragRow=null;renderPreview()});
row.addEventListener('dragover',e=>{if(!dragRow||dragRow===row)return;e.preventDefault();e.dataTransfer.dropEffect='move';
const r=row.getBoundingClientRect();row.parentNode.insertBefore(dragRow,e.clientY<r.top+r.height/2?row:row.nextSibling)})})}
async function homeData(kind,action,extra){const r=await fetch('/api/home-data',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind,action,...(extra||{})})});
const d=await r.json().catch(()=>({}));if(r.ok){meta[kind]=d[kind];const mod={todos:'checklist',countdowns:'countdown'}[kind];if(document.querySelector('.dashgrid'))renderDashKeep(mod?[mod]:[...document.querySelectorAll('.dashcard')].map(c=>c.dataset.mod).filter(m=>m.startsWith('custom:')));else render();return d}toast(d.error||'保存失败',true);return null}
function addTodo(){const v=$('todoNew').value.trim();if(v)homeData('todos','add',{text:v})}
function addCountdown(){const t=$('cdTitle').value.trim(),d=$('cdDate').value;
if(!t||!d){toast('填名称和日期',true);return}homeData('countdowns','add',{title:t,date:d})}
function hotSource(){const v=localStorage.bm_hot_source;return ['weibo','zhihu','baidu','toutiao','ithome'].includes(v)?v:'baidu'}
function setHotSource(v){localStorage.bm_hot_source=v;window._hot=null;if(document.querySelector('.dashgrid'))renderDashKeep(['hotlist']);else render()}
async function loadHot(){const el=$('hotBody');if(!el)return;const src=hotSource();
const cached=window._hot&&window._hot.src===src?window._hot.d:null;
const cachedAt=cached&&(cached.fetched_at||cached.updated);
if(cached&&cachedAt&&Date.now()/1000-cachedAt<600){fillHot(cached,src);return}
try{const d=await (await fetch('/api/hotlist?source='+src)).json();window._hot={src,d};
fillHot(d,src)}catch(e){const cur=$('hotBody');if(cur)cur.innerHTML='<div class="cnt">热榜加载失败 <a onclick="loadHot()">重试</a></div>'}}
function fillHot(d,src){const cur=$('hotBody');if(!cur||hotSource()!==src)return;
if(!d.items||!d.items.length){cur.innerHTML=`<div class="cnt">${esc(d.error||'热榜暂时抓不到')} <a onclick="window._hot=null;loadHot()">重试</a></div>`;return}
const exp=isExpanded('hotlist');const items=exp?d.items:d.items.slice(0,8);
cur.innerHTML=`<div class="modlist">${items.map((x,i)=>`<div class="hotrow"><span class="no">${i+1}</span><a href="${esc(x.url)}" target="_blank" rel="noopener" title="${esc(x.title)}">${esc(x.title)}</a>${x.hot?`<span class="hot">${esc(String(x.hot))}</span>`:''}</div>`).join('')}</div>
<div class="cnt" style="margin-top:6px">${esc(d.source||'')}${d.fetched_at?' · 更新于 '+new Date(d.fetched_at*1000).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}):''}</div>`;
queueDashLayout()}
document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='visible')return;if(!$('hotBody'))return;const at=window._hot&&window._hot.d&&(window._hot.d.fetched_at||window._hot.d.updated);if(!at||Date.now()/1000-at>600)loadHot()});
function customCardItems(c,alive){const byUrl=new Map(alive.map(b=>[b.url,b]));const out=[],seen=new Set();
for(const u of c.urls||[]){const b=byUrl.get(u);if(b&&!seen.has(u)){seen.add(u);out.push(b)}}
const fids=new Set(c.folder_ids||[]);
if(fids.size){const walk=(nodes,fid)=>{for(const n of nodes){
if(n.type==='bookmark'){if(fids.has(fid)&&!seen.has(n.url)){seen.add(n.url);const b=byUrl.get(n.url);if(b)out.push(b)}}
else walk(n.children||[],fids.has(fid)?fid:n.id)}};walk(tree,'root')}
if(c.sort==='freq')out.sort((a,b)=>openInfo(b).count-openInfo(a).count||openInfo(b).last-openInfo(a).last);
else if(c.sort==='recent')out.sort((a,b)=>openInfo(b).last-openInfo(a).last||openInfo(b).count-openInfo(a).count);
return out}
function editCustomCard(id){const c=id?customCards().find(x=>x.id===id):null;
const selF=new Set(c?c.folder_ids||[]:[]),selU=new Set(c?c.urls||[]:[]);
const bms=allBookmarks().filter(b=>!b.path.startsWith('回收站'));
showDlg(c?'编辑自定义卡片':'新建自定义卡片',`<label>卡片名称${helpBtn('自定义卡片','选<b>文件夹</b>=整夹（含子文件夹）书签都进卡片，文件夹里增删会自动跟随；选<b>书签</b>=只放勾选的几条。<br>默认显示 6 条，「展开全部」在卡内滚动。数据存服务器。')}</label><input id="cc_name" placeholder="如：工作常用 / 摸鱼专区" value="${esc(c?c.name:'')}">
<label>排序方式</label><select id="cc_sort">${[['orig','原顺序（默认）'],['freq','点击频次（打开次数多在前）'],['recent','最近打开（最近打开在前）']].map(([v,t])=>`<option value="${v}" ${(c&&c.sort||'orig')===v?'selected':''}>${t}</option>`).join('')}</select>
<label>选文件夹（整夹书签都进卡片，含子文件夹）</label><div class="scenefolders">${normalFolders().map(f=>`<label style="padding-left:${8+Math.max(0,f.depth-1)*18}px"><input type="checkbox" class="cc_folder" value="${f.id}" ${selF.has(f.id)?'checked':''}><span>${esc(f.title.replace(/^📥 /,''))}</span></label>`).join('')}</div>
<label>选书签（可搜索勾选）</label><input id="cc_search" placeholder="搜索书签标题/域名过滤">
<div class="scenefolders" id="cc_bms" style="margin-top:6px">${bms.map(b=>`<label class="cc_bm" data-s="${esc((b.title+' '+domainOf(b.url)).toLowerCase())}"><input type="checkbox" class="cc_url" value="${esc(b.url)}" ${selU.has(b.url)?'checked':''}><span>${esc(b.title)||esc(b.url)} <small class="cnt">${esc(domainOf(b.url))}</small></span></label>`).join('')}</div>
${c?`<p><button type="button" class="danger" onclick="delCustomCard('${c.id}')">删除这张卡片</button></p>`:''}`,
async()=>{const name=$('cc_name').value.trim();if(!name){toast('请填卡片名称',true);return false}
const folder_ids=[...document.querySelectorAll('.cc_folder:checked')].map(x=>x.value);
const urls=[...document.querySelectorAll('.cc_url:checked')].map(x=>x.value);
if(!folder_ids.length&&!urls.length){toast('请至少选一个文件夹或书签',true);return false}
const d=await homeData('custom_cards',c?'update':'add',{id:c?c.id:null,name,folder_ids,urls,sort:$('cc_sort').value});
if(d&&!c){const nc=(d.custom_cards||[])[(d.custom_cards||[]).length-1];
if(nc){const ids=homeModules();if(!ids.includes('custom:'+nc.id)){ids.push('custom:'+nc.id);localStorage.bm_home_modules=JSON.stringify(ids)}}render()}
return !!d});
$('cc_search').addEventListener('input',e=>{const q=e.target.value.trim().toLowerCase();
document.querySelectorAll('.cc_bm').forEach(el=>el.style.display=!q||el.dataset.s.includes(q)||el.querySelector('input').checked?'':'none')})}
async function delCustomCard(id){if(!await confirmDlg('删除这张自定义卡片？书签本身不受影响。','删除','删除卡片',true))return;
await homeData('custom_cards','delete',{id});closeDlg()}
async function openMany(items,label,confirmOver){if(!items.length)return;
if(items.length>(confirmOver||10)&&!await confirmDlg(`「${label}」共 ${items.length} 条，一次打开 ${items.length} 个标签页，浏览器可能拦截弹窗，确定吗？`,'全部打开','一键全开'))return;
let blocked=0;
for(const b of items){const w=window.open(b.url,'_blank');if(w){try{w.opener=null}catch(e){}markOpened(b.url)}else blocked++}
toast(blocked?`已打开 ${items.length-blocked} 个，${blocked} 个被浏览器拦截：请在地址栏弹窗提示里允许本站弹窗，再点一次`
:`已打开 ${items.length} 个标签页`,!!blocked)}
async function openCustomCard(id){const c=customCards().find(x=>x.id===id);if(!c)return;
const alive=allBookmarks().filter(b=>!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'));
await openMany(customCardItems(c,alive),c.name,6)}
function helpBtn(title,html){return `<span class="helpq" title="说明" onclick="event.stopPropagation();showHelp('${title}',this.dataset.h)" data-h="${esc(html)}">?</span>`}
function showHelp(title,html){showDlg('💡 '+title,`<div class="helpbody">${html}</div>`,async()=>true);
$('dlgOk').textContent='知道了';$('dlgCancel').style.display='none'}
function rankRange(){const v=localStorage.bm_rank_range;
return v==='30d'||v==='all'?v:'7d'} /* 旧值 week 迁移为近7天滚动窗口，非自然周 */
function renderDashKeep(except){const old={};document.querySelectorAll('.dashcard').forEach(c=>{if(!except.includes(c.dataset.mod))old[c.dataset.mod]=c});
const y=window.scrollY;renderDash();try{enhanceSelects();syncCustomSelects()}catch(e){}
document.querySelectorAll('.dashcard').forEach(c=>{const o=old[c.dataset.mod];if(o&&o!==c)c.replaceWith(o)});
layoutDashGrid();window.scrollTo(0,y);queueDashLayout();
requestAnimationFrame(()=>{if(Math.abs(window.scrollY-y)>1)window.scrollTo(0,y)})}
function setRankRange(v){localStorage.bm_rank_range=v;renderDashKeep(['frequent'])}
function rankingRows(alive,limit){const range=rankRange();
const since=Date.now()/1000-(range==='30d'?30:7)*86400;
const byUrl=new Map();
for(const b of alive){if(byUrl.has(b.url))continue;const o=openInfo(b);
const n=range==='all'?o.count:(o.events||[]).filter(t=>t>=since).length;
if(n>0)byUrl.set(b.url,{b,n,last:o.last})}
const rows=[...byUrl.values()].sort((x,y)=>y.n-x.n||y.last-x.last);return limit?rows.slice(0,limit):rows}
function refreshStickiesCard(){const cardEl=document.querySelector('.dashcard[data-mod=stickies]');
if(!cardEl){renderDash();queueDashLayout();return}
const y=window.scrollY,exp=isExpanded('stickies'),total=(meta.stickies||[]).length;
const h4=cardEl.querySelector('h4');
if(h4){const more=h4.querySelector('.more');
const label=exp?'收起':(total>3?'展开全部（'+total+'）':'');
if(more){more.textContent=label;more.style.display=label?'':'none'}
else if(label)h4.insertAdjacentHTML('beforeend',`<span class="more" onclick="toggleExpand('stickies')">${label}</span>`)}
[...cardEl.children].forEach(el=>{if(el!==h4)el.remove()});
cardEl.insertAdjacentHTML('beforeend',stickiesHtml(exp?0:3));
queueDashLayout();requestAnimationFrame(()=>window.scrollTo(0,y))}
async function stickyAct(action,id,text,color){const r=await fetch('/api/stickies',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,id,text,color})});
const d=await r.json().catch(()=>({}));if(r.ok){meta.stickies=d.stickies;refreshStickiesCard()}else toast('便签保存失败',true)}
function addSticky(){const v=$('stickyNew').value.trim();if(v)stickyAct('add',null,v)}
function editSticky(id){const it=(meta.stickies||[]).find(x=>x.id===id);if(!it)return;
showDlg('编辑便签',`<label>内容</label><textarea id="st_text" rows="4">${esc(it.text)}</textarea>`,
async()=>{await stickyAct('update',id,$('st_text').value);return true})}
async function delSticky(id){if(await confirmDlg('删除这条便签？','删除','删除便签',true))stickyAct('delete',id)}
function copySticky(id){const it=(meta.stickies||[]).find(x=>x.id===id);if(it)navigator.clipboard.writeText(it.text).then(()=>toast('已复制'))}
const STICKY_COLORS={yellow:'#eab308',green:'#22c55e',blue:'#3b82f6',pink:'#ec4899',purple:'#a855f7',orange:'#f97316'};
function cycleStickyColor(id){const it=(meta.stickies||[]).find(x=>x.id===id);if(!it)return;
const keys=['',...Object.keys(STICKY_COLORS)];const next=keys[(keys.indexOf(it.color||'')+1)%keys.length];
stickyAct('color',id,null,next)}
function stickyTime(t){if(!t)return'';const d=new Date(t*1000),now=new Date();
const same=d.toDateString()===now.toDateString();
return same?d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false})
:(d.getMonth()+1)+'/'+d.getDate()+' '+d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false})}
function stickiesHtml(limit){const all=[...(meta.stickies||[])].sort((a,b)=>(b.pinned-a.pinned)||(b.updated-a.updated));const items=limit?all.slice(0,limit):all;
return `<div class="stickynew"><input id="stickyNew" placeholder="记一条…回车保存（事件看板 / 跨端传文本）" onkeydown="if(event.key==='Enter')addSticky()"><button class="primary" onclick="addSticky()" style="min-height:38px">＋</button></div>`+
(items.map(it=>{const lines=String(it.text||'').split('\n');const head=lines[0],rest=lines.slice(1).join('\n');
return `<div class="stickycard${it.pinned?' pinned':''}" style="--sc:${STICKY_COLORS[it.color]||'var(--accent)'}">
${it.pinned?'<span class="pinmark" title="已置顶">📌</span>':''}
<div class="st-main"><div class="st-t">${esc(head)}</div>
${rest?`<div class="st-b">${esc(rest)}</div>`:''}</div>
<span class="st-time">${stickyTime(it.updated||it.created)}</span>
<span class="stickyops"><a onclick="stickyAct('pin','${it.id}')" title="${it.pinned?'取消置顶':'置顶'}">📌</a><a onclick="cycleStickyColor('${it.id}')" title="换颜色">🎨</a><a onclick="copySticky('${it.id}')" title="复制">📋</a><a onclick="editSticky('${it.id}')" title="编辑">✏️</a><a onclick="delSticky('${it.id}')" title="删除">🗑</a></span></div>`}).join('')
||'<div class="cnt">暂无便签，记一条当事件看板/跨端传文本</div>')}
const WMO={0:'☀️ 晴',1:'🌤 晴间多云',2:'⛅ 多云',3:'☁️ 阴',45:'🌫 雾',48:'🌫 雾凇',51:'🌦 毛毛雨',53:'🌦 毛毛雨',55:'🌦 毛毛雨',56:'🌦 冻毛毛雨',57:'🌦 冻毛毛雨',61:'🌧 小雨',63:'🌧 中雨',65:'🌧 大雨',66:'🌧 冻雨',67:'🌧 冻雨',71:'🌨 小雪',73:'🌨 中雪',75:'🌨 大雪',77:'🌨 雪粒',80:'🌦 阵雨',81:'🌧 阵雨',82:'⛈ 暴雨',85:'🌨 阵雪',86:'🌨 阵雪',95:'⛈ 雷阵雨',96:'⛈ 雷阵雨伴冰雹',99:'⛈ 雷阵雨伴冰雹'};
function windDir(d){if(d==null)return'';return['北风','东北风','东风','东南风','南风','西南风','西风','西北风'][Math.round(d/45)%8]}
function aqiText(a){if(a==null)return'';return a<=50?'优':a<=100?'良':a<=150?'轻度污染':a<=200?'中度污染':a<=300?'重度污染':'严重污染'}
function groupWarnings(ws,loc){const groups=new Map();
for(const w of ws||[]){const label=(w.title||'').replace(/^.*?发布/,'')||w.title;
let area=((w.title||'').match(/^(.*?)气象台发布/)||[])[1]||'';
area=area.replace(/^.*?(省|自治区)/,'');
const cityCore=((loc&&loc.city)||'').replace(/市$/,'');
if(cityCore&&area.startsWith(cityCore+'市'))area=area.slice(cityCore.length+1);
if(!groups.has(label))groups.set(label,{label,areas:[],url:w.url,time:w.time});
const g=groups.get(label);if(area&&!g.areas.includes(area))g.areas.push(area)}
return [...groups.values()]}
function warnHtml(d,loc,expanded){const gs=groupWarnings(d.warnings,loc);if(!gs.length)return'';
if(!expanded)return `<div class="wxwarn">⚠️ ${gs.map(g=>`<a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.label)}${g.areas.length>1?' ×'+g.areas.length:''}</a>${g.areas.length?'（'+esc(g.areas.slice(0,3).join('、'))+(g.areas.length>3?'等':'')+'）':''}`).join('；')}</div>`;
return gs.map(g=>`<div class="wxwarn">⚠️ <a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.label)}${g.areas.length>1?' ×'+g.areas.length:''}</a>${g.areas.length?'<br>'+esc(g.areas.join('、')):''}<br><span class="cnt">${esc(g.time||'')} · 中央气象台</span></div>`).join('')}
function wxDragScroll(el){if(!el||el._drag)return;el._drag=true;let down=false,sx=0,sl=0,moved=false;
el.addEventListener('pointerdown',e=>{down=true;moved=false;sx=e.clientX;sl=el.scrollLeft;el.classList.add('dragging')});
el.addEventListener('pointermove',e=>{if(!down)return;const dx=e.clientX-sx;
if(Math.abs(dx)>3)moved=true;el.scrollLeft=sl-dx});
const up=()=>{down=false;el.classList.remove('dragging')};
el.addEventListener('pointerup',up);el.addEventListener('pointerleave',up)}
function weatherTargets(){return [$('weatherTodayBody'),$('weatherForecastBody')].filter(Boolean)}
async function loadWeather(){const targets=weatherTargets();if(!targets.length)return;
let loc=null;try{loc=JSON.parse(localStorage.bm_weather_loc||'null')}catch(e){}
if(!loc){targets.forEach(el=>el.innerHTML='<div class="cnt">正在获取所在城市…</div>');autoWeatherLoc();return}
const expanded=isExpanded('weather_today'),wxLg=modSize('weather_today')==='lg';
try{const q=new URLSearchParams({lat:loc.lat,lon:loc.lon,city:loc.city||loc.name||'',admin:loc.admin||'',district:loc.district||''});
const r=await fetch('/api/weather?'+q);const d=await r.json();
if(d.error||!d.current)throw new Error(d.error||'no data');
const c=d.current,dy=d.daily,hr=d.hourly;
let hours='';
if((expanded||wxLg)&&hr&&hr.time){const _n=new Date();const nowH=_n.getFullYear()+'-'+String(_n.getMonth()+1).padStart(2,'0')+'-'+String(_n.getDate()).padStart(2,'0')+'T'+String(_n.getHours()).padStart(2,'0');
let i=hr.time.findIndex(t=>t.slice(0,13)>=nowH);if(i<0)i=0;
hours='<div class="wxhour" id="wxHour">'+hr.time.slice(i,i+(expanded?24:12)).map((t,k)=>`<div class="wh"><div>${k===0?'现在':t.slice(11,16)}</div><div class="ic">${(WMO[hr.weather_code[i+k]]||'').split(' ')[0]}</div><b>${Math.round(hr.temperature_2m[i+k])}°</b>${hr.precipitation_probability&&hr.precipitation_probability[i+k]!=null?`<div class="pp">💧${hr.precipitation_probability[i+k]}%</div>`:''}</div>`).join('')+'</div>'}
let days='',todayLine='';
if(dy&&dy.time){todayLine=`最高 ${Math.round(dy.temperature_2m_max[0])}° · 最低 ${Math.round(dy.temperature_2m_min[0])}°${dy.precipitation_probability_max&&dy.precipitation_probability_max[0]!=null?' · 降水概率 '+dy.precipitation_probability_max[0]+'%':''}`;
if(true){const wkMin=Math.min(...dy.temperature_2m_min),wkMax=Math.max(...dy.temperature_2m_max),span=Math.max(wkMax-wkMin,1);
days=dy.time.slice(0,7).map((t,i)=>{const lo=dy.temperature_2m_min[i],hi=dy.temperature_2m_max[i];
const left=((lo-wkMin)/span*100).toFixed(1),width=Math.max((hi-lo)/span*100,4).toFixed(1);
const wd=i===0?'今天':'周'+'日一二三四五六'[new Date(t+'T12:00').getDay()];
return `<div class="wxday"><span class="wd">${wd}</span><span class="wi" title="${WMO[dy.weather_code[i]]||''}">${(WMO[dy.weather_code[i]]||'').split(' ')[0]}</span><span class="wp">${dy.precipitation_probability_max&&dy.precipitation_probability_max[i]!=null?'💧'+dy.precipitation_probability_max[i]+'%':''}</span><span class="wl">${Math.round(lo)}°</span><span class="wxbar"><i style="left:${left}%;width:${width}%"></i></span><span class="wh2">${Math.round(hi)}°</span></div>`}).join('')}}
else if(d.cma_daily&&d.cma_daily[0]){const x=d.cma_daily[0];todayLine=`最高 ${esc(x.high??'')}° · 最低 ${esc(x.low??'')}°`;
days=d.cma_daily.slice(0,7).map(x=>`<div class="wxday"><span class="wd">${esc((x.date||'').slice(5))}</span><span style="flex:1">${esc(x.dayText||'')} / ${esc(x.nightText||'')}</span><span class="wl">${esc(x.low??'')}°</span><span class="wh2">${esc(x.high??'')}°</span></div>`).join('')}

let precipHtml='',adviceHtml='';
if((wxLg||expanded)&&hr&&hr.time){const _n2=new Date();const nowH2=_n2.getFullYear()+'-'+String(_n2.getMonth()+1).padStart(2,'0')+'-'+String(_n2.getDate()).padStart(2,'0')+'T'+String(_n2.getHours()).padStart(2,'0');
let i2=hr.time.findIndex(t=>t.slice(0,13)>=nowH2);if(i2<0)i2=0;
const slice12=hr.time.slice(i2,i2+12);
const probs=slice12.map((t,k)=>hr.precipitation_probability?hr.precipitation_probability[i2+k]:null);
const mms=slice12.map((t,k)=>hr.precipitation?hr.precipitation[i2+k]:null);
const maxProb=Math.max(...probs.filter(v=>v!=null),0);
const peakK=probs.indexOf(maxProb);
const totalMm=mms.filter(v=>v!=null).reduce((a,b)=>a+b,0);
precipHtml=`<div class="wx-precip"><div class="ph"><span>🌧 未来 12 小时降水趋势</span><span>最高概率 ${maxProb}%${peakK>=0&&maxProb>0?' · '+slice12[peakK].slice(11,16)+' 最明显':''}${totalMm>0?' · 预计约 '+totalMm.toFixed(1)+'mm':''}</span></div>
<div class="bars">${slice12.map((t,k)=>`<div class="bar" title="${t.slice(11,16)} 降水概率 ${probs[k]??'—'}%${mms[k]!=null?' · '+mms[k]+'mm':''}"><i style="height:${Math.max((probs[k]||0)/100*26,2)}px"></i><small>${k%3===0?t.slice(11,13)+'时':''}</small></div>`).join('')}</div></div>`;
const feel=c.apparent_temperature!=null?c.apparent_temperature:c.temperature_2m;
const hi=dy&&dy.temperature_2m_max?dy.temperature_2m_max[0]:feel,lo=dy&&dy.temperature_2m_min?dy.temperature_2m_min[0]:feel;
const windMax=Math.max(c.wind_speed_10m||0,...slice12.map((t,k)=>hr.wind_speed_10m?hr.wind_speed_10m[i2+k]||0:0));
const uv=dy&&dy.uv_index_max?dy.uv_index_max[0]:null;
const aqiV=d.aqi&&d.aqi.us_aqi!=null?d.aqi.us_aqi:null;
const cloth=feel==null?'按体感增减衣物':feel<0?'羽绒服+保暖内衣，帽子手套别落下':feel<6?'厚外套/棉服，内搭毛衣':feel<12?'外套+长袖，早晚加一层':feel<18?'薄外套或长袖，温差大带一件备用':feel<24?'长袖/薄衫舒适':feel<29?'短袖透气，注意补水':'短袖+防晒，避开正午暴晒';
const clothExtra=[maxProb>=40?'带伞，鞋选防滑防水的':'',windMax>=28?'风大，防风外套更稳妥':'',uv!=null&&uv>=6?'紫外线强，涂防晒/戴帽':'',lo!=null&&hi!=null&&hi-lo>=10?'昼夜温差 '+(Math.round(hi-lo))+'°，洋葱式穿法':''].filter(Boolean).join('；');
const snow=[71,73,75,77,85,86].includes(c.weather_code)||slice12.some((t,k)=>[71,73,75,77,85,86].includes(hr.weather_code[i2+k]));
const travel=snow?'有降雪，路面易滑，开车慢行留车距，能公共交通优先':maxProb>=70?'降水概率高，出行预留时间，低洼路段慢行':maxProb>=40?'可能下雨，带伞，出门前再看一眼逐时':windMax>=35?'大风，骑行注意横风，高空坠物路段绕行':aqiV!=null&&aqiV>150?'空气较差，户外久留戴口罩，运动改室内':aqiV!=null&&aqiV>100?'空气一般，敏感人群减少户外久留':'天气对出行影响不大，正常安排';
const warnN=groupWarnings(d.warnings,loc).length;
adviceHtml=`<div class="wx-advice"><div><b>👕 穿衣建议</b>${cloth}${clothExtra?'；'+clothExtra:''}</div>
<div><b>🚗 出行建议</b>${travel}${warnN?'；另有 '+warnN+' 条气象预警，见上方':''}</div></div>`}
const aqi=d.aqi&&d.aqi.us_aqi!=null?`AQI ${Math.round(d.aqi.us_aqi)} ${aqiText(d.aqi.us_aqi)}${(expanded||wxLg)&&d.aqi.pm2_5!=null?' · PM2.5 '+Math.round(d.aqi.pm2_5):''}`:'';
const detail=[c.apparent_temperature!=null?'体感 '+Math.round(c.apparent_temperature)+'°':'',
c.relative_humidity_2m!=null?'湿度 '+Math.round(c.relative_humidity_2m)+'%':'',
c.wind_speed_10m!=null?windDir(c.wind_direction_10m)+' '+Math.round(c.wind_speed_10m)+'km/h':'',aqi].filter(Boolean).join(' · ');
const srcNote=loc.src==='ip'?' · <span style="color:#b45309">IP定位，可能有偏差</span>':loc.src==='geo'?' · 📍浏览器定位':'';
const chips=detail.split(' · ').filter(Boolean).map(x=>`<span class="wx-chip">${x}</span>`).join('');
const metrics=[['体感',c.apparent_temperature!=null?Math.round(c.apparent_temperature)+'°':''],
['湿度',c.relative_humidity_2m!=null?Math.round(c.relative_humidity_2m)+'%':''],
['风',c.wind_speed_10m!=null?windDir(c.wind_direction_10m)+' '+Math.round(c.wind_speed_10m)+'km/h':''],
['空气',aqi],['日出日落',dy&&dy.sunrise?dy.sunrise[0].slice(11,16)+' / '+dy.sunset[0].slice(11,16):''],
['紫外线',dy&&dy.uv_index_max?Math.round(dy.uv_index_max[0])+'':'']].filter(x=>x[1])
.map(x=>`<div class="wx-metric"><small>${x[0]}</small><b>${x[1]}</b></div>`).join('');
const locLine=`<div class="wx-loc"><span>📍 ${esc(loc.name||'')}${loc.admin?' · '+esc(loc.admin):''}${srcNote}</span>
<span><a onclick="setWeatherCity(true)">换城市</a> · <a onclick="setWeatherCity()">${loc.src==='ip'?'定位更准':'定位'}</a></span></div>`;
const srcLine=`<div class="wx-src">数据来源：${esc(d.source||'Open-Meteo 多模式预报 · 中央气象台预警')}</div>`;
const todayEl=$('weatherTodayBody'),forecastEl=$('weatherForecastBody');
if(todayEl)todayEl.innerHTML=warnHtml(d,loc,false)
+`<div class="wx-hero">${locLine}
<div class="wx-top"><div class="wx-temp">${c.temperature_2m!=null?Math.round(c.temperature_2m)+'°':''}</div>
<div class="wx-cond"><b>${WMO[c.weather_code]||esc((d.cma_now||{}).weather||'')}</b>
${todayLine?`<div class="wx-range">${todayLine}</div>`:''}</div>
${metrics?`<div class="wx-metrics">${metrics}</div>`:''}</div>
${chips?`<div class="wx-chips">${chips}</div>`:''}</div>`
+hours+precipHtml+adviceHtml
+(expanded&&!wxLg&&dy&&dy.sunrise?`<div class="wx-detail" style="margin-top:8px">🌅 ${dy.sunrise[0].slice(11,16)} 日出 · 🌇 ${dy.sunset[0].slice(11,16)} 日落${dy.uv_index_max?' · 紫外线 '+Math.round(dy.uv_index_max[0]):''}</div>`:'')
+srcLine;
if(forecastEl)forecastEl.innerHTML=locLine+(days||'<div class="cnt">暂无预报数据</div>')
+(dy&&dy.sunrise?`<div class="wx-detail" style="margin-top:8px">🌅 ${dy.sunrise[0].slice(11,16)} 日出 · 🌇 ${dy.sunset[0].slice(11,16)} 日落${dy.uv_index_max?' · 紫外线 '+Math.round(dy.uv_index_max[0]):''}</div>`:'')
+srcLine;
wxDragScroll($('wxHour'));queueDashLayout();
}catch(e){weatherTargets().forEach(el=>el.innerHTML='<div class="cnt">天气加载失败，稍后刷新</div><button onclick="loadWeather()">重试</button>');queueDashLayout()}}
function saveWeatherLoc(name,lat,lon,admin,src,city,district){localStorage.bm_weather_loc=JSON.stringify({name,lat,lon,admin:admin||'',src:src||'manual',city:city||name,district:district||''});loadWeather()}
function parseAddr(address,displayName,name){address=address||{};
const parts=(displayName||'').split(',').map(x=>x.trim()).filter(x=>x&&x!=='中国');
const admin=address.state||parts.find(x=>/(省|自治区)$/.test(x))||'';
let district=address.city_district||address.district||address.county||'';
let city=address.city||address.town||'';
const cityPart=parts.find(x=>/市$/.test(x)&&x!==name);
if(city&&/(区|县)$/.test(city)){if(!district)district=city;city=cityPart||''}
if(!city)city=cityPart||name||'';
if(!district&&name&&/(区|县)$/.test(name)&&name!==city)district=name;
if(district===city)district='';
return{city,district,admin}}
async function reverseGeo(lat,lon){
try{const r=await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=jsonv2&addressdetails=1&accept-language=zh-CN&zoom=14`);
const d=await r.json();const a=parseAddr(d.address,d.display_name,d.name);
if(a.city||a.district)return a}catch(e){}
try{const r=await fetch(`https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${lat}&longitude=${lon}&localityLanguage=zh`);
const d=await r.json();let district='';
const adm=((d.localityInfo||{}).administrative||[]).slice().sort((a,b)=>(b.order||0)-(a.order||0));
for(const x of adm){if(x.name&&/(区|县)$/.test(x.name)&&x.name!==d.city){district=x.name;break}}
return{city:d.city||d.locality||'',district,admin:d.principalSubdivision||''}}catch(e){}
return{city:'',district:'',admin:''}}
async function geoWeatherLoc(src){navigator.geolocation.getCurrentPosition(async p=>{
const{latitude:lat,longitude:lon}=p.coords;const a=await reverseGeo(lat,lon);
const name=a.district?(a.city?a.city+'·'+a.district:a.district):(a.city||'当前位置');
saveWeatherLoc(name,lat,lon,a.admin,src||'geo',a.city,a.district)},
()=>ipWeatherLoc(),{timeout:8000,maximumAge:300000,enableHighAccuracy:true})}
async function ipWeatherLoc(){try{const r=await fetch('/api/ip-loc');const d=await r.json();
if(d.name){saveWeatherLoc(d.name,d.lat,d.lon,d.admin,'ip',d.name,'');return}}catch(e){}
weatherTargets().forEach(el=>el.innerHTML='<div class="cnt">没能自动定位到城市</div><button onclick="setWeatherCity()">📍 定位</button> <button onclick="setWeatherCity(true)">手动设城市</button>')}
function autoWeatherLoc(){
const geo=()=>{if(!navigator.geolocation)return ipWeatherLoc();geoWeatherLoc('geo')};
if(navigator.permissions&&navigator.permissions.query)
navigator.permissions.query({name:'geolocation'}).then(st=>{st.state==='denied'?ipWeatherLoc():geo()}).catch(geo);
else geo()}
async function searchWeatherCity(){const q=($('wx_q')||{}).value?.trim();const box=$('wx_results');if(!box)return;
if(!q){box.innerHTML='<div class="cnt">输入城市或区县名，如：郑州、金水区、深圳南山</div>';return}
box.innerHTML='<div class="cnt">搜索中…</div>';window._wxResults=[];
try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=jsonv2&addressdetails=1&limit=8&accept-language=zh-CN&countrycodes=cn&q='+encodeURIComponent(q));
const list=await r.json();
window._wxResults=(list||[]).map(x=>{const a=parseAddr(x.address,x.display_name,x.name);
return{name:a.district?(a.city?a.city+'·'+a.district:a.district):(x.name||a.city),lat:+x.lat,lon:+x.lon,
admin:a.admin,city:a.city,district:a.district,
label:(x.display_name||'').replace(/, 中国$/,'')}})}catch(e){}
if(!window._wxResults.length){try{const r=await fetch('https://geocoding-api.open-meteo.com/v1/search?count=8&language=zh&countryCode=CN&name='+encodeURIComponent(q));
const d=await r.json();window._wxResults=(d.results||[]).map(x=>({name:x.name,lat:x.latitude,lon:x.longitude,
admin:x.admin1||'',city:x.admin2||x.name,district:'',label:[x.name,x.admin2,x.admin1].filter(Boolean).join(' · ')}))}catch(e){}}
if(!window._wxResults.length){box.innerHTML='<div class="cnt">没找到，换个写法试试（带上城市名，如：郑州市金水区）</div>';return}
box.innerHTML=window._wxResults.map((x,i)=>`<button type="button" class="wxresult" onclick="pickWeatherResult(${i})"><span>📍 ${esc(x.name)}</span><small>${esc(x.label)}</small></button>`).join('')}
function pickWeatherResult(i){const x=(window._wxResults||[])[i];if(!x)return;
dlg._snap=undefined;dlg.close();saveWeatherLoc(x.name,x.lat,x.lon,x.admin,'manual',x.city,x.district);toast('天气城市已设为 '+x.name)}
function setWeatherCity(manual){
if(manual){let loc=null;try{loc=JSON.parse(localStorage.bm_weather_loc||'null')}catch(e){}
showDlg('换城市',`<label>搜索城市 / 区县</label>
<input id="wx_q" placeholder="如：郑州、金水区、深圳南山" value="${esc((loc&&(loc.district||loc.city||loc.name))||'')}">
<div id="wx_results" style="margin-top:8px"><div class="cnt">输入后自动搜索，点候选即可，精确到区县并记住</div></div>`,
async()=>{await searchWeatherCity();return false});
$('dlgOk').textContent='搜索';
let timer=null;$('wx_q').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(searchWeatherCity,450)});
if($('wx_q').value)searchWeatherCity();return}
if(!navigator.geolocation){toast('这个浏览器不支持定位，手动选城市吧',true);setWeatherCity(true);return}
geoWeatherLoc('geo')}
function ensureLunar(){if(window.Solar)return true;
if(!window._lunarLoading){window._lunarLoading=true;const sc=document.createElement('script');
sc.src='/lunar.js';sc.onload=()=>render();sc.onerror=()=>{window._lunarLoading=false};document.head.appendChild(sc)}
return false}
function calSelDate(){const now=new Date();
if(window._calSel){const[y,m,d]=window._calSel.split('-').map(Number);return new Date(y,m-1,d)}
return new Date(now.getFullYear(),now.getMonth(),now.getDate())}
function pickCalDay(y,m,d){window._calSel=`${y}-${m}-${d}`;window._calSelOpen=false;render()}
function calMonth(off){window._calOff=(window._calOff||0)+off;render()}
function calToday(){window._calOff=0;window._calSel=null;window._calSelOpen=false;render()}
function toggleCalRem(){const c=localStorage.bm_cal_rem_collapsed==='1';localStorage.bm_cal_rem_collapsed=c?'0':'1';if(document.querySelector('.dashgrid'))renderDashKeep(['monthcal']);else render()}
function toggleCalSel(){window._calSelOpen=!window._calSelOpen;if(document.querySelector('.dashgrid'))renderDashKeep(['monthcal']);else render()}
function calEvents(){return Array.isArray(meta.cal_events)?meta.cal_events:[]}
function calDateStr(y,m,d){return y+'-'+String(m).padStart(2,'0')+'-'+String(d).padStart(2,'0')}
function calTodayStr(){const n=new Date();return calDateStr(n.getFullYear(),n.getMonth()+1,n.getDate())}
function calDueEvents(){const today=calTodayStr();const t=new Date(today+'T12:00');
return calEvents().filter(ev=>{if(ev.done||!ev.date)return false;
const diff=Math.round((new Date(ev.date+'T12:00')-t)/86400000);
return diff<=(ev.remind_days||0)}).sort((a,b)=>a.date<b.date?-1:1)}
async function calEventAct(action,id,extra){const r=await fetch('/api/cal-events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,id,...(extra||{})})});
const d=await r.json().catch(()=>({}));if(r.ok){meta.cal_events=d.cal_events;render();return true}toast(d.error||'保存失败',true);return false}
function openCalEvent(dateStr,id){const ev=id?calEvents().find(x=>x.id===id):null;
const date=ev?ev.date:(dateStr||calTodayStr());
showDlg(ev?'编辑重要事项':'圈日期 · 加重要事项',`<label>日期</label><input id="ce_date" type="date" value="${esc(date)}">
<label>事项</label><input id="ce_title" placeholder="如：交房租、生日、续费到期" value="${esc(ev?ev.title:'')}">
<label>备注（可空）</label><input id="ce_note" value="${esc(ev?ev.note||'':'')}">
<label>提前提醒</label><select id="ce_remind">${[[0,'当天提醒'],[1,'提前 1 天'],[3,'提前 3 天'],[7,'提前 7 天']].map(([v,t])=>`<option value="${v}"${ev&&ev.remind_days===v?' selected':''}>${t}</option>`).join('')}</select>`,
async()=>{const ok=await calEventAct(ev?'update':'add',ev?ev.id:null,{date:$('ce_date').value,title:$('ce_title').value,note:$('ce_note').value,remind_days:+$('ce_remind').value});
if(ok)toast(ev?'事项已保存':'已圈上，首页到期会提醒');return ok})}
async function delCalEvent(id){if(await confirmDlg('删除这个重要事项？','删除','删除事项',true))calEventAct('delete',id)}
function huangliHtml(expanded){if(!ensureLunar())return '<div class="cnt">今日黄历加载中…</div>';
const now=new Date(),sel=new Date(now.getFullYear(),now.getMonth(),now.getDate());
const solar=Solar.fromYmd(sel.getFullYear(),sel.getMonth()+1,sel.getDate()),l=solar.getLunar();
const prev=l.getPrevJieQi(),next=l.getNextJieQi();
const daysTo=Math.round((new Date(next.getSolar().getYear(),next.getSolar().getMonth()-1,next.getSolar().getDay())-sel)/86400000);
const hol=HolidayUtil.getHoliday(sel.getFullYear(),sel.getMonth()+1,sel.getDate());
const fests=[...solar.getFestivals(),...l.getFestivals()].map(String);
let detail=`<div class="hl-core"><div class="hl-big"><div class="hl-daynum">${sel.getDate()}</div>
<div class="hl-bigsub">${sel.getFullYear()}年${sel.getMonth()+1}月<br>星期${'日一二三四五六'[sel.getDay()]} · 今天</div></div>
<div class="hl-right"><div class="hl-lunar">农历${l.getMonthInChinese()}月${l.getDayInChinese()} <span class="hl-zodiac">${solar.getXingZuo()}座</span></div>
<div class="hl-meta">${l.getYearInGanZhi()}年（属${l.getYearShengXiao()}）· ${l.getMonthInGanZhi()}月 · ${l.getDayInGanZhi()}日<br>
节气 ${prev.getName()} → <b>${next.getName()}</b>（${next.getSolar().getMonth()}/${next.getSolar().getDay()}，还有${daysTo}天）${l.getJieQi()?' · <b>今日'+l.getJieQi()+'</b>':''}
${fests.length?'<br>🎉 '+fests.join(' · '):''}${hol?`<br>${hol.isWork()?'💼 调休上班':'🏖 法定假日'}：${hol.getName()}`:''}</div></div></div>
<div class="hl-yiji">
<div class="hl-yi"><span class="hl-tag">宜</span><span class="hl-pills">${l.getDayYi().map(x=>`<i>${x}</i>`).join('')||'—'}</span></div>
<div class="hl-ji"><span class="hl-tag">忌</span><span class="hl-pills">${l.getDayJi().map(x=>`<i>${x}</i>`).join('')||'—'}</span></div></div>
<div class="hl-chong"><span class="seg">冲煞 <b>冲${l.getDayChongShengXiao()}（${l.getDayChong()}）煞${l.getDaySha()}</b></span> · <span class="seg">建除 <b>${l.getZhiXing()}日</b></span> · <span class="seg">值神 <b>${l.getDayTianShen()}（${l.getDayTianShenType()}·${l.getDayTianShenLuck()}）</b></span></div>`;
if(expanded)detail+=`<div class="hl-detail">
<div>纳音：${l.getDayNaYin()}</div><div>方位：财神${l.getDayPositionCaiDesc()} · 喜神${l.getDayPositionXiDesc()} · 福神${l.getDayPositionFuDesc()}</div>
<div>吉神：${l.getDayJiShen().join(' ')||'—'}</div><div>胎神：${l.getDayPositionTai()}</div>
<div>凶煞：${l.getDayXiongSha().join(' ')||'—'}</div><div>彭祖百忌：${l.getPengZuGan()}；${l.getPengZuZhi()}</div></div>`;
return '<div class="hl-wrap">'+detail+'<div class="hl-src">数据来源：寿星天文历（lunar-javascript）· 民俗参考</div></div>'}
function monthHtml(){if(!ensureLunar())return '<div class="cnt">月历加载中…</div>';
const now=new Date(),sel=calSelDate(),off=window._calOff||0;
const base=new Date(now.getFullYear(),now.getMonth()+off,1),y=base.getFullYear(),mo=base.getMonth();
const evByDate={};calEvents().forEach(ev=>{(evByDate[ev.date]=evByDate[ev.date]||[]).push(ev)});
const first=(base.getDay()+6)%7,days=new Date(y,mo+1,0).getDate();
let cells='';for(let i=0;i<first;i++)cells+='<span></span>';
for(let d=1;d<=days;d++){const ls=Solar.fromYmd(y,mo+1,d),ll=ls.getLunar();
const h=HolidayUtil.getHoliday(y,mo+1,d);
const mark=h?(h.isWork()?'<span class="work">班</span>':'<span class="off">休</span>'):'';
const today=d===now.getDate()&&mo===now.getMonth()&&y===now.getFullYear();
const selected=d===sel.getDate()&&mo===sel.getMonth()&&y===sel.getFullYear();
const evs=evByDate[calDateStr(y,mo+1,d)]||[];
const hasOpen=evs.some(e=>!e.done);
cells+=`<span class="calcell${today?' today':''}${selected?' sel':''}${evs.length?' hasev':''}${evs.length&&!hasOpen?' doneev':''}" onclick="pickCalDay(${y},${mo+1},${d})" title="农历${ll.getMonthInChinese()}月${ll.getDayInChinese()}${ll.getJieQi()?' · '+ll.getJieQi():''}${evs.length?' · '+esc(evs.map(e=>e.title).join('、')):''}"><b>${d}${mark}</b><small>${ll.getJieQi()||ll.getDayInChinese()}</small>${hasOpen?'<span class="evdot"></span>':''}</span>`}
const selStr=calDateStr(sel.getFullYear(),sel.getMonth()+1,sel.getDate());
const selEvs=evByDate[selStr]||[];
const dueEvs=(typeof calDueEvents==='function')?calDueEvents():[];
const dueIds=new Set(dueEvs.map(e=>e.id));
/* 顶部提醒合并：到期在前、即将随后；默认全部展开（有提醒时提醒比月历重要），可手动收起并记住；7 天外的远期事项不进顶部 */
const _todayT=new Date(calTodayStr()+'T12:00');
const upcoming=calEvents().filter(e=>!e.done&&!dueIds.has(e.id)&&Math.round((new Date(e.date+'T12:00')-_todayT)/86400000)>=1&&Math.round((new Date(e.date+'T12:00')-_todayT)/86400000)<=7).sort((a,b)=>a.date<b.date?-1:1);
const remEvs=[...dueEvs.map(ev=>({ev,due:true})),...upcoming.map(ev=>({ev,due:false}))];
const remCollapsed=localStorage.bm_cal_rem_collapsed==='1';
const remIds=new Set(remEvs.map(x=>x.ev.id)); // 收起浮层时选中日也不重复列，卡高不变
const remShow=remCollapsed?[]:remEvs;
/* 选中日与顶部去重：同一事项只出现一处（优先顶部），选中日只列不在顶部的 */
const selRest=selEvs.filter(e=>!remIds.has(e.id));
const selInTop=selEvs.length-selRest.length;
const selOpen=!!window._calSelOpen;
const selShow=selOpen?selRest:selRest.slice(0,3);
const remRow=({ev,due})=>`<div class="cal-ev"><span>${due?'🔴':'🟠'}</span><span class="t" title="${esc(ev.title)}${ev.note?' · '+esc(ev.note):''}"><b>${esc(ev.title)}</b>${ev.note?' · '+esc(ev.note):''} <small class="cnt">${due?(ev.date===calTodayStr()?'今天到期':ev.date<calTodayStr()?'已过期 '+esc(ev.date):esc(ev.date)+' 到期'):esc(ev.date)+(ev.remind_days?' · 提前'+ev.remind_days+'天提醒':'')}</small></span><button onclick="calEventAct('done','${ev.id}')">完成</button><button onclick="openCalEvent(null,'${ev.id}')">编辑</button></div>`;
const evRow=ev=>`<div class="cal-ev${ev.done?' done':''}"><span>${ev.done?'✅':'🔴'}</span><span class="t" title="${esc(ev.title)}${ev.note?' · '+esc(ev.note):''}"><b>${esc(ev.title)}</b>${ev.note?' · '+esc(ev.note):''} <small class="cnt">${esc(ev.date)}${ev.remind_days?' · 提前'+ev.remind_days+'天提醒':' · 当天提醒'}</small></span>
<button onclick="calEventAct('done','${ev.id}')" title="${ev.done?'恢复':'标记完成'}">${ev.done?'恢复':'完成'}</button>
<button onclick="openCalEvent(null,'${ev.id}')">编辑</button>
<button onclick="delCalEvent('${ev.id}')">删除</button></div>`;
return `<div class="cal-wrap">${remEvs.length&&!remCollapsed?`<div class="cal-due-top" role="alert"><div class="cd-head">📌 事项提醒（${remEvs.length}）${dueEvs.length&&upcoming.length?`<small class="cnt"> 到期 ${dueEvs.length} · 即将 ${upcoming.length}</small>`:dueEvs.length?'':`<small class="cnt"> 即将到期</small>`}</div>
<div class="cal-rem-list">${remShow.map(remRow).join('')}</div></div>`:''}<div class="cal-nav" style="display:flex;align-items:center;gap:8px;margin:2px 0 6px"><button onclick="calMonth(-1)" style="min-height:28px;padding:2px 9px">‹</button>
<b style="flex:1;text-align:center">${y} 年 ${mo+1} 月</b>${remEvs.length?`<button class="cal-rem-toggle" style="margin-left:0" onclick="toggleCalRem()" title="${remCollapsed?'展开事项提醒':'收起事项提醒，查看月历'}">📌 事项提醒（${remEvs.length}）${remCollapsed?'展开 ▾':'收起 ▴'}</button>`:''}<button onclick="calToday()" style="min-height:28px;padding:2px 9px">今天</button><button onclick="calMonth(1)" style="min-height:28px;padding:2px 9px">›</button></div>
<div class="calgrid">${'一二三四五六日'.split('').map(x=>`<span class="calhead">${x}</span>`).join('')}${cells}</div></div>
<div class="cal-evlist"><div class="cnt">${selStr} ${selEvs.length?selEvs.length+' 个事项'+(selInTop?'（'+selInTop+' 个在上方提醒）':''):'暂无事项，点下面圈上'}</div>
${selShow.length?`<div class="cal-rem-list${selOpen?' open':''}">${selShow.map(evRow).join('')}</div>`:''}${selRest.length>3?`<button class="cal-more" onclick="toggleCalSel()">${selOpen?'收起 ▴':'还有 '+(selRest.length-3)+' 条 ▾'}</button>`:''}
<button class="cal-add" onclick="openCalEvent('${selStr}')">＋ 圈这一天 · 加重要事项</button></div>`}
function expandedMods(){try{if(!localStorage.bm_wx_compact1){localStorage.bm_wx_compact1='1';
const v0=JSON.parse(localStorage.bm_home_expanded||'null');
if(Array.isArray(v0))localStorage.bm_home_expanded=JSON.stringify(v0.filter(x=>x!=='weather'))}
if(!localStorage.bm_hl_compact1){localStorage.bm_hl_compact1='1';
const v1=JSON.parse(localStorage.bm_home_expanded||'null');
if(Array.isArray(v1))localStorage.bm_home_expanded=JSON.stringify(v1.filter(x=>x!=='calendar'))}
const v=JSON.parse(localStorage.bm_home_expanded||'null');
if(Array.isArray(v))return new Set(v)}catch(e){}return new Set()}
function isExpanded(id){return expandedMods().has(id)}
function toggleExpand(id){const set=expandedMods();const opening=!set.has(id);
const cardEl=document.querySelector('.dashcard[data-mod="'+CSS.escape(id)+'"]');
const h=opening&&cardEl?cardEl.getBoundingClientRect().height:0;
opening?set.add(id):set.delete(id);
localStorage.bm_home_expanded=JSON.stringify([...set]);
window._expPin=window._expPin||{};
if(opening&&h)window._expPin[id]=h;else delete window._expPin[id];
if(document.querySelector('.dashgrid'))renderDashKeep([id]);else render()}
function expandBtn(id,total,preview){if(total!=null&&total<=preview)return'';
return `<span class="more" onclick="toggleExpand('${id}')">${isExpanded(id)?'收起':'展开全部'+(total!=null?'（'+total+'）':'')}</span>`}
function saveHomeOrder(ids){localStorage.bm_home_modules=JSON.stringify(ids)}
const ICO_GRIP='<svg width="10" height="14" viewBox="0 0 10 14" fill="currentColor"><circle cx="2.5" cy="2.5" r="1.3"/><circle cx="7.5" cy="2.5" r="1.3"/><circle cx="2.5" cy="7" r="1.3"/><circle cx="7.5" cy="7" r="1.3"/><circle cx="2.5" cy="11.5" r="1.3"/><circle cx="7.5" cy="11.5" r="1.3"/></svg>';
function modHead(m,more){return `${m.title}${more||''}`}
/* 手机做减法：次要模块默认折叠（点标题展开，记住选择），桌面配置不变 */
const MOB_FOLD=['weather_today','weather_forecast','calendar','monthcal','stickies','hotlist','checklist','countdown','domains','random'];
function mobOpen(){try{return new Set(JSON.parse(localStorage.bm_mob_open||'[]'))}catch(e){return new Set()}}
function isMobFold(id){return window.innerWidth<=700&&MOB_FOLD.includes(id)&&!mobOpen().has(id)}
function toggleMobFold(ev,id){if(ev.target.closest('button,select,a,input,.more,.helpq'))return;
const s=mobOpen();s.has(id)?s.delete(id):s.add(id);localStorage.bm_mob_open=JSON.stringify([...s]);renderDashKeep([id])}
function layoutDashGrid(){const g=document.querySelector('.dashgrid');if(!g||window.innerWidth<=700)return;
for(const c of g.children){const h=c.getBoundingClientRect().height;
c.style.gridRowEnd='span '+Math.max(1,Math.ceil((h+12)/8))}}
let _dashLayoutT=null;function queueDashLayout(){clearTimeout(_dashLayoutT);
_dashLayoutT=setTimeout(()=>requestAnimationFrame(layoutDashGrid),30)}
window.addEventListener('resize',queueDashLayout);
function renderDash(){const el=$('dash');
if(isSmartView()&&panel==='views'&&!$('q').value.trim()&&curFolder!=='all'){el.innerHTML='';return}
if(curFolder!=='all'||!homeMode||$('statusFilter').value!=='all'){el.innerHTML='';return}
const searching=$('q').value.trim()&&!routeOf($('q').value);
const all=allBookmarks();
const alive=all.filter(b=>!b.path.startsWith('回收站')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('重复副本'));
const row=b=>`<div class="dashrow">${faviconHtml(b)}<a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(b.url)}')" title="${esc(b.title)}">${esc(b.title)||esc(b.url)}</a><span class="dom">${esc(domainOf(b.url))}</span></div>`;
const card=(m,body,more)=>`<div class="dashcard size-${modSize(m.id)}${body?'':' empty'}${isExpanded(m.id)?' expanded':''}${isMobFold(m.id)?' mobfold':''}" data-mod="${m.id}"><h4 onclick="toggleMobFold(event,'${m.id}')">${modHead(m,more)}</h4>${body||'<div class="cnt">暂无</div>'}</div>`;
const pend=meta.pending_changes;const pendN=pend?(pend.new_dead||[]).length+(pend.recovered||[]).length:0;
const todo=all.filter(b=>b.path.startsWith('📥 先收着')||b.path.startsWith('待整理')||b.folderId==='root').length;
const followStale=alive.filter(b=>{const n=noteOf(b);return n.source_url&&n.source_follow&&(!n.source_last||Date.now()/1000-n.source_last>30*86400)}).length;
const staleTodo=all.filter(b=>b.path.startsWith('待看')&&createdOf(b)&&Date.now()/1000-createdOf(b)>30*86400&&!openInfo(b).count).length;
const listMod=(m,items,preview=5)=>items.length?card(m,`<div class="modlist">${(isExpanded(m.id)?items:items.slice(0,preview)).map(row).join('')}</div>`,expandBtn(m.id,items.length,preview)):'';
const builders={
frequent:m=>{const exp=isExpanded(m.id),range=rankRange();
const rows=rankingRows(alive),total=rows.length;
let items=exp?rows.slice(0,30):rows.slice(0,12);
if(!exp&&items.length<12){const seen=new Set(items.map(x=>x.b.url));
const fb=alive.filter(b=>(b.path.startsWith('常用网址')||b.folderId==='root')&&!seen.has(b.url))
.map(b=>({b,n:0}));items=items.concat(fb.slice(0,12-items.length))}
const toggle=`<span class="ranktoggle"><button class="${range==='7d'?'on':''}" onclick="setRankRange('7d')">近7天</button><button class="${range==='30d'?'on':''}" onclick="setRankRange('30d')">近30天</button><button class="${range==='all'?'on':''}" onclick="setRankRange('all')">全部</button></span>`;
if(!items.length)return card(m,`<div class="freqempty"><div class="iconwall">${'<span class="freqph"></span>'.repeat(12)}</div><div class="cnt">${range!=='all'?`近${range==='30d'?30:7}天暂无点击记录，切「全部」看累计常用`:'暂无点击记录，在管理网页点开书签后统计'}</div></div>`,toggle);
return `<div class="dashcard size-${modSize(m.id)}${exp?' expanded':''}" data-mod="${m.id}"><h4>${m.title}${helpBtn('常用','按在<b>管理网页里打开</b>的次数排序（浏览器书签栏打开的统计不到）。<br><b>近7天/近30天</b>是滚动窗口：从现在往前数，不是自然周/自然月。<br>默认显示 12 条，展开最多 30 条。')}${toggle}</h4>
<div class="iconwall">${items.map(x=>`<a href="${esc(x.b.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(x.b.url)}')" title="${esc(x.b.title)}${x.n?' · '+(range==='all'?'累计':'近'+(range==='30d'?30:7)+'天')+'打开 '+x.n+' 次':''}">${faviconHtml(x.b)}<span class="tiletitle">${esc(x.b.title)||esc(domainOf(x.b.url))}</span>${x.n?`<small class="freqcnt">${x.n}次</small>`:''}</a>`).join('')}${exp?'':'<span class="freqph"></span>'.repeat(Math.max(0,12-items.length))}</div>${total>12?`<button type="button" class="freqmore" onclick="toggleExpand('${m.id}')">${exp?'收起':'展开全部（最多 30 条）'}</button>`:''}</div>`},
starred:m=>listMod(m,alive.filter(b=>noteOf(b).starred)),
recent_open:m=>listMod(m,[...alive].filter(b=>openInfo(b).last).sort((a,b)=>openInfo(b).last-openInfo(a).last)),
recent_add:m=>{const items=[...alive].filter(b=>addedOf(b)).sort((a,b)=>addedOf(b)-addedOf(a));
if(!items.length)return'';
return card(m,(`<div class="modlist">${(isExpanded(m.id)?items:items.slice(0,5)).map(row).join('')}</div>`)
+'<div class="cnt" style="margin-top:6px">只算真实新收藏，统一导入的旧书签不算</div>',expandBtn(m.id,items.length,5))},
never_opened:m=>{const ns=alive.filter(b=>!openInfo(b).count);
if(!ns.length)return'';
if(!window._neverSample||!window._neverSample.length)window._neverSample=[...ns].sort(()=>Math.random()-0.5).map(b=>b.id);
const sample=window._neverSample.map(id=>ns.find(b=>b.id===id)).filter(Boolean);
const items=isExpanded(m.id)?ns:sample.slice(0,5);
return card(m,`<div class="modlist">${items.map(row).join('')}</div>`+(ns.length?`<div class="cnt" style="margin-top:6px">共 ${ns.length} 条收藏后没打开过${isExpanded(m.id)?'':'，随机精选几条'}</div>`:''),
(isExpanded(m.id)?'':`<span class="more" onclick="window._neverSample=null;renderDashKeep(['never_opened'])">🔀 换一批</span>`)+expandBtn(m.id,ns.length,5))},
random:m=>{if(!window._homeRandom||!window._homeRandom.length)
window._homeRandom=[...alive].sort(()=>Math.random()-0.5).map(b=>b.id);
const allItems=window._homeRandom.map(id=>alive.find(b=>b.id===id)).filter(Boolean);
const items=allItems.slice(0,5);
if(!items.length)return'';
return card(m,`<div class="modlist">${items.map(row).join('')}</div>`,
`<span class="more" onclick="window._homeRandom=null;renderDashKeep(['random'])">🔀 换一批</span>`)},
todo:m=>card(m,`${calDueEvents().length?`<div class="dashrow"><a href="javascript:void(0)" onclick="openCalEvent(calTodayStr())">📌 重要事项到期 ${calDueEvents().length} 条：${esc(calDueEvents().map(e=>e.title).join('、'))}</a></div>`:''}${pendN?`<div class="dashrow"><a href="javascript:void(0)" onclick="pick('history')">🩺 检查变化 ${pendN} 条待处理</a></div>`:''}${tcPending()?`<div class="dashrow"><a href="javascript:void(0)" onclick="openTitleClean()">✂️ 标题精简有 ${tcPending()} 条待确认</a></div>`:''}
<div class="dashrow"><a href="javascript:void(0)" onclick="openReview()">🧹 先收着/未分组待归类审阅（${todo} 条）</a></div>
${staleTodo?`<div class="dashrow"><a href="javascript:void(0)" onclick="pick('never_opened')">⏰ 待看里有 ${staleTodo} 条放了超 30 天没打开</a></div>`:''}
${followStale?`<div class="dashrow"><a href="javascript:void(0)" onclick="pick('source_follow')">↩ ${followStale} 条关注的原帖超 30 天没回看，瞄一眼有没有更新</a></div>`:''}
<div class="dashrow"><a href="javascript:void(0)" onclick="setFilter('bad')">⚠️ 查看异常链接</a></div>`),
stickies:m=>card(m,stickiesHtml(isExpanded(m.id)?0:3),expandBtn(m.id,(meta.stickies||[]).length,3)),
weather_today:m=>{setTimeout(loadWeather,0);return card(m,'<div id="weatherTodayBody"><div class="cnt">加载中…</div></div>',expandBtn(m.id))},
weather_forecast:m=>{setTimeout(loadWeather,0);return card(m,'<div id="weatherForecastBody"><div class="cnt">加载中…</div></div>')},
calendar:m=>card(m,huangliHtml(isExpanded(m.id)),expandBtn(m.id)),
monthcal:m=>card(m,monthHtml()),
checklist:m=>{const items=[...(meta.todos||[])];const doneN=items.filter(x=>x.done).length;
return card(m,`<div class="stickynew"><input id="todoNew" placeholder="记一条待办…回车保存" onkeydown="if(event.key==='Enter')addTodo()"><button class="primary" onclick="addTodo()" style="min-height:38px">＋</button></div>
<div class="checklist">${items.map(it=>`<div class="checkrow${it.done?' done':''}"><input type="checkbox" ${it.done?'checked':''} onchange="homeData('todos','toggle',{id:'${it.id}'})"><span class="t">${esc(it.text)}</span><button class="rowdel" title="删除" onclick="homeData('todos','delete',{id:'${it.id}'})">✕</button></div>`).join('')||'<div class="cnt">暂无待办</div>'}</div>
${doneN?`<div class="cnt" style="margin-top:6px">已完成 ${doneN} 条 <a onclick="homeData('todos','clear_done')">清除</a></div>`:''}`)},
countdown:m=>{const items=[...(meta.countdowns||[])];const today=new Date(calTodayStr()+'T12:00');
return card(m,`<div class="cdadd"><input id="cdTitle" placeholder="如：发工资 / 假期"><input type="date" id="cdDate"><button class="primary" onclick="addCountdown()">＋</button></div>
<div class="cdlist">${items.map(it=>{const diff=Math.round((new Date(it.date+'T12:00')-today)/86400000);
return `<div class="cdrow"><span class="t"><b>${esc(it.title)}</b><br><small class="cnt">${esc(it.date)}</small></span><span class="cddays${diff<0?' past':''}">${diff===0?'就是今天':diff>0?'还有 '+diff+' 天':'已过 '+(-diff)+' 天'}</span><button class="rowdel" title="删除" onclick="homeData('countdowns','delete',{id:'${it.id}'})">✕</button></div>`}).join('')||'<div class="cnt">暂无倒计时，加一个重要日子</div>'}</div>`)},
hotlist:m=>{setTimeout(loadHot,0);const src=hotSource();
const toggle=`<span class="hotselwrap"><select class="hotsel" aria-label="热榜来源" onchange="setHotSource(this.value)">${[['baidu','百度'],['weibo','微博'],['zhihu','知乎'],['toutiao','头条'],['ithome','IT之家']].map(([v,t])=>`<option value="${v}" ${src===v?'selected':''}>${t}</option>`).join('')}</select></span>`;
return card({...m,title:m.title+helpBtn('热榜','数据由<b>服务器</b>抓取，打开页面或切回标签页时更新，默认百度热搜，可切微博/知乎/头条/IT之家。<br>某个来源抓不到时会提示，换一个来源或稍后重试。')},'<div id="hotBody"><div class="cnt">热榜加载中…</div></div>',toggle+expandBtn(m.id,30,8))},
domains:m=>{const cnt={};alive.forEach(b=>{const d=domainOf(b.url);if(d)cnt[d]=(cnt[d]||0)+1});
const allDoms=Object.entries(cnt).filter(([,n])=>n>=3).sort((a,b)=>b[1]-a[1]);
const doms=isExpanded(m.id)?allDoms:allDoms.slice(0,12);
if(!allDoms.length)return'';
return card(m,`<div class="domchips">${doms.map(([d,n])=>
`<span onclick="pick('domain:${esc(d)}')">🌐 ${esc(d)} ${n}</span>`).join('')||'<div class="cnt">暂无</div>'}</div>`,
expandBtn(m.id,allDoms.length,12))}};
let mods=homeModules().map(id=>allHomeModules().find(m=>m.id===id)).filter(Boolean);
if(window.innerWidth<=700){const pri={frequent:0,recent_open:1,recent_add:2,starred:3,todo:4,never_opened:5};
mods=mods.map((m,i)=>[m,i]).sort((a,b)=>((pri[a[0].id]??(a[0].custom?6:10+a[1]))-(pri[b[0].id]??(b[0].custom?6:10+b[1])))).map(x=>x[0])}
const gridHtml=mods.map(m=>{if(m.custom){const items=customCardItems(m.custom,alive);
const exp=isExpanded(m.id);const show=exp?items:items.slice(0,6);
return `<div class="dashcard size-${modSize(m.id)}${exp?' expanded':''}" data-mod="${m.id}"><h4>${modHead(m,(items.length>1?`<span class="more" title="在新标签页打开这张卡片的全部 ${items.length} 条链接" onclick="openCustomCard('${m.custom.id}')">↗ 全开 ${items.length}</span>`:'')+`<span class="more" onclick="editCustomCard('${m.custom.id}')">✎ 编辑</span>`+expandBtn(m.id,items.length,6))}</h4>
<div class="iconwall">${show.map(b=>`<a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(b.url)}')" title="${esc(b.title)}">${faviconHtml(b)}<span class="tiletitle">${esc(b.title)||esc(domainOf(b.url))}</span></a>`).join('')||'<div class="cnt">卡片里暂无书签，点编辑添加</div>'}</div></div>`}
return builders[m.id]?builders[m.id](m):''}).join('');
el.innerHTML=`${searching?'':`<div class="dashgrid">${gridHtml}</div>`}
${searching||gridHtml?'':'<div class="empty">首页模块都关掉了或暂无内容，点右下角「首页模块」勾选要显示的模块</div>'}
<button id="addBmBtn" onclick="openAdd()" title="添加书签（Alt+N）">＋ 添加书签</button>
<button id="homeModBtn" onclick="openHomeCustomize()" title="勾选首页显示哪些模块">⚙ 首页模块</button>`;
for(const [mid,hh] of Object.entries(window._expPin||{})){if(!isExpanded(mid))continue;
const c=el.querySelector('.dashcard[data-mod="'+CSS.escape(mid)+'"]');if(c)c.style.height=hh+'px'}
layoutDashGrid();queueDashLayout();setTimeout(layoutDashGrid,350);
}
const VIEW_TITLES={frequent:['⭐ 常用','按在管理网页打开次数排序'],starred:['⭐ 星标收藏','你星标过的书签'],
recent_open:['🕐 最近打开','最近在管理网页点开的'],recent_add:['🆕 最近添加','真实新收藏（导入的旧书签不算）'],
never_opened:['💤 从未打开','收藏后还没在管理网页打开过，首页随机精选'],random:['🎲 随机翻旧账','随机抽的旧书签'],
all:['📚 全部书签','所有真实文件夹的书签'],source_follow:['↩ 关注原帖','超 30 天没回原帖看更新的，点 ↩ 回帖子瞄一眼']};
function renderPageHead(items){syncChips();const el=$('pagehead');if(!el)return;
const q=$('q').value.trim();let title,sub='',titleIcon='';
if($('statusFilter').value==='dup'){title='🔁 重复链接';sub='同一网址存了多份，处理后多余副本移入重复副本'}
else if($('statusFilter').value==='noted'){title='💬 有备注';sub='写过备注的书签，备注过的更有印象'}
else if(q&&!routeOf(q)){title='🔍 搜索结果';sub='关键词：'+q+(privateUnlocked?(localStorage.bm_search_include_trash==='1'?' · 含失效待恢复+回收站':' · 含失效待恢复 · 不含回收站'):' · 含失效待恢复')}
else if(curFolder.startsWith('domain:')){title='🌐 '+curFolder.slice(7);sub='这个域名下的全部书签'}
else if(VIEW_TITLES[curFolder]){[title,sub]=VIEW_TITLES[curFolder];
if(isSmartView()&&curFolder!=='all')sub+=' · ✦ 网页视图，浏览器书签栏里没有这个分组'}
else if(curFolder==='root'){title='未分组（根目录）';titleIcon=pinSvg();sub='直接放在书签栏根目录的书签'}
else{const f=findFolder(curFolder);
if(f&&['失效待恢复','重复副本','确认失效','大概率失效'].includes(f.title))sub=f.title==='重复副本'?'🔁 这里是重复的多余副本：同一网址（忽略 www、末尾斜杠和 utm 等跟踪参数）存了多份时，原分类保留一份、多余的移到这里。原来有 3 份，这里就会有 2 条一样的。不计入总数，可放心删除；不要移回，移回会再次形成重复。删除后仍可恢复。':'⚠️ 先别急着删：这里是单独收起来的失效书签，原分类里已经没有了。确认失效=404/410 二次复核仍死且两处检测都负面；大概率失效=域名解析失败，或一处 404 另一处被拦截。被拦截/连不上不算失效、不会自动移进来。检测用服务器网络可能误判，能正常打开的请移回原分类。删除后仍可恢复。';
title=(f?f.title:curFolder).replace(/^📥 /,'');titleIcon=f&&f.title==='📥 先收着'?inboxSvg():f&&f.title==='回收站'?trashSvg():folderSvg(true,f?folderStyle(f.id).color:'');sub='真实文件夹，同步到浏览器书签栏（含子文件夹）'}
el.innerHTML=`<button class="backhome" onclick="goHome()">← ${esc(folderStyle('__home__').title||'首页')}</button><h2>${titleIcon}${esc(title)}</h2><span class="phcnt">共 ${items.length} 条</span>${sub?`<div class="phsub${sub.startsWith('⚠️')?' warnnote':''}">${esc(sub)}${sub.startsWith('⚠️')?` <button class="primary" style="margin-left:8px" onclick="restoreRecoveredTop()">↩ 一键恢复已恢复项</button>`:''}${dupCopies().length&&(sub.startsWith('⚠️')||sub.startsWith('🔁'))?` <button style="margin-left:8px" onclick="deleteDupCopies()">🗑 删除重复副本（${dupCopies().length}）</button>`:''}</div>`:''}`;
$('groupSel').style.display=curFolder==='all'?'':'none';
const _gw=$('groupSel').closest('.csel');if(_gw)_gw.style.display=curFolder==='all'?'':'none';syncCustomSelects();
$('draghint').style.display=(findFolder(curFolder)||curFolder==='root')?'':'none'}
function render(){try{ // 记住当前视图，浏览器刷新后恢复原位置（全新打开仍默认首页；神秘星球不恢复、搜索词不恢复）
if(curFolder==='private')sessionStorage.removeItem('bm_view');
else if(!$('q').value.trim())sessionStorage.bm_view=JSON.stringify({home:homeMode,folder:curFolder})}catch(e){}
for(const fn of [enhanceSelects,syncCustomSelects,syncModeBtns,renderStats,renderSide,renderBanner,renderDash]){try{fn()}catch(e){console.error(fn.name,e)}}
const isHome=homeMode&&curFolder==='all'&&(!$('q').value.trim()||!!routeOf($('q').value))&&$('statusFilter').value==='all';
$('toolbar').style.display=(isHome||['history','activity','settings','backups','import','private'].includes(curFolder))?'none':'';
if(isHome||['history','activity','settings','backups','import','private'].includes(curFolder))$('pagehead').innerHTML='';
if(isHome){$('list').innerHTML='';$('list').className='';updateBatch();return}
if(curFolder==='history'){$('dash').innerHTML='';renderHistory();return}
if(curFolder==='private'){$('dash').innerHTML='';renderPrivate();updateBatch();return}
if(curFolder==='activity'){$('dash').innerHTML='';renderActivity();return}
if(curFolder==='backups'){$('dash').innerHTML='';renderBackups();return}
if(curFolder==='settings'){$('dash').innerHTML='';try{renderSettings()}catch(e){console.error('renderSettings',e);
$('list').innerHTML='<div class="viewcard"><h4>⚙️ 设置</h4><p>设置页渲染出错，请刷新重试；若反复出现，把这句发给维护者：'+esc(String(e&&e.message||e))+'</p><button class="primary" onclick="location.reload()">刷新页面</button></div>'}return}
if(curFolder==='import'){$('dash').innerHTML='';renderImport();return}
const items=visible();renderPageHead(items);
const _q=$('q').value.trim();
if(_q&&!routeOf(_q)&&!items.length){$('toolbar').style.display='none';
$('list').className='';$('dash').innerHTML='';
$('list').innerHTML=`<div class="empty">书签里没搜到「${esc(_q)}」<div style="margin-top:12px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap">
${/^https?:\/\/\S+$/i.test(_q)?`<button class="primary" onclick="openAdd('${esc(_q)}')">＋ 添加这个链接</button>`:''}
<button onclick="window.open(ROUTES['/g']('${esc(_q)}'),'_blank','noopener')">去 Google 搜</button>
<button onclick="window.open(ROUTES['/b']('${esc(_q)}'),'_blank','noopener')">去百度搜</button></div></div>`;
updateBatch();return}
const mode=displayMode();
document.querySelectorAll('#modebtns button').forEach(b=>b.classList.toggle('on',b.dataset.mode===mode));
$('list').className='seglist mode-'+mode;
$('listinfo').textContent=`共 ${items.length} 条`;
if(curFolder==='all'&&$('statusFilter').value!=='dup'){
renderSegmented(items,mode);bindDrag();updateBatch();
syncSelAll(items);return}
if($('statusFilter').value==='dup'&&items.length){
$('list').className='seglist dupwrap';
const groups={};items.forEach(b=>{(groups[normUrl(b.url)]=groups[normUrl(b.url)]||[]).push(b)});
const keepOf=g=>g.find(b=>!isBadPath(b))||g[0];
let idx=0,h='';
const allExtra=Object.values(groups).flatMap(g=>{const k=keepOf(g);
return g.filter(b=>b!==k).map(b=>b.id)}).join(',');
h+=`<div class="viewnote">🔁 共 ${Object.keys(groups).length} 组重复，一组一块横向对照。
<b>重复怎么判断：</b>网址规范化后相同就算同一条——忽略 www、末尾斜杠、utm/spm/from/ref/share 等跟踪参数，其余参数不同仍算不同网址。
<span style="color:var(--st-ok-fg);font-weight:700">绿色「建议保留」</span>是正常文件夹里的那份，
<span style="color:var(--st-dup-fg);font-weight:700">黄色「多余」</span>处理后移入「重复副本」，不直接删除、不计入总数。
已在「重复副本/失效待恢复」里的已处理副本不参与检测，所以副本里有两条一样的也不会再报重复。
<button style="margin-left:8px" onclick="moveExtras('${allExtra}')">一键处理全部重复组</button></div>`;
Object.entries(groups).forEach(([url,g],gi)=>{
const keep=keepOf(g);
const ordered=[keep,...g.filter(b=>b!==keep)];
const extra=ordered.slice(1).map(b=>b.id).join(',');
h+=`<section class="dupgroup ${gi%2?'alt':''}">
<div class="duphead"><span>🔁</span><span class="t" title="${esc(url)}">${esc(url)}</span>
<span class="n">${g.length} 条重复</span>
<button onclick="moveExtras('${extra}')">多余副本移入重复副本</button></div>
<div class="duprow">${ordered.map(b=>`<div class="dupcell ${b===keep?'keep':'extra'}">
<span class="duptag ${b===keep?'keep':'extra'}">${b===keep?'✅ 建议保留':'多余'}</span>
${itemHtml(b,idx++,'list')}</div>`).join('')}</div></section>`});
$('list').innerHTML=h;
}else{
const _deadView=items.length&&items.every(b=>b.path.startsWith('失效待恢复'));
const _srcItems=_deadView?items.filter(b=>noteOf(b).source_url):[];
const _restItems=_srcItems.length?items.filter(b=>!noteOf(b).source_url):items;
let _idx=0;
$('list').innerHTML=items.length?(_srcItems.length?`<div class="seghead" style="cursor:default"><span class="segbar"></span>↩ 有出处 · 可回原帖找回<span class="cnt">${_srcItems.length} 条，先处理有线索的</span></div>`
+_srcItems.map(b=>`<div>${itemHtml(b,_idx++)}<div style="margin:-4px 0 10px 8px"><button onclick="openSource('${b.id}')" style="min-height:30px">↩ 回出处看看（${esc(domainOf(noteOf(b).source_url))}）</button></div></div>`).join('')
+(_restItems.length?`<div class="seghead" style="cursor:default"><span class="segbar"></span>其他失效<span class="cnt">${_restItems.length} 条</span></div>`:''):'')
+_restItems.map(b=>itemHtml(b,_idx++)).join('')
:`<div class="empty">${$('statusFilter').value==='dup'
?'✅ 当前没有待处理重复，所以不显示一键处理按钮。<br>重复按规范化网址判断（忽略 www、末尾斜杠和跟踪参数）；「重复副本」里的是已处理多余副本，不参与检测、不计入总数，原分类已保留一份，可放心删除。'
:findFolder(curFolder)?'这个文件夹（含子文件夹）是空的，收藏时可存进来，或把书签拖进来':'这里没有书签'}</div>`}
bindDrag();updateBatch();
syncSelAll(items)}
function bindDrag(){document.querySelectorAll('.item[draggable=true]').forEach(el=>{
el.addEventListener('dragstart',e=>{dragId=el.dataset.id;el.classList.add('dragging');
e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',dragId)});
el.addEventListener('dragend',()=>{dragId=null;document.querySelectorAll('.item').forEach(x=>x.classList.remove('dragging','drop-before','drop-after'))});
el.addEventListener('dragover',e=>{if(!dragId||dragId===el.dataset.id)return;e.preventDefault();
const r=el.getBoundingClientRect(),after=e.clientY>r.top+r.height/2;
el.classList.toggle('drop-after',after);el.classList.toggle('drop-before',!after)});
el.addEventListener('dragleave',()=>el.classList.remove('drop-before','drop-after'));
el.addEventListener('drop',async e=>{e.preventDefault();if(!dragId||dragId===el.dataset.id)return;
const after=el.classList.contains('drop-after');
const ids=visible().map(b=>b.id).filter(id=>id!==dragId);
ids.splice(ids.indexOf(el.dataset.id)+(after?1:0),0,dragId);
if(await mutate('reorder_bookmarks',{folder_id:curFolder,ids}))toast('顺序已保存')})})}
function applySel(ev,id,idx,on){const items=visible();
const validIdx=items[idx]&&String(items[idx].id)===String(id)?idx:items.findIndex(b=>String(b.id)===String(id));
if(ev.shiftKey&&lastSelIdx!==null&&validIdx>=0&&lastSelIdx<items.length){
const [a,b]=[Math.min(lastSelIdx,validIdx),Math.max(lastSelIdx,validIdx)];
for(let i=a;i<=b;i++)on?selected.add(items[i].id):selected.delete(items[i].id)}
else on?selected.add(id):selected.delete(id);
lastSelIdx=validIdx>=0?validIdx:null;render()}
function toggleSel(ev,id,idx){ev.stopPropagation();applySel(ev,id,idx,ev.target.checked)}
function cardClick(ev,id,idx){
if(sceneMode)return;
if(ev.target.closest('a,button,input,select,label,.grip,.acts'))return;
applySel(ev,id,idx,!selected.has(id))}
function clearSel(){selected.clear();lastSelIdx=null;render()}
function updateBatch(){$('batchbar').style.display=selected.size?'flex':'none';
$('batchinfo').textContent=`已选 ${selected.size} 条`;
const bok=$('batchOk');if(bok){const nb=[...selected].filter(id=>{const b=allBookmarks().find(x=>String(x.id)===String(id));
return b&&statuses[b.url]&&statuses[b.url]!=='ok'&&!(meta.status_override||{})[b.url]}).length;
bok.style.display=nb?'':'none';bok.textContent=`✅ 标注正常（${nb}）`}
const bb=$('batchBack');if(bb){const visIds=new Set(visible().map(b=>String(b.id)));
const n=[...selected].filter(id=>{if(!visIds.has(String(id)))return false;
const b=allBookmarks().find(x=>String(x.id)===String(id));return b&&b.path.startsWith('失效待恢复')}).length;
bb.style.display=n?'':'none';bb.textContent=`↩ 移回原分组（已选 ${n}）`}
const inPriv=curFolder==='private';
const show=(id,on)=>{const el=$(id);if(el)el.style.display=on?'':'none'};
show('moveWrap',!inPriv);show('batchMoveBtn',!inPriv);show('batchDelBtn',!inPriv);
show('batchOpenBtn',!inPriv);show('batchCheck',!inPriv);
show('batchToPrivate',!inPriv&&privateUnlocked);
show('batchFromPrivate',inPriv);
if(inPriv){show('batchOk',false);show('batchBack',false)}}
async function mutate(action,payload){if(sceneMode){toast('只读登录，不能修改',true);return false}const r=await fetch('/api/mutate',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({action,hash,...payload})});
const d=await r.json().catch(()=>({}));
if(r.status===409){toast(d.error||'数据已更新，已为你刷新',true);await load();return false}
if(!r.ok){toast(d.error||'操作失败',true);return false}
hash=d.hash;await load();return true}
function folderOptions(sel){return noTrashFolders().map(f=>
`<option value="${f.id}" ${String(f.id)===String(sel)?'selected':''}>${'　'.repeat(f.depth)}${esc(f.title.replace(/^📥 /,''))}</option>`).join('')}
// ===== 自定义下拉：全站原生 select 只做隐藏数据源，界面统一主题 =====
function enhanceSelect(sel){if(sel._csel||sel.id==='moveTarget'||!sel.parentNode)return;
const wrap=document.createElement('span');wrap.className='csel';
sel.parentNode.insertBefore(wrap,sel);wrap.appendChild(sel);sel._csel=wrap;
const btn=document.createElement('button');btn.type='button';btn.className='csel-btn';
btn.setAttribute('aria-haspopup','listbox');
btn.innerHTML='<span class="csel-label"></span><span class="csel-caret">▾</span>';
const menu=document.createElement('div');menu.className='csel-menu';menu.setAttribute('role','listbox');
wrap.append(btn,menu);
const sync=()=>{const o=sel.options[sel.selectedIndex];
const label=o?o.textContent.trim():'请选择';const lb=btn.querySelector('.csel-label');
if(lb.textContent!==label)lb.textContent=label;
if(btn.disabled!==sel.disabled)btn.disabled=sel.disabled;
const disp=sel.style.display==='none'?'none':'';
if(wrap.style.display!==disp)wrap.style.display=disp};
sel._cselSync=sync;
const build=()=>{menu.innerHTML=[...sel.options].map((o,i)=>
`<div class="csel-opt${i===sel.selectedIndex?' on':''}" role="option" data-i="${i}">${esc(o.textContent.trim())}${i===sel.selectedIndex?' <span style="float:right">✓</span>':''}</div>`).join('')
||'<div class="csel-opt">暂无选项</div>';
menu.querySelectorAll('.csel-opt[data-i]').forEach(el=>el.onclick=e=>{e.stopPropagation();
sel.selectedIndex=+el.dataset.i;wrap.classList.remove('open');sync();
sel.dispatchEvent(new Event('input',{bubbles:true}));
sel.dispatchEvent(new Event('change',{bubbles:true}));btn.focus()})};
btn.onclick=e=>{e.stopPropagation();const was=wrap.classList.contains('open');
document.querySelectorAll('.csel.open').forEach(x=>x.classList.remove('open'));
if(!was){build();sync();wrap.classList.add('open');
const r=btn.getBoundingClientRect(),mh=menu.offsetHeight;
wrap.classList.toggle('up',r.bottom+mh+12>innerHeight&&r.top>mh+12);
const on=menu.querySelector('.on');if(on)on.scrollIntoView({block:'nearest'})}};
btn.onkeydown=e=>{if(e.key==='Escape'){wrap.classList.remove('open')}
else if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();
if(!wrap.classList.contains('open')){btn.click();return}
const opts=[...menu.querySelectorAll('.csel-opt[data-i]')];
let i=opts.findIndex(x=>x.classList.contains('hl'));
i=i<0?sel.selectedIndex:Math.min(opts.length-1,Math.max(0,i+(e.key==='ArrowDown'?1:-1)));
opts.forEach(x=>x.classList.remove('hl'));
if(opts[i]){opts[i].classList.add('hl');opts[i].scrollIntoView({block:'nearest'})}}
else if(e.key==='Enter'&&wrap.classList.contains('open')){
const hl=menu.querySelector('.hl');if(hl){e.preventDefault();hl.click()}}};
sel.addEventListener('change',sync);sync()}
function enhanceSelects(root){(root||document).querySelectorAll('select').forEach(enhanceSelect)}
function syncCustomSelects(){document.querySelectorAll('select').forEach(x=>{if(x._cselSync)x._cselSync()})}
document.addEventListener('click',e=>{if(!e.target.closest('.csel'))
document.querySelectorAll('.csel.open').forEach(x=>x.classList.remove('open'))});
// ===== 自定义确认框（替代原生 confirm）=====
let _cfmResolve=null;
function confirmDlg(msg,okText,title,danger){return new Promise(res=>{
$('cfmTitle').textContent=title||'确认';$('cfmBody').textContent=msg;
const ok=$('cfmOk');ok.textContent=okText||'确定';ok.className=danger?'danger':'primary';
_cfmResolve=res;$('cfm').showModal();ok.focus()})}
function cfmDone(v){const c=$('cfm');if(c.open)c.close();
if(_cfmResolve){_cfmResolve(v);_cfmResolve=null}}
function dlgSnapshot(){return [...dlg.querySelectorAll('#dlgBody input,#dlgBody select,#dlgBody textarea')].map(el=>el.type==='checkbox'||el.type==='radio'?el.checked:el.value).join('\u0001')}
function dlgDirty(){return dlg.open&&dlg._snap!==undefined&&dlgSnapshot()!==dlg._snap}
async function closeDlg(){if(dlgDirty()&&!await confirmDlg('有未保存的改动，确定关闭吗？','确定关闭','未保存的改动',true))return false;dlg.close();return true}
function showDlg(title,bodyHtml,onOk){dlg.classList.remove('wide');
$('dlgTitle').textContent=title;$('dlgBody').innerHTML=bodyHtml;
$('dlgOk').textContent='保存';$('dlgOk').className='primary';$('dlgCancel').textContent='取消';$('dlgCancel').style.display='';
$('dlgOk').onclick=async()=>{if(await onOk())dlg.close()};
$('dlgCancel').onclick=()=>closeDlg();
dlg._snap=undefined;dlg.showModal();enhanceSelects(dlg);syncCustomSelects();dlg._snap=dlgSnapshot();
const first=dlg.querySelector('input');if(first)first.focus()}
dlg.addEventListener('cancel',e=>{e.preventDefault();closeDlg()});
$('cfm').addEventListener('cancel',e=>{e.preventDefault();cfmDone(false)});
$('cfm').addEventListener('click',e=>{if(e.target===$('cfm'))cfmDone(false)});
dlg.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing&&!/TEXTAREA|SELECT/.test(e.target.tagName)&&e.target.type!=='checkbox'){e.preventDefault();$('dlgOk').click()}})
function openAdd(preset){if(sceneMode){toast('只读登录，不能添加',true);return}showDlg('＋ 新增书签',`<div class="addprev" id="f_prev" style="display:${preset?'flex':'none'}"><img id="f_fav" alt="" src="${preset?'https://www.google.com/s2/favicons?domain='+esc(domainOf(preset))+'&sz=64':''}" onerror="this.style.visibility='hidden'"><span><span class="dom" id="f_dom">${preset?esc(domainOf(preset)):''}</span><br><span class="cnt">收藏到书签栏，同步到各浏览器</span></span></div><label>网址（填完自动抓标题）</label><input id="f_url" placeholder="https://…" value="${esc(preset||'')}">
<label>标题</label><input id="f_title"><div id="f_hint" style="font-size:13px;color:var(--muted);margin-top:6px"></div>
<label>文件夹</label><select id="f_folder">${folderOptions(isSmartView()||['backups','settings','import'].includes(curFolder)?(folders().find(f=>f.title==='📥 先收着')?.id||'root'):curFolder)}</select>
<details style="margin:8px 0"><summary style="cursor:pointer">备注 / 出处（可选）</summary>
<label>备注（仅管理网页可见，不同步到浏览器）</label><input id="f_note" placeholder="写一句备注…">
<label>出处链接（论坛原帖地址，链接失效/更新时回原帖找）</label><input id="f_source" placeholder="https://…">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="f_follow" style="width:auto"> 关注原帖更新（太久没回看会在待处理提醒）</label></details>`,
async()=>{const url=$('f_url').value.trim(),note=$('f_note').value.trim(),src=$('f_source').value.trim(),follow=$('f_follow').checked;
const ok=await mutate('add_bookmark',{title:$('f_title').value,url,folder_id:$('f_folder').value});
if(ok){if(note||src||follow){await saveNote(url,{note,source_url:src,source_follow:follow});render();
if(src&&!/^https?:\/\//i.test(src))toast('书签已添加，但出处链接需以 http(s):// 开头，未保存出处',true);
else toast('书签已添加')}else toast('书签已添加')}return ok});
$('f_url').addEventListener('input',()=>{const u=$('f_url').value.trim();const pv=$('f_prev');if(!pv)return;
if(/^https?:\/\//i.test(u)){pv.style.display='flex';$('f_dom').textContent=domainOf(u);
const fv=$('f_fav');fv.style.visibility='';fv.src='https://www.google.com/s2/favicons?domain='+domainOf(u)+'&sz=64'}else pv.style.display='none'});
$('f_url').addEventListener('blur',async()=>{const url=$('f_url').value.trim();if(!url)return;
const all=allBookmarks();const dup=all.find(b=>normUrl(b.url)===normUrl(url));
if(dup){($('f_hint')||{}).textContent='⚠️ 已收藏在「'+(dup.path||'未分组')+'」';return}
try{const dom=domainOf(url).replace(/^www\./,'');
const same=all.filter(b=>domainOf(b.url).replace(/^www\./,'')===dom&&b.path);
if(same.length){const cnt={};same.forEach(b=>cnt[b.path]=(cnt[b.path]||0)+1);
const best=Object.entries(cnt).sort((a,b)=>b[1]-a[1])[0][0];
($('f_hint')||{}).textContent='同域名已有 '+same.length+' 条，建议放「'+best+'」';
const f=folders().find(x=>best.endsWith(x.title));if(f)$('f_folder').value=f.id}}catch(e){}
if(!$('f_title').value){($('f_hint')||{}).textContent='正在抓取标题…';
try{const r=await fetch('/api/fetch-title',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
const d=await r.json();if(d.title&&$('f_title')){$('f_title').value=d.title;($('f_hint')||{}).textContent=''}
else ($('f_hint')||{}).textContent=d.error||'没抓到标题，手动填一下'}catch(e){($('f_hint')||{}).textContent='抓取失败，手动填标题'}}});
if(preset)$('f_url').dispatchEvent(new Event('blur'))}
function openEdit(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
showDlg('编辑书签',`<label>标题</label><input id="f_title" value="${esc(b.title)}">
<label>网址（改完自动抓新标题）</label><input id="f_url" value="${esc(b.url)}"><div id="f_hint" style="font-size:13px;color:var(--muted);margin-top:6px"></div>
<label>文件夹（改这里就是移动）</label><select id="f_folder">${folderOptions(b.folderId)}</select>
<label>备用地址（内网/外网双链接，可空；仅管理网页）</label><input id="f_alt" value="${esc(noteOf(b).alt_url||'')}" placeholder="http://192.168.… 或 https://…">
<details class="srcfold" style="margin:8px 0"${noteOf(b).source_url?' open':''}><summary style="cursor:pointer" id="f_source_sum">↩ 出处（原帖）${noteOf(b).source_url?' · '+esc(domainOf(noteOf(b).source_url)):' · 未填'}</summary>
<label>出处链接（论坛帖子地址）</label><input id="f_source" value="${esc(noteOf(b).source_url||'')}" placeholder="https://…" oninput="srcSum(this,'f_source_sum')">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="f_follow" ${noteOf(b).source_follow?'checked':''} style="width:auto"> 关注原帖更新</label></details>`,
async()=>{const ok=await mutate('edit_bookmark',{id,title:$('f_title').value,url:$('f_url').value,folder_id:$('f_folder').value});
if(ok){await saveNote($('f_url').value.trim(),{alt_url:$('f_alt').value.trim(),source_url:$('f_source').value.trim(),source_follow:$('f_follow').checked});toast('已保存')}return ok});
let lastFetchedUrl=b.url;
const fetchNewTitle=async()=>{const url=$('f_url').value.trim();
if(!url||url===lastFetchedUrl||!/^https?:\/\//i.test(url))return;
lastFetchedUrl=url;const hint=$('f_hint');if(!hint)return;
hint.textContent='网址变了，正在抓取新标题…';
try{const r=await fetch('/api/fetch-title',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
const d=await r.json();
if(!$('f_hint')||$('f_url').value.trim()!==url)return;
if(d.title&&d.title!==$('f_title').value.trim()){
if(!$('f_title').value.trim()){$('f_title').value=d.title;hint.textContent='已自动填入抓到的标题'}
else{hint.innerHTML=`抓到新标题：「${esc(d.title)}」 <button type="button" id="f_use_title" style="min-height:28px;padding:3px 10px;font-size:12.5px">替换标题</button> <button type="button" id="f_keep_title" style="min-height:28px;padding:3px 10px;font-size:12.5px">保留原标题</button>`;
$('f_use_title').onclick=()=>{$('f_title').value=d.title;hint.textContent='已替换为新标题'};
$('f_keep_title').onclick=()=>{hint.textContent='保留原标题'}}}
else hint.textContent=d.title?'抓到的标题和现在一样':(d.error||'没抓到新标题，原标题不变')}
catch(e){if($('f_hint'))hint.textContent='抓取新标题失败，原标题不变'}};
$('f_url').addEventListener('blur',fetchNewTitle);
$('f_url').addEventListener('paste',()=>setTimeout(fetchNewTitle,0))}
function openMove(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
showDlg('移动书签',`<label>移动到文件夹</label><select id="f_folder">${folderOptions(b.folderId)}</select>`,
async()=>{const ok=await mutate('move_bookmarks',{ids:[id],folder_id:$('f_folder').value});
if(ok)toast('已移动');return ok})}
async function copyLink(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
try{await navigator.clipboard.writeText(b.url);toast('链接已复制')}
catch(e){showDlg('复制链接',`<label>手动复制这个链接</label><input id="cp_url" readonly value="${esc(b.url)}">`,
async()=>true);$('dlgOk').textContent='关闭';setTimeout(()=>{$('cp_url').select()},50)}}
async function delOne(id){const b=allBookmarks().find(x=>x.id===id);
if(await confirmDlg(`删除「${b?b.title:id}」？删除后仍可恢复。`,
'删除','删除书签',true)){selected.delete(id);
if(await mutate('delete_bookmarks',{ids:[id]}))toast('已删除 1 条')}}
async function batchMarkNormal(){const items=[...selected].map(id=>allBookmarks().find(x=>String(x.id)===String(id)))
.filter(b=>b&&statuses[b.url]&&statuses[b.url]!=='ok'&&!(meta.status_override||{})[b.url]);
if(!items.length){toast('选中的都已经是正常');return}
if(!await confirmDlg(`把选中的 ${items.length} 条标注为正常？\n\n${items.slice(0,10).map(b=>'· '+(b.title||b.url)).join('\n')}${items.length>10?'\n…等 '+items.length+' 条':''}\n\n标注后后续检查不再判它们失效。`,'标注正常','批量标注正常'))return;
const r=await fetch('/api/status-override',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({urls:items.map(b=>b.url),on:true})});
if(r.ok){meta.status_override=meta.status_override||{};
items.forEach(b=>{meta.status_override[b.url]=1;statuses[b.url]='ok'});
selected.clear();toast(`已标注正常 ${items.length} 条`);render()}else toast('操作失败',true)}
async function batchDelete(){if(await confirmDlg(`删除选中的 ${selected.size} 条书签？删除后仍可恢复。`,'删除','批量删除',true)){
const n=selected.size;if(await mutate('delete_bookmarks',{ids:[...selected]})){selected.clear();toast(`已删除 ${n} 条`);render()}}}
async function batchMove(){const n=selected.size;
if(await mutate('move_bookmarks',{ids:[...selected],folder_id:$('moveTarget').value})){selected.clear();toast(`已移动 ${n} 条`);render()}}
function openAddFolder(parentId){if(sceneMode){toast('只读登录，不能修改',true);return}showDlg(parentId?'新建子文件夹':'新建文件夹',`<label>名称</label><input id="f_title">
<label>上级文件夹</label><select id="f_folder">${folderOptions(parentId||(curFolder==='all'?'root':curFolder))}</select>`,
async()=>{const ok=await mutate('add_folder',{title:$('f_title').value,parent_id:$('f_folder').value});
if(ok)toast('文件夹已创建');return ok})}
function findFolder(id){let found=null;(function walk(nodes){for(const n of nodes){
if(n.type==='folder'){if(String(n.id)===String(id))found=n;walk(n.children)}}})(tree);return found}
function openRename(id){const f=findFolder(id);if(!f)return;
showDlg('重命名文件夹',`<label>名称</label><input id="f_title" value="${esc(f.title)}">`,
async()=>{const ok=await mutate('rename_folder',{id,title:$('f_title').value});
if(ok)toast('已重命名');return ok})}
async function delFolder(id){const f=findFolder(id);if(!f)return;const cnt=countBookmarks(f.children);
if(!cnt){if(await confirmDlg(`删除空文件夹「${f.title}」？`,'删除文件夹','删除文件夹',true)){
if(curFolder===id)curFolder='all';
if(await mutate('delete_folder',{id}))toast('文件夹已删除')}return}
const code=String(Math.floor(1000+Math.random()*9000));
showDlg('⚠️ 删除非空文件夹',`<p style="line-height:1.8">文件夹「<b>${esc(f.title)}</b>」里有 <b style="color:var(--danger,#dc2626)">${cnt} 条书签</b>，删除会连带全部删掉（删除后可恢复）。</p>
<p style="line-height:1.8">确认码：<b style="font-size:22px;letter-spacing:4px">${code}</b></p>
<label>输入确认码<input id="delFolderCode" inputmode="numeric" autocomplete="off" placeholder="输入上面 4 位数字" style="letter-spacing:4px;font-size:16px"></label>`,
async()=>{if($('delFolderCode').value.trim()!==code){toast('确认码不一致，未删除',true);return false}
if(curFolder===id)curFolder='all';
if(await mutate('delete_folder',{id}))toast(`文件夹已删除，${cnt} 条书签`);
return true});
$('dlgOk').textContent='确认删除';$('dlgOk').className='danger';
setTimeout(()=>$('delFolderCode')?.focus(),60)}
function placeCtx(ev){const m=$('ctxmenu');m.style.display='block';
const w=m.offsetWidth,h=m.offsetHeight,pad=8;let x=ev.clientX,y=ev.clientY;
if(x+w>innerWidth-pad)x=ev.clientX-w;
if(y+h>innerHeight-pad)y=ev.clientY-h;
m.style.left=Math.max(pad,Math.min(x,innerWidth-w-pad))+'px';
m.style.top=Math.max(pad,Math.min(y,innerHeight-h-pad))+'px'}
function ctxMenu(ev,id){ev.preventDefault();ev.stopPropagation();if(sceneMode){const b=allBookmarks().find(x=>x.id===id);if(!b)return false;const m=$('ctxmenu');m.innerHTML=`<div onclick="window.open('${esc(b.url)}','_blank');hideCtx()">↗ 打开链接</div><div onclick="copyLink('${id}');hideCtx()">🔗 复制链接</div>`;placeCtx(ev);return false}
const b=allBookmarks().find(x=>x.id===id);if(!b)return false;
const m=$('ctxmenu');
m.innerHTML=`<div onclick="window.open('${esc(b.url)}','_blank')">↗ 打开链接</div>
<div onclick="copyLink('${id}');hideCtx()">🔗 复制链接</div>
${noteOf(b).alt_url?`<div onclick="window.open('${esc(noteOf(b).alt_url)}','_blank');hideCtx()">🔀 打开备用地址</div>`:''}
${noteOf(b).source_url?`<div onclick="openSource('${id}');hideCtx()">↩ 打开出处（原帖）</div>`:''}
<div onclick="openDetail('${id}');hideCtx()">ℹ️ 详情/备注</div>
${privateUnlocked?`<div onclick="moveToPrivate('${id}');hideCtx()">🪐 移入神秘星球</div>`:''}
<div onclick="toggleStar('${id}');hideCtx()">${noteOf(b).starred?'☆ 取消星标':'⭐ 星标收藏'}</div>
<div onclick="openReminder('${id}');hideCtx()">⏰ 待看提醒</div>
<div onclick="openEdit('${id}');hideCtx()">✏️ 编辑</div>
<div onclick="openMove('${id}');hideCtx()">${folderSvg(false)}移动到…</div>
${(statuses[b.url]==='dead'||statuses[b.url]==='likely_dead')?`<div onclick="wayback('${esc(b.url)}');hideCtx()">🗄 查看存档</div>`:''}
${(meta.status_override||{})[b.url]?`<div onclick="statusOverride('${id}',false);hideCtx()">↩ 取消手动标记正常</div>`
:(statuses[b.url]&&statuses[b.url]!=='ok'?`<div onclick="statusOverride('${id}',true);hideCtx()">✅ 手动标记正常（能打开）</div>`:'')}
${b.path.startsWith('失效待恢复')?`<div onclick="moveBackOrig(['${id}']);hideCtx()">↩ 移回原分组</div>`:''}
<div class="danger" onclick="delOne('${id}');hideCtx()">🗑 删除</div>`;
placeCtx(ev);return false}
function hideCtx(){$('ctxmenu').style.display='none'}
document.addEventListener('click',hideCtx);
document.addEventListener('keydown',e=>{
if(e.key==='Escape'){hideCtx();if($('palette').classList.contains('open'))closePalette();else if(dlg.open)closeDlg()}
const typing=/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)||document.activeElement.isContentEditable;
if(e.key==='/'&&!typing){e.preventDefault();$('q').focus();$('q').select()}
if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();
if($('palette').classList.contains('open')){closePalette();return}
if(dlg.open){closeDlg().then(ok=>{if(ok)openPalette()});return}openPalette()}
if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'&&!typing){
e.preventDefault();visible().forEach(b=>selected.add(b.id));render()}
if(e.altKey&&!e.ctrlKey&&!e.metaKey&&e.code==='KeyN'&&!dlg.open){e.preventDefault();
if($('palette').classList.contains('open'))closePalette();openAdd()}});
function extractUrls(text){const raw=(text||'').match(/(?:https?:\/\/|www\.)[^\s<>"'，。；、）】》」]+/gi)||[];
return [...new Set(raw.map(u=>{u=u.replace(/[.,;:!?，。；：！？、)）\]}>]+$/,'');
return /^www\./i.test(u)?'https://'+u:u}).filter(u=>/^https?:\/\/[^\s]+\.[^\s]+/i.test(u)))]}
$('q').addEventListener('paste',e=>{if(sceneMode||dlg.open||document.getElementById('subModalOv'))return;
const text=((e.clipboardData||window.clipboardData)?.getData('text')||'').trim();
const urls=extractUrls(text);
if(urls.length!==1)return; // 只处理单个链接，普通关键词/多链接粘贴不干扰搜索
if(allBookmarks().some(b=>normUrl(b.url)===normUrl(urls[0])))return; // 已收藏则正常搜索定位
e.preventDefault();e.stopPropagation();$('q').value='';openAdd(urls[0])});
document.addEventListener('paste',e=>{
const t=e.target;if(sceneMode||/INPUT|TEXTAREA|SELECT/.test(t.tagName)||t.isContentEditable||dlg.open||document.getElementById('subModalOv'))return;
const text=(e.clipboardData||window.clipboardData)?.getData('text')||'';
const urls=extractUrls(text);
if(!urls.length)return;e.preventDefault();
if(urls.length===1){openAdd(urls[0]);return}
showDlg('批量收藏 '+urls.length+' 条',`<div style="font-size:13px;color:var(--muted);max-height:180px;overflow:auto">${urls.map(u=>esc(u)).join('<br>')}</div>
<label>存入文件夹</label><select id="f_folder">${folderOptions(folders().find(f=>f.title==='📥 先收着')?.id||'root')}</select>
<details style="margin:8px 0"><summary style="cursor:pointer">共用备注 / 出处（可选，几条共用同一个原帖时填）</summary>
<label>共用备注（仅管理网页可见）</label><input id="f_note" placeholder="写一句备注…">
<label>共用出处链接（论坛原帖地址）</label><input id="f_source" placeholder="https://…">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="f_follow" style="width:auto"> 关注原帖更新</label></details>`,
async()=>{const note=$('f_note').value.trim(),src=$('f_source').value.trim(),follow=$('f_follow').checked,folderId=$('f_folder').value;
let ok=0;for(const u of urls){if(await mutate('add_bookmark',{title:'',url:u,folder_id:folderId})){ok++;
if(note||src||follow)await saveNote(u,{note,source_url:src,source_follow:follow})}}
if(note||src||follow)render();
toast('已收藏 '+ok+'/'+urls.length+' 条'+(src&&!/^https?:\/\//i.test(src)?'（出处链接需以 http(s):// 开头，未保存出处）':''),!!(src&&!/^https?:\/\//i.test(src)));return true})});
async function logout(){await fetch('/api/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});location.reload()}
$('q').addEventListener('input',()=>{lastSelIdx=null;const v=$('q').value.trim();if(v&&!routeOf(v)){homeMode=false;curFolder='all'}render()});$('statusFilter').addEventListener('change',render);
(function(){let old=localStorage.bm_sort;
if(old==='created_desc'||old==='created_asc'){localStorage.bm_sort_dir=old==='created_asc'?'asc':'desc';old='created'}
if(['default','title','created','open_count'].includes(old))$('sortSel').value=old;
syncSortChips()})();
$('groupSel').value=localStorage.bm_group||'folder';
$('groupSel').addEventListener('change',e=>{localStorage.bm_group=e.target.value;render()});
document.querySelectorAll('#modebtns button').forEach(b=>b.onclick=()=>setDisplay(b.dataset.mode));
function markRailPops(){
document.querySelectorAll('#fontPop button').forEach(b=>b.classList.toggle('on',b.dataset.font===(localStorage.bm_font||'medium')));
document.querySelectorAll('#themePop button').forEach(b=>b.classList.toggle('on',b.dataset.theme===(localStorage.bm_theme||'light')))}
function applyTheme(){const t=localStorage.bm_theme||'light';
const eff=t==='auto'?(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):t;
if(eff==='light')delete document.documentElement.dataset.theme;
else document.documentElement.dataset.theme=eff}
function setTheme(t){localStorage.bm_theme=t;applyTheme();markRailPops();hideRailPops()}
try{matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>{
if(localStorage.bm_theme==='auto')applyTheme()})}catch(e){}
function setFont(f){localStorage.bm_font=f;
if(f==='medium')delete document.documentElement.dataset.font;else document.documentElement.dataset.font=f;
markRailPops();hideRailPops()}
function hideRailPops(){document.querySelectorAll('.railpop').forEach(x=>x.classList.remove('show'))}
function railPop(id,ev){ev.stopPropagation();const el=$(id),was=el.classList.contains('show');
hideRailPops();if(!was)el.classList.add('show');markRailPops()}
document.addEventListener('click',e=>{if(!e.target.closest('.railpop'))hideRailPops()});
markRailPops();
$('selall').addEventListener('change',e=>{visible().forEach(b=>e.target.checked?selected.add(b.id):selected.delete(b.id));render()});
document.addEventListener('click',e=>{if(!selected.size)return;
if(!e.target.closest('main'))return;
if(e.target.closest('.item,button,a,input,select,label,.toolbar,.dashcard,.seghead,dialog,#ctxmenu'))return;
clearSel()});
$('menubtn').onclick=()=>$('side').classList.toggle('show');
document.addEventListener('click',e=>{if(window.innerWidth<=700&&$('side').classList.contains('show')
&&!e.target.closest('#side,#bottomnav'))$('side').classList.remove('show')});
/* 手机抽屉左滑关闭 */
(()=>{let sx=0,sy=0;const el=$('side');
el.addEventListener('touchstart',e=>{sx=e.touches[0].clientX;sy=e.touches[0].clientY},{passive:true});
el.addEventListener('touchend',e=>{if(window.innerWidth>700)return;
const dx=e.changedTouches[0].clientX-sx,dy=e.changedTouches[0].clientY-sy;
if(dx<-60&&Math.abs(dy)<80)el.classList.remove('show')},{passive:true})})();


// ===== 拼音首字母（GB2312 一级汉字分界表，浏览器内建表）=====
let _pyMap=null;
function pinyinInitials(text){if(!_pyMap){_pyMap={};
const bounds=[['a',0xB0A1],['b',0xB0C5],['c',0xB2C1],['d',0xB4EE],['e',0xB6EA],['f',0xB7A2],['g',0xB8C1],['h',0xB9FE],['j',0xBBF7],['k',0xBFA6],['l',0xC0AC],['m',0xC2E8],['n',0xC4C3],['o',0xC5B6],['p',0xC5BE],['q',0xC6DA],['r',0xC8BB],['s',0xC8F6],['t',0xCBFA],['w',0xCDDA],['x',0xCEF4],['y',0xD1B9],['z',0xD4D1]];
try{const dec=new TextDecoder('gb2312');
for(let code=0xB0A1;code<=0xD7F9;code++){const ch=dec.decode(new Uint8Array([code>>8,code&255]));
if(ch.length===1&&ch!=='�'){let init='';for(const [l,b] of bounds)if(code>=b)init=l;_pyMap[ch]=init}}}catch(e){}}
return [...(text||'')].map(ch=>_pyMap[ch]||ch.toLowerCase()).join('')}
// ===== 顶部提示条（仅未处理变化时显示，可关闭，不弹窗）=====
function tcPending(){const n=window._tcCount||0;const dis=+localStorage.bm_tc_dismissed||0;return n>dis?n:0}
function dismissTc(){localStorage.bm_tc_dismissed=String(window._tcCount||0);render()}
function fetchTcCount(){if(window._tcCount!==undefined||window._tcFetching||sceneMode)return;window._tcFetching=true;
fetch('/api/title-clean/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(r=>r.json()).then(d=>{window._tcCount=d.count||0;renderBanner();if(document.querySelector('.dashgrid'))renderDashKeep(['todo'])}).catch(()=>{window._tcCount=0})}
function renderBanner(){fetchTcCount();const pend=meta.pending_changes;const el=$('banner');
const due=typeof dueReminders==='function'?dueReminders():[];
const dismissed=sessionStorage.bm_rem_dismissed&&Date.now()-+sessionStorage.bm_rem_dismissed<12*3600*1000;
const remHtml=(due.length&&!dismissed)?`<span>⏰ 待看提醒：<b>${due.length}</b> 条到期</span>
<button onclick="reminderAction('view')">查看</button>
<button onclick="reminderAction('snooze')">全部延后 3 天</button>
<button onclick="reminderAction('read')">全部标已读</button>
<button title="关闭（12 小时内不再提示）" onclick="reminderAction('dismiss')">✕</button>`:'';
const calDue=typeof calDueEvents==='function'?calDueEvents():[];
const calDismissed=sessionStorage.bm_cal_dismissed===new Date().toDateString();
const calHtml=(calDue.length&&!calDismissed)?`<span>📌 重要事项到期：${calDue.map(ev=>`<b>${esc(ev.title)}</b>（${ev.date===calTodayStr()?'今天':ev.date<calTodayStr()?'已过期 '+esc(ev.date):esc(ev.date)+' 到期'}）`).join('、')}</span>
${calDue.map(ev=>`<button onclick="calEventAct('done','${ev.id}')">完成「${esc(ev.title)}」</button>`).join('')}
<button title="今天不再提示" onclick="sessionStorage.bm_cal_dismissed=new Date().toDateString();render()">✕</button>`:'';
const tcN=tcPending();
const tcHtml=tcN?`<span>✂️ 标题精简有 <b>${tcN}</b> 条待确认（存量长标题可批量改短）</span>
<button onclick="openTitleClean()">查看预览</button>
<button title="忽略，不再提醒（有新增待确认时再提示）" onclick="dismissTc()">✕</button>`:'';
const dupG=dupUrls().size,dupKnown=meta.dup_known||0;
const dupHtml=dupG>dupKnown?`<span>🔁 发现 <b>${dupG-dupKnown}</b> 组新重复书签（共 ${dupG} 组），可能是某台电脑的浏览器自带书签同步开着。请检查各浏览器自带书签同步是否关闭（只关「书签」一项）。</span>
<button onclick="openDupView()">查看并处理重复</button>
<button title="关闭，下次再出现新重复才提示" onclick="dismissDup()">✕</button>`:'';
const checkHtml=(()=>{if(sceneMode)return'';
const all=allBookmarks().filter(b=>!b.path.startsWith('重复副本'));
const c={ok:0,dead:0,likely_dead:0,blocked:0,unreachable:0};
all.forEach(b=>{const st=statuses[b.url];if(st in c)c[st]++});
const lc=meta.last_check;
return `<div class="checkline"><span>🩺 链接检测${lc?' · 上次 '+fmt(lc.at):''}：正常 <b>${c.ok}</b> · 失效 <b>${c.dead+c.likely_dead}</b> · 被拦截 <b>${c.blocked}</b> · 连不上 <b>${c.unreachable}</b></span><button onclick="pick('history')">检查记录</button></div>`})();
if(!pend||(!pend.new_dead?.length&&!pend.recovered?.length)){
el.innerHTML=[tcHtml,calHtml,remHtml,dupHtml].filter(Boolean).map(x=>'<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;flex-basis:100%">'+x+'</div>').join('')+checkHtml;return}
const nd=pend.new_dead||[],rc=pend.recovered||[];
el.innerHTML=`<span>🩺 链接复查有新变化：${nd.length?`新失效 <b>${nd.length}</b> 条`:''}${nd.length&&rc.length?'，':''}${rc.length?`已恢复 <b>${rc.length}</b> 条`:''}</span>
${nd.length?'<button onclick="processPending(\'dead\')">新失效移入失效待恢复</button>':''}
${rc.length?'<button onclick="processPending(\'recovered\')">已恢复移回原分组</button>':''}
<button onclick="pick(\'history\')">查看检查记录</button>
<button style="margin-left:auto" title="关闭，下次复查有新变化再提示" onclick="dismissBanner()">✕</button>`+checkHtml+[tcHtml,calHtml,remHtml,dupHtml].filter(Boolean).map(x=>'<div style="flex-basis:100%;display:flex;gap:8px;align-items:center;flex-wrap:wrap">'+x+'</div>').join('')}
async function dismissBanner(){await fetch('/api/dismiss-changes',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
delete meta.pending_changes;render()}
async function processPending(kind){const pend=meta.pending_changes;if(!pend)return;
const urls=kind==='dead'?pend.new_dead:pend.recovered;
const items=allBookmarks().filter(b=>urls.includes(b.url));
const ids=items.map(b=>b.id);
const destOf=b=>{const o=(meta.dead_orig||{})[b.url];return o&&o.length?o:['📥 先收着']};
const listHtml=items.map(b=>`<div class="chgitem"><span class="cntchip ${statuses[b.url]==='dead'?'dead':statuses[b.url]==='likely_dead'?'likely':'ok'}" style="flex:none">${statuses[b.url]==='dead'?'失效':statuses[b.url]==='likely_dead'?'大概率失效':'已恢复'}</span><span class="t" title="${esc(b.url)}">${esc(b.title||b.url)}</span><span class="dom">${kind==='recovered'?'→ '+esc(destOf(b).join(' / ')):esc(domainOf(b.url))}</span></div>`).join('');
const _dupN=kind==='recovered'?items.filter(b=>allBookmarks().some(x=>!x.path.startsWith('失效待恢复')&&normUrl(x.url)===normUrl(b.url))).length:0;
const confirmed=await new Promise(res=>{showDlg(kind==='dead'?'确认移入失效待恢复':'确认移回原分组',
`<p style="font-size:14px;line-height:1.7">${kind==='dead'
?`下面 <b>${items.length}</b> 条将被移入「失效待恢复」（确认失效/大概率失效分开存放，不删除，站点恢复还能移回来）：`
:`下面 <b>${items.length}</b> 条已恢复，将移回各自原分组（原文件夹未知时进「📥 先收着」）：`}</p>${_dupN?`<p style="color:var(--st-dead-fg,#b91c1c)"><b>⚠️ 其中 ${_dupN} 条原分类已有同链接，恢复会形成重复，建议删除副本不要恢复。</b></p>`:''}<div class="chgwrap">${listHtml}</div>`,
async()=>{res(true);return true});
$('dlgOk').textContent=kind==='dead'?'确认移入':'确认移出';
$('dlgCancel').onclick=()=>{res(false);dlg.close()}});
if(!confirmed)return;
let ok=true;
if(kind==='dead'){const deadIds=ids.filter(id=>{const b=allBookmarks().find(x=>x.id===id);return statuses[b.url]==='dead'});
const likelyIds=ids.filter(id=>!deadIds.includes(id));
if(deadIds.length)ok=await mutate('move_to_path',{ids:deadIds,path:['失效待恢复','确认失效']})&&ok;
if(likelyIds.length)ok=await mutate('move_to_path',{ids:likelyIds,path:['失效待恢复','大概率失效']})&&ok}
else{const groups={};items.forEach(b=>{const k=destOf(b).join('\u0001');
(groups[k]=groups[k]||{path:destOf(b),ids:[]}).ids.push(b.id)});
for(const g of Object.values(groups))ok=await mutate('move_to_path',{ids:g.ids,path:g.path})&&ok}
if(ok){const left=kind==='dead'?{...pend,new_dead:[]}:{...pend,recovered:[]};
if(!left.new_dead.length&&!left.recovered.length)await dismissBanner();
else{meta.pending_changes=left;render()}
toast(kind==='recovered'?`已移回原分组 ${ids.length} 条`:`已处理 ${ids.length} 条`)}}
async function moveExtras(csv){const ids=csv.split(',').filter(Boolean);
if(!ids.length)return;
if(await mutate('move_to_path',{ids,path:['重复副本']})){render();toast(`已把 ${ids.length} 条多余副本移入重复副本`)}}
function batchMoveBackOrig(){const visIds=new Set(visible().map(b=>String(b.id)));
const ids=[...selected].map(String).filter(id=>visIds.has(id));
if(!ids.length){toast('当前列表里没有选中的失效书签',true);return}
moveBackOrig(ids,'selected')}
async function moveBackOrig(ids,scope){const idSet=new Set((ids||[]).map(String));
const items=allBookmarks().filter(b=>idSet.has(String(b.id))&&b.path.startsWith('失效待恢复'));
if(!items.length){toast('选中的不在失效待恢复里',true);return}
const destOf=b=>{const o=(meta.dead_orig||{})[b.url];return o&&o.length?o:['📥 先收着']};
const outside=allBookmarks().filter(b=>!b.path.startsWith('失效待恢复')&&!b.path.startsWith('回收站'));
const dupOf=b=>outside.find(x=>normUrl(x.url)===normUrl(b.url));
const dupItems=items.filter(b=>dupOf(b));
const cleanItems=items.filter(b=>!dupOf(b));
window._moveBackCleanIds=cleanItems.map(b=>String(b.id));
const listHtml=items.map(b=>{const dup=dupOf(b);
return `<div class="chgitem"><span class="cntchip ${dup?'likely':'ok'}" style="flex:none">${dup?'⚠️ 已有同链接':'移回'}</span><span class="t" title="${esc(b.url)}">${esc(b.title||b.url)}</span><span class="dom">→ ${esc(destOf(b).join(' / '))}${dup?' · 原分类已有「'+esc(dup.path||'未分组')+'」':''}</span></div>`}).join('');
const dupWarn=dupItems.length?`<p style="font-size:14px;line-height:1.7;color:var(--st-dead-fg,#b91c1c)"><b>⚠️ 其中 ${dupItems.length} 条原分类已有同链接，恢复会形成重复。</b>建议不要恢复这些副本，直接删除副本即可；原分类那份不受影响。</p>
${cleanItems.length?`<p><button type="button" onclick="dlg.close();moveBackOrig(window._moveBackCleanIds,'selected')">只移回不重复的 ${cleanItems.length} 条</button></p>`:''}`:'';
const scopeText=scope==='all'?'全部已恢复项':'已选中的';
const confirmed=await new Promise(res=>{showDlg('确认移回原分组',
`<p style="font-size:14px;line-height:1.7">下面 <b>${items.length}</b> 条（${scopeText}）将移回各自原分组（原文件夹未知时进「📥 先收着」）：</p>${dupWarn}<div class="chgwrap">${listHtml}</div>`,
async()=>{res(true);return true});
$('dlgOk').textContent=dupItems.length?'仍要全部移回':'确认移回';
$('dlgCancel').onclick=()=>{res(false);dlg.close()}});
if(!confirmed)return;
const groups={};items.forEach(b=>{const k=destOf(b).join('\u0001');
(groups[k]=groups[k]||{path:destOf(b),ids:[]}).ids.push(b.id)});
let ok=true;for(const g of Object.values(groups))ok=await mutate('move_to_path',{ids:g.ids,path:g.path})&&ok;
if(ok){items.forEach(b=>selected.delete(b.id));toast(`已移回原分组 ${items.length} 条`);render()}}
function dupCopies(){return allBookmarks().filter(b=>b.path.startsWith('重复副本'))}
async function deleteDupCopies(){const items=dupCopies();
if(!items.length){toast('没有重复副本');return}
if(!await confirmDlg(`删除 ${items.length} 条重复副本？原分类已保留一份，删除后仍可恢复。`,'删除副本','清理重复副本',true))return;
if(await mutate('delete_bookmarks',{ids:items.map(b=>b.id)}))toast(`已删除重复副本 ${items.length} 条`)}
function restoreRecoveredTop(){const items=allBookmarks().filter(b=>
(b.path.startsWith('失效待恢复 / 确认失效')||b.path.startsWith('失效待恢复 / 大概率失效'))
&&(statuses[b.url]==='ok'||statuses[b.url]==='blocked'));
const dupN=dupCopies().length;
if(!items.length){toast(dupN?`暂无已恢复项；另有 ${dupN} 条重复副本可直接删除`:'失效待恢复里暂无已恢复项');return}
if(dupN)toast(`重复副本 ${dupN} 条不参与一键恢复，可单独删除`);
moveBackOrig(items.map(b=>b.id),'all')}
async function restoreOne(id){if(await mutate('restore_bookmarks',{ids:[id]}))toast('已恢复到先收着')}
function markOpened(url){if(sceneMode)return;fetch('/api/opened',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
meta.opened=meta.opened||{};const o=meta.opened[url];
const nowS=Math.floor(Date.now()/1000);meta.opened[url]={count:(typeof o==='number'?1:(o?.count||0))+1,last:nowS,events:[...(o?.events||[]),nowS].slice(-300)}}
async function statusOverride(id,on){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
const r=await fetch('/api/status-override',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({url:b.url,on})});
if(r.ok){meta.status_override=meta.status_override||{};
if(on){meta.status_override[b.url]=1;statuses[b.url]='ok';toast('已标记正常')}
else{delete meta.status_override[b.url];toast('已取消手动标记，下次检查重新判定')}
render()}else toast('操作失败',true)}
async function wayback(url){toast('正在查询 Wayback 存档…');
try{const r=await fetch('/api/wayback?url='+encodeURIComponent(url));const d=await r.json();
if(d.available)window.open(d.url,'_blank');else toast(d.error||'Wayback 没有这个页面的存档',true)}
catch(e){toast('Wayback 查询失败',true)}}
function pickRandom(){setPanel('views');const all=allBookmarks();
randomIds=[...all].sort(()=>Math.random()-0.5).slice(0,12).map(b=>b.id);pick('random')}
// ===== 快速收藏 bookmarklet =====
function openBookmarklet(){const base=location.origin;
const code=`javascript:void(window.open('${base}/quick-add?url='+encodeURIComponent(location.href)+'&title='+encodeURIComponent(document.title),'bmquick','width=460,height=560'))`;
showDlg('⚡ 快速收藏',`<p style="font-size:14px;line-height:1.7">把下面这个按钮<b>拖到浏览器书签栏</b>，以后在任意网页点它，就能把当前页存进书签（自动带标题、可选文件夹、查重提示）。临时电脑也能用，不用装插件。</p>
<p style="text-align:center;margin:18px 0"><a href="${esc(code)}" style="background:var(--accent);color:#fff;padding:10px 22px;border-radius:10px;text-decoration:none;font-weight:600">🔖 收藏到书途同归</a></p>
<p style="font-size:13px;color:var(--muted)">手机上：把管理网页添加到主屏幕后，在其他 App 里用「分享」发给它即可存入「先收着」。</p>`,
async()=>true);$('dlgOk').textContent='知道了'}
// ===== 审阅模式 =====
function reviewGroups(){const items=allBookmarks().filter(b=>
(b.path.startsWith('📥 先收着')||b.path.startsWith('待整理')||b.folderId==='root')&&!reviewSkip.has(domainOf(b.url)||b.url));
const groups={};items.forEach(b=>{const d=domainOf(b.url)||'(无域名)';(groups[d]=groups[d]||[]).push(b)});
return Object.entries(groups).sort((a,b)=>b[1].length-a[1].length)}
function suggestFolder(domain){const same=allBookmarks().filter(b=>domainOf(b.url)===domain&&b.path
&&!b.path.startsWith('📥 先收着')&&!b.path.startsWith('待整理')&&!b.path.startsWith('失效待恢复')&&!b.path.startsWith('回收站'));
if(!same.length)return null;const cnt={};same.forEach(b=>cnt[b.path]=(cnt[b.path]||0)+1);
return Object.entries(cnt).sort((a,b)=>b[1]-a[1])[0][0]}
function openReview(){const groups=reviewGroups();
if(!groups.length){toast('先收着和未分组都处理完了 🎉');return}
const [domain,items]=groups[0];const sug=suggestFolder(domain);
showDlg(`🧹 审阅（还剩 ${groups.length} 组）`,
`<p style="font-size:14px"><b>${esc(domain)}</b> 共 ${items.length} 条：</p>
<div style="max-height:180px;overflow:auto;font-size:13px;color:var(--muted)">${items.slice(0,12).map(b=>'· '+esc(b.title)).join('<br>')}${items.length>12?'<br>…':''}</div>
<label>移动到文件夹${sug?`（建议：${esc(sug)}）`:''}</label>
<select id="rv_folder">${folderOptions('root')}</select>`,
async()=>{const ok=await mutate('move_bookmarks',{ids:items.map(b=>b.id),folder_id:$('rv_folder').value});
if(ok){toast(`已移动 ${items.length} 条`);setTimeout(openReview,350)}return ok});
if(sug){const f=folders().find(x=>sug.endsWith(x.title));if(f)$('rv_folder').value=f.id}
$('dlgOk').textContent='确认移动';
const skip=document.createElement('button');skip.textContent='跳过这组';
skip.onclick=()=>{reviewSkip.add(domain);dlg.close();openReview()};
dlg.querySelector('.row').prepend(skip)}
// ===== 检查记录 + 立即检查 =====
const SRCNAME={'vps':'VPS 国内','vps-manual':'VPS 手动','github':'GitHub 国外'};
let _histSeq=0;
async function renderHistory(){const seq=++_histSeq;subEl().className='';if(!_subModal)$('listinfo').textContent='历次链接检查记录';
if(!window._hist)subEl().innerHTML='<div class="empty">加载中…</div>';
const d=await (await fetch('/api/check-history')).json();
if(seq!==_histSeq||(!_subModal&&curFolder!=='history'))return;
const h=d.history||[];
const _pend=meta.pending_changes;const _nd=_pend?.new_dead?.length||0,_rc=_pend?.recovered?.length||0;
const pendBar=(_nd||_rc)?`<div class="viewnote" style="margin-bottom:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span>🩺 待处理变化：${_nd?`新失效 <b>${_nd}</b> 条`:''}${_nd&&_rc?'，':''}${_rc?`已恢复 <b>${_rc}</b> 条`:''}（只提示，确认清单后才移动）</span>${_nd?`<button class="primary" onclick="processPending('dead')">新失效移入失效待恢复</button>`:''}${_rc?`<button class="primary" onclick="processPending('recovered')">已恢复移回原分组</button>`:''}<button onclick="dismissBanner()">忽略本次</button></div>`:'';
const checkBtn=`<div class="histwrap">${pendBar}<div style="margin-bottom:10px"><button id="checkbtn" class="primary" onclick="checkNow()">🩺 立即检查全部链接</button>
<button id="localbtn" onclick="localRecheck()" title="用你这台电脑的浏览器网络复测被拦截/连不上的链接，能打开的自动标记正常">💻 本机复测异常链接</button>
<span id="checkhint" class="cnt" style="margin-left:8px"></span>
${h.length>1?`<button style="float:right" onclick="clearOldHistory(${h.length})" title="只保留最近一条检查记录，书签状态不受影响">🧹 清空旧记录</button>`:''}
<div class="viewnote" style="margin-top:8px;line-height:1.85">
<div class="checknote-head" onclick="toggleCheckNote()"><b>失效怎么判断（保守判定，宁可漏判不误删）</b><button type="button" id="checkNoteBtn" onclick="event.stopPropagation();toggleCheckNote()">${localStorage.bm_check_note_open==='0'?'展开说明':'收起说明'}</button></div>
<div id="checkNoteBody" style="display:${localStorage.bm_check_note_open==='0'?'none':'block'}">
✅ <b>正常</b>：任一检测位置能打开，就算活着（配置了第二位置复查时双位置合并判定）。<br>
⛔ <b>被拦截</b>：403/401/429/5xx 等，站点活着但拦服务器 IP（如 Cloudflare 验证），<b>不算失效</b>。<br>
❓ <b>连不上</b>：超时/连接失败/内网地址，慢不等于死，<b>不算失效</b>，不会自动移入失效区。<br>
⚠️ <b>大概率失效</b>：域名 DNS 解析失败（域名多半没了），或 404 且复核仍负面（含一处 404、另一处被拦截/连不上），或返回 200 但页面正文是「404 Not Found」（软 404，站点已没了）。<br>
❌ <b>确认失效</b>：404/410 经 GET 二次复核仍死，且双位置检测证据均为负面（404 或 DNS 失败）。<br>
默认是服务器单位置检测；可选配置第二位置复查（如 GitHub Actions 国外环境跑 check_links.py 回传合并），国外站点不会只因国内连不上就被误判。检测在上方手动触发，也可自行用定时任务周期运行。检测<b>只提示、从不自动移动或删除</b>；移入/移回都要你看清单二次确认。失效区里恢复判定只认「正常」，变成「被拦截」只记待确认、不算恢复。本机复测用你这台电脑的网络，更接近实际打开结果。</div></div>
<div id="checkbar" style="display:none;height:6px;border-radius:99px;background:var(--hover);margin-top:8px;overflow:hidden"><i id="checkbarFill" style="display:block;height:100%;width:0;background:var(--accent);border-radius:99px;transition:width .4s ease"></i></div></div>`;
setTimeout(()=>{syncCheckBtn(d.progress);
if(d.progress&&d.progress.running){_cfWasRunning=true;syncCheckFloat(d.progress);
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000)}},0);
if(!h.length){window._hist=h;subEl().innerHTML=checkBtn+'<div class="empty">还没有检查记录，点上方「立即检查」跑一次</div></div>';return}
subEl().innerHTML=checkBtn+h.map((r,i)=>{const c=r.counts||{};
const when=new Date(r.at*1000).toLocaleString('zh-CN',{hour12:false});
return `<div class="viewcard histcard" title="点击查看详情" onclick="showHistory(${i})"><span class="histchev">›</span>
<button class="histdel" title="删除这条记录（不影响书签状态）" onclick="event.stopPropagation();delHistory(${r.at})">🗑</button>
<h4 style="margin-bottom:4px;padding-right:36px">🩺 ${when} <span class="cnt">${esc(SRCNAME[r.source]||r.source)} · ${esc(r.scope||'全部链接')} · 共 ${r.total} 条</span></h4>
<div><span class="cntchip ok">✅ 正常 ${c.ok||0}</span><span class="cntchip blocked">⛔ 被拦截 ${c.blocked||0}</span><span class="cntchip unreachable">❓ 连不上 ${c.unreachable||0}</span><span class="cntchip likely">⚠️ 大概率失效 ${c.likely_dead||0}</span><span class="cntchip dead">❌ 失效 ${c.dead||0}</span></div>
<div style="margin-top:4px">${r.new_dead?.length?`<span class="cntchip likely">新失效 ${r.new_dead.length}</span>`:''}${r.recovered?.length?`<span class="cntchip rec">已恢复 ${r.recovered.length}</span>`:''}${r.recovered_pending?.length?`<span class="cntchip blocked">待确认 ${r.recovered_pending.length}</span>`:''}<span class="cnt">状态变更 ${(r.changes||[]).length} 条 · 点击卡片看详情 ›</span></div>
${r.note?`<div style="font-size:12px;color:var(--muted);margin-top:6px">📌 ${esc(r.note)}</div>`:''}
</div>`}).join('')+'</div>';
window._hist=h}
async function delHistory(at){if(!await confirmDlg('删除这条检查记录？只是删记录，书签状态不受影响。','删除','删除记录',true))return;
const r=await fetch('/api/check-history/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({at})});
if(r.ok){toast('记录已删除');renderHistory()}else toast('删除失败',true)}
async function clearOldHistory(n){if(!await confirmDlg(`清空旧记录？共 ${n} 条，只保留最近一条，删掉 ${n-1} 条。书签状态不受影响。`,'清空','清空旧记录',true))return;
const r=await fetch('/api/check-history/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'clear_old'})});
if(r.ok){toast('旧记录已清空，只保留最近一条');renderHistory()}else toast('清空失败',true)}
function showHistory(i){const r=window._hist[i];if(!r)return;
const ST={ok:'正常',blocked:'被拦截',unreachable:'连不上',likely_dead:'大概率失效',dead:'失效',unknown:'未知'};
const STCLS={ok:'ok',blocked:'blocked',unreachable:'unreachable',likely_dead:'likely',dead:'dead'};
const c=r.counts||{};
const item=(x,badge)=>`<div class="chgitem">${badge||''}
<span class="t"><a href="${esc(x.url)}" target="_blank" rel="noopener" title="${esc(x.url)}">${esc(x.title||x.url)}</a></span>
<span class="dom">${esc(domainOf(x.url))}</span>
<button title="复制链接" onclick="navigator.clipboard.writeText('${esc(x.url)}');toast('链接已复制')">🔗</button></div>`;
const chgBadge=x=>`<span class="stbadge"><span class="cntchip ${STCLS[x.from]||''}" style="margin:0">${ST[x.from]||x.from}</span> → <span class="cntchip ${STCLS[x.to]||''}" style="margin:0">${ST[x.to]||x.to}</span></span>`;
const chipF=(cls,label,n,st)=>`<span class="cntchip ${cls}" style="cursor:pointer" title="点击筛选这类书签" onclick="filterByStatus('${st}')">${label} ${n}</span>`;
showDlg('检查记录详情',`<div>
<div>${chipF('ok','✅ 正常',c.ok||0,'ok')}${chipF('blocked','⛔ 被拦截',c.blocked||0,'blocked')}${chipF('unreachable','❓ 连不上',c.unreachable||0,'unreachable')}${chipF('likely','⚠️ 大概率失效',c.likely_dead||0,'likely_dead')}${chipF('dead','❌ 失效',c.dead||0,'dead')}</div>
<div class="cnt" style="margin-top:4px">点上方徽标可筛选对应书签列表</div>
${r.note?`<div style="font-size:12px;color:var(--muted);margin-top:8px">📌 ${esc(r.note)}</div>`:''}
<div class="chgwrap">
${r.recovered?.length?`<div class="chggroup">✅ 已恢复 ${r.recovered.length} 条</div>${r.recovered.map(x=>item(x,'<span class="cntchip rec" style="flex:none">已恢复</span>')).join('')}`:''}
${r.recovered_pending?.length?`<div class="chggroup">⛔ 待确认（被拦截，不算恢复）${r.recovered_pending.length} 条</div>${r.recovered_pending.map(x=>item(x,'<span class="cntchip blocked" style="flex:none">待确认</span>')).join('')}`:''}
${r.new_dead?.length?`<div class="chggroup">⚠️ 新失效 ${r.new_dead.length} 条</div>${r.new_dead.map(x=>item(x,'<span class="cntchip likely" style="flex:none">新失效</span>')).join('')}`:''}
<div class="chggroup">🔄 全部状态变更 ${(r.changes||[]).length} 条</div>
${(r.changes||[]).map(x=>item(x,chgBadge(x))).join('')||'<div class="empty">无变化</div>'}
</div></div>`,async()=>true);
dlg.classList.add('wide');$('dlgOk').textContent='关闭';$('dlgCancel').style.display='none'}
function toggleCheckNote(){const body=$('checkNoteBody'),btn=$('checkNoteBtn');if(!body)return;
const open=body.style.display==='none';
body.style.display=open?'block':'none';
localStorage.bm_check_note_open=open?'1':'0';
if(btn)btn.textContent=open?'收起说明':'展开说明'}
let _checkTimer=null;
function syncCheckBtn(p){const btn=$('checkbtn');if(!btn)return;
const hint=$('checkhint'),bar=$('checkbar'),fill=$('checkbarFill');
if(p&&p.running){btn.disabled=true;btn.classList.add('checking');
btn.textContent=`⏳ 检查进行中 ${p.done||0}/${p.total||'…'}${p.total?'（'+Math.round((p.done||0)/p.total*100)+'%）':''}`;
if(hint){hint.textContent='正在逐个访问链接，别重复点；跑完记录自动出现在下方顶部';hint.classList.add('checking')}
if(bar){bar.style.display='block';if(fill)fill.style.width=(p.total?Math.round((p.done||0)/p.total*100):0)+'%'}
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000);return}
btn.classList.remove('checking');if(hint)hint.classList.remove('checking');
const cd=p&&p.last_finished?300-(Date.now()/1000-p.last_finished):0;
if(cd>0){btn.disabled=true;btn.textContent='🩺 立即检查全部链接';
if(hint)hint.textContent=`刚检查过，${Math.ceil(cd/60)} 分钟后可再查（防重复）`;
if(bar)bar.style.display='none';
if(!_checkTimer)_checkTimer=setInterval(pollCheck,5000);return}
btn.disabled=false;btn.textContent='🩺 立即检查全部链接';
if(hint)hint.textContent='';if(bar)bar.style.display='none'}
let _cfWasRunning=false,_cfDone=null,_cfSuppressRun=false,_cfDismissedFinish=0;
function syncCheckFloat(p){
const box=$('checkFloat');if(!box||sceneMode)return;
if(p&&p.running){_cfWasRunning=true;_cfDone=null;
if(_cfSuppressRun){box.style.display='none';return}
box.style.display='block';
$('cfText').textContent=`🩺 检测中 ${p.done||0}/${p.total||'…'}`;
const pct=p.total?Math.round((p.done||0)/p.total*100):0;
$('cfPanel').innerHTML=`<b>🩺 链接检测进行中</b><br>范围：${esc(p.scope||'全部链接')}<br>进度：${p.done||0}/${p.total||'…'}（${pct}%）
<div class="cf-bar"><i style="width:${pct}%"></i></div>
<span style="color:var(--muted)">只提示、不自动移动或删除；可切到其他页面，检完这里会提示。</span>`;return}
if(_cfDone){if(_cfDismissedFinish===_cfDone.last_finished){box.style.display='none';return}
box.style.display='block';
$('cfText').textContent=`✅ 检测完成 · 异常 ${_cfDone.bad||0} 条`;
$('cfPanel').innerHTML=`<b>✅ 检测完成</b><br>范围：${esc(_cfDone.scope||'全部链接')} · 共 ${_cfDone.total||0} 条 · 异常 ${_cfDone.bad||0} 条<br>
<span style="color:var(--muted)">点胶囊查看检查记录并处理异常。</span>`;return}
box.style.display='none'}
function closeCheckFloat(){const box=$('checkFloat');if(box)box.style.display='none';
if(_cfDone)_cfDismissedFinish=_cfDone.last_finished;else _cfSuppressRun=true}
function cfPillClick(){if(_cfDone){closeCheckFloat();pick('history');return}
$('checkFloat').classList.toggle('open')}
async function pollCheck(){try{const p=await (await fetch('/api/check-progress')).json();
syncCheckBtn(p);
if(p.running){syncCheckFloat(p);
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000);return}
if(_cfWasRunning){_cfWasRunning=false;_cfSuppressRun=false;_cfDone=p;syncCheckFloat(p);
await load();if(curFolder==='history')await renderHistory();
toast(p.interrupted?'⚠️ 检测被中断，已在检查记录里留了一条说明，请重新检测':`检测完成：异常 ${p.bad||0} 条`)}
else syncCheckFloat(p);
if(_checkTimer){clearInterval(_checkTimer);_checkTimer=null}
}catch(e){}}
async function startCheck(payload){
try{const r=await fetch('/api/check-now',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify(payload||{scope:'all'})});
const d=await r.json().catch(()=>({}));
if(!r.ok){toast(d.error||'启动检测失败',true);return false}
if(d.cooldown){toast(`刚检查过，${Math.ceil(d.cooldown/60)} 分钟后再试`);syncCheckBtn(d);return false}
if(d.already)toast(`已有检测在跑（${d.scope||''} ${d.done||0}/${d.total||'…'}），等它跑完`);
else toast(`检测开始（${d.scope||'全部链接'}）`);
_cfSuppressRun=false;_cfDone=null;syncCheckFloat({running:true,...d});syncCheckBtn({running:true,...d});
if(!_checkTimer)_checkTimer=setInterval(pollCheck,2000);
return true}catch(e){toast('启动检测失败',true);return false}}
function checkFolder(id){startCheck({scope:'folder',folder_id:id})}
function checkSelected(){if(!selected.size)return;
startCheck({scope:'selected',ids:[...selected]})}
async function localRecheck(){const btn=$('localbtn');if(!btn||btn.disabled)return;
const urls=[...new Set(allBookmarks().filter(b=>['blocked','unreachable'].includes(statuses[b.url])
&&!(meta.status_override||{})[b.url]).map(b=>b.url))];
if(!urls.length){toast('没有被拦截/连不上的链接需要复测');return}
if(!await confirmDlg(`用本机浏览器探测 ${urls.length} 条被拦截/连不上的链接，能连通的标记正常。`,
'开始复测','💻 本机复测'))return;
btn.disabled=true;const hint=$('checkhint'),bar=$('checkbar'),fill=$('checkbarFill');
if(bar)bar.style.display='block';
let done=0,fixed=0;const queue=[...urls];
async function probe(u){const ctrl=new AbortController();const t=setTimeout(()=>ctrl.abort(),8000);
try{await fetch(u,{mode:'no-cors',credentials:'include',cache:'no-store',signal:ctrl.signal});return true}
catch(e){return false}finally{clearTimeout(t)}}
async function worker(){while(queue.length){const u=queue.shift();
if(await probe(u)){try{const r=await fetch('/api/status-override',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({url:u,on:true})});
if(r.ok){fixed++;meta.status_override=meta.status_override||{};meta.status_override[u]=1;statuses[u]='ok'}}catch(e){}}
done++;btn.textContent=`💻 本机复测中 ${done}/${urls.length}`;
if(fill)fill.style.width=Math.round(done/urls.length*100)+'%';
if(hint)hint.textContent=`已修正 ${fixed} 条误判`}}
await Promise.all([worker(),worker(),worker(),worker()]);
btn.disabled=false;btn.textContent='💻 本机复测异常链接';
if(bar)bar.style.display='none';
toast(`本机复测完成：${fixed} 条标记正常`);
await load()}
async function checkNow(){const btn=$('checkbtn');if(btn&&btn.disabled)return;
await startCheck({scope:'all'})}
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});


// ===== 备注/评分/详情（侧车 meta，仅管理网页可见，不进 XBEL）=====
function noteOf(b){return (meta.notes||{})[b.url]||{}}
function showRating(){return localStorage.bm_show_rating==='1'}
function setShowRating(on){localStorage.bm_show_rating=on?'1':'0';render()}
function srcSum(input,sumId){const el=$(sumId);if(!el)return;const v=input.value.trim();
el.textContent='↩ 出处（原帖）'+(v?' · '+(domainOf(v)||'已填'):' · 未填')}
function sourceIconHtml(b){const su=noteOf(b).source_url;if(!su)return'';
return `<a class="srcicon" href="${esc(su)}" target="_blank" rel="noopener" title="原帖：${esc(domainOf(su))}（点击回原帖）" onclick="event.stopPropagation();markSourceSeen('${b.id}')">↩</a>`}
async function markSourceSeen(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
await saveNote(b.url,{source_seen:true})}
function openSource(id){const b=allBookmarks().find(x=>x.id===id);const su=b&&noteOf(b).source_url;
if(!su){toast('还没填出处',true);return}markSourceSeen(id);window.open(su,'_blank','noopener')}
async function saveNote(url,patch){const r=await fetch('/api/note',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({url,...patch})});
const d=await r.json().catch(()=>({}));
if(r.ok){meta.notes=meta.notes||{};meta.notes[url]=d.note;return true}
toast(d.error||'保存失败',true);return false}
async function toggleStar(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
if(await saveNote(b.url,{starred:!noteOf(b).starred})){toast(noteOf(b).starred?'已星标':'已取消星标');render()}}
async function loadArchiveDetail(b){const el=$('d_archive');if(!el)return;
try{const r=await fetch('/api/archive?url='+encodeURIComponent(b.url));const d=await r.json();
if(d.text){el.innerHTML=`<details><summary style="cursor:pointer">📦 存档正文（${d.chars} 字，${new Date(d.at*1000).toLocaleDateString('zh-CN')} 抓取）</summary>
<pre style="white-space:pre-wrap;max-height:300px;overflow:auto;font-size:13px;line-height:1.7;background:var(--hover);padding:10px;border-radius:9px">${esc(d.text.slice(0,20000))}</pre></details>`}
else el.innerHTML=`<button onclick="refetchArchive('${esc(b.url)}')" style="min-height:32px">📦 抓取正文存档</button>${d.error?` <span class="cnt">上次失败：${esc(d.error)}</span>`:''}`;
}catch(e){}}
async function refetchArchive(url){toast('正在抓取…');const r=await fetch('/api/archive',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url,force:true})});
const d=await r.json().catch(()=>({}));toast(d.text?'存档成功':'抓取失败：'+(d.error||''),!d.text);
const b=allBookmarks().find(x=>x.url===url);if(b)loadArchiveDetail(b)}
function openDetail(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
const n=noteOf(b),st=statuses[b.url];
const ST={ok:'✅ 正常',blocked:'⛔ 被拦截',unreachable:'❓ 连不上',likely_dead:'⚠️ 大概率失效',dead:'❌ 失效'};
const fmt=t=>t?new Date(t*1000).toLocaleString('zh-CN',{hour12:false}):'未知';
const lastCheck=meta.last_check?fmt(meta.last_check.at)+'（'+(SRCNAME[meta.last_check.source]||meta.last_check.source)+'）':'未知';
setTimeout(()=>loadArchiveDetail(b),0);showDlg('书签详情',`<div style="font-size:14px;line-height:1.9">
<div><b>${esc(b.title)||esc(b.url)}</b></div>
<div style="word-break:break-all"><a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(b.url)}')">${esc(b.url)}</a></div>
<div>域名：${esc(domainOf(b.url))}　文件夹：${esc(b.path||'未分组')}</div>
${n.alt_url?`<div style="word-break:break-all">备用：<a href="${esc(n.alt_url)}" target="_blank" rel="noopener">${esc(n.alt_url)}</a></div>`:''}
<div>收藏时间：${fmt(createdOf(b))}　最近打开：${fmt(openInfo(b).last)}　打开次数：${openInfo(b).count}（仅网页内点击）</div>
<div>链接状态：${ST[st]||'未知'}　上次检查：${lastCheck}</div></div>
<div id="d_archive" style="margin:8px 0"></div>
<details class="srcfold" style="margin:8px 0"${n.source_url?' open':''}><summary style="cursor:pointer" id="d_source_sum">↩ 出处（原帖）${n.source_url?' · '+esc(domainOf(n.source_url)):' · 未填'}</summary>
<label>出处链接（论坛帖子地址，链接失效/更新时回原帖找）</label>
<input id="d_source" value="${esc(n.source_url||'')}" placeholder="https://…" oninput="srcSum(this,'d_source_sum')">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="d_follow" ${n.source_follow?'checked':''} style="width:auto"> 关注原帖更新（太久没回看会在待处理提醒）</label>
${n.source_url?`<div style="font-size:13px;color:var(--muted)">上次回原帖：${n.source_last?fmt(n.source_last):'还没回看过'}　<a href="${esc(n.source_url)}" target="_blank" rel="noopener" onclick="markSourceSeen('${b.id}')">↩ 回出处看看</a></div>`:''}
</details>
<label>备注（这个网站干啥的、哪方面好用；仅管理网页可见，不同步到浏览器）</label>
<input id="d_note" value="${esc(n.note||'')}" placeholder="写一句备注…">
${showRating()?'<label>评分</label><div id="d_stars" style="font-size:26px;cursor:pointer;color:#f59e0b"></div>':''}
<label>⏰ 待看提醒</label><select id="d_rem">
<option value="">不提醒</option><option value="1">明天</option><option value="3">3 天后</option>
<option value="7">一周后</option><option value="custom">自定义日期…</option></select>
<input type="date" id="d_rem_date" style="display:none;margin-top:6px">
${(meta.reminders||{})[b.url]?`<div style="font-size:13px;color:var(--muted)">当前提醒：${new Date(meta.reminders[b.url].at*1000).toLocaleString('zh-CN',{hour12:false})}（选「不提醒」保存可取消）</div>`:''}
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="d_star" ${n.starred?'checked':''} style="width:auto"> ⭐ 星标收藏</label>`,
async()=>{const ok=await saveNote(b.url,{note:$('d_note').value,rating:window._rating||0,starred:$('d_star').checked,source_url:$('d_source').value.trim(),source_follow:$('d_follow').checked});
if(ok){await applyReminderChoice(b.url,$('d_rem').value,$('d_rem_date').value);toast('备注已保存');render()}return ok});
$('d_rem').addEventListener('change',e=>{$('d_rem_date').style.display=e.target.value==='custom'?'block':'none'});
window._rating=n.rating||0;
const draw=()=>{if(!$('d_stars'))return;$('d_stars').innerHTML=[1,2,3,4,5].map(i=>
`<span onclick="window._rating=${i};drawStars()">${i<=window._rating?'★':'☆'}</span>`).join('')};
window.drawStars=draw;draw()}


// ===== 全部书签分段卡片墙 + 分组维度 =====
const SEGCOLORS=['#2563eb','#0891b2','#059669','#d97706','#dc2626','#7c3aed','#db2777','#4d7c0f','#0f766e','#b45309','#4338ca','#be185d'];
function groupKey(b){const mode=$('groupSel').value;
if(mode==='none')return '全部';
if(mode==='domain')return domainOf(b.url)||'(无域名)';
if(mode==='time'){const t=createdOf(b);if(!t)return '更早/未知';
const now=new Date(),d=new Date(t*1000);
const day=x=>new Date(x.getFullYear(),x.getMonth(),x.getDate());
const diff=(day(now)-day(d))/86400000;
if(diff<1)return '今天';if(diff<7)return '本周';if(diff<30)return '本月';
if(d.getFullYear()===now.getFullYear())return '今年';return '更早'}
return b.path?b.path.split(' / ')[0]:'📥 未分组'}
function renderSegmented(items,dmode){const mode=$('groupSel').value;
const groups={};items.forEach(b=>{const k=groupKey(b);(groups[k]=groups[k]||[]).push(b)});
let keys=Object.keys(groups);
if(mode==='time'){const order=['今天','本周','本月','今年','更早','更早/未知'];
keys.sort((a,b)=>order.indexOf(a)-order.indexOf(b))}
else if(mode==='domain')keys.sort((a,b)=>groups[b].length-groups[a].length);
else if(mode==='folder'){const top=tree.filter(n=>n.type==='folder').map(n=>n.title);
keys.sort((a,b)=>{const ia=top.indexOf(a),ib=top.indexOf(b);
return (ia<0?99:ia)-(ib<0?99:ib)})}
$('list').className='';let idx=0,h='';
keys.forEach((k,gi)=>{const g=groups[k];const isCol=collapsed.has(k)&&mode==='folder';
const topNode=mode==='folder'?tree.find(n=>n.type==='folder'&&n.title===k):null;
const fst=topNode?folderStyle(topNode.id):{};
h+=`<div class="seghead" onclick="toggleSeg('${esc(k)}')">
<span class="segbar" style="background:${fst.color||SEGCOLORS[gi%SEGCOLORS.length]}"></span>
${isCol?'▸':'▾'} ${mode==='folder'?(fst.icon?esc(fst.icon):folderSvg(!isCol,fst.color)):''}${esc(k.replace(/^📥 /,''))} <span class="cnt">${g.length} 条</span></div>`;
if(!isCol){h+=`<div class="seglist mode-${dmode}">`
+g.map(b=>itemHtml(b,idx++)).join('')+'</div>'}
else idx+=g.length});
$('list').innerHTML=h||'<div class="empty">这里没有书签</div>'}
function toggleSeg(k){collapsed.has(k)?collapsed.delete(k):collapsed.add(k);
localStorage.bm_collapsed=JSON.stringify([...collapsed]);render()}


// ===== 隐私区：隐藏入口 Ctrl+Shift+H / 连点标题 5 次，独立密码，10 分钟无操作锁定 =====
async function openPrivateGate(){const st=await (await fetch('/api/private/status',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'})).json();
if(st.unlocked){enterPrivate();return}
showDlg(st.configured?'🪐 输入神秘星球密码':'🪐 首次设置神秘星球密码',
`<label>${st.configured?'神秘星球密码':'设置一个独立的神秘星球密码（与登录密码分开，请牢记，忘记无法找回）'}</label>
<input id="pv_pw" type="password">`,
async()=>{const r=await fetch('/api/private/unlock',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({password:$('pv_pw').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){toast(d.setup?'神秘星球密码已设置':'神秘星球已解锁');enterPrivate();return true}
toast(d.error||'解锁失败',true);return false});
$('dlgOk').textContent=st.configured?'解锁':'设置并进入'}
async function refreshPrivateData(){const r=await fetch('/api/private/list',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'});
if(!r.ok){privateUnlocked=false;privateItems=[];privateTrash=[];privateFolders=[];syncInclDead();return false}
const d=await r.json();privateItems=d.items||[];privateTrash=d.trash||[];privateFolders=d.folders||[];
privateUnlocked=true;window._trashCount=privateTrash.length;syncInclDead();return true}
async function enterPrivate(){if(!await refreshPrivateData()){toast('神秘星球已锁定',true);render();return}
homeMode=false;curFolder='private';selected.clear();clearSearchState();armPrivateTimer();render()}
function armPrivateTimer(){clearTimeout(privateTimer);
if(privateUnlocked)privateTimer=setTimeout(()=>lockPrivate(true),10*60*1000)}
async function lockPrivate(auto){await fetch('/api/private/lock',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'});
privateItems=[];privateTrash=[];privateFolders=[];privateUnlocked=false;window._trashCount=0;selected.clear();
clearTimeout(privateTimer);syncInclDead();const _tb=$('toasts');if(_tb)_tb.innerHTML='';
if(curFolder==='private'){curFolder='all';homeMode=true}
toast(auto?'已超时自动锁定':'已锁定');render()}
function privateFolderPath(id){const by={};privateFolders.forEach(f=>by[f.id]=f);
const parts=[];let cur=by[id],guard=0;
while(cur&&guard++<20){parts.unshift(cur.title);cur=by[cur.parent_id]}return parts.join(' / ')}
function privateFolderOptions(sel,exclude){const out=[`<option value="" ${!sel?'selected':''}>未分组</option>`];
const walk=(parent,depth)=>{privateFolders.filter(f=>(f.parent_id||'')===parent)
.sort((a,b)=>a.title.localeCompare(b.title,'zh')).forEach(f=>{
if(f.id!==exclude)out.push(`<option value="${f.id}" ${String(f.id)===String(sel)?'selected':''}>${'　'.repeat(depth)}${esc(f.title)}</option>`);
walk(f.id,depth+1)})};walk('',0);return out.join('')}
function privateItemHtml(b){const rating=(showRating()&&b.rating)?` <span style="color:#f59e0b" title="评分 ${b.rating}/5">${'★'.repeat(b.rating)}</span>`:'';
return `<div class="item ${selected.has(b.id)?'sel':''}" data-pid="${b.id}" onclick="privateCardClick(event,'${b.id}')">
<input type="checkbox" ${selected.has(b.id)?'checked':''} onclick="event.stopPropagation()" onchange="togglePrivateSel('${b.id}',this.checked)" title="选择（可批量移出）">
<button type="button" class="starbtn ${b.starred?'on':''}" title="${b.starred?'取消星标':'星标收藏'}" onclick="togglePrivateStar('${b.id}')">${b.starred?'★':'☆'}</button>
${faviconHtml(b)}<div class="info"><a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markPrivateOpened('${b.id}')" title="${esc(b.title)}">${esc(b.title)||esc(b.url)}</a>${rating}
${b.note?`<div style="font-size:.8rem;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px">📝 ${esc(b.note)}</div>`:''}
<div class="meta"><span class="metaline"><span class="domain">${esc(domainOf(b.url))}</span></span>
<span class="metaline"><span class="mpath">${folderSvg(false)}${esc(privateFolderPath(b.folder_id)||'未分组')}</span>${b.created?`<span>🕐 ${new Date(b.created*1000).toLocaleDateString('zh-CN')}</span>`:''}</span></div></div>
<div class="acts" style="opacity:1"><button title="详情/备注" onclick="openPrivateDetail('${b.id}')">ℹ️</button>
<button title="复制链接" onclick="copyPrivateLink('${b.id}')">🔗</button>
<button title="编辑" onclick="openPrivateEdit('${b.id}')">✏️</button>
<button title="移回普通书签" onclick="moveBackPrivate('${b.id}')">↩</button>
<button title="删除" onclick="delPrivate('${b.id}')">🗑</button></div></div>`}
function renderPrivate(){$('list').className='seglist mode-'+displayMode();
$('listinfo').textContent=`🪐 神秘星球 ${privateItems.length} 条 · ${privateFolders.length} 个自建分组（不参与同步，浏览器里不存在）`;
let h=`<div class="planet-hero"><h3>🪐 神秘星球</h3><p>只在这里可见，不同步到浏览器书签栏 · ${privateFolders.length} 个自建分组 · ${privateItems.length} 条书签</p>
<div class="ph-acts"><button onclick="openPrivateFolderEdit(null,'')">＋ 新建分组</button>
<button onclick="openPrivateAdd('')">＋ 添加书签</button>
<button onclick="lockPrivate(false)">🔒 锁定星球</button></div></div>`;
const section=(fid,title,depth,folder)=>{
const items=privateItems.filter(b=>(b.folder_id||'')===fid);
const subs=privateFolders.filter(f=>(f.parent_id||'')===fid);
if(fid&&!items.length&&!subs.length){
return `<div class="seghead planet-folder" style="grid-column:1/-1;padding-left:${depth*18}px">🪐 ${esc(title)} <span class="cnt">0 条</span>
<button onclick="openPrivateAdd('${fid}')">+ 书签</button><button onclick="openPrivateFolderEdit(null,'${fid}')">+ 子文件夹</button>
<button onclick="openPrivateFolderEdit('${fid}')">✏️ 改名</button><button onclick="delPrivateFolder('${fid}')">🗑 删除文件夹</button></div>`}
let out='';
if(fid||items.length)out+=`<div class="seghead ${fid?'planet-folder':''}" style="grid-column:1/-1;padding-left:${depth*18}px">${fid?'🪐 ':''}${esc(title)} <span class="cnt">${items.length} 条</span>
<button onclick="openPrivateAdd('${fid}')">+ 书签</button>${fid?`<button onclick="openPrivateFolderEdit(null,'${fid}')">+ 子文件夹</button><button onclick="openPrivateFolderEdit('${fid}')">✏️ 改名</button><button onclick="delPrivateFolder('${fid}')">🗑 删除文件夹</button>`:''}</div>`
+items.map(privateItemHtml).join('');
if(fid)subs.sort((a,b)=>a.title.localeCompare(b.title,'zh')).forEach(f=>{out+=section(f.id,f.title,depth+1,f)});
return out};
privateFolders.filter(f=>!(f.parent_id||'')).sort((a,b)=>a.title.localeCompare(b.title,'zh')).forEach(f=>{h+=section(f.id,f.title,0,f)});
h+=section('','未分组',0,null);
if(!privateItems.length&&!privateFolders.length)h+='<div class="empty">神秘星球是空的，先建个分组，再往里放书签</div>';
const trashOpen=window._trashOpen===true;
h+=`<div class="seghead trash-head" style="grid-column:1/-1" onclick="window._trashOpen=!window._trashOpen;render()"><span>${trashOpen?'▾':'▸'} 🗑 回收站 ${privateTrash.length} 条</span>${trashOpen?`<button onclick="event.stopPropagation();emptyTrash()">清空回收站</button>`:''}</div>`
+(trashOpen?`<div style="grid-column:1/-1;color:var(--muted);font-size:.85rem">回收站只在神秘星球显示，不同步到浏览器；恢复后回到原分类。</div>`
+(privateTrash.length?privateTrash.map(b=>`<div class="item">
${faviconHtml(b)}<div class="info"><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.title)||esc(b.url)}</a>
<div class="meta"><span class="domain">${esc(domainOf(b.url))}</span><span>原分类：${esc(b.kind==='private'?(privateFolderPath(b.folder_id)||'神秘星球未分组'):((b.orig_path||[]).join(' / ')||'未分组'))}</span></div></div>
<div class="acts" style="opacity:1"><button title="恢复到原分类" onclick="restoreTrash('${b.id}')">↩ 恢复</button>
<button title="彻底删除" onclick="delTrash('${b.id}')">🗑</button></div></div>`).join('')
:'<div class="empty">回收站是空的</div>'):'');
$('list').innerHTML=h}
async function privatePost(path,body){const r=await fetch(path,{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
const d=await r.json().catch(()=>({}));
if(r.ok){armPrivateTimer();await refreshPrivateData()}
return [r,d]}
async function restoreTrash(id){const [r,d]=await privatePost('/api/private/trash-restore',{id,hash});
if(r.ok){if(d.hash)hash=d.hash;await load();await refreshPrivateData();curFolder='private';render();toast('已恢复到原分类')}
else toast(d.error||'恢复失败',true)}
async function delTrash(id){const b=privateTrash.find(x=>x.id===id);
if(!await confirmDlg(`彻底删除「${b?b.title:id}」？不可恢复`,'彻底删除','彻底删除',true))return;
await privatePost('/api/private/trash-delete',{id});render();toast('已彻底删除 1 条')}
async function emptyTrash(){if(!privateTrash.length){toast('回收站已经是空的');return}
if(!await confirmDlg(`清空回收站 ${privateTrash.length} 条？不可恢复`,'清空','清空回收站',true))return;
const [r,d]=await privatePost('/api/private/trash-empty',{});render();
toast(`已清空回收站 ${d.count||0} 条`)}
function openPrivateFolderEdit(id,parentId){const f=privateFolders.find(x=>x.id===id)||{};
showDlg(id?'重命名文件夹':'新建文件夹',`<label>名称</label><input id="pv_fname" value="${esc(f.title||'')}">
<label>上级文件夹</label><select id="pv_fparent">${privateFolderOptions(id?(f.parent_id||''):(parentId||''),id||'__none__')}</select>`,
async()=>{const [r,d]=await privatePost('/api/private/folder-save',
{id:id||'',title:$('pv_fname').value,parent_id:$('pv_fparent').value});
if(r.ok){render();toast(id?'已重命名':'文件夹已创建');return true}
toast(d.error||'保存失败',true);return false})}
async function delPrivateFolder(id){const f=privateFolders.find(x=>x.id===id);if(!f)return;
const n=privateItems.filter(b=>b.folder_id===id).length;
if(!await confirmDlg(`删除文件夹「${f.title}」？里面的 ${n} 条书签和子文件夹会移到上级，不会删除书签。`,'删除文件夹','删除文件夹',true))return;
await privatePost('/api/private/folder-delete',{id});render();toast('文件夹已删除，书签已保留')}
function openPrivateAdd(folderId){openPrivateEdit(null,folderId||'')}
function openPrivateEdit(id,folderId){const b=privateItems.find(x=>x.id===id)||{folder_id:folderId||''};
showDlg(id?'编辑隐私书签':'添加隐私书签',`<label>标题</label><input id="pv_t" value="${esc(b.title||'')}">
<label>网址（改完自动抓新标题）</label><input id="pv_u" value="${esc(b.url||'')}" placeholder="https://"><div id="pv_hint" style="font-size:13px;color:var(--muted);margin-top:6px"></div>
<label>文件夹</label><select id="pv_f">${privateFolderOptions(b.folder_id||'')}</select>
<label>备注</label><input id="pv_n" value="${esc(b.note||'')}" placeholder="写一句备注…">
<label>评分</label><select id="pv_r">${[0,1,2,3,4,5].map(i=>`<option value="${i}" ${(b.rating||0)===i?'selected':''}>${i?('★'.repeat(i)+' '+i+' 分'):'不评分'}</option>`).join('')}</select>
<label>备用地址（可空）</label><input id="pv_alt" value="${esc(b.alt_url||'')}" placeholder="http://192.168.… 或 https://…">
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="pv_star" ${b.starred?'checked':''} style="width:auto"> ⭐ 星标收藏</label>`,
async()=>{const [r,d]=await privatePost('/api/private/save',
{id:id||'',title:$('pv_t').value,url:$('pv_u').value,folder_id:$('pv_f').value,
note:$('pv_n').value,rating:+$('pv_r').value,alt_url:$('pv_alt').value,starred:$('pv_star').checked});
if(r.ok){render();toast('已保存');return true}
toast(d.error||'保存失败',true);return false});
let lastUrl=b.url||'';
const fetchTitle=async()=>{const url=$('pv_u').value.trim();
if(!url||url===lastUrl||!/^https?:\/\//i.test(url))return;lastUrl=url;
const hint=$('pv_hint');if(hint)hint.textContent='正在抓取标题…';
try{const r=await fetch('/api/fetch-title',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
const d=await r.json();if(!$('pv_hint'))return;
if(d.title&&!$('pv_t').value.trim()){$('pv_t').value=d.title;$('pv_hint').textContent='已自动填入抓到的标题'}
else if(d.title&&d.title!==$('pv_t').value.trim()){$('pv_hint').innerHTML=`抓到新标题：「${esc(d.title)}」 <button type="button" id="pv_use_title">替换标题</button>`;
$('pv_use_title').onclick=()=>{$('pv_t').value=d.title;$('pv_hint').textContent='已替换为新标题'}}
else $('pv_hint').textContent=d.title?'抓到的标题和现在一样':(d.error||'没抓到标题，原标题不变')}
catch(e){if($('pv_hint'))$('pv_hint').textContent='抓取标题失败，原标题不变'}};
$('pv_u').addEventListener('blur',fetchTitle);
$('pv_u').addEventListener('paste',()=>setTimeout(fetchTitle,0))}
function openPrivateDetail(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
const fmt=t=>t?new Date(t*1000).toLocaleString('zh-CN',{hour12:false}):'未知';
showDlg('书签详情',`<div style="font-size:14px;line-height:1.9">
<div><b>${esc(b.title)||esc(b.url)}</b></div>
<div style="word-break:break-all"><a href="${esc(b.url)}" target="_blank" rel="noopener" onclick="markPrivateOpened('${b.id}')">${esc(b.url)}</a></div>
<div>域名：${esc(domainOf(b.url))}　文件夹：${esc(privateFolderPath(b.folder_id)||'未分组')}</div>
${b.alt_url?`<div style="word-break:break-all">备用：<a href="${esc(b.alt_url)}" target="_blank" rel="noopener">${esc(b.alt_url)}</a></div>`:''}
<div>收藏时间：${fmt(b.created)}　最近打开：${fmt(b.last_open)}　打开次数：${b.open_count||0}（仅网页内点击）</div></div>
<label>备注（仅管理网页可见，不同步到浏览器）</label><input id="pv_d_note" value="${esc(b.note||'')}" placeholder="写一句备注…">
<label>评分</label><div id="pv_d_stars" style="font-size:26px;cursor:pointer;color:#f59e0b"></div>
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="pv_d_star" ${b.starred?'checked':''} style="width:auto"> ⭐ 星标收藏</label>`,
async()=>{const [r,d]=await privatePost('/api/private/save',{...b,note:$('pv_d_note').value,
rating:window._pvRating||0,starred:$('pv_d_star').checked});
if(r.ok){render();toast('备注已保存');return true}toast(d.error||'保存失败',true);return false});
window._pvRating=b.rating||0;
const draw=()=>{$('pv_d_stars').innerHTML=[1,2,3,4,5].map(i=>
`<span onclick="window._pvRating=${i};drawPrivateStars()">${i<=window._pvRating?'★':'☆'}</span>`).join('')};
window.drawPrivateStars=draw;draw()}
async function togglePrivateStar(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
const [r]=await privatePost('/api/private/save',{...b,starred:!b.starred});
if(r.ok){render();toast(b.starred?'已取消星标':'已星标')}}
async function copyPrivateLink(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
try{await navigator.clipboard.writeText(b.url);toast('链接已复制')}
catch(e){showDlg('复制链接',`<label>手动复制这个链接</label><input id="cp_url" readonly value="${esc(b.url)}">`,async()=>true);
$('dlgOk').textContent='关闭';setTimeout(()=>$('cp_url').select(),50)}}
function markPrivateOpened(id){fetch('/api/private/opened',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({id})}).then(()=>armPrivateTimer()).catch(()=>{})}
async function delPrivate(id){const b=privateItems.find(x=>x.id===id);
if(!await confirmDlg(`删除隐私书签「${b?b.title:id}」？删除后可在回收站恢复。`,'删除','删除隐私书签',true))return;
await privatePost('/api/private/delete',{id});render();toast('已删除 1 条')}
async function moveToPrivate(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
if(!privateUnlocked)return;
if(!await confirmDlg(`把「${b.title}」移入神秘星球？
移入后下次同步浏览器书签栏里也会消失。`,'移入神秘星球','移入神秘星球'))return;
const r=await fetch('/api/private/move-in',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,hash})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;await refreshPrivateData();toast('已移入神秘星球');await load()}
else toast(d.error||'移动失败',true)}
function moveBackPrivate(id){const b=privateItems.find(x=>x.id===id);if(!b)return;
showDlg('移回普通书签',`<label>放回哪个文件夹</label><select id="pv_f">${folderOptions('root')}</select>
<p style="font-size:13px;color:var(--muted)">移回后会重新出现在浏览器书签栏（下次同步）。</p>`,
async()=>{const r=await fetch('/api/private/move-back',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,hash,folder_id:$('pv_f').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;await refreshPrivateData();toast('已移回普通书签');await load();curFolder='private';render();return true}
toast(d.error||'移动失败',true);return false})}
function togglePrivateSel(id,on){on?selected.add(id):selected.delete(id);render()}
function privateCardClick(ev,id){if(ev.target.closest('a,button,input,select,label,.acts'))return;
selected.has(id)?selected.delete(id):selected.add(id);render()}
async function batchMoveToPrivate(){
const items=[...selected].map(id=>allBookmarks().find(x=>String(x.id)===String(id))).filter(Boolean);
if(!items.length||!privateUnlocked)return;
if(!await confirmDlg(`把选中的 ${items.length} 条移入神秘星球？\n\n${items.slice(0,10).map(b=>'· '+(b.title||b.url)).join('\n')}${items.length>10?'\n…等 '+items.length+' 条':''}\n\n移入后下次同步浏览器书签栏里也会消失。`,
'移入神秘星球','批量移入神秘星球'))return;
const r=await fetch('/api/private/move-in-batch',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({ids:items.map(b=>b.id),hash})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;selected.clear();await refreshPrivateData();toast(`移入神秘星球 ${d.moved} 条`);await load()}
else toast(d.error||'移动失败',true)}
async function moveFolderToPrivate(id){const f=findFolder(id);if(!f||!privateUnlocked)return;
const cnt=countBookmarks(f.children);
let subs=0;(function walk(nodes){for(const n of nodes)if(n.type==='folder'){subs++;walk(n.children)}})(f.children);
if(!await confirmDlg(`把文件夹「${f.title}」整组移入神秘星球？\n\n书签 ${cnt} 条 · 子分组 ${subs} 个（结构原样保留）\n\n移入后下次同步浏览器书签栏里也会消失。`,
'整组移入','整组移入神秘星球'))return;
const r=await fetch('/api/private/move-in-folder',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({folder_id:id,hash})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;if(String(curFolder)===String(id))curFolder='all';
await refreshPrivateData();toast(`整组移入神秘星球 ${d.moved} 条`);await load()}
else toast(d.error||'移动失败',true)}
function batchMoveFromPrivate(){
const items=privateItems.filter(b=>selected.has(b.id));
if(!items.length)return;
showDlg('批量移出神秘星球',`<p style="font-size:13.5px;line-height:1.8">移出选中的 <b>${items.length} 条</b>：<br>
${items.slice(0,10).map(b=>'· '+esc(b.title||b.url)).join('<br>')}${items.length>10?'<br>…等 '+items.length+' 条':''}</p>
<label>放回哪个文件夹</label><select id="pv_f">${folderOptions('root')}</select>
<p style="font-size:13px;color:var(--muted)">移回后下次同步重新出现在浏览器书签栏。</p>`,
async()=>{const r=await fetch('/api/private/move-back-batch',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({ids:items.map(b=>b.id),hash,folder_id:$('pv_f').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){hash=d.hash;selected.clear();await refreshPrivateData();toast(`移出神秘星球 ${d.moved} 条`);await load();curFolder='private';render();return true}
toast(d.error||'移动失败',true);return false});
$('dlgOk').textContent='确认移出'}
document.addEventListener('keydown',e=>{
if(e.ctrlKey&&e.shiftKey&&e.key.toLowerCase()==='h'){e.preventDefault();if(!sceneMode)openPrivateGate()}});
document.addEventListener('click',()=>{if(privateUnlocked)armPrivateTimer()});
$('apptitle').addEventListener('click',()=>{titleClicks++;
setTimeout(()=>titleClicks=0,2000);
if(titleClicks>=5){titleClicks=0;openPrivateGate()}});


// ===== 使用记录 =====
let activityFilter='all';
function relTime(t){const d=Math.floor(Date.now()/1000)-t;
if(d<60)return '刚刚';if(d<3600)return Math.floor(d/60)+' 分钟前';
if(d<86400)return Math.floor(d/3600)+' 小时前';return Math.floor(d/86400)+' 天前'}
async function renderActivity(){subEl().className='seglist mode-list';if(!_subModal)$('listinfo').textContent='使用记录（最近 1000 条）';
subEl().innerHTML='<div class="empty">加载中…</div>';
const d=await (await fetch('/api/activity')).json();
const rows=d.activity||[];
const KIND={login:'🔑 登录',open:'👀 打开',modify:'✏️ 修改',check:'🩺 检查',private:'🔒 隐私'};
const filt={all:()=>true,open:r=>r.kind==='open',login:r=>r.kind==='login',
modify:r=>r.kind==='modify'||r.kind==='check'};
const shown=rows.filter(filt[activityFilter]||filt.all);
subEl().innerHTML=`<div style="display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap">
${[['all','全部'],['open','打开'],['login','登录'],['modify','修改']].map(([v,l])=>
`<span class="chip ${activityFilter===v?'on':''}" onclick="activityFilter='${v}';renderActivity()">${l}</span>`).join('')}</div>`
+(shown.length?shown.map(r=>`<div class="item"><div class="info">
<div>${KIND[r.kind]||r.kind} · ${esc(r.desc)}</div>
<div class="meta"><span>${relTime(r.at)}</span>
<span>${new Date(r.at*1000).toLocaleString('zh-CN',{hour12:false})}</span>
<span>${esc(r.device||'')}</span><span>${esc(r.ip||'')}</span></div></div></div>`).join('')
:'<div class="empty">暂无记录</div>')}


// ===== 备份与恢复 =====
async function renderBackups(){subEl().className='';if(!_subModal)$('listinfo').textContent='备份与恢复';
subEl().innerHTML='<div class="empty">加载中…</div>';
const d=await (await fetch('/api/backups',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).json();
const rows=d.backups||[];
const now=new Date(),dayMs=86400000;
const startToday=new Date(now.getFullYear(),now.getMonth(),now.getDate()).getTime();
const groups={'今天':[],'本周':[],'更早':[]};
rows.forEach(r=>{const t=r.at*1000;
groups[t>=startToday?'今天':(Date.now()-t<7*dayMs?'本周':'更早')].push(r)});
let h=`<div class="viewcard"><h4>💾 备份与恢复</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.7">每次修改书签前自动备份。保留策略：近 7 天全留（最多 50 份），
7–30 天每日一份，30 天前每周一份，最多留 3 个月，不会越积越乱。
恢复前会先预览差异，并自动备份当前数据；恢复后浏览器下次 Floccus 同步会跟随。</p>
<button class="primary" onclick="backupNow()">立即备份</button></div>`;
for(const [g,rs] of Object.entries(groups)){if(!rs.length)continue;
h+=`<div class="seghead">${g}</div><div class="seglist mode-list">`+rs.map(r=>`<div class="item"><div class="info">
<div>${new Date(r.at*1000).toLocaleString('zh-CN',{hour12:false})} · ${esc(r.reason)}</div>
<div class="meta"><span>${relTime(r.at)}</span><span>${r.count??'?'} 条书签</span></div></div>
<div class="acts" style="opacity:1"><button onclick="previewRestore('${r.name}')">恢复到这份</button></div></div>`).join('')+'</div>'}
subEl().innerHTML=h+(rows.length?'':'<div class="empty">还没有备份</div>')}
async function backupNow(){const r=await fetch('/api/backup-now',{method:'POST',
headers:{'Content-Type':'application/json'},body:'{}'});
if(r.ok){toast('已备份');renderBackups()}else toast('备份失败',true)}
async function previewRestore(name){
const r=await fetch('/api/backup-preview',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name})});const d=await r.json().catch(()=>({}));
if(!r.ok){toast(d.error||'预览失败',true);return}
const fc=(d.folder_changes||[]).map(x=>`<div style="display:flex;align-items:center;gap:6px">· ${folderSvg(false)}${esc(x.folder.replace(/^📥 /,''))}：${x.from} → ${x.to} 条</div>`).join('');
showDlg('恢复备份确认',`<div style="font-size:14px;line-height:1.8">
<div>当前 ${d.current_total} 条，备份 ${d.backup_total} 条</div>
<div>恢复后：<b>多 ${d.more} 条、少 ${d.fewer} 条</b></div>
${fc?`<div style="margin-top:6px">文件夹变化：${fc}</div>`:'<div>文件夹结构无变化</div>'}
<p style="color:var(--muted);font-size:13px">恢复前会自动备份当前数据，恢复错了还能回来。
恢复后浏览器下次 Floccus 同步（15 分钟内或手动点同步）书签栏会跟随。</p></div>`,
async()=>{const rr=await fetch('/api/backup-restore',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({name,hash})});const dd=await rr.json().catch(()=>({}));
if(rr.ok){toast('已恢复');await load();return true}
toast(dd.error||'恢复失败',true);return false});
$('dlgOk').textContent='确认恢复'}

// ===== 设置 =====
async function openTitleClean(){
const r=await fetch('/api/title-clean/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));
if(!r.ok){toast(d.error||'预览失败',true);return}
if(!d.items.length){toast('没有需要精简的标题');return}
window._tcHash=d.hash;
showDlg('✂️ 标题精简预览（'+d.count+' / '+d.total+' 条）',
`<p style="font-size:13px;color:var(--muted);line-height:1.7">下面是会被改短的标题，勾选确认后才批量修改（改前自动备份，同步后浏览器书签栏标题也会变短）。拿不准的取消勾选。</p>
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="tc_all" checked style="width:auto" onchange="document.querySelectorAll('.tc_cb').forEach(x=>x.checked=this.checked)"> 全选</label>
<div style="max-height:46vh;overflow:auto;margin-top:8px;display:flex;flex-direction:column;gap:8px">${d.items.map(x=>`<label style="display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,var(--bg))">
<input type="checkbox" class="tc_cb" value="${x.id}" checked style="width:auto;margin-top:4px;flex:none">
<span style="min-width:0;flex:1">
<span style="display:block;font-size:12px;line-height:1.55;color:var(--muted);opacity:.62;text-decoration:line-through;text-decoration-thickness:1px;word-break:break-all"><span style="text-decoration:none;display:inline-block;font-size:11px;border:1px solid var(--border);border-radius:4px;padding:0 4px;margin-right:6px;vertical-align:1px">改前</span>${esc(x.title)}</span>
<span style="display:flex;gap:8px;align-items:flex-start;margin-top:6px;padding:7px 9px;border-left:3px solid var(--accent,#2563eb);border-radius:0 8px 8px 0;background:color-mix(in srgb,var(--accent,#2563eb) 8%,transparent)">
<span style="flex:none;color:var(--accent,#2563eb);font-weight:700;line-height:1.5">→</span>
<span style="min-width:0"><span style="display:inline-block;font-size:11px;font-weight:700;color:var(--accent,#2563eb);border:1px solid color-mix(in srgb,var(--accent,#2563eb) 45%,transparent);border-radius:4px;padding:0 4px;margin-right:6px;vertical-align:1px">改后</span><b style="font-size:15px;line-height:1.5;word-break:break-all">${esc(x.new_title)}</b></span></span>
<span style="display:block;margin-top:5px;font-size:11px;color:var(--muted);opacity:.75">${esc(x.domain)}${x.path?' · '+esc(x.path):''}</span></span></label>`).join('')}</div>`,
async()=>{const ids=[...document.querySelectorAll('.tc_cb:checked')].map(x=>x.value);
if(!ids.length){toast('没有勾选条目',true);return false}
const rr=await fetch('/api/title-clean/apply',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({hash:window._tcHash,ids})});
const dd=await rr.json().catch(()=>({}));
if(rr.ok){toast('已精简 '+dd.changed+' 条标题');window._tcCount=undefined;localStorage.removeItem('bm_tc_dismissed');await load();render();return true}
toast(dd.error||'精简失败',true);return false});
$('dlgOk').textContent='确认精简勾选的标题'}
function openGuide(title,html){closeSubModal();const ov=document.createElement('div');ov.className='submodal';ov.id='subModalOv';
ov.innerHTML=`<div class="submodal-box" style="width:min(640px,96vw)"><div class="submodal-head"><h3>${title}</h3><button onclick="closeSubModal()">✕ 关闭</button></div><div class="submodal-body"><div style="line-height:1.85;font-size:14px">${html}</div></div></div>`;
ov.addEventListener('mousedown',e=>{if(e.target===ov)closeSubModal()});document.body.appendChild(ov);_subModal=$('subModalBody')||ov}
function guideHtml(k){return{
paste:'在页面空白处（不在输入框里）按 Ctrl+V 粘贴含链接的文本：1 条链接弹「新增书签」弹窗，标题/文件夹确认后才保存；多条链接弹批量收藏，选文件夹后确认才存，都不会自动存。搜索框里粘贴完整链接（未收藏过）也会弹新增；粘贴普通关键词正常搜索，已收藏的链接正常定位。备注等输入框里粘贴不打扰。',
sync:'常用浏览器装 Floccus 连到本站 WebDAV，平时照常在浏览器收藏即可自动同步；临时/公司电脑不用装插件，打开本站网页登录使用。注意：装了 Floccus 的浏览器要关掉浏览器自带书签同步（只关「书签」一项），两边混用会重复或删掉又回来。Floccus 弹出 failsafe 保护时，先看清是下载覆盖本地还是上传覆盖服务器，别点反。标题精简三处共用同一套规则判定，确认方式分清：管理网页收藏时弹窗里能看到精简后的标题再保存，算已确认；浏览器同步进来的长标题和存量一样不自动改，进待处理提醒，在「标题精简预览」勾选确认后才改并同步回浏览器；手改过的标题不会被自动改。同步逻辑：Floccus 自动双向合并（浏览器收藏自动上服务器，管理网页改动自动回浏览器），不用手动确认；若出现重复书签，进「重复」视图处理，多余副本移入重复副本不直接删。',
dead:'链接检测只提示、绝不自动挪删；确认移动前会列清单二次确认。失效的移到「失效待恢复」先存着，站点恢复可移回；重复多余的移到「重复副本」，不计入书签总数。两者都不直接删除，删错找不回，所以处理前看清清单。',
planet:'神秘星球是管理网页独有的隐藏区，不同步到浏览器，独立密码、10 分钟无操作自动锁定，忘记密码无法找回。回收站放在神秘星球里，正常模式不显示名称和数量；搜索默认不搜回收站、仍搜失效待恢复。',
scene:'场景密码是<b>只读分享</b>：设置 → 账号与安全 → 场景密码，填名称、设密码、勾选关联文件夹（可多选）新建。对方在登录页输场景密码，只能看勾选的文件夹，不能改、不能看其他内容和设置。适合公司电脑、借电脑给同事、给家人分享常用网站。已建场景随时可删，删除后已登录会话立即失效。失效待恢复、重复副本、神秘星球等特殊区域不能关联。',
title:'论坛标题常带固定尾巴，如「帖子名 - 版块 - 站名」。标题精简按同域名共同前后缀识别并去掉。管理网页收藏时弹窗里能看到精简后的标题，保存即生效；浏览器同步进来的长标题和存量<b>不自动改</b>，进待处理提醒，到设置 → 显示偏好 →「标题精简预览」看改前/改后对比，勾选确认后才批量改（改前自动备份），改完同步回浏览器。手改过的标题不会被自动改。',
source:'在论坛发现的网站，把原帖链接填进书签详情的「出处（原帖）」，备注写这个站干啥的。列表/卡片上的小 ↩ 点它回原帖；勾选「关注原帖更新」后，超 30 天没回看会在待处理提醒。站点失效时，失效区里有出处的置顶，方便回原帖找新地址。备注、星标、出处只在管理网页可见，不同步到浏览器书签栏。',
inbox:'<b>先收着</b>是收集箱：收藏时不知道放哪先扔这里，首页待处理提示积压，点「待归类审阅」按域名一组组归类（会按已有分类给建议）。<b>待看</b>是打算以后看的：移入待看文件夹，或在详情/右键设待看提醒（明天/3天/一周/自定义），到期打开网页顶部提示；待看超 30 天没打开也会在待处理提醒。点星标或设待看提醒时自动抓一次<b>正文存档</b>存服务器，链接失效后详情里还能看内容、搜索能搜正文。',
mail:'设置 → 数据与记录 → 邮箱与周备份，填通用 SMTP：服务器、端口、发件账号、<b>授权码</b>（邮箱设置里生成的，不是登录密码）、收件邮箱。保存后先发测试邮件验证。每周五晚上发周汇报（周六到周五：新增/删除/本周点击前5/先收着积压），有变化附备份文件，无变化不附并写明；数量异常暴增或新重复大增时另发报警，正常小增减不发。配置一次后自动折叠成一行状态。',
home:'点右下角「⚙ 首页模块」：勾选显示哪些模块、拖动排序、切换小卡（1列）/大卡（2列），弹窗带布局预览，保存生效。模块有常用、星标、最近打开/添加、从未打开、随机、待处理、按域名、便签、天气、近日预报、今日黄历、月历、待办、倒计时、热榜；内容固定的为固定小卡。<b>自定义卡片</b>：自己起名，选整个文件夹（增删自动跟随）或勾选单条书签，默认显示 6 条，可一键全开。主题和字号在侧边栏底部，显示方式（卡片/列表/紧凑/导航）在顶栏切换。',
impexp:'<b>导入</b>：设置 → 数据管理 → 导入书签，选浏览器导出的 HTML 或本工具 JSON，先预览分类：同名合并、没有的新建、也可映射到已有分类或整类跳过，重复链接自动跳过，确认后才写入（写前自动备份）。<b>导出</b>：HTML 浏览器通用；JSON 含备注/星标/评分，搬家备份用它。<b>备份恢复</b>：每次修改前自动备份，恢复前预览差异并自动备份当前数据。',
keys:'Ctrl+K 聚焦搜索；Alt+N 添加书签（仅本页）；搜索支持拼音首字母、not/or 布尔（中间加空格）；不在输入框时粘贴链接会弹收藏确认；快速收藏插件在「工具与插件」里下载，每个常用浏览器装一次。'}[k]||''}
function setNavGo(k){const el=$('set-sec-'+k);if(!el)return;window._setNavUntil=Date.now()+1200;window._setNavTarget=k;
document.querySelectorAll('.setnav button').forEach(b=>b.classList.toggle('on',b.dataset.sec===k));
el.scrollIntoView({behavior:'smooth',block:'start'})}
function initSetSpy(){if(window._setSpy)window._setSpy.disconnect();
const secs=[...document.querySelectorAll('.setgroup[id]')];if(!secs.length)return;
const mark=k=>{if(Date.now()<(window._setNavUntil||0)&&k!==window._setNavTarget)return;
document.querySelectorAll('.setnav button').forEach(b=>b.classList.toggle('on',b.dataset.sec===k))};
mark(secs[0].id.replace('set-sec-',''));
window._setSpy=new IntersectionObserver(es=>{es.forEach(e=>{if(e.isIntersecting)mark(e.target.id.replace('set-sec-',''))});
if(scrollY+innerHeight>=document.documentElement.scrollHeight-4)mark(secs[secs.length-1].id.replace('set-sec-',''))},
{rootMargin:'-15% 0px -70% 0px'});secs.forEach(el=>window._setSpy.observe(el));
if(window._setSpyScroll)removeEventListener('scroll',window._setSpyScroll);
window._setSpyScroll=()=>{if(curFolder==='settings'&&scrollY+innerHeight>=document.documentElement.scrollHeight-4)
mark(secs[secs.length-1].id.replace('set-sec-',''))};
addEventListener('scroll',window._setSpyScroll,{passive:true})}
let smtpData=null,smtpEditing=false;
function smtpTestText(d){if(!d||!d.last_test_at)return'上次测试：未测试';
let raw=String(d.last_test_at);if(!/[zZ]|[+-]\d\d:?\d\d$/.test(raw))raw+='Z'; /* 旧记录无时区=服务器UTC */
const dt=new Date(raw);
const t=isNaN(dt)?raw.replace('T',' ').slice(0,16)
:dt.toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}).replace(/\//g,'-').slice(0,16);
return d.last_test_ok?`上次测试：✅ 成功（${t}）`:`上次测试：❌ 失败（${t}）`}
function renderSmtp(){if(!$('smtp_summary'))return;const d=smtpData||{};
const configured=!!d.configured;
$('smtp_summary').innerHTML=configured
?`<span>✅ <b>已配置</b> · 收件：${esc(d.to||'')} · ${esc(smtpTestText(d))}</span>`
:`<span>尚未配置。填一次即可，周五晚上自动发周备份与周汇报。</span>`;
$('smtp_form').style.display=(!configured||smtpEditing)?'':'none';
$('smtp_edit_btn').style.display=configured?'':'none';
$('smtp_edit_btn').textContent=smtpEditing?'收起':'修改配置';
$('smtp_state').textContent=configured?'授权码已保存，不回显':''}
function toggleSmtpForm(){smtpEditing=!smtpEditing;renderSmtp();
if(smtpEditing&&$('smtp_host'))$('smtp_host').focus()}
async function loadSmtp(keepOpen){try{const d=await (await fetch('/api/smtp')).json();
if(!$('smtp_host'))return;smtpData=d;$('smtp_host').value=d.host||'';$('smtp_port').value=d.port||465;
$('smtp_user').value=d.user||'';$('smtp_to').value=d.to||'';$('smtp_ssl').checked=!!d.ssl;
if(!keepOpen)smtpEditing=false;renderSmtp()}catch(e){if($('smtp_form'))$('smtp_form').style.display=''}}
async function saveSmtp(){const r=await fetch('/api/smtp',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({host:$('smtp_host').value,port:+$('smtp_port').value||465,user:$('smtp_user').value,
password:$('smtp_pw').value,to:$('smtp_to').value,ssl:$('smtp_ssl').checked,enabled:true})});
const d=await r.json().catch(()=>({}));if(r.ok){toast('邮箱配置已保存');$('smtp_pw').value='';smtpEditing=false;loadSmtp()}else toast(d.error||'保存失败',true)}
async function testSmtp(){toast('正在发送测试邮件…');const r=await fetch('/api/smtp/test',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(r.ok?'测试邮件已发送，去收件箱看看':(d.error||'发送失败'),!r.ok);loadSmtp(true)}
async function weeklyNow(){toast('正在发送周汇报…');const r=await fetch('/api/mail/weekly-now',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json().catch(()=>({}));toast(r.ok?`周汇报已发送（新增 ${d.added}、删除 ${d.deleted}）`:(d.error||'发送失败'),!r.ok)}
function renderSettings(){$('list').className='';$('listinfo').textContent='设置';
$('list').innerHTML=`<div class="setlayout"><div class="setwrap"><div class="setgroup" id="set-sec-account"><h3>🔐 账号与安全</h3><p>登录密码、会话与只读场景密码</p></div><div class="viewcard"><h4>🔑 修改登录密码</h4>
<label>旧密码</label><input id="set_oldpw" type="password">
<label>新密码（至少 4 位）</label><input id="set_newpw" type="password">
<label>再输一遍新密码</label><input id="set_newpw2" type="password">
<button class="primary" style="margin-top:14px" onclick="changeLoginPw()">修改密码</button>
<p style="font-size:13px;color:var(--muted)">修改后其他设备登录自动失效，本设备保持登录。</p></div>
${privateUnlocked?`<div class="viewcard"><h4>🪐 修改神秘星球密码</h4>
<label>旧隐私密码</label><input id="set_pv_old" type="password">
<label>新隐私密码（至少 4 位）</label><input id="set_pv_new" type="password">
<button class="primary" style="margin-top:14px" onclick="changePrivatePw()">修改隐私密码</button></div>`:''}
<div class="viewcard"><h4>👀 场景密码（只读登录）${helpBtn('场景密码','给公司/公共电脑用的<b>只读密码</b>：用它登录只能看勾选的文件夹，不能改、不能看其他内容和设置。<br>可多选文件夹；已建的在下面列表里，随时可删，删除后已登录会话立即失效。')}</h4>
<label style="margin-top:2px">已建场景密码</label><div id="scene_list" style="font-size:13.5px">正在读取…</div>
<label>场景名称</label><input id="scene_name" placeholder="如：公司电脑 / 给家人看">
<label>场景密码（至少 4 位，不能和登录密码相同）</label><input id="scene_pw" type="password">
<details style="margin:10px 0 2px"><summary style="cursor:pointer;font-size:13.5px">选择关联文件夹<span id="scene_sel_cnt" class="cnt">（已选 0）</span></summary><div class="scenefolders" id="scene_folders" style="margin-top:6px">${normalFolders().map(f=>`<label style="padding-left:${8+Math.max(0,f.depth-1)*18}px"><input type="checkbox" class="scene_folder_cb" value="${f.id}" onchange="sceneSelCnt()"><span>${esc(f.title.replace(/^📥 /,''))}</span></label>`).join('')||'<div class="cnt" style="padding:6px">暂无可关联的文件夹</div>'}</div></details>
<button class="primary" style="margin-top:14px" onclick="createScene()">＋ 新建场景密码</button></div>
<div class="viewcard setwide"><h4>🚪 会话${helpBtn('会话','默认登录保持 <b>30 分钟</b>（活动续期，关浏览器失效）；登录时勾选「信任此设备」才保持 <b>30 天</b>。<br>快速收藏插件令牌单独保持 30 天；改密码或退出所有设备后，插件需重新登录。')}</h4>
<p id="sess_info" style="font-size:13px;color:var(--muted)">正在读取当前会话…</p>
<button id="untrust_btn" style="display:none;margin-bottom:10px" onclick="untrust()">撤销信任此设备（改回 30 分钟）</button>
<button onclick="logout()" style="margin-bottom:10px">退出本设备登录</button>
<button class="danger" onclick="logoutAll()">退出所有设备登录</button></div>
<div class="setgroup" id="set-sec-display"><h3>🎨 显示偏好</h3><p>评分、标题等可选显示</p></div><div class="viewcard setwide"><h4>🎨 显示偏好</h4>
<div class="setrow"><label style="display:flex;gap:8px;align-items:center;margin:0"><input type="checkbox" id="set_show_rating" ${showRating()?'checked':''} onchange="setShowRating(this.checked)" style="width:auto"> ⭐ 显示评分星</label><span class="cnt">默认关，评分跨分类没统一标准；已有数据保留，星标不受影响</span></div>
<div class="setrow"><span>✂️ 标题精简</span><span class="cnt">收藏时自动去站点固定前后缀；存量先预览勾选确认才批量改</span><button onclick="openTitleClean()">✂️ 标题精简预览</button></div></div>
<div class="setgroup" id="set-sec-data"><h3>🗄️ 数据与记录</h3><p>导出、导入、备份与使用记录</p></div><div class="viewcard setwide"><h4>🗄️ 数据管理</h4>
<div class="setbtns"><button onclick="location.href='/api/export.html'">⬇ 导出 HTML（浏览器通用）</button>
<button onclick="location.href='/api/export.json'">⬇ 导出 JSON（含备注/星标）</button>
<button onclick="pick('import')">📥 导入书签（HTML / JSON）</button>
<button onclick="pick('backups')">💾 备份与恢复</button>
<button onclick="pick('history')">🩺 检查记录</button>
<button onclick="pick('activity')">📜 使用记录</button></div></div>
<div class="viewcard setwide"><h4>📧 邮箱与周备份${helpBtn('邮箱与周备份','通用 SMTP（填你邮箱的授权码，不是登录密码）。每周五晚上发送周汇报（周六到周五：新增/删除/本周点击/先收着积压）并附备份；无变化不附附件并说明。数量暴增或新重复异常时另发报警，正常小增减不发。')}</h4>
<div id="smtp_summary" style="font-size:13.5px;color:var(--muted);line-height:1.6">正在读取邮箱配置…</div>
<div id="smtp_form" style="display:none">
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 14px">
<div><label>SMTP 服务器</label><input id="smtp_host" placeholder="如 smtp.qq.com"></div>
<div><label>端口</label><input id="smtp_port" type="number" placeholder="465"></div>
<div><label>账号（发件邮箱）</label><input id="smtp_user" placeholder="you@example.com"></div>
<div><label>授权码</label><input id="smtp_pw" type="password" placeholder="已保存则留空不改"></div>
<div><label>收件邮箱</label><input id="smtp_to" placeholder="收备份的邮箱"></div>
<div><label style="display:flex;gap:8px;align-items:center;margin-top:34px"><input type="checkbox" id="smtp_ssl" checked style="width:auto"> SSL（465 端口选这个）</label></div></div>
<div style="margin-top:14px"><button class="primary" onclick="saveSmtp()">保存邮箱配置</button>
<span id="smtp_state" class="cnt" style="margin-left:8px"></span></div></div>
<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
<button id="smtp_edit_btn" onclick="toggleSmtpForm()" style="display:none">修改配置</button>
<button onclick="testSmtp()">发送测试邮件</button><button onclick="weeklyNow()">立即发一次周汇报</button></div></div>
<div class="setgroup" id="set-sec-tools"><h3>🧩 工具与插件</h3><p>快速收藏等浏览器工具</p></div><div class="viewcard setwide"><h4>🧩 快速收藏插件</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.6">点工具栏图标把当前页收藏进「📥 先收着」。浏览器限制不能网页一键安装，每个浏览器手动加载一次即可。</p>
<button onclick="openBookmarklet()" style="margin-bottom:8px">⚡ 快速收藏书签按钮（临时电脑用）</button>
<a href="/api/extension.crx"><button class="primary" type="button">⬇️ 下载插件（.crx 免解压）</button></a>
<a href="/api/extension.zip"><button type="button" style="margin-top:8px">⬇️ 下载插件包（zip 解压版）</button></a>
<details style="margin-top:10px"><summary style="cursor:pointer;font-size:13.5px">安装步骤（每个浏览器一次）</summary><p style="font-size:13px;color:var(--muted);line-height:1.8">方式一（免解压）：下载 .crx，打开扩展管理页（百分/Chrome：chrome://extensions，夸克：插件中心），把 .crx 文件拖进去松手，确认安装。Chrome/Edge 新版会拦截非商店 .crx，被拦截就用方式二。<br>
方式二（解压加载）：解压 zip 把文件夹放到不会删的位置，扩展管理页开启「开发者模式」→「加载已解压的扩展程序」→选该文件夹（Edge：edge://extensions；夸克在插件中心开开发者模式加载本地扩展）。<br>
装好后把图标固定到工具栏，点它输一次管理密码即可。</p></details></div>
<div class="setgroup" id="set-sec-guide"><h3>📖 使用说明</h3><p>常用操作与注意事项，点开看</p></div>
<div class="viewcard setwide"><div class="setbtns" style="margin-top:0">
<button onclick="openGuide('书签同步怎么用？',guideHtml('sync'))">书签同步怎么用？</button>
<button onclick="openGuide('失效待恢复 / 重复副本？',guideHtml('dead'))">失效待恢复 / 重复副本？</button>
${privateUnlocked?`<button onclick="openGuide('神秘星球与回收站？',guideHtml('planet'))">神秘星球与回收站？</button>`:''}
<button onclick="openGuide('粘贴添加怎么触发？',guideHtml('paste'))">粘贴添加怎么触发？</button>
<button onclick="openGuide('先收着 / 待看与存档？',guideHtml('inbox'))">先收着 / 待看与存档？</button>
<button onclick="openGuide('标题精简怎么确认？',guideHtml('title'))">标题精简怎么确认？</button>
<button onclick="openGuide('备注 / 星标 / 出处？',guideHtml('source'))">备注 / 星标 / 出处？</button>
<button onclick="openGuide('场景分享怎么用？',guideHtml('scene'))">场景分享怎么用？</button>
<button onclick="openGuide('首页模块与自定义卡片？',guideHtml('home'))">首页模块与自定义卡片？</button>
<button onclick="openGuide('邮箱周备份怎么配？',guideHtml('mail'))">邮箱周备份怎么配？</button>
<button onclick="openGuide('导入 / 导出 / 备份恢复？',guideHtml('impexp'))">导入 / 导出 / 备份恢复？</button>
<button onclick="openGuide('快捷键与小技巧',guideHtml('keys'))">快捷键与小技巧</button>
</div><p style="margin:12px 2px 0;color:var(--muted);font-size:12px">当前版本 v1.0.0 · MIT License</p></div></div><nav class="setnav">${[['account','账号与安全'],['display','显示偏好'],['data','数据与记录'],['tools','工具与插件'],['guide','使用说明']].map(([k,t])=>`<button data-sec="${k}" onclick="setNavGo('${k}')">${t}</button>`).join('')}</nav></div>`;
initSetSpy();
fetch('/api/session-info').then(r=>r.json()).then(d=>{const el=$('sess_info');if(!el)return;
const mins=Math.max(0,Math.round((d.remaining||0)/60));
el.textContent=d.trusted?`当前会话：信任此设备，约 ${Math.floor(mins/1440)} 天 ${Math.floor(mins%1440/60)} 小时后到期`:`当前会话：默认短会话，约 ${mins} 分钟无操作后失效（活动自动续期）`;
if(d.trusted)$('untrust_btn').style.display=''}).catch(()=>{});
loadScenes();loadSmtp();
}
function sceneSelCnt(){const n=document.querySelectorAll('.scene_folder_cb:checked').length;
const el=$('scene_sel_cnt');if(el)el.textContent=`（已选 ${n}）`}
async function loadScenes(){const el=$('scene_list');if(!el)return;
try{const r=await fetch('/api/scene-passwords');const d=await r.json();
if(!r.ok)throw new Error(d.error||'读取失败');
const rows=d.scenes||[];
el.innerHTML=rows.length?rows.map(x=>{const ts=(x.folder_titles&&x.folder_titles.length)?x.folder_titles:[x.folder_title].filter(Boolean);
return `<div class="scenerow"><span>👀 <b>${esc(x.name)}</b><br><span class="cnt">📁 ${esc(ts.join('、')||'（文件夹已不存在）')}</span></span>
<button class="danger" onclick="deleteScene('${x.id}','${esc(x.name)}')">删除</button></div>`}).join('')
:'<div class="cnt" style="padding:4px 0 2px">还没有场景密码，在下面新建。</div>'}catch(e){el.innerHTML='<span style="color:var(--danger)">已建场景读取失败：'+esc(String(e.message||e))+'</span>'}}
async function createScene(){const name=$('scene_name').value.trim(),pw=$('scene_pw').value,fids=[...document.querySelectorAll('.scene_folder_cb:checked')].map(x=>x.value);
if(!name){toast('请填场景名称',true);return}
if(pw.length<4){toast('场景密码至少 4 位',true);return}
if(!fids.length){toast('请至少勾选一个关联文件夹',true);return}
const r=await fetch('/api/scene-passwords',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({action:'create',name,password:pw,folder_ids:fids})});
const d=await r.json().catch(()=>({}));
if(r.ok){toast('场景密码已创建');renderSettings()}
else toast(d.error||'创建失败',true)}
async function deleteScene(id,name){if(!await confirmDlg(`删除场景密码「${name}」？用它登录的只读会话会立即失效。`,'删除','删除场景密码',true))return;
const r=await fetch('/api/scene-passwords',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({action:'delete',id})});
if(r.ok){toast('场景密码已删除');renderSettings()}else toast('删除失败',true)}
async function changeLoginPw(){
if($('set_newpw').value!==$('set_newpw2').value){toast('两次新密码不一致',true);return}
const r=await fetch('/api/change-password',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({old:$('set_oldpw').value,new:$('set_newpw').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){toast('密码已修改');renderSettings()}
else toast(d.error||'修改失败',true)}
async function changePrivatePw(){
const r=await fetch('/api/private/change-password',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({old:$('set_pv_old').value,new:$('set_pv_new').value})});
const d=await r.json().catch(()=>({}));
if(r.ok){armPrivateTimer();toast('隐私密码已修改');renderSettings()}
else toast(d.error||'修改失败',true)}
async function untrust(){if(!await confirmDlg('撤销信任此设备？本设备改回 30 分钟会话。','撤销信任','撤销信任'))return;
await fetch('/api/session/untrust',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
toast('已撤销信任，改回 30 分钟会话');renderSettings()}
async function logoutAll(){if(!await confirmDlg('退出所有设备登录？本设备也要重新登录。','退出所有设备','退出登录',true))return;
await fetch('/api/logout-all',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
location.reload()}

// ===== 导入书签 HTML / JSON =====
function renderImport(){subEl().className='';if(!_subModal)$('listinfo').textContent='导入书签';
subEl().innerHTML=`<div class="viewcard"><h4>📥 导入书签（HTML / JSON）</h4>
<p style="font-size:13px;color:var(--muted);line-height:1.7">选择浏览器导出的书签 HTML，或本工具导出的 JSON，先预览分类再决定怎么合并：
同名分类可合并、没有的分类可新建、也可映射到已有分类或整类跳过。重复链接自动跳过；
JSON 里的备注、星标、评分、收藏时间会一并带回。</p>
<input type="file" id="imp_file" accept=".html,.htm,.json,text/html,application/json">
<div id="imp_preview"></div></div>`;
$('imp_file').addEventListener('change',async e=>{
const f=e.target.files[0];if(!f)return;
window._impHtml=await f.text();
window._impFmt=/\.json$/i.test(f.name)||window._impHtml.trimStart().startsWith('{')||window._impHtml.trimStart().startsWith('[')?'json':'html';
const r=await fetch('/api/import/preview',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({content:window._impHtml,format:window._impFmt})});
const d=await r.json().catch(()=>({}));
if(!r.ok){$('imp_preview').innerHTML=`<p style="color:var(--danger)">${esc(d.error||'解析失败')}</p>`;return}
window._impData=d;
const folderOpts=noTrashFolders().map(x=>`<option value="${x.id}">${'　'.repeat(x.depth)}${esc(x.title)}</option>`).join('');
$('imp_preview').innerHTML=`<p style="font-size:14px">共 <b>${d.total}</b> 条，其中重复 <b>${d.duplicates}</b> 条将自动跳过。</p>
<table class="imptable"><tr><th>导入分类</th><th>条数</th><th>处理方式</th><th>映射到</th></tr>
${d.categories.map((c,i)=>`<tr><td><b>${esc(c.name)}</b>${c.exists?' <span class="badge b-recovered">已有同名</span>':''}
<div style="color:var(--muted);font-size:12px">${c.sample.map(esc).join('、')}</div></td>
<td>${c.count}</td>
<td><select id="imp_mode_${i}" onchange="$('imp_target_${i}').disabled=this.value!=='map'">
<option value="merge" ${c.exists?'selected':''}>合并到同名分类</option>
<option value="new" ${c.exists?'':'selected'}>新建分类</option>
<option value="map">映射到已有分类</option>
<option value="skip">整类跳过</option></select></td>
<td><select id="imp_target_${i}" disabled>${folderOpts}</select></td></tr>`).join('')}
${d.loose?`<tr><td><b>无分类散书签</b></td><td>${d.loose}</td>
<td><select id="imp_loose"><option value="root">放未分组（书签栏根目录）</option>
<option value="todo">放 📥 先收着</option><option value="skip">跳过</option></select></td><td></td></tr>`:''}
</table>
<button class="primary" style="margin-top:14px" onclick="confirmImport()">确认导入</button>`})}
async function confirmImport(){const d=window._impData;if(!d)return;
const mapping={};
d.categories.forEach((c,i)=>{mapping[c.name]={mode:$('imp_mode_'+i).value,
target_id:$('imp_target_'+i).value}});
const r=await fetch('/api/import/confirm',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({content:window._impHtml,format:window._impFmt,mapping,hash,
loose_mode:$('imp_loose')?$('imp_loose').value:'root'})});
const dd=await r.json().catch(()=>({}));
if(r.ok){toast(`导入完成：新增 ${dd.added} 条，跳过 ${dd.skipped} 条`);closeSubModal();await load();if(curFolder!=='settings')pick('all');else render()}
else toast(dd.error||'导入失败',true)}

// ===== 文件夹颜色/图标 =====
const FOLDER_COLORS=['#2563eb','#0891b2','#059669','#65a30d','#d97706','#dc2626','#db2777','#7c3aed','#4f46e5','#0f766e','#b45309','#64748b'];
const FOLDER_ICONS=['⭐','🔥','💼','🛠','📚','🎬','🎮','💰','🏠','✈️','❤️','📌','🧪','🖥','📱'];
function folderCtx(ev,id){ev.preventDefault();ev.stopPropagation();if(sceneMode)return false;
const m=$('ctxmenu');
m.innerHTML=`<div onclick="pick('${id}');hideCtx()">${folderSvg(true)}打开文件夹</div>
<div onclick="openAddFolder('${id}');hideCtx()">${folderSvg(false)}新建子文件夹</div>
<div onclick="openFolderStyle('${id}');hideCtx()">🎨 设置颜色/图标</div>
<div onclick="openRename('${id}');hideCtx()">✏️ 重命名</div>
<div onclick="checkFolder('${id}');hideCtx()">🩺 检测本组（含子文件夹）</div>
${privateUnlocked?`<div onclick="moveFolderToPrivate('${id}');hideCtx()">🪐 整组移入神秘星球</div>`:''}
<div class="danger" onclick="delFolder('${id}');hideCtx()">🗑 删除文件夹</div>`;
placeCtx(ev);return false}
function openFolderStyle(id){const f=findFolder(id);if(!f)return;
const cur=folderStyle(id);window._fstyle={color:cur.color||'',icon:cur.icon||''};
showDlg(`🎨 文件夹样式 · ${f.title}`,
`<label>颜色</label><div class="swatches" id="fs_colors">
<span data-c="" title="无颜色" style="background:var(--hover);border:2px dashed var(--border)"></span>
${FOLDER_COLORS.map(c=>`<span data-c="${c}" style="background:${c}"></span>`).join('')}</div>
<label>图标</label><div class="emojipick" id="fs_icons">
<span data-i="" title="默认（文件夹）">${folderSvg(false)}</span>
${FOLDER_ICONS.map(i=>`<span data-i="${i}">${i}</span>`).join('')}</div>
<label>或自定义 emoji</label><input id="fs_custom" maxlength="4" placeholder="如 🚀">`,
async()=>{const icon=$('fs_custom').value.trim()||window._fstyle.icon;
const r=await fetch('/api/folder-style',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,color:window._fstyle.color,icon})});
if(r.ok){meta.folder_styles=meta.folder_styles||{};
if(window._fstyle.color||icon)meta.folder_styles[id]={color:window._fstyle.color,icon};
else delete meta.folder_styles[id];
toast('文件夹样式已保存');render();return true}
toast('保存失败',true);return false});
const paint=()=>{document.querySelectorAll('#fs_colors span').forEach(el=>
el.classList.toggle('on',el.dataset.c===window._fstyle.color));
document.querySelectorAll('#fs_icons span').forEach(el=>
el.classList.toggle('on',el.dataset.i===window._fstyle.icon))};
document.querySelectorAll('#fs_colors span').forEach(el=>el.onclick=()=>{
window._fstyle.color=el.dataset.c;paint()});
document.querySelectorAll('#fs_icons span').forEach(el=>el.onclick=()=>{
window._fstyle.icon=el.dataset.i;paint()});
paint()}


// ===== 首页/文件夹标签：改名/颜色/图标（存 meta.folder_styles，跨端）=====
function navCtx(ev,id){ev.preventDefault();ev.stopPropagation();if(sceneMode)return false;
const m=$('ctxmenu');
m.innerHTML=id==='__home__'
?`<div onclick="goHome();hideCtx()">${homeSvg(folderStyle('__home__').color)}打开${esc(folderStyle('__home__').title||'首页')}</div>
<div onclick="openNavStyle('__home__');hideCtx()">✏️ 改名 / 颜色 / 图标</div>`
:`<div onclick="openNavStyle('__folders__');hideCtx()">🎨 设置颜色</div>
<div onclick="openAddFolder();hideCtx()">${folderSvg(false)}新建文件夹</div>`;
placeCtx(ev);return false}
function openNavStyle(id){const isHome=id==='__home__';
const cur=folderStyle(id);window._fstyle={color:cur.color||'',icon:cur.icon||''};
showDlg(isHome?'✏️ 首页样式':'🎨 文件夹标签颜色',
`${isHome?`<label>名称（留空恢复「首页」）</label><input id="ns_title" maxlength="20" value="${esc(cur.title||'')}" placeholder="首页">`:''}
<label>颜色</label><div class="swatches" id="fs_colors">
<span data-c="" title="默认颜色" style="background:var(--hover);border:2px dashed var(--border)"></span>
${FOLDER_COLORS.map(c=>`<span data-c="${c}" style="background:${c}"></span>`).join('')}</div>
${isHome?`<label>图标</label><div class="emojipick" id="fs_icons">
<span data-i="" title="默认（房子）">${homeSvg()}</span>
${FOLDER_ICONS.map(i=>`<span data-i="${i}">${i}</span>`).join('')}</div>
<label>或自定义 emoji</label><input id="fs_custom" maxlength="4" placeholder="如 🚀">`:''}`,
async()=>{const icon=isHome?($('fs_custom').value.trim()||window._fstyle.icon):'';
const title=isHome?$('ns_title').value.trim():'';
const r=await fetch('/api/folder-style',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,color:window._fstyle.color,icon,title})});
if(r.ok){meta.folder_styles=meta.folder_styles||{};
if(window._fstyle.color||icon||title)meta.folder_styles[id]={color:window._fstyle.color,icon,title};
else delete meta.folder_styles[id];
toast('已保存');render();return true}
toast('保存失败',true);return false});
const paint=()=>{document.querySelectorAll('#fs_colors span').forEach(el=>
el.classList.toggle('on',el.dataset.c===window._fstyle.color));
document.querySelectorAll('#fs_icons span').forEach(el=>
el.classList.toggle('on',el.dataset.i===window._fstyle.icon))};
document.querySelectorAll('#fs_colors span').forEach(el=>el.onclick=()=>{
window._fstyle.color=el.dataset.c;paint()});
document.querySelectorAll('#fs_icons span').forEach(el=>el.onclick=()=>{
window._fstyle.icon=el.dataset.i;paint()});
paint()}

// ===== 批量栏自定义移动下拉 =====
function renderMoveMenu(){const menu=$('moveMenu');if(!menu)return;
const cur=$('moveTarget').value;
menu.innerHTML=noTrashFolders().map(f=>`<div class="mvitem ${f.id===cur?'on':''}" style="padding-left:${10+f.depth*16}px" onclick="chooseMoveTarget('${f.id}')">${folderSvg(false)}<span>${esc(f.title.replace(/^📥 /,''))}</span></div>`).join('');
const sel=folders().find(f=>f.id===cur);
$('moveLabel').textContent=sel?sel.title.replace(/^📥 /,''):'选择文件夹'}
function chooseMoveTarget(id){$('moveTarget').value=id;hideMoveMenu();renderMoveMenu()}
function toggleMoveMenu(ev){ev.stopPropagation();renderMoveMenu();$('moveMenu').classList.toggle('show')}
function hideMoveMenu(){const m=$('moveMenu');if(m)m.classList.remove('show')}
document.addEventListener('click',e=>{if(!e.target.closest('.movewrap'))hideMoveMenu()});

// ===== 侧边栏折叠后悬停左边缘预览，点箭头固定展开 =====
let _previewTimer=null,_previewHide=null;
function sidePreview(on){const side=$('side');
if(window.innerWidth<=700||!panelCollapsed){side.classList.remove('preview');return}
clearTimeout(on?_previewHide:_previewTimer);
if(on){_previewTimer=setTimeout(()=>{if(panelCollapsed)side.classList.add('preview')},140)}
else{_previewHide=setTimeout(()=>side.classList.remove('preview'),260)}}
(function(){const edge=$('edgeHover'),side=$('side'),btn=$('expandBtn');
if(!edge||!side)return;
edge.addEventListener('mouseenter',()=>sidePreview(true));
edge.addEventListener('mouseleave',()=>sidePreview(false));
side.addEventListener('mouseenter',()=>{if(panelCollapsed)sidePreview(true)});
side.addEventListener('mouseleave',()=>{if(panelCollapsed)sidePreview(false)});
if(btn){btn.addEventListener('mouseenter',()=>sidePreview(true));
btn.addEventListener('mouseleave',()=>sidePreview(false));
btn.addEventListener('click',()=>side.classList.remove('preview'))}})();

// ===== 批量打开 =====
async function batchOpen(){const items=allBookmarks().filter(b=>selected.has(b.id));
await openMany(items,'批量打开')}

// ===== 待看提醒 =====
async function setReminder(url,at){
const r=await fetch('/api/reminder',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({url,at})});
if(r.ok){meta.reminders=meta.reminders||{};
if(at)meta.reminders[url]={at};else delete meta.reminders[url];return true}
toast('提醒保存失败',true);return false}
async function applyReminderChoice(url,choice,dateStr){
if(!choice){if((meta.reminders||{})[url])await setReminder(url,null);return}
let at=0;
if(choice==='custom'){if(!dateStr)return;at=Math.floor(new Date(dateStr+'T09:00:00').getTime()/1000)}
else at=Math.floor(Date.now()/1000)+parseInt(choice)*86400;
await setReminder(url,at)}
function openReminder(id){const b=allBookmarks().find(x=>x.id===id);if(!b)return;
const cur=(meta.reminders||{})[b.url];
showDlg('⏰ 待看提醒',`<p style="font-size:14px"><b>${esc(b.title)}</b></p>
${cur?`<p style="font-size:13px;color:var(--muted)">当前提醒：${new Date(cur.at*1000).toLocaleString('zh-CN',{hour12:false})}</p>`:''}
<label>提醒时间</label><select id="rm_choice">
<option value="">不提醒（取消现有）</option><option value="1">明天</option>
<option value="3" selected>3 天后</option><option value="7">一周后</option>
<option value="custom">自定义日期…</option></select>
<input type="date" id="rm_date" style="display:none;margin-top:6px">`,
async()=>{await applyReminderChoice(b.url,$('rm_choice').value,$('rm_date').value);
toast($('rm_choice').value?'提醒已设置，到期打开网页会提示':'提醒已取消');render();return true});
$('rm_choice').addEventListener('change',e=>{
$('rm_date').style.display=e.target.value==='custom'?'block':'none'})}
function dueReminders(){const now=Date.now()/1000;
return Object.entries(meta.reminders||{}).filter(([,r])=>r.at<=now)
.map(([url,r])=>({url,at:r.at,b:allBookmarks().find(x=>x.url===url)}))}
async function reminderAction(kind){
const due=dueReminders();
if(kind==='view'){showDlg('⏰ 到期提醒',due.map(x=>
`<div style="margin:8px 0"><a href="${esc(x.url)}" target="_blank" rel="noopener" onclick="markOpened('${esc(x.url)}')">${esc(x.b?x.b.title:x.url)}</a>
<span style="color:var(--muted);font-size:12px"> ${x.b?esc(x.b.path||'未分组'):''}</span></div>`).join(''),
async()=>true);$('dlgOk').textContent='关闭';return}
if(kind==='dismiss'){sessionStorage.bm_rem_dismissed=String(Date.now());render();return}
for(const x of due){
if(kind==='snooze')await setReminder(x.url,Math.floor(Date.now()/1000)+3*86400);
else await setReminder(x.url,null)}
toast(kind==='snooze'?'已延后 3 天':'已标为已读');render()}

function openDupView(){setPanel('views');curFolder='all';$('statusFilter').value='dup';render()}
async function dismissDup(){const dg=dupUrls().size;meta.dup_known=dg;
await fetch('/api/dup-ack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({count:dg})});
render()}
// ===== 搜索历史 =====
const PAL_ACTIONS=[
{icon:'🏠',title:'首页',sub:'智能聚合',keys:'home shouye',run:()=>goHome()},
{icon:'📚',title:'全部书签',sub:'分段卡片墙',keys:'all quanbu',run:()=>{homeMode=false;curFolder='all';clearSearchState();render()}},
{icon:'➕',title:'新增书签',sub:'粘贴链接自动抓标题 · Alt+N',keys:'add new xinzeng alt+n',run:()=>openAdd()},
{icon:'📁',title:'新建文件夹',sub:'',keys:'folder wenjianjia',run:()=>openAddFolder()},
{icon:'⭐',title:'星标收藏',sub:'',keys:'star xingbiao',run:()=>pick('starred')},
{icon:'🕐',title:'最近打开',sub:'',keys:'recent zuijin',run:()=>pick('recent_open')},
{icon:'🎲',title:'随机翻旧账',sub:'',keys:'random suiji',run:()=>pickRandom()},
{icon:'🔁',title:'重复链接',sub:'查重处理',keys:'dup chongfu',run:()=>setFilter('dup')},
{icon:'⚠️',title:'异常链接',sub:'失效/连不上/被拦截',keys:'bad yichang',run:()=>setFilter('bad')},
{icon:'🩺',title:'检查记录',sub:'链接定期检查',keys:'check jiancha',run:()=>pick('history')},
{icon:'📥',title:'导入书签',sub:'HTML / JSON',keys:'import daoru',run:()=>pick('import')},
{icon:'⚙️',title:'设置',sub:'密码/备份/导出/插件',keys:'settings shezhi',run:()=>pick('settings')}];
let palItems=[],palIdx=0;
function palMatch(text,q){if(!q)return true;const t=(text||'').toLowerCase();
return t.includes(q)||pinyinInitials(text||'').includes(q)}
function paletteData(q){q=(q||'').trim().toLowerCase();const out=[];
const acts=PAL_ACTIONS.filter(a=>palMatch(a.title+' '+a.keys,q));
if(acts.length)out.push({group:'功能',items:acts.map(a=>({icon:a.icon,title:a.title,sub:a.sub,run:a.run}))});
const fs=noTrashFolders().filter(f=>f.id!=='root'&&palMatch(f.title,q)).slice(0,q?6:0);
if(fs.length)out.push({group:'文件夹',items:fs.map(f=>({icon:'📁',title:f.title,sub:'文件夹',run:()=>pick(f.id)}))});
let bms=allBookmarks().filter(b=>!b.path.startsWith('回收站'));
bms=q?bms.filter(b=>matchQuery(b,q)).slice(0,12)
:[...bms].sort((a,b)=>(openInfo(b).count-openInfo(a).count)||(openInfo(b).last-openInfo(a).last)).slice(0,8);
if(bms.length)out.push({group:q?'书签':'常用书签',items:bms.map(b=>({icon:'🔖',title:b.title||b.url,sub:(b.path?b.path+' · ':'')+domainOf(b.url),
run:()=>{markOpened(b.url);window.open(b.url,'_blank','noopener')}}))});
return out}
function renderPalette(){const q=$('paletteInput').value;const groups=paletteData(q);
palItems=[];let h='';
for(const g of groups){h+=`<div class="pal-group">${g.group}</div>`;
for(const it of g.items){const i=palItems.length;palItems.push(it);
h+=`<div class="pal-item${i===palIdx?' on':''}" data-i="${i}" onmouseenter="palHover(${i})" onclick="palRun(${i})">
<span>${it.icon}</span><span class="pt">${esc(it.title)}</span><span class="ps">${esc(it.sub||'')}</span>${i===palIdx?'<span class="pk">Enter</span>':''}</div>`}}
$('paletteList').innerHTML=h||'<div class="pal-empty">没找到，换个词试试</div>';
const on=$('paletteList').querySelector('.pal-item.on');if(on)on.scrollIntoView({block:'nearest'})}
function palHover(i){if(i!==palIdx){palIdx=i;renderPalette()}}
function palRun(i){const it=palItems[i];if(!it)return;closePalette();it.run()}
function openPalette(){$('palette').classList.add('open');$('paletteInput').value='';palIdx=0;
renderPalette();setTimeout(()=>$('paletteInput').focus(),30)}
function closePalette(){$('palette').classList.remove('open')}
$('palette').addEventListener('mousedown',e=>{if(e.target.id==='palette')closePalette()});
$('paletteInput').addEventListener('input',()=>{palIdx=0;renderPalette()});
$('paletteInput').addEventListener('keydown',e=>{
if(e.key==='ArrowDown'){e.preventDefault();palIdx=Math.min(palIdx+1,palItems.length-1);renderPalette()}
else if(e.key==='ArrowUp'){e.preventDefault();palIdx=Math.max(palIdx-1,0);renderPalette()}
else if(e.key==='Enter'){e.preventDefault();palRun(palIdx)}
else if(e.key==='Escape'){e.preventDefault();closePalette()}});
function syncEngines(force){const r=routeOf($('q').value);const cur=r?r.prefix:'bm';
document.querySelectorAll('#engines button').forEach(b=>b.classList.toggle('on',b.dataset.eng===cur));
$('engines').classList.toggle('show',!!$('q').value.trim())}
document.querySelectorAll('#engines button').forEach(b=>b.addEventListener('mousedown',e=>{
e.preventDefault();const eng=b.dataset.eng;const r=routeOf($('q').value);
const query=(r?r.query:$('q').value.trim());
if(eng==='bm'){$('q').value=query;if(query){homeMode=false;curFolder='all'}render();$('q').focus()}
else if(query){window.open(ROUTES[eng](query),'_blank','noopener')}
else{$('q').value=eng+' ';render();$('q').focus()}
syncEngines()}));
$('q').addEventListener('focus',()=>syncEngines());
$('q').addEventListener('input',syncEngines);
$('q').addEventListener('blur',()=>setTimeout(syncEngines,220));
function syncInclDead(){const slot=$('inclTrashSlot');if(!slot)return;
if(!privateUnlocked){slot.innerHTML='';return}
slot.innerHTML=`<label id="inclDeadWrap" title="搜索默认含失效待恢复、不含回收站"><input type="checkbox" id="inclDead" ${localStorage.bm_search_include_trash==='1'?'checked':''} onchange="inclTrashChanged(this)"> 含回收站</label>`}
function inclTrashChanged(el){if(!privateUnlocked)return;
localStorage.bm_search_include_trash=el.checked?'1':'0';
syncEngines(true);render();
toast(el.checked?'搜索包含回收站':'搜索已排除回收站（含失效待恢复）')}
syncInclDead();
function searchHistory(){try{return JSON.parse(localStorage.bm_search_hist||'[]')}catch(e){return[]}}
function saveSearchHist(q){q=(q||'').trim();if(q.length<2)return;
if(/^https?:\/\//i.test(q)||/^www\./i.test(q)||/^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(q))return; // 粘贴的 URL 不进搜索历史
let h=searchHistory().filter(x=>x!==q);h.unshift(q);h=h.slice(0,10);
localStorage.bm_search_hist=JSON.stringify(h)}
function showSearchHist(){const q=$('q').value.trim();const el=$('searchHist');
let h=searchHistory();
if(q)h=h.filter(x=>x.toLowerCase().includes(q.toLowerCase())&&x!==q); // 有输入只露匹配的历史，不盖结果
if(!h.length){el.style.display='none';return}
el.innerHTML=h.map(x=>`<div onclick="useSearchHist(this.dataset.q)" data-q="${esc(x)}">
<span>🕐 ${esc(x)}</span><span class="sh-del" title="删除这条历史" onclick="event.stopPropagation();delSearchHist(this.parentNode.dataset.q)">✕</span></div>`).join('')
+(q?'':'<div style="color:var(--muted);font-size:12px" onclick="clearSearchHist()"><span>清除搜索历史</span></div>');
el.style.display='block'}
function delSearchHist(q){localStorage.bm_search_hist=JSON.stringify(searchHistory().filter(x=>x!==q));showSearchHist()}
function useSearchHist(q){$('q').value=q;$('searchHist').style.display='none';saveSearchHist(q);if(q.trim()&&!routeOf(q)){homeMode=false;curFolder='all'}render()}
function clearSearchHist(){localStorage.removeItem('bm_search_hist');
$('searchHist').style.display='none'}
$('q').addEventListener('focus',showSearchHist);
$('q').addEventListener('input',showSearchHist);
$('q').addEventListener('blur',()=>{saveSearchHist($('q').value);
setTimeout(()=>{if(document.activeElement!==$('q'))$('searchHist').style.display='none'},200)});
$('q').addEventListener('keydown',e=>{if(e.key==='Enter')searchEnter($('q').value)});


fetch('/api/private/status',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
.then(r=>r.json()).then(async st=>{privateUnlocked=!!st.unlocked;
if(privateUnlocked){armPrivateTimer();await refreshPrivateData();syncInclDead();render()}
else syncInclDead();pollCheck()}).catch(()=>{});
enhanceSelects();syncCustomSelects();
const _cselObs=new MutationObserver(()=>{_cselObs.disconnect();
try{enhanceSelects();syncCustomSelects()}finally{
_cselObs.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','style']})}});
_cselObs.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','style']});
try{const _nav=performance.getEntriesByType('navigation')[0]; // 仅浏览器刷新恢复视图，全新打开默认首页
if(_nav&&_nav.type==='reload'){const _v=JSON.parse(sessionStorage.bm_view||'null');
if(_v&&_v.folder&&_v.folder!=='private'){homeMode=!!_v.home;curFolder=homeMode?'all':String(_v.folder)}}}catch(e){}
load();
if(!localStorage.bm_first_guide){const g=document.createElement('div');g.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px';g.innerHTML=`<div style="background:var(--card,#fff);color:var(--text,#111);max-width:520px;border-radius:16px;padding:24px;line-height:1.7"><h3 style="margin-top:0">👋 首次使用</h3><p>已放入 60 条演示书签与建议分类，你可以：</p><p><button data-m="keep">保留全部</button> <button data-m="categories">只留分类</button> <button data-m="clear">全部清除</button></p><p>浏览器同步请装 Floccus 并<b>关闭浏览器自带书签同步</b>；临时电脑直接网页登录即可，不用装插件。</p><button id="fgok" class="primary">知道了</button></div>`;document.body.appendChild(g);g.querySelectorAll('[data-m]').forEach(b=>b.onclick=async()=>{await fetch('/api/first-run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:b.dataset.m})});localStorage.bm_first_guide='1';location.reload()});g.querySelector('#fgok').onclick=()=>{localStorage.bm_first_guide='1';g.remove()}}
</script></body></html>"""

def migrate_legacy_trash():
    try:
        with LOCK:
            raw, h, children, highest = read_state()
            moved = []
            for n in children:
                if n['type'] == 'folder' and n['title'] == '回收站':
                    def collect(nodes):
                        for x in nodes:
                            if x['type'] == 'bookmark': moved.append(x)
                            else: collect(x['children'])
                    collect(n['children']); n['children'].clear()
            if moved:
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

if __name__ == '__main__':
    recover_interrupted_check()
    migrate_legacy_trash()
    migrate_dup_copies()
    threading.Thread(target=archive_backfill, daemon=True).start()
    threading.Thread(target=mail_scheduler, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
