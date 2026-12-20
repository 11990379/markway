import base64, gzip, hashlib, io, zipfile, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote, unquote
from .config import *
from .store import *

# ---------- 邮箱：通用 SMTP + 周备份/周汇报 + 异常报警 ----------
import smtplib, ssl as _ssl, datetime as _dt
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
TZ_SH = _dt.timezone(_dt.timedelta(hours=8), 'Asia/Shanghai')
def now_sh(): return _dt.datetime.now(TZ_SH)
SMTP_FILE = os.environ.get('BM_SMTP_FILE', os.path.join(os.path.dirname(DATA_FILE), '.smtp.json'))
WEEKLY_FILE = os.environ.get('BM_WEEKLY_FILE', os.path.join(os.path.dirname(DATA_FILE), '.weekly-state.json'))
NAS_BACKUP_FILE = os.environ.get('BM_NAS_BACKUP_FILE', os.path.join(os.path.dirname(DATA_FILE), '.nas-backup.json'))
NAS_LOCK = threading.Lock()
def backup_schedule():
    d = load_nas() if 'load_nas' in globals() else {}
    try: weekday = int(d.get('schedule_weekday', 4))
    except Exception: weekday = 4
    if not 0 <= weekday <= 6: weekday = 4
    t = str(d.get('schedule_time') or '20:00')
    m = re.fullmatch(r'([01]\d|2[0-3]):([0-5]\d)', t)
    return {'weekday': weekday, 'time': t if m else '20:00'}
def _last_schedule_dt(now):
    sch = backup_schedule(); hh, mm = map(int, sch['time'].split(':'))
    days = (now.weekday() - sch['weekday']) % 7
    dt = (now - _dt.timedelta(days=days)).replace(hour=hh, minute=mm, second=0, microsecond=0)
    return dt if now >= dt else dt - _dt.timedelta(days=7)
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
    d = load_smtp(); weekly = load_weekly()
    last_weekly = str(weekly.get('last_weekly') or '')
    last_weekly_at = str(weekly.get('last_weekly_at') or '')
    # 旧数据只有周汇报日期；若最后一次邮件正落在那天，用它补出发送时刻。
    # 之后发过测试/报警邮件则日期对不上，不拿 last_mail_at 冒充周汇报时间。
    if not last_weekly_at and last_weekly and str(d.get('last_mail_at') or '').startswith(last_weekly):
        last_weekly_at = str(d.get('last_mail_at'))
    return {'host': d.get('host',''), 'port': d.get('port',465), 'user': d.get('user',''),
            'to': d.get('to',''), 'ssl': bool(d.get('ssl', True)), 'has_password': bool(d.get('password')),
            'enabled': bool(d.get('enabled', True)), 'backup_enabled': bool(d['backup_enabled']) if 'backup_enabled' in d else backup_destination() == 'email', 'backup_destination': backup_destination(), 'backup_schedule': backup_schedule(), 'backup_scope': backup_scope(),
            'configured': bool(d.get('host') and d.get('user') and d.get('password') and d.get('to')),
            'last_test_at': d.get('last_test_at',''), 'last_test_ok': d.get('last_test_ok'),
            'last_test_error': str(d.get('last_test_error',''))[:120],
            'last_weekly': last_weekly, 'last_weekly_at': last_weekly_at,
            'last_mail_at': d.get('last_mail_at',''), 'last_mail_error': str(d.get('last_mail_error',''))[:200]}
def test_smtp_config(d):
    missing=[x for x,ok in [('SMTP 服务器',d.get('host')),('账号',d.get('user')),('授权码',d.get('password')),('收件邮箱',d.get('to'))] if not ok]
    if missing: raise ValueError('邮箱配置还不能保存，缺：'+'、'.join(missing))
    port=int(d.get('port') or 465)
    try:
        if d.get('ssl',True):
            with smtplib.SMTP_SSL(d['host'],port,context=_ssl.create_default_context(),timeout=15) as s:
                s.login(d['user'],d['password']); s.noop()
        else:
            with smtplib.SMTP(d['host'],port,timeout=15) as s:
                s.starttls(context=_ssl.create_default_context()); s.login(d['user'],d['password']); s.noop()
    except Exception as e:
        raise ValueError('邮箱配置测试失败，未保存：'+str(e)[:180])
def save_smtp_config(p):
    d=load_smtp()
    for k in ('host','user','to'):
        if k in p: d[k]=str(p[k]).strip()[:200]
    if p.get('port'): d['port']=max(1,min(65535,int(p['port'])))
    d['ssl']=bool(p.get('ssl',True))
    if 'enabled' in p: d['enabled']=bool(p['enabled'])
    if 'backup_enabled' in p: d['backup_enabled']=bool(p['backup_enabled'])
    if p.get('password'): d['password']=str(p['password'])
    test_smtp_config(d)
    d['last_test_at']=now_sh().isoformat(timespec='seconds'); d['last_test_ok']=True; d['last_test_error']=''
    save_smtp(d); return smtp_public()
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
<tr><td style="padding:12px 26px;background:#f9fafb;border-top:1px solid #eef0f2;font-size:12px;color:#9ca3af">书途同归 Markway 自动发送</td></tr>
</table></td></tr></table></body></html>"""
def _mail_section(title, rows, compact=False):
    if not rows: return ''
    m = '2px 0' if compact else '5px 0'; lh = '1.4' if compact else '1.55'
    lis = ''.join(f'<li style="margin:{m};line-height:{lh};word-break:break-all;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{r}</li>' if compact else f'<li style="margin:{m};line-height:{lh};word-break:break-all">{r}</li>' for r in rows)
    return f'<div style="margin-top:18px"><div style="font-size:14px;font-weight:700;margin-bottom:6px">{html.escape(title)}</div><ul style="margin:0;padding-left:18px;font-size:13.5px;color:#374151">{lis}</ul></div>'
def _send_mail_once(d, subject, body, attach, html_body):
    msg = EmailMessage()
    msg['Subject'] = subject; msg['From'] = d['user']; msg['To'] = d['to']
    msg['Date'] = format_datetime(now_sh()); msg['Message-ID'] = make_msgid(domain='markway.local')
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

def backup_scope():
    return 'xbel' if str(load_nas().get('backup_scope') or '').lower() == 'xbel' else 'full'

def build_backup_package(raw=None, scope=None):
    """整包备份：书签 xbel + meta.json（备注/星标/评分等）+ software.json。
    不含单独隔离保存的数据、密码/令牌等密钥配置，也不含正文存档缓存。"""
    if raw is None:
        raw, _h, _children, _highest = read_state()
    scope = scope or backup_scope()
    if scope == 'xbel':
        return raw, {'format':'xbel','scope':'xbel','includes':['bookmarks.xbel（仅书签与文件夹）'],'excludes':['meta.json 备注/星标/评分','software.json 软件数据','单独隔离保存的数据','密钥配置']}
    meta = load_meta()
    meta = {k: v for k, v in meta.items() if k != 'archive_texts'}
    files = {'bookmarks.xbel': raw,
             'meta.json': json.dumps(meta, ensure_ascii=False, indent=2).encode()}
    software_file = os.environ.get('BM_SOFTWARE_FILE', os.path.join(os.path.dirname(DATA_FILE), 'software.json'))
    software_included = False
    try:
        with open(software_file, 'rb') as f: files['software.json'] = f.read()
        software_included = True
    except OSError:
        pass
    manifest = {'format': 'markway-backup', 'version': 1,
                'created_at': now_sh().isoformat(timespec='seconds'),
                'includes': ['bookmarks.xbel（书签与文件夹）', 'meta.json（备注/星标/评分/打开记录/文件夹样式等）'] +
                            (['software.json（软件收藏数据）'] if software_included else []),
                'excludes': ['单独隔离保存的数据', '登录密码与令牌等密钥配置', '正文存档缓存 archive_texts'],
                'sha256': {name: hashlib.sha256(blob).hexdigest() for name, blob in files.items()}}
    files['manifest.json'] = json.dumps(manifest, ensure_ascii=False, indent=2).encode()
    files['README.txt'] = ('Markway 内置整包备份\n\n'
        '包含：bookmarks.xbel（书签与文件夹）、meta.json（备注/星标/评分等）'
        + ('、software.json（软件收藏数据）' if software_included else '（本次无 software.json）') + '。\n'
        '不含：单独隔离保存的数据、登录密码、令牌等密钥配置、正文存档缓存。\n\n'
        '恢复：先停 Markway 容器，备份当前数据目录；解压本包，把 bookmarks.xbel、meta.json'
        + ('、software.json' if software_included else '') +
        ' 放回数据目录（覆盖同名文件），再启动容器。可用 manifest.json 里的 sha256 核对文件完整性。\n').encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, blob in files.items(): z.writestr(name, blob)
    return buf.getvalue(), manifest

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
    _pkg, _manifest = build_backup_package(raw)
    _pkg_hash = hashlib.sha256(_pkg).hexdigest()
    changed = st.get('hash') != _pkg_hash
    lines = [f"书签周汇报（周六到周五周期）{today.isoformat()}", '',
             f"总数 {len(urls)} 条；本周新增 {len(added)} 条，删除 {len(deleted)} 条。",
             f"先收着未分类 {inbox} 条。", '']
    if added: lines += ['新增：'] + [f"- {b['title']} {b['url']}" for b in added[:30]] + ['']
    if deleted: lines += ['删除：'] + [f"- {u}" for u in deleted[:30]] + ['']
    if clicks: lines += ['本周点击较多：'] + [f"- {t}（{n} 次）" for n, t in clicks[:5]] + ['']
    _smtp = load_smtp(); _dest = backup_destination()
    backup_on = bool(_smtp['backup_enabled']) if 'backup_enabled' in _smtp else _dest == 'email'
    if backup_on and changed:
        lines.append('附件为 Markway 整包备份 zip（含 bookmarks.xbel、meta.json 备注/星标/评分、software.json 软件数据；不含单独隔离保存的数据与密钥配置），恢复说明在包内 README.txt。' if _manifest.get('scope') != 'xbel' else '附件为仅书签备份 bookmarks.xbel（不含备注/星标/评分、软件数据、单独隔离保存的数据与密钥配置）。')
        attach = (f"bookmarks-{today.isoformat()}.xbel" if _manifest.get('scope') == 'xbel' else f"markway-backup-{today.isoformat()}.zip", _pkg)
    elif backup_on:
        lines.append('本周无变化，未附备份文件，沿用上周那份。')
        attach = None
    else:
        lines.append('本邮件只汇报、不附备份文件（邮箱备份未勾选）。')
        attach = None
    e = html.escape
    cards = ''.join(
        f'<td width="25%" style="padding:4px"><div style="background:#f3f6fb;border:1px solid #e3eaf4;border-radius:10px;padding:12px 6px;text-align:center">'
        f'<div style="font-size:22px;font-weight:700;color:#1d4ed8">{v}</div><div style="font-size:12px;color:#6b7280;margin-top:2px">{k}</div></div></td>'
        for k, v in [('书签总数', len(urls)), ('本周新增', len(added)), ('本周删除', len(deleted)), ('先收着未分类', inbox)])
    inner = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cards}</tr></table>'
    inner += _mail_section('新增', [f'{e(b["title"])}<br><span style="color:#6b7280;font-size:12px">{e(b["url"])}</span>' for b in added[:30]])
    inner += _mail_section('删除', [e(u) for u in deleted[:30]])
    inner += _mail_section('本周点击较多（前 5）', [f'{e(t)} <span style="color:#6b7280">（{n} 次）</span>' for n, t in clicks[:5]], compact=True)
    note = (('附件为仅书签备份 bookmarks.xbel（不含备注/星标/评分、软件数据、单独隔离保存的数据与密钥配置）。' if _manifest.get('scope') == 'xbel' else '附件为 Markway 整包备份 zip（含书签、备注/星标/评分、软件数据；不含单独隔离保存的数据与密钥配置），恢复说明在包内 README.txt。') if attach else
            '本周无变化，未附备份文件，沿用上周那份。' if backup_on else
            '本邮件只汇报、不附备份文件（邮箱备份未勾选）。')
    inner += f'<div style="margin-top:18px;background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:11px 14px;font-size:13px;color:#92400e">📎 {e(note)}</div>'
    html_body = _mail_html('书签周汇报', f'周六到周五周期 · {today.isoformat()}', inner)
    send_mail(f"书签{'备份' if backup_on else '周汇报'} {today.isoformat()}", '\n'.join(lines), attach, html_body)
    st.update({'hash': _pkg_hash, 'urls': urls, 'last_weekly': today.isoformat(), 'last_weekly_at': now_sh().isoformat(timespec='seconds'), 'count': len(urls)})
    save_weekly(st)
    return {'added': len(added), 'deleted': len(deleted), 'changed': changed, 'total': len(urls), 'backup_attached': bool(attach)}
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
# ---------- NAS WebDAV 书签备份（与邮箱附件 / 不备份三选一） ----------
class NasBackupError(Exception):
    pass

def load_nas():
    try:
        with open(NAS_BACKUP_FILE, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def save_nas(d):
    parent = os.path.dirname(os.path.abspath(NAS_BACKUP_FILE))
    os.makedirs(parent, exist_ok=True)
    tmp = NAS_BACKUP_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
    os.chmod(tmp, 0o600); os.replace(tmp, NAS_BACKUP_FILE)
    try: os.chmod(NAS_BACKUP_FILE, 0o600)
    except OSError: pass

def backup_destination():
    dest = str(load_nas().get('destination') or '').strip().lower()
    if dest in ('email', 'nas', 'none'):
        return dest
    # 兼容老用户：没存过去向时沿用旧开关；旧版关掉附件的人不自动切到 NAS。
    return 'email' if load_smtp().get('backup_enabled', True) else 'none'

def _nas_retention(v):
    try: n = int(v)
    except Exception: raise NasBackupError('保留份数请填 1–52 的整数')
    if not 1 <= n <= 52: raise NasBackupError('保留份数请填 1–52 的整数')
    return n

def validate_nas_url(raw):
    url = str(raw or '').strip()
    if not url:
        raise NasBackupError('请填 NAS WebDAV 地址')
    if any(ord(c) <= 32 for c in url):
        raise NasBackupError('NAS WebDAV 地址里不能有空格')
    try:
        u = urlparse(url)
        _ = u.port
    except Exception:
        raise NasBackupError('NAS WebDAV 地址格式不对')
    if u.scheme not in ('http', 'https') or not u.hostname:
        raise NasBackupError('NAS WebDAV 地址只支持 http:// 或 https:// 开头')
    if u.username or u.password:
        raise NasBackupError('地址里不要嵌账号密码，账号密码填下面单独的字段')
    if u.query or u.fragment:
        raise NasBackupError('NAS WebDAV 地址不要带 ? 参数或 # 片段')
    path = u.path or '/'
    if not path.endswith('/'): path += '/'
    return f'{u.scheme}://{u.netloc}{path}'

def nas_public():
    d = load_nas()
    return {
        'destination': backup_destination(),
        'enabled': bool(d['enabled']) if 'enabled' in d else backup_destination() == 'nas',
        'url': d.get('url', ''), 'user': d.get('user', ''),
        'retention': d.get('retention', 12) if isinstance(d.get('retention', 12), int) else 12,
        'has_password': bool(d.get('password')),
        'configured': bool(d.get('url') and d.get('user') and d.get('password')),
        'missing': [x for x, ok in [('NAS WebDAV 地址', d.get('url')), ('NAS 账号', d.get('user')), ('NAS 密码', d.get('password'))] if not ok],
        'usable': bool(d.get('url') and d.get('user') and d.get('password') and d.get('last_test_ok')),
        'last_test_at': d.get('last_test_at', ''), 'last_test_ok': d.get('last_test_ok'),
        'last_test_error': str(d.get('last_test_error', ''))[:200],
        'last_success_at': d.get('last_success_at', ''),
        'last_attempt_at': d.get('last_attempt_at', ''),
        'last_error': str(d.get('last_error', ''))[:200],
        'last_file': d.get('last_file', ''), 'backup_schedule': backup_schedule(), 'backup_scope': backup_scope(),
    }

def save_nas_config(p):
    d = load_nas(); _old_cfg = (d.get('url'), d.get('user'), d.get('password'))
    dest = str(p.get('destination') or backup_destination()).strip().lower()
    if dest not in ('email', 'nas', 'none'):
        raise NasBackupError('备份去向不对')
    d['destination'] = dest
    if 'enabled' in p:
        d['enabled'] = bool(p.get('enabled'))
    elif 'enabled' not in d:
        d['enabled'] = dest == 'nas'
    if 'url' in p:
        raw = str(p.get('url') or '').strip()
        d['url'] = validate_nas_url(raw) if raw else ''
    if 'user' in p:
        d['user'] = str(p.get('user') or '').strip()[:200]
    if 'retention' in p and p.get('retention') not in (None, ''):
        d['retention'] = _nas_retention(p.get('retention'))
    d.setdefault('retention', 12)
    if p.get('password'):
        d['password'] = str(p['password'])
    if dest == 'nas' or d.get('enabled'):
        missing = [x for x, ok in [('NAS WebDAV 地址', d.get('url')), ('NAS 账号', d.get('user')), ('NAS 密码', d.get('password'))] if not ok]
        if missing:
            raise NasBackupError('NAS 备份还不能启用，缺：' + '、'.join(missing) + '。填完整保存后，再点测试连接，测试通过才算可用')
        d['url'] = validate_nas_url(d['url'])
    if 'schedule_weekday' in p or 'schedule_time' in p:
        try: wd = int(p.get('schedule_weekday', d.get('schedule_weekday', 4)))
        except Exception: raise NasBackupError('备份星期不对')
        tm = str(p.get('schedule_time') or d.get('schedule_time') or '20:00')
        if not 0 <= wd <= 6 or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', tm):
            raise NasBackupError('备份时间不对，请选星期和 HH:MM 时间')
        d['schedule_weekday'] = wd; d['schedule_time'] = tm
    if 'backup_scope' in p:
        scope = str(p.get('backup_scope') or 'full').lower()
        if scope not in ('full','xbel'): raise NasBackupError('备份范围不对')
        d['backup_scope'] = scope
    _full_save = any(k in p for k in ('url','user','password','enabled'))
    if _full_save and (d.get('enabled') or d.get('url') or d.get('user') or d.get('password')):
        missing=[x for x,ok in [('NAS WebDAV 地址',d.get('url')),('NAS 账号',d.get('user')),('NAS 密码',d.get('password'))] if not ok]
        if missing: raise NasBackupError('NAS 配置还不能保存，缺：'+'、'.join(missing))
        cfg=dict(d); cfg['url']=validate_nas_url(cfg['url']); cfg['retention']=_nas_retention(cfg.get('retention',12))
        try: _test_nas_cfg(cfg)
        except NasBackupError as e: raise NasBackupError('NAS 配置测试失败，未保存：'+str(e))
        d['url']=cfg['url']; d['last_test_at']=now_sh().isoformat(timespec='seconds'); d['last_test_ok']=True; d['last_test_error']=''
    elif (d.get('url'), d.get('user'), d.get('password')) != _old_cfg:
        d['last_test_at']=''; d['last_test_ok']=None; d['last_test_error']=''
    save_nas(d)
    return nas_public()

def _record_nas(**kw):
    d = load_nas(); d.update(kw); save_nas(d); return d

def _nas_http_error(code, action):
    hints = {
        401: '账号或密码不对', 403: '没有写权限，请确认备份账号对该目录有读写删权限',
        404: '目录不存在，请先在 NAS 上建好备份目录', 405: 'NAS 不支持这个 WebDAV 操作',
        409: '目录不存在或上级目录缺失', 413: '文件太大，NAS 拒绝接收',
        507: 'NAS 空间不足',
    }
    return NasBackupError(f'{action}失败（HTTP {code}）：{hints.get(code, "NAS 返回错误，请检查 WebDAV 地址与权限")}')

class _NasRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlparse(req.full_url), urlparse(newurl)
        if new.scheme not in ('http', 'https'):
            return None
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None and (old.netloc != new.netloc or (old.scheme == 'https' and new.scheme == 'http')):
            # 跨域或降级重定向绝不带认证头，避免把 NAS 密码送去别处。
            for store in (new_req.headers, new_req.unredirected_hdrs):
                for k in list(store):
                    if k.lower() == 'authorization': del store[k]
        return new_req

def _nas_request(cfg, method, url, data=None, headers=None, timeout=30):
    token = base64.b64encode(f"{cfg.get('user','')}:{cfg.get('password','')}".encode()).decode()
    hdrs = {'Authorization': 'Basic ' + token, 'User-Agent': 'Markway-NAS-Backup'}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    opener = urllib.request.build_opener(
        _NasRedirectHandler(),
        urllib.request.HTTPSHandler(context=_ssl.create_default_context()))
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.headers, r.read(2 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        try: e.read(4096)
        except Exception: pass
        return e.code, e.headers, b''
    except urllib.error.URLError as e:
        reason = str(getattr(e, 'reason', e))
        if 'CERTIFICATE' in reason.upper() or 'SSL' in reason.upper():
            raise NasBackupError('连接 NAS 失败：HTTPS 证书校验不通过，请检查 NAS 证书或改用内网地址')
        raise NasBackupError('连接 NAS 失败：地址连不上，请确认 NAS 开机、WebDAV 已开启且服务器能访问到它')
    except (TimeoutError, OSError):
        raise NasBackupError('连接 NAS 超时，请确认 NAS 开机且网络能通')

def _nas_join(base, name):
    return base.rstrip('/') + '/' + quote(name, safe='')

def _nas_propfind(cfg, depth=1):
    body = b'<?xml version="1.0"?><propfind xmlns="DAV:"><prop><resourcetype/></prop></propfind>'
    code, _h, data = _nas_request(cfg, 'PROPFIND', cfg['url'], data=body,
        headers={'Depth': str(depth), 'Content-Type': 'application/xml; charset=utf-8'})
    if code not in (200, 207):
        raise _nas_http_error(code, '读取 NAS 目录')
    hrefs = []
    try:
        root = ET.fromstring(data)
        for el in root.iter():
            if el.tag.rsplit('}', 1)[-1] == 'href' and el.text:
                hrefs.append(el.text.strip())
    except Exception:
        pass
    return hrefs

def _nas_head_size(cfg, url, action):
    code, headers, _ = _nas_request(cfg, 'HEAD', url)
    if code not in (200, 204):
        raise _nas_http_error(code, action)
    try: return int(headers.get('Content-Length'))
    except Exception: return None

def _nas_put(cfg, url, blob, action):
    code, _h, _ = _nas_request(cfg, 'PUT', url, data=blob,
        headers={'Content-Type': 'application/octet-stream', 'Content-Length': str(len(blob))})
    if code not in (200, 201, 204):
        raise _nas_http_error(code, action)
    size = _nas_head_size(cfg, url, action + '后核对大小')
    if size is not None and size != len(blob):
        raise NasBackupError(f'{action}后大小对不上（本地 {len(blob)} 字节，NAS 上 {size} 字节），备份不可靠')

def _nas_delete(cfg, url, action='删除 NAS 文件'):
    code, _h, _ = _nas_request(cfg, 'DELETE', url)
    if code not in (200, 202, 204, 404):
        raise _nas_http_error(code, action)

def _nas_cfg_or_raise():
    d = load_nas()
    missing = [x for x, ok in [('NAS WebDAV 地址', d.get('url')), ('NAS 账号', d.get('user')), ('NAS 密码', d.get('password'))] if not ok]
    if missing:
        raise NasBackupError('NAS 备份还不能启用，缺：' + '、'.join(missing))
    d = dict(d); d['url'] = validate_nas_url(d['url'])
    d['retention'] = _nas_retention(d.get('retention', 12))
    return d

def _test_nas_cfg(cfg):
    _nas_propfind(cfg, depth=0)
    name=f".markway-test-{secrets.token_hex(6)}.txt"; blob=b'markway nas backup test\n'; url=_nas_join(cfg['url'],name)
    try: _nas_put(cfg,url,blob,'写入测试文件')
    finally:
        try: _nas_delete(cfg,url,'删除测试文件')
        except Exception: pass
def test_nas_backup():
    try:
        cfg = _nas_cfg_or_raise()
        _nas_propfind(cfg, depth=0)
        name = f".markway-test-{secrets.token_hex(6)}.txt"
        blob = b'markway nas backup test\n'
        url = _nas_join(cfg['url'], name)
        try:
            _nas_put(cfg, url, blob, '写入测试文件')
        finally:
            try: _nas_delete(cfg, url, '删除测试文件')
            except Exception: pass
    except NasBackupError as e:
        _record_nas(last_test_at=now_sh().isoformat(timespec='seconds'),
                    last_test_ok=False, last_test_error=str(e)[:200])
        raise
    _record_nas(last_test_at=now_sh().isoformat(timespec='seconds'),
                last_test_ok=True, last_test_error='')
    return {'ok': True, **nas_public()}

def _nas_cleanup(cfg):
    names = []
    for href in _nas_propfind(cfg, depth=1):
        base = unquote(urlparse(href).path.rstrip('/').rsplit('/', 1)[-1])
        if re.fullmatch(r'(bookmarks-\d{8}-\d{6}\.xbel|markway-backup-\d{8}-\d{6}\.zip)', base):
            names.append(base)
    names = sorted(set(names), reverse=True)
    removed = []
    for old in names[cfg['retention']:]:
        _nas_delete(cfg, _nas_join(cfg['url'], old), '清理旧备份')
        _nas_delete(cfg, _nas_join(cfg['url'], old + '.sha256'), '清理旧校验文件')
        removed.append(old)
    return removed

def run_nas_backup():
    with NAS_LOCK:
        started = now_sh()
        try:
            cfg = _nas_cfg_or_raise()
            raw, _manifest = build_backup_package()
            stamp = started.strftime('%Y%m%d-%H%M%S')
            name = f"bookmarks-{stamp}.xbel" if _manifest.get('scope') == 'xbel' else f'markway-backup-{stamp}.zip'
            # 同一秒重复点立即备份时等到下一秒，避免覆盖同名文件。
            code, _hd, _ = _nas_request(cfg, 'HEAD', _nas_join(cfg['url'], name))
            if code == 200:
                time.sleep(1.1)
                stamp = now_sh().strftime('%Y%m%d-%H%M%S')
                name = f"bookmarks-{stamp}.xbel" if _manifest.get('scope') == 'xbel' else f'markway-backup-{stamp}.zip'
            digest = hashlib.sha256(raw).hexdigest()
            _nas_put(cfg, _nas_join(cfg['url'], name), raw, '上传整包备份')
            sha_blob = f'{digest}  {name}\n'.encode()
            _nas_put(cfg, _nas_join(cfg['url'], name + '.sha256'), sha_blob, '上传校验文件')
            cleanup_error = ''
            removed = []
            try:
                removed = _nas_cleanup(cfg)
            except Exception as e:
                cleanup_error = str(e)[:200]
            _record_nas(last_attempt_at=started.isoformat(timespec='seconds'),
                        last_success_at=now_sh().isoformat(timespec='seconds'),
                        last_error=cleanup_error, last_file=name, last_sha256=digest,
                        next_retry_at='')
            return {'ok': True, 'file': name, 'sha256': digest, 'removed': removed,
                    'cleanup_error': cleanup_error, **nas_public()}
        except NasBackupError as e:
            retry = (now_sh() + _dt.timedelta(hours=3)).isoformat(timespec='seconds')
            _record_nas(last_attempt_at=started.isoformat(timespec='seconds'),
                        last_error=str(e)[:200], next_retry_at=retry)
            raise
        except Exception:
            msg = 'NAS 备份失败：读取书签或上传时出错，请看设置页状态后重试'
            retry = (now_sh() + _dt.timedelta(hours=3)).isoformat(timespec='seconds')
            _record_nas(last_attempt_at=started.isoformat(timespec='seconds'),
                        last_error=msg, next_retry_at=retry)
            raise NasBackupError(msg)

def _nas_due(now):
    _d = load_nas()
    _enabled = bool(_d['enabled']) if 'enabled' in _d else backup_destination() == 'nas'
    if not _enabled or not (_d.get('url') and _d.get('user') and _d.get('password') and _d.get('last_test_ok')):
        return False
    friday = _last_schedule_dt(now)
    d = load_nas()
    last_ok = str(d.get('last_success_at') or '')
    if last_ok:
        try:
            if _dt.datetime.fromisoformat(last_ok) >= friday:
                return False
        except Exception:
            pass
    retry = str(d.get('next_retry_at') or '')
    if retry:
        try:
            if now < _dt.datetime.fromisoformat(retry):
                return False
        except Exception:
            pass
    return True

def _nas_scheduled():
    if not _nas_due(now_sh()):
        return
    try:
        run_nas_backup()
    except Exception as e:
        print(f'[nas-backup] 定时备份失败 err={e}', file=sys.stderr, flush=True)
        # 配了邮箱就报警，一天最多一封，避免 NAS 关机时刷屏。
        d = load_nas(); today = now_sh().date().isoformat()
        if d.get('last_alert_date') != today:
            try:
                send_mail('⚠️ NAS 书签备份失败',
                          f'本次 Markway 内置 NAS 书签备份没成功：{e}\n\n请检查 NAS 是否开机、WebDAV 与账号权限；系统稍后会自动重试，设置页「备份与通知」也能看状态并手动立即备份。')
                _record_nas(last_alert_date=today)
            except Exception:
                pass


def mail_scheduler():
    while True:
        try:
            _nas_scheduled()
        except Exception as e:
            print(f'[nas-backup] 调度失败 err={type(e).__name__}: {e}', file=sys.stderr, flush=True)
        try:
            d = load_smtp()
            if d.get('enabled', True) and d.get('host'):
                now = now_sh()
                st = load_weekly()
                _due = _last_schedule_dt(now)
                if st.get('last_weekly') != _due.date().isoformat() and str(st.get('last_weekly') or '') < _due.date().isoformat():
                    send_weekly()
                anomaly_check()
        except Exception as e:
            print(f'[mail] 调度失败 err={type(e).__name__}: {e}', file=sys.stderr, flush=True)
        time.sleep(1800)

__all__ = ['TZ_SH', 'now_sh', 'SMTP_FILE', 'WEEKLY_FILE', 'load_smtp', 'save_smtp','save_smtp_config','test_smtp_config', 'smtp_public', 'record_smtp_test', '_mail_html', '_mail_section', '_send_mail_once', 'send_mail', '_record_mail_error', '_all_bms', 'load_weekly', 'save_weekly', 'send_weekly', '_dup_groups', 'anomaly_check', 'mail_scheduler', 'NAS_BACKUP_FILE', 'NasBackupError', 'load_nas', 'save_nas', 'backup_destination', 'backup_schedule', 'backup_scope', 'validate_nas_url', 'nas_public', 'save_nas_config', 'test_nas_backup', 'run_nas_backup', 'build_backup_package']
