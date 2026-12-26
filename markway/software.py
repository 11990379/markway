import json, os, re, secrets, threading, time
import urllib.request, urllib.error
from urllib.parse import urlparse
from .config import *

# ---------- 软件收藏（个人实例独立页，数据与书签分开存 software.json） ----------
# 目的：需要时快速找到、快速安装；不增加人工维护靠自动化，
# 自动化不对时人工可改，人工改过的字段记 manual_fields，自动刷新不再覆盖。
SOFTWARE_FILE = os.environ.get('BM_SOFTWARE_FILE',
    os.path.join(os.path.dirname(DATA_FILE), 'software.json'))
SOFTWARE_NAS_DIR = os.environ.get('BM_SOFTWARE_NAS_DIR', '')
# NAS 软件包认领（WebDAV）：地址走环境变量，账号密码读挂载的配置文件（600，不进环境变量）
SOFTWARE_NAS_WEBDAV = os.environ.get('BM_SOFTWARE_NAS_WEBDAV', '')
NAS_CONF_FILE = os.environ.get('BM_NAS_CONF_FILE', '')

def _nas_webdav_dirs():
    """列 NAS 8-Serverbackup/software 子目录名；未配置/失败返回 None。"""
    if not SOFTWARE_NAS_WEBDAV or not NAS_CONF_FILE or not os.path.isfile(NAS_CONF_FILE):
        return None
    conf = {}
    for ln in open(NAS_CONF_FILE, encoding='utf-8-sig'):
        ln = ln.strip().strip('\r')
        if ln and not ln.startswith('#') and '=' in ln:
            k, v = ln.split('=', 1); conf[k.strip()] = v.strip().strip('\r').strip('"\'')
    import base64
    if conf.get('NAS_PASS_B64'):
        try:
            conf['NAS_PASS'] = base64.b64decode(conf['NAS_PASS_B64']).decode()
        except Exception:
            return None
    if not conf.get('NAS_USER') or not conf.get('NAS_PASS'):
        return None
    from urllib.parse import quote, unquote
    auth = 'Basic ' + base64.b64encode(
        f"{conf['NAS_USER']}:{conf['NAS_PASS']}".encode()).decode()
    def propfind(path):
        req = urllib.request.Request(SOFTWARE_NAS_WEBDAV.rstrip('/') + quote(path),
                                     method='PROPFIND')
        req.add_header('Authorization', auth); req.add_header('Depth', '1')
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception:
            return None
    for cand in ('/团队文件-8-Serverbackup/software', '/8-Serverbackup/software',
                 '/团队文件/8-Serverbackup/software'):
        body = propfind(cand)
        if body:
            names = [unquote(h.rstrip('/').rsplit('/', 1)[-1])
                     for h in re.findall(r'<[^:>]*:?href>([^<]+)</[^:>]*:?href>', body)]
            return [n for n in names if n and n != 'software']
    return None
PLATFORMS = ['win', 'android', 'ios', 'linux', 'mac', 'web', 'ext', 'docker']
CATEGORIES = ['系统工具', '办公学习', '效率启动', '网络通信', '影音图片',
              'AI工具', '手机App', '浏览器扩展', '未分类']
EDITABLE = ['name', 'category', 'summary', 'tags', 'open_source', 'size',
            'size_date', 'platforms', 'price', 'source', 'status', 'star',
            'rating', 'nas', 'url', 'note', 'eval', 'eval_date']

def _seed():
    d = '2026-12-19'
    rows = [
        ('Everything','系统工具','文件名秒搜，界面丑',['搜索','轻量','装机必备'],0,'约 2MB',{'win':'1.4.1'},'免费','官网','using',1,'已关联 NAS/软件/Everything','https://www.voidtools.com/'),
        ('Listary','效率启动','搜索启动跳转，好用',['启动器','搜索'],0,'约 8MB',{'win':'6.x'},'免费/Pro ¥98','官网','try',1,'未存包','https://www.listary.com/'),
        ('PixPin','影音图片','截图长图 OCR 贴图',['截图','OCR'],0,'约 30MB',{'win':'1.x'},'免费/付费','官网','try',0,'未存包',''),
        ('7-Zip','系统工具','压缩解压，格式全',['压缩','开源','轻量'],1,'约 1.5MB',{'win':'24.x','linux':'24.x'},'免费','开源','try',0,'已关联 NAS/软件/7-Zip','https://www.7-zip.org/'),
        ('Snipaste','影音图片','截图贴图，标注顺手',['截图','贴图'],0,'约 20MB',{'win':'2.x','mac':'2.x'},'免费/付费','官网','try',0,'未存包','https://www.snipaste.com/'),
        ('PotPlayer','影音图片','本地视频，解码强',['播放器'],0,'约 35MB',{'win':'1.7'},'免费','官网','try',0,'未存包',''),
        ('Geek Uninstaller','系统工具','卸载清残留，便携',['卸载','便携','轻量'],0,'约 7MB',{'win':'1.5'},'免费/付费','官网','try',0,'未存包','https://geekuninstaller.com/'),
        ('LocalSend','网络通信','局域网互传，全平台',['传文件','开源'],1,'约 15MB',{'win':'1.17','android':'1.17','ios':'1.17','linux':'1.17','mac':'1.17'},'免费','开源','try',1,'未存包','https://github.com/localsend/localsend'),
        ('Bitwarden / Vaultwarden','系统工具','密码管理，可自建',['密码','安全','开源','自建'],1,'镜像约 306MB',{'win':'2026.11','android':'2026.11','ios':'2026.11','linux':'1.37.5','mac':'2026.11','web':'mm 站','ext':'浏览器','docker':'1.37.5'},'免费','开源','using',1,'服务器 ~/vaultwarden','https://github.com/dani-garcia/vaultwarden'),
        ('阅读 Legado','手机App','自定义书源阅读',['阅读','开源'],1,'约 25MB',{'android':'3.x'},'免费','开源','try',0,'未存包','https://github.com/gedoor/legado'),
        ('Via 浏览器','手机App','轻量浏览器，小而快',['浏览器','轻量'],0,'约 5MB',{'android':'4.x'},'免费','官网','try',0,'未存包',''),
        ('Infuse','手机App','NAS 视频海报墙',['播放器','NAS'],0,'约 80MB',{'ios':'8.x','mac':'8.x'},'订阅/买断','论坛分享','try',0,'未存包',''),
        ('VS Code','办公学习','代码编辑，插件多',['编辑器','开发','开源'],1,'约 100MB',{'win':'1.x','linux':'1.x','mac':'1.x','web':'网页版'},'免费','开源','try',0,'未存包','https://code.visualstudio.com/'),
        ('旧版播放器（示例）','影音图片','已被替代，留包',['播放器','特定版本'],0,'约 20MB',{'win':'旧版'},'免费','论坛分享','out',0,'已关联 NAS/软件/旧版',''),
    ]
    return [{'id': secrets.token_hex(6), 'name': n, 'category': c, 'summary': s,
             'tags': tags, 'open_source': bool(o), 'size': size, 'size_date': d,
             'platforms': plat, 'price': price, 'source': src, 'status': st,
             'star': bool(star), 'rating': 0, 'nas': nas, 'url': url, 'note': '',
             'manual_fields': [], 'created': int(time.time())}
            for (n, c, s, tags, o, size, plat, price, src, st, star, nas, url) in rows]

def load_software():
    try:
        with open(SOFTWARE_FILE, encoding='utf-8') as f:
            d = json.load(f)
        items = d.get('items', []) if isinstance(d, dict) else d
        if isinstance(items, list):
            return items
    except Exception:
        pass
    items = _seed()
    save_software(items)
    return items

def save_software(items):
    os.makedirs(os.path.dirname(SOFTWARE_FILE) or '.', exist_ok=True)
    tmp = SOFTWARE_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'items': items, 'updated': int(time.time())}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SOFTWARE_FILE)

_TAG_RULES = [('截图', '截图'), ('ocr', 'OCR'), ('搜索', '搜索'), ('启动', '启动器'),
              ('压缩', '压缩'), ('卸载', '卸载'), ('播放', '播放器'), ('阅读', '阅读'),
              ('浏览器', '浏览器'), ('密码', '密码'), ('传文件', '传文件'),
              ('编辑', '编辑器'), ('轻量', '轻量'), ('开源', '开源'), ('自建', '自建'),
              ('nas', 'NAS'), ('ai', 'AI'), ('下载', '下载'), ('笔记', '笔记')]

def auto_tags(name, summary, open_source):
    text = f'{name} {summary}'.lower()
    tags = []
    for kw, tag in _TAG_RULES:
        if kw in text and tag not in tags:
            tags.append(tag)
    if open_source and '开源' not in tags:
        tags.append('开源')
    return tags[:6]

def _http_json(url, wait=6):
    req = urllib.request.Request(url, headers={'User-Agent': 'Markway/1.0',
                                               'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=wait) as r:
        return json.loads(r.read(2_000_000).decode('utf-8', 'replace'))

def _plat_from_asset(name):
    n = name.lower()
    if n.endswith('.apk'): return 'android'
    if n.endswith(('.ipa',)): return 'ios'
    if n.endswith(('.exe', '.msi')) or 'windows' in n or 'win64' in n or 'win32' in n: return 'win'
    if n.endswith(('.dmg', '.pkg')) or 'macos' in n or 'darwin' in n: return 'mac'
    if n.endswith(('.appimage', '.deb', '.rpm', '.tar.gz', '.tgz')) or 'linux' in n: return 'linux'
    return ''

def _fmt_size(n):
    if not n: return ''
    if n >= 1024 ** 3: return f'{n / 1024 ** 3:.1f}GB'
    if n >= 1024 ** 2: return f'{n / 1024 ** 2:.0f}MB'
    return f'{max(1, round(n / 1024))}KB'

def _fmt_stars(n):
    try: n=int(n)
    except Exception: return ''
    if n>=10000: return f'{n/10000:.1f}万'.replace('.0万','万')
    if n>=1000: return f'{n/1000:.1f}k'.replace('.0k','k')
    return str(n)

def _appstore_eval(url):
    """App Store 链接（搜索或 /id 详情）抓评分，抓不到返回空不编。"""
    from urllib.parse import parse_qs, quote
    u=urlparse(url or '')
    if 'apps.apple.com' not in (u.hostname or ''):
        return ''
    country=(u.path.strip('/').split('/') or ['cn'])[0] or 'cn'
    m=re.search(r'/id(\d+)', u.path)
    try:
        if m:
            api=f'https://itunes.apple.com/lookup?id={m.group(1)}&country={country}'
        else:
            term=(parse_qs(u.query).get('term') or [''])[0]
            if not term: return ''
            api=f'https://itunes.apple.com/search?term={quote(term)}&entity=software&country={country}&limit=5'
        d=_http_json(api)
        for r in d.get('results') or []:
            rating=r.get('averageUserRating'); cnt=r.get('userRatingCount')
            if rating:
                return f'App Store ★{float(rating):.1f}' + (f'（{_fmt_stars(cnt)}评）' if cnt else '')
    except Exception:
        pass
    return ''

def auto_fetch(url):
    """自动抓：GitHub 抓名称/开源/最新版平台与包大小；普通链接抓标题。抓不到不猜。"""
    out = {}
    m = re.match(r'https?://github\.com/([^/]+)/([^/#?]+)', url or '')
    if m:
        owner, repo = m.group(1), re.sub(r'\.git$', '', m.group(2))
        out.update(source='开源', open_source=True, name=repo)
        try:
            info = _http_json(f'https://api.github.com/repos/{owner}/{repo}')
            out['name'] = info.get('name') or repo
            if info.get('description'):
                out['summary'] = str(info['description'])[:60]
            out['open_source'] = bool(info.get('license'))
            if info.get('stargazers_count') is not None:
                out['eval'] = 'GitHub ★' + _fmt_stars(info['stargazers_count'])
                out['eval_date'] = time.strftime('%Y-%m-%d')
        except Exception:
            pass
        try:
            rel = _http_json(f'https://api.github.com/repos/{owner}/{repo}/releases/latest')
            ver = str(rel.get('tag_name') or '').lstrip('v')[:30]
            plats, sizes = {}, []
            for a in rel.get('assets') or []:
                p = _plat_from_asset(str(a.get('name') or ''))
                if p and ver:
                    plats[p] = ver
                if a.get('size'):
                    sizes.append(a['size'])
            if plats:
                out['platforms'] = plats
            if sizes:
                out['size'] = _fmt_size(sorted(sizes)[len(sizes) // 2])
                out['size_date'] = time.strftime('%Y-%m-%d')
        except Exception:
            pass
        return out
    out['source'] = '官网'
    ev = _appstore_eval(url)
    if ev:
        out['eval'] = ev
        out['eval_date'] = time.strftime('%Y-%m-%d')
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 Markway/1.0'})
        with urllib.request.urlopen(req, timeout=6) as r:
            raw = r.read(300_000).decode('utf-8', 'replace')
        t = re.search(r'<title[^>]*>(.*?)</title>', raw, re.I | re.S)
        if t:
            title = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', t.group(1))).strip()
            out['name'] = re.split(r'\s*[-|·–—]\s*', title)[0][:60] or title[:60]
    except Exception:
        pass
    if not out.get('name'):
        out['name'] = (urlparse(url).hostname or '新软件')
    return out

def _clean_item(p, base=None):
    it = dict(base or {})
    for k in EDITABLE:
        if k in p:
            it[k] = p[k]
    it['name'] = str(it.get('name') or '未命名')[:80]
    it['category'] = it.get('category') if it.get('category') in CATEGORIES else '未分类'
    it['summary'] = str(it.get('summary') or '')[:80]
    tags = it.get('tags') or []
    if isinstance(tags, str):
        tags = [x.strip() for x in re.split(r'[,，、\s]+', tags) if x.strip()]
    it['tags'] = [str(x)[:20] for x in tags
                  if str(x) not in ('待试', '正在用', '已弃用')][:8]
    if base and '自动收录' in (base.get('tags') or []) \
            and '自动收录' not in it['tags']:
        it['tags'].append('自动收录')
    it['open_source'] = bool(it.get('open_source'))
    it['size'] = str(it.get('size') or '')[:40]
    it['size_date'] = str(it.get('size_date') or '')[:10]
    plats = it.get('platforms') or {}
    if isinstance(plats, str):
        plats = dict(x.split(':', 1) if ':' in x else (x, '')
                     for x in re.split(r'[,，\s]+', plats) if x)
    it['platforms'] = {k: str(v)[:30] for k, v in plats.items() if k in PLATFORMS}
    it['price'] = str(it.get('price') or '待确认')[:40]
    it['source'] = it.get('source') if it.get('source') in ('官网', '开源', '论坛分享') else '官网'
    it['status'] = it.get('status') if it.get('status') in ('using', 'try', 'out') else 'try'
    it['star'] = bool(it.get('star'))
    try:
        it['rating'] = max(0, min(5, int(it.get('rating') or 0)))
    except Exception:
        it['rating'] = 0
    it['nas'] = str(it.get('nas') or '未存包')[:120]
    it['url'] = str(it.get('url') or '')[:500]
    it['note'] = str(it.get('note') or '')[:200]
    it['eval'] = str(it.get('eval') or '')[:60]
    it['eval_date'] = str(it.get('eval_date') or '')[:10]
    return it


_NAS_SCAN_LOCK = threading.Lock()
def _rescan_nas(_locked=False):
    """扫 NAS software 子目录名自动关联存包；未配置/失败返回 None。
    先列目录（慢），再临保存前重读最新数据，避免覆盖并发编辑；人工字段不覆盖。"""
    names = None
    if SOFTWARE_NAS_DIR and os.path.isdir(SOFTWARE_NAS_DIR):
        names = [d for d in os.listdir(SOFTWARE_NAS_DIR)
                 if os.path.isdir(os.path.join(SOFTWARE_NAS_DIR, d))]
    if names is None:
        names = _nas_webdav_dirs()
    if names is None:
        return None
    dirs = {d.lower(): d for d in names}
    matched = 0
    # 自动扫时拿全局 LOCK 与编辑互斥；手动 action 已持 LOCK 时不重复拿
    _guard = _NAS_SCAN_LOCK if _locked else LOCK
    with _guard:
        items = load_software()
        for it in items:
            if 'nas' in (it.get('manual_fields') or []):
                continue
            key = re.sub(r'[^a-z0-9]', '', (it.get('name') or '').lower())
            hit = next((v for k, v in dirs.items()
                        if re.sub(r'[^a-z0-9]', '', k) == key), None)
            if hit:
                it['nas'] = f'已关联 NAS/8-Serverbackup/software/{hit}'
                matched += 1
        save_software(items)
    return matched

def _nas_scan_loop():
    # 低频操作不占界面：启动后先扫一次，之后每 6 小时扫一次（一天 4 次）
    time.sleep(60)
    while True:
        try:
            _rescan_nas()
        except Exception:
            pass
        time.sleep(6 * 3600)

if SOFTWARE_NAS_DIR or SOFTWARE_NAS_WEBDAV:
    threading.Thread(target=_nas_scan_loop, daemon=True).start()

def software_action(p):
    """返回 (code, obj)。人工 save 标记 manual_fields；refresh 只补非人工字段。"""
    action = str(p.get('action') or '')
    with LOCK:
        items = load_software()
        if action == 'add_url':
            url = str(p.get('url') or '').strip()
            if not re.match(r'^https?://', url):
                return 400, {'error': '请粘贴 http/https 链接'}
            if any((x.get('url') or '').rstrip('/') == url.rstrip('/') for x in items):
                return 200, {'ok': True, 'duplicate': True, 'items': items}
            auto = auto_fetch(url)
            summary = str(p.get('summary') or '').strip()[:80] or auto.get('summary', '')
            it = _clean_item({
                'name': auto.get('name'), 'category': '未分类', 'summary': summary or '待补总结',
                'tags': auto_tags(auto.get('name', ''), summary, auto.get('open_source')),
                'open_source': auto.get('open_source', False), 'size': auto.get('size', ''),
                'size_date': auto.get('size_date', ''), 'platforms': auto.get('platforms', {}),
                'price': '免费' if auto.get('open_source') else '待确认',
                'source': auto.get('source', '官网'), 'status': 'try', 'star': False,
                'rating': 0, 'nas': '未存包', 'url': url,
                'eval': auto.get('eval', ''), 'eval_date': auto.get('eval_date', '')})
            it.update(id=secrets.token_hex(6), manual_fields=[], created=int(time.time()))
            items.insert(0, it)
            save_software(items)
            return 200, {'ok': True, 'item': it, 'items': items}
        if action == 'save':
            data = p.get('item') or {}
            idx = next((i for i, x in enumerate(items) if x.get('id') == data.get('id')), None)
            if idx is None:
                it = _clean_item(data)
                it.update(id=secrets.token_hex(6), created=int(time.time()))
                it['manual_fields'] = [k for k in EDITABLE if k in data]
                items.insert(0, it)
            else:
                it = _clean_item(data, items[idx])
                manual = set(items[idx].get('manual_fields') or [])
                manual.update(k for k in EDITABLE if k in data)
                it['manual_fields'] = sorted(manual)
                it['id'] = items[idx]['id']
                it['created'] = items[idx].get('created')
                items[idx] = it
            save_software(items)
            return 200, {'ok': True, 'item': it, 'items': items}
        if action in ('delete', 'star', 'rate', 'refresh', 'add_tag', 'remove_tag', 'status'):
            idx = next((i for i, x in enumerate(items) if x.get('id') == p.get('id')), None)
            if idx is None:
                return 404, {'error': '没找到这个软件'}
            if action == 'delete':
                items.pop(idx)
            elif action == 'star':
                items[idx]['star'] = not items[idx].get('star')
            elif action == 'status':
                st = str(p.get('status') or '')
                if st not in ('using', 'try', 'out'):
                    return 400, {'error': '状态无效'}
                items[idx]['status'] = st
                mf = set(items[idx].get('manual_fields') or []); mf.add('status')
                items[idx]['manual_fields'] = sorted(mf)
            elif action == 'add_tag':
                tag = str(p.get('tag') or '').strip()[:20]
                if not tag or tag in ('自动收录', '待试', '正在用', '已弃用'):
                    return 400, {'error': '标签无效'}
                cur = items[idx].get('tags') or []
                if tag not in cur:
                    cur.append(tag)
                items[idx]['tags'] = cur
                mf = set(items[idx].get('manual_fields') or []); mf.add('tags')
                items[idx]['manual_fields'] = sorted(mf)
            elif action == 'remove_tag':
                tag = str(p.get('tag') or '').strip()[:20]
                if not tag or tag in ('自动收录', '待试', '正在用', '已弃用'):
                    return 400, {'error': '标签无效'}
                items[idx]['tags'] = [t for t in (items[idx].get('tags') or []) if t != tag]
                mf = set(items[idx].get('manual_fields') or []); mf.add('tags')
                items[idx]['manual_fields'] = sorted(mf)
            elif action == 'rate':
                items[idx]['rating'] = max(0, min(5, int(p.get('rating') or 0)))
                mf = set(items[idx].get('manual_fields') or []); mf.add('rating')
                items[idx]['manual_fields'] = sorted(mf)
            else:  # refresh：自动补齐，人工字段不覆盖
                url = items[idx].get('url') or ''
                if not url:
                    return 400, {'error': '没有链接，无法自动抓取'}
                auto = auto_fetch(url)
                manual = set(items[idx].get('manual_fields') or [])
                for k, v in auto.items():
                    if k in EDITABLE and k not in manual and v not in ('', None, {}):
                        items[idx][k] = v
                if 'tags' not in manual:
                    keep_auto = '自动收录' in (items[idx].get('tags') or [])
                    items[idx]['tags'] = auto_tags(items[idx].get('name', ''),
                        items[idx].get('summary', ''), items[idx].get('open_source'))
                    if keep_auto:
                        items[idx]['tags'].append('自动收录')
                items[idx] = _clean_item(items[idx], items[idx])
            save_software(items)
            return 200, {'ok': True, 'items': items}
        if action == 'rescan_nas':
            matched = _rescan_nas(_locked=True)
            return 200, {'ok': True, 'matched': matched or 0,
                         'configured': bool(SOFTWARE_NAS_DIR or SOFTWARE_NAS_WEBDAV),
                         'items': load_software()}
    return 400, {'error': '未知操作'}

__all__ = ['SOFTWARE_FILE', 'load_software', 'save_software', 'software_action',
           'auto_fetch', 'auto_tags', 'SOFTWARE_PAGE']

# 页面配色与主站同源：六套主题变量与 templates.py APP_PAGE 完全一致，
# 读同一 localStorage.bm_theme，切换主题同步；不自创配色。
SOFTWARE_PAGE = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="/icon.svg?v=teal2" type="image/svg+xml"><title>软件收藏 · Markway</title>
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
:root{--st-ok:#16a34a;--st-ok-bg:#dcfce7;--st-ok-fg:#166534;--st-unreach:#d97706;--st-unreach-bg:#fef3c7;--st-unreach-fg:#92400e}
[data-theme=dark],[data-theme=forest]{--st-ok:#4ade80;--st-ok-bg:#14532d;--st-ok-fg:#bbf7d0;--st-unreach:#fbbf24;--st-unreach-bg:#451a03;--st-unreach-fg:#fde68a}
html{font-size:15px}html[data-font=small]{font-size:13.5px}html[data-font=large]{font-size:17px}
*{box-sizing:border-box}html{background:var(--bg)}
body{font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;margin:0;background:var(--bg);color:var(--text)}
header{background:var(--card);border-bottom:1px solid var(--border);padding:8px 16px;display:flex;gap:16px;align-items:center;flex-wrap:wrap;position:sticky;top:0;z-index:20}
#apptitle{display:flex;align-items:center;gap:6px;color:var(--text);text-decoration:none;padding-right:28px}
#apptitle .brandicon{width:auto}
#apptitle .brandicon img{width:32px;height:32px;display:block;border-radius:24%}
.wm{display:inline-flex;flex-direction:column;line-height:1}
.wm-en{font-size:15.5px;font-weight:700;letter-spacing:.015em;color:var(--text);white-space:nowrap;position:relative}
.wm-ver{position:absolute;left:calc(100% + 3px);top:0;font-size:9px;font-weight:600;color:var(--faint);letter-spacing:0}
.wm-line{height:1.5px;background:var(--accent);opacity:.75;margin:2.5px 0 3px;border-radius:2px}
.wm-zh{display:flex;justify-content:space-between;font-size:10.5px;font-weight:600;color:var(--muted)}
[data-theme=dark] .wm-zh,[data-theme=forest] .wm-zh{color:#c3cede}nav{display:flex;gap:4px;flex-wrap:wrap}
nav a{padding:6px 14px;border-radius:99px;color:var(--muted);text-decoration:none;font-size:.93rem;transition:background .15s,color .15s}
nav a:hover{background:var(--hover)}nav a.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
main{max-width:1160px;margin:0 auto;padding:20px 20px 90px}
::selection{background:var(--accent-soft)}
.toolbar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;align-items:center}
.modeswitch{display:inline-flex;border:1px solid var(--border);border-radius:10px;overflow:hidden}
.modeswitch button{border:none;border-radius:0;padding:8px 18px;background:var(--card)}
.modeswitch button+button{border-left:1px solid var(--border)}
.modeswitch button.on{background:var(--accent-soft);color:var(--accent);font-weight:700}
input[type=search]{flex:1;min-width:200px;padding:9px 12px;border:1px solid var(--border);border-radius:9px;font-size:15px;background:var(--input);color:var(--text);outline:none;transition:border-color .15s,box-shadow .15s}
input[type=search]:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
button{padding:8px 14px;border:1px solid var(--border);background:var(--card);color:var(--text);border-radius:10px;cursor:pointer;font-size:.93rem;min-height:38px;transition:background .15s,color .15s,border-color .15s,transform .1s}
button:active{transform:scale(.98)}
button:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button:hover{background:var(--hover)}button.on{background:var(--accent-soft);color:var(--accent);border-color:var(--accent);font-weight:700}
button.primary{background:var(--accent);color:var(--bar-text);border-color:var(--accent);font-weight:700}
.cats{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.plats-filter{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;align-items:center}
#srcFilter{margin-bottom:16px}
.tag .tagx{display:none;border:none;background:none;color:inherit;padding:0 0 0 4px;font-size:12px;line-height:1;cursor:pointer;opacity:.7}
.tag:hover .tagx{display:inline}
@media(hover:none){.tag .tagx{display:inline;opacity:.5}}
.plats-filter .pflabel{color:var(--faint);font-size:12.5px;margin-right:2px}
.plats-filter button{padding:5px 12px;border-radius:99px;min-height:32px;font-size:.87rem;color:var(--muted);background:var(--card)}
.plats-filter button:hover{color:var(--text)}
.plats-filter button.on{background:var(--accent-soft);color:var(--accent);border-color:var(--accent);font-weight:650}
.plats-filter .pfcount{font-size:11px;opacity:.75;margin-left:4px}.cats button{padding:5px 12px;border-radius:99px;min-height:32px;font-size:.87rem;color:var(--muted);background:var(--card)}
.cats button:hover{color:var(--text)}
.cats button.on{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:700}
#tagFilter button.on{background:var(--accent-soft);color:var(--accent);border-color:var(--accent);font-weight:650}
.meta{color:var(--faint);font-size:12.5px;margin-bottom:12px;letter-spacing:.02em}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--border);border-radius:12px;box-shadow:var(--shadow);table-layout:fixed}
th,td{padding:12px 16px;text-align:left;border-bottom:1px solid var(--border);font-size:.93rem;vertical-align:middle}
th{background:var(--side);color:var(--muted);font-weight:600;font-size:12.5px;letter-spacing:.03em;padding:9px 14px;white-space:nowrap}
tbody tr{transition:background .15s}tbody tr:hover{background:color-mix(in srgb,var(--hover) 55%,transparent)}
tbody tr:last-child td{border-bottom:none}
td .note{color:var(--muted);font-size:12px;margin-top:3px;overflow-wrap:anywhere}
.price{white-space:nowrap;font-weight:600}.price .sep{color:var(--faint);font-weight:400;margin:0 2px}
.sizeline{color:var(--muted);font-size:12px;white-space:nowrap;margin-top:3px}
.src{display:inline-block;margin-top:7px;background:var(--side);border:1px solid var(--border);color:var(--muted);
border-radius:99px;padding:1px 9px;font-size:12px;white-space:nowrap}
.nasline{color:var(--muted);font-size:12px;margin-bottom:7px;overflow-wrap:anywhere}
.name{font-weight:700;font-size:1.13rem;letter-spacing:-.01em;line-height:1.35}.name a{color:var(--text);text-decoration:none}.name a:hover{color:var(--accent)}
.small{color:var(--faint);font-size:12px}
.rowplats{margin:6px 0 0 60px}
.mainmeta{margin:7px 0 0 60px;color:var(--muted);font-size:12.5px;display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.mainmeta .sep{color:var(--faint)}
.evaltxt{color:var(--muted);font-weight:600;white-space:nowrap}
.card .cmeta-main{margin:8px 0 0}
.foot-note{margin-top:16px}
.avatarwrap{position:relative;flex:none;display:inline-block}
.autostamp{position:absolute;right:-9px;bottom:-5px;z-index:2;background:var(--card);color:var(--muted);border:1px solid var(--border);border-radius:99px;padding:0 5px;font-size:9px;line-height:1.6;white-space:nowrap;transform:rotate(-6deg);opacity:.92}
.tag{display:inline-block;background:var(--accent-soft);color:var(--accent);border:1px solid color-mix(in srgb,var(--accent) 35%,transparent);border-radius:99px;padding:3px 11px;margin:2px 4px 2px 0;font-size:12.5px;font-weight:700;line-height:1.5;white-space:nowrap}
.rowtags{margin:6px 0 0 60px}
.card .ctags{margin-top:8px}
.plat{display:inline-flex;align-items:center;gap:2px;background:var(--side);color:var(--text);border:1px solid var(--border);border-radius:99px;padding:1px 8px;margin:1px 3px 1px 0;font-size:11.5px;font-weight:600;line-height:1.5;white-space:nowrap}
.plat .pv{color:var(--muted);font-weight:400;font-size:10.5px}
.plat-win{background:color-mix(in srgb,#2563eb 12%,var(--card));border-color:color-mix(in srgb,#2563eb 32%,transparent);color:#1d4ed8}
.plat-android{background:color-mix(in srgb,#16a34a 12%,var(--card));border-color:color-mix(in srgb,#16a34a 32%,transparent);color:#15803d}
.plat-ios{background:color-mix(in srgb,#111827 10%,var(--card));border-color:color-mix(in srgb,#111827 28%,transparent)}
.plat-linux{background:color-mix(in srgb,#ea580c 12%,var(--card));border-color:color-mix(in srgb,#ea580c 32%,transparent);color:#c2410c}
.plat-mac{background:color-mix(in srgb,#64748b 14%,var(--card));border-color:color-mix(in srgb,#64748b 32%,transparent)}
.plat-web{background:color-mix(in srgb,#0891b2 12%,var(--card));border-color:color-mix(in srgb,#0891b2 32%,transparent);color:#0e7490}
.plat-ext{background:color-mix(in srgb,#7c3aed 12%,var(--card));border-color:color-mix(in srgb,#7c3aed 32%,transparent);color:#6d28d9}
.plat-docker{background:color-mix(in srgb,#0284c7 12%,var(--card));border-color:color-mix(in srgb,#0284c7 32%,transparent);color:#0369a1}
[data-theme=dark] .plat-win,[data-theme=forest] .plat-win{color:#93c5fd}
[data-theme=dark] .plat-android,[data-theme=forest] .plat-android{color:#86efac}
[data-theme=dark] .plat-linux,[data-theme=forest] .plat-linux{color:#fdba74}
[data-theme=dark] .plat-web,[data-theme=forest] .plat-web{color:#67e8f9}
[data-theme=dark] .plat-ext,[data-theme=forest] .plat-ext{color:#c4b5fd}
[data-theme=dark] .plat-docker,[data-theme=forest] .plat-docker{color:#7dd3fc}
.st{position:absolute;top:-15px;right:-13px;z-index:3;pointer-events:none;transform:rotate(-12deg);
width:56px;height:56px;border-radius:50%;display:flex;align-items:center;justify-content:center;text-align:center;
border:2.5px solid currentColor;font-size:12.5px;font-weight:800;letter-spacing:.06em;line-height:1.15;
white-space:nowrap;background:color-mix(in srgb,var(--card) 82%,transparent);
box-shadow:inset 0 0 0 2px var(--card),inset 0 0 0 3.5px currentColor,0 2px 6px rgba(20,30,55,.12);opacity:.94}
.using{color:var(--st-ok-fg)}
.out{color:var(--muted)}
td.namecell{position:relative}
.rowgrid{display:grid;grid-template-columns:minmax(240px,1fr) minmax(165px,.7fr) minmax(150px,.45fr);gap:8px 18px;align-items:start}
.rowmid .rowtags,.rowmid .rowplats{margin:0}
.rowmid .rowplats{margin-top:5px;display:flex;flex-wrap:nowrap;overflow:hidden;white-space:nowrap}
.card .cplats{display:flex;flex-wrap:nowrap;overflow:hidden;white-space:nowrap}
.rowplats .plat,.cplats .plat{flex:none}
.mainmeta.lmeta,.mainmeta.cmeta-main{margin:4px 0 0}
.rowright .ops{margin-top:2px;flex-direction:row;align-items:center;gap:8px;justify-content:flex-end}
.tagadd{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;min-height:0;padding:0;
border:1.5px dashed color-mix(in srgb,var(--accent) 55%,transparent);border-radius:50%;background:transparent;
color:var(--accent);font-size:15px;font-weight:700;line-height:1;vertical-align:middle;margin:2px 0}
.tagadd:hover{background:var(--accent-soft)}
.taginput{width:96px;padding:4px 10px;border:1.5px solid var(--accent);border-radius:99px;background:var(--input);
color:var(--text);font-size:12.5px;outline:none;vertical-align:middle}
.star{cursor:pointer;color:var(--faint);font-size:15px;background:none;border:0;padding:0 2px;min-height:0;opacity:.45;transition:opacity .15s,transform .15s;vertical-align:1px}
.star:hover{opacity:1;transform:scale(1.15)}
.star.on{color:var(--st-unreach);opacity:1}
.rate{cursor:pointer;color:var(--faint);font-size:14px;letter-spacing:2px;white-space:nowrap}
.rate span{cursor:pointer;padding:2px 1px}.rate span:hover{color:var(--st-unreach)}
.rate .on{color:var(--st-unreach)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(272px,1fr));gap:20px 16px;align-items:start}
.card{position:relative;background:var(--card);border-radius:12px;padding:16px;border:1px solid var(--border);box-shadow:var(--shadow);
display:flex;flex-direction:column;transition:border-color .15s,box-shadow .15s,transform .15s}
.card:hover{border-color:color-mix(in srgb,var(--accent) 35%,var(--border));transform:translateY(-2px);box-shadow:0 2px 6px rgba(20,30,55,.07),0 10px 24px rgba(20,30,55,.07)}
.card h3{margin:0;font-size:1.2rem;font-weight:700;letter-spacing:-.01em;line-height:1.35}.card.hasstamp .apphead{padding-right:34px}
.card .csummary{min-height:1.5em;line-height:1.5;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card .cplats{margin-top:8px}
.card .crate{margin-top:4px}.card .cmeta{margin:8px 0 0;line-height:1.55}
.card .ops{margin-top:12px;padding-top:10px;border-top:1px solid var(--border)}
.moreplat{display:inline-block;border:1px dashed var(--border);background:var(--card);color:var(--muted);border-radius:99px;
padding:2px 10px;margin:2px 4px 2px 0;font-size:12px;font-weight:600;line-height:1.55;min-height:0;cursor:pointer}
.moreplat:hover{background:var(--side);color:var(--text)}
.avatar{position:relative;width:48px;height:48px;border-radius:13px;overflow:hidden;flex:none;
display:flex;align-items:center;justify-content:center;font-weight:800;font-size:20px;
border:1px solid var(--border);box-shadow:0 2px 8px rgba(20,30,55,.10)}
.avatar img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;padding:5px;background:#fff}
.avatar img.ghavatar{object-fit:cover;padding:0}
.apphead{display:flex;gap:12px;align-items:center;min-width:0}
.subtitle{color:color-mix(in srgb,var(--text) 76%,var(--muted));font-size:.97rem;line-height:1.55;margin-top:3px}
.installpill{background:var(--accent);color:var(--bar-text);border-color:var(--accent);box-shadow:0 3px 10px color-mix(in srgb,var(--accent) 30%,transparent);font-weight:700;
border-radius:99px;padding:7px 18px;min-height:36px;min-width:82px;font-size:13.5px;white-space:nowrap}
.installpill:hover{filter:brightness(1.08);box-shadow:0 5px 14px color-mix(in srgb,var(--accent) 40%,transparent)}
.detailbtn{background:var(--card);border:1px solid var(--border);border-radius:99px;color:var(--muted);padding:5px 12px;min-height:32px;font-size:12.5px;font-weight:600;white-space:nowrap}
.detailbtn:hover{background:var(--side);color:var(--text)}
.detailbox{background:var(--side);border-radius:12px;padding:14px 16px;margin-top:12px;overflow-wrap:anywhere}
.detailbox a{overflow-wrap:anywhere;word-break:break-all;min-width:0}
.naspath{overflow-wrap:anywhere;word-break:break-all;min-width:0}
tr.detailrow td{background:var(--side);padding:14px 18px}
tr.detailrow .detailbox{background:none;padding:0;margin:0}
.dgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:6px 28px;font-size:13px;color:var(--muted)}
.dgrid>span{display:flex;align-items:center;flex-wrap:wrap;gap:2px 4px;min-width:0}
.drow{display:flex;align-items:center;flex-wrap:wrap;gap:4px 10px;margin-top:6px;font-size:13px;color:var(--muted)}
.drow .plats{display:inline-flex;flex-wrap:nowrap;gap:4px;overflow-x:auto;max-width:100%}
.drow .k{color:var(--faint);font-size:12px;flex:none}
.dgrid .k{flex:none}
.dgrid .k{color:var(--faint);font-size:12px;margin-right:6px}
.dops{display:flex;gap:6px;margin-top:12px;justify-content:flex-end}
.dops button{padding:4px 12px;min-height:30px;font-size:12.5px;border-radius:8px;background:var(--card)}
.dops button.del:hover{color:var(--danger)}
.card .ops{align-items:center;gap:8px}
.ops{display:flex;gap:4px;flex-wrap:wrap}.ops button{padding:3px 9px;min-height:28px;font-size:12px;border-radius:8px}
.listops{flex-direction:column;align-items:flex-end;gap:2px}
.listops .install{background:var(--accent-soft);color:var(--accent);border-color:transparent;font-weight:700;padding:6px 10px;min-height:32px;font-size:13px}
.listops .install:hover{background:var(--accent);color:var(--bar-text)}
.listops .minor{display:flex;gap:2px}
.listops .minor button{flex:1;background:none;border:none;color:var(--muted);padding:4px 2px;min-height:28px;font-size:12.5px;opacity:.55;transition:opacity .12s,background .12s}
tbody tr:hover .listops .minor button{opacity:1}
.listops .minor button:hover{background:var(--side);color:var(--text)}
.listops .minor button.del:hover{color:var(--danger)}
@media(hover:none){.listops .minor button{opacity:1;min-height:36px}.listops .install{min-height:38px}}
.toast{position:fixed;left:50%;bottom:28px;transform:translate(-50%,16px);background:var(--text);color:var(--bg);padding:12px 20px;border-radius:14px;font-size:14px;font-weight:600;box-shadow:0 12px 32px rgba(0,0,0,.25);opacity:0;pointer-events:none;transition:.25s;z-index:99;max-width:90vw;text-align:center}
.toast.show{opacity:1;transform:translate(-50%,0)}
.nasmark{color:var(--accent);font-weight:700;font-size:12px;text-align:right}
dialog{border:1px solid var(--border);border-radius:18px;padding:24px;box-shadow:0 16px 48px rgba(20,30,55,.18);width:min(520px,94vw);max-height:90dvh;overflow:auto;background:var(--card);color:var(--text)}
dialog::backdrop{background:rgba(0,0,0,.35)}
.req{color:#dc2626;font-weight:700;margin-left:2px}
dialog label{display:block;font-size:13px;color:var(--muted);margin:10px 0 3px}
dialog input,dialog select,dialog textarea{width:100%;padding:9px 11px;border:1px solid var(--border);border-radius:9px;background:var(--input);color:var(--text);font-size:14px}
dialog .row{display:flex;gap:8px;justify-content:flex-end;margin-top:16px;flex-wrap:wrap}
.platgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:6px}
.platgrid label{margin:0}.manual{color:var(--accent);font-size:11px}
@media(max-width:700px){main{padding:10px 10px 90px}header{padding:10px 14px}.rowplats,.rowtags,.mainmeta{margin-left:0}.card{padding:16px}.card:hover{transform:none}table thead{display:none}table,tbody,tr,td{display:block;width:100%}
table{table-layout:auto}tr{border-bottom:8px solid var(--bg)}td{border:none;padding:5px 12px}
td:first-child{padding-top:14px}td:last-child{padding-bottom:14px}.grid{grid-template-columns:1fr}
.listops{flex-direction:row;align-items:center}.listops .install{flex:1}.listops .minor{flex:1}.rowgrid{grid-template-columns:1fr;gap:6px}.st{right:4px;width:50px;height:50px;font-size:11.5px}}
@media(max-width:700px){.toolbar{flex-wrap:wrap;gap:6px;margin-bottom:10px}.toolbar input[type=search]{flex:1 1 100%;min-width:0;min-height:44px;padding:9px 12px;border-radius:9px;font-size:16px}.modeswitch{flex:none}.modeswitch button{padding:6px 10px;font-size:13px;min-height:36px}.toolbar>button{flex:1 1 auto;padding:6px 8px;font-size:13px;min-height:36px;white-space:nowrap}
.cats,.plats-filter{flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-webkit-overflow-scrolling:touch;padding-bottom:2px;margin-bottom:6px}
.cats::-webkit-scrollbar,.plats-filter::-webkit-scrollbar{display:none}
.cats button,.plats-filter button{flex:none;white-space:nowrap;padding:4px 11px;font-size:12.5px}
.plats-filter .pflabel{flex:none;white-space:nowrap}
/* 手机卡片/列表压缩：标签小号横滑、平台一行、操作一行不溢出 */
.card{padding:12px}.grid{gap:12px}td{padding:4px 10px}td:first-child{padding-top:10px}td:last-child{padding-bottom:10px}
.avatar{width:40px;height:40px;border-radius:11px;font-size:17px}.apphead{gap:9px}
.name{font-size:1rem}.card h3{font-size:1.02rem}.subtitle{font-size:.88rem;line-height:1.45}
.mainmeta{font-size:11.5px;gap:4px}.rate{font-size:12px;letter-spacing:1px}
.rowtags,.card .ctags{display:flex;flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-webkit-overflow-scrolling:touch;gap:4px;margin-top:6px;padding-bottom:2px;max-width:100%}
.rowtags::-webkit-scrollbar,.card .ctags::-webkit-scrollbar{display:none}
.tag{flex:none;font-size:11px;padding:1px 8px;margin:0;line-height:1.6}
.tagadd{flex:none;width:22px;height:22px;font-size:13px;margin:0}
.rowmid .rowplats,.card .cplats{display:flex;flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-webkit-overflow-scrolling:touch;gap:4px;margin-top:5px;padding-bottom:2px;max-width:100%}
.rowplats::-webkit-scrollbar,.card .cplats::-webkit-scrollbar{display:none}
.plat{flex:none;font-size:11px;padding:1px 7px;margin:0}.plat .pv{font-size:10px}
.moreplat{flex:none;font-size:11px;padding:1px 8px;margin:0}
.rowplats>span,.card .cplats>span{flex:none;white-space:nowrap}
.rowright .ops,.card .ops,.ops.listops{display:flex;flex-wrap:nowrap;align-items:center;gap:6px;justify-content:flex-start;width:100%;max-width:100%;overflow:hidden}
.card .ops{margin-top:9px;padding-top:8px}
.installpill{flex:none;min-width:0;padding:6px 14px;min-height:34px;font-size:13px}
.detailbtn{flex:none;padding:5px 10px;min-height:32px;font-size:12px}
.nasmark{flex:none;white-space:nowrap;font-size:12px;text-align:left}
.st{width:44px;height:44px;font-size:10.5px;top:-10px;right:2px}}
#filterToggle{display:none}
@media(max-width:700px){.filterhead{display:flex;gap:6px;align-items:flex-start}.filterhead .cats{flex:1;min-width:0}
#filterToggle{display:block;flex:none;min-height:32px;padding:5px 12px;border-radius:99px;font-size:.87rem;color:var(--muted);background:var(--card);white-space:nowrap}
#filterToggle.on{background:var(--accent-soft);color:var(--accent);border-color:var(--accent);font-weight:650}
#moreFilters{display:none}#moreFilters.open{display:block}}

/* 手机定版：放弃卡片，紧凑列表 + 整页详情 + 筛选弹层；桌面不变。详情样式全部限 #detailPage，不污染书签页/桌面 */
#catLabel{display:none}.sheethead{display:none}
#activeFilters{display:none}
.mlist,#detailPage{display:none}
@media(max-width:700px){
.modeswitch{display:none}
.toolbar{flex-wrap:nowrap;align-items:stretch}.toolbar input[type=search]{flex:1 1 auto}.toolbar>button{flex:none}.addlabel{display:none}.toolbar>.addbtn{display:none!important}
#catLabel{display:none!important}
.filterhead .cats{flex:1;min-width:0;margin-bottom:0}
#tagFilter{margin:6px 0 0;padding-bottom:10px;border-bottom:1px solid var(--border)}
.filterhead{padding-left:0}
#view{margin-top:12px}
/* 快速添加弹窗手机紧凑（同书签添加弹窗）：键盘弹起按钮吸底不被遮 */
dialog#dlg{width:calc(100vw - 24px);max-width:calc(100vw - 24px);max-height:calc(100dvh - 24px);padding:12px 16px;overflow-y:auto;scroll-padding-bottom:84px}
dialog#dlg h3{font-size:17px;padding:2px 0 4px}
dialog#dlg label{margin:6px 0 2px;font-size:12px}
dialog#dlg input,dialog#dlg select,dialog#dlg textarea{padding:7px 10px;min-height:40px;font-size:16px}
dialog#dlg .row{position:sticky;bottom:-12px;background:var(--card);margin:12px -16px -12px;padding:10px 16px calc(10px + env(safe-area-inset-bottom));border-top:1px solid var(--border);box-shadow:0 -6px 16px rgba(0,0,0,.08);z-index:10}
dialog#dlg .row button{flex:1;min-height:44px}
#catLabel{display:block;flex:none;align-self:center;color:var(--faint);font-size:12.5px;margin-right:2px}
.filterhead{align-items:center}
#filterToggle{position:relative}
#filterToggle .fbadge{display:inline-flex;align-items:center;justify-content:center;min-width:17px;height:17px;padding:0 4px;margin-left:4px;border-radius:99px;background:var(--accent);color:var(--bar-text);font-size:10.5px;font-weight:800;vertical-align:1px}
#moreFilters{position:fixed;left:0;right:0;bottom:0;z-index:70;background:var(--card);border-top:1px solid var(--border);border-radius:20px 20px 0 0;box-shadow:0 -12px 40px rgba(20,30,55,.22);padding:8px 14px calc(16px + env(safe-area-inset-bottom));max-height:80dvh;overflow-y:auto}
#moreFilters.open{display:block}
.sheethead{display:flex;align-items:center;justify-content:space-between;padding:6px 2px 10px}
.sheethead b{font-size:15px}
.sheethead button{min-height:34px;padding:5px 16px;border-radius:99px;background:var(--accent);color:var(--bar-text);border-color:var(--accent);font-weight:700}
#moreFilters .cats,#moreFilters .plats-filter{margin-bottom:10px}
#moreFilters .plats-filter{flex-wrap:wrap;overflow:visible;gap:6px;align-items:center}
#moreFilters .pflabel{flex:0 0 100%;font-size:12.5px;color:var(--faint);margin:2px 0 0}
#moreFilters .plats-filter button{padding:4px 11px;min-height:32px;font-size:12.5px;border-radius:99px;background:var(--card);color:var(--muted)}
#moreFilters .plats-filter button.on{background:var(--accent-soft);color:var(--accent);border-color:var(--accent);font-weight:650}
#moreFilters .pfcount{font-size:11px;opacity:.75;margin-left:4px}
#sheetBackdrop{position:fixed;inset:0;background:rgba(10,16,28,.42);z-index:65;display:none}
#sheetBackdrop.show{display:block}
#activeFilters{display:flex;gap:6px;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:-4px 0 10px;padding-bottom:2px}
#activeFilters::-webkit-scrollbar{display:none}
#activeFilters:empty{display:none}
.afchip{flex:none;display:inline-flex;align-items:center;gap:4px;background:var(--accent-soft);color:var(--accent);border:1px solid color-mix(in srgb,var(--accent) 35%,transparent);border-radius:99px;padding:3px 6px 3px 11px;font-size:12px;font-weight:700;min-height:28px}
.afchip button{border:none;background:none;color:inherit;padding:0 4px;min-height:0;font-size:14px;line-height:1}
.afclear{flex:none;border:none;background:none;color:var(--muted);font-size:12.5px;min-height:28px;padding:3px 6px;text-decoration:underline}
.mlist{display:flex;flex-direction:column;gap:10px;background:transparent;border:none;overflow:visible}
.mrow{display:flex;align-items:center;gap:10px;min-height:62px;padding:10px 12px;background:var(--card);border:1px solid var(--border);border-radius:12px;box-shadow:var(--shadow);cursor:pointer;-webkit-tap-highlight-color:transparent}
/* 盖戳与书签一致：只留星标左上角金星（同书签手机参数）；状态已撤，只留星标 */
.mrow{position:relative}
.mrow.starred{background:color-mix(in srgb,var(--card) 90%,#f59e0b 10%);border-color:color-mix(in srgb,var(--border) 55%,#f59e0b 45%)}
.mrow.starred .avatarwrap{margin-left:6px}
.mstarstamp{position:absolute;top:-10px;left:-8px;z-index:5;width:26px;height:26px;font-size:22px;line-height:26px;text-align:center;color:var(--st-unreach);transform:rotate(-12deg);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35));pointer-events:none}
.mrow:active{background:var(--hover)}
.mrow .avatar{width:40px;height:40px}
.mrow .autostamp{display:none}
.mmid{flex:1;min-width:0}
.mline1{display:flex;align-items:center;gap:5px;min-width:0}
.mname{flex:1 1 auto;font-weight:700;font-size:15px;line-height:1.3;white-space:normal;overflow-wrap:anywhere;min-width:0}
.mline1 .star{flex:none;font-size:13px;padding:2px}
.mline1 .star:not(.on){display:none}
.mplats{display:inline-flex;gap:3px;flex:none;margin-left:auto}
.mplat{font-size:10px;font-weight:700;line-height:1;padding:3px 5px;border-radius:6px;background:var(--side);color:var(--muted);border:1px solid var(--border);white-space:nowrap}
.mline2{display:flex;align-items:center;gap:6px;margin-top:3px;min-width:0}
.msummary{flex:1 1 auto;min-width:0;color:var(--muted);font-size:12.5px;line-height:1.4;white-space:normal;overflow-wrap:anywhere}
.mchev{flex:none;color:var(--faint);font-size:18px;line-height:1}
#rowMenuBackdrop{position:fixed;inset:0;background:rgba(10,16,28,.42);z-index:84;display:none}
#rowMenuBackdrop.show{display:block}
#rowMenu{position:fixed;left:10px;right:10px;bottom:calc(10px + env(safe-area-inset-bottom));z-index:85;background:var(--card);
border:1px solid var(--border);border-radius:18px;box-shadow:0 16px 44px rgba(20,30,55,.28);padding:8px;display:none}
#rowMenu.open{display:block}
#rowMenu .rmtitle{padding:8px 12px 4px;font-weight:700;font-size:15px;overflow-wrap:anywhere}
/* 左滑动作（同书签页）：星标/改/删除；右滑打开官网 */
.mrow .swipeacts{position:absolute;top:0;bottom:0;right:-150px;width:144px;display:flex;gap:6px;align-items:stretch;padding:4px 0;z-index:3}
.mrow .swipeacts button{flex:1 1 0;min-width:0;border:0;border-radius:10px;color:#fff;font-size:12.5px;font-weight:700;cursor:pointer;min-height:0;padding:2px 1px;white-space:nowrap;overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;line-height:1.15}
.mrow .swipeacts .sa-ico{font-size:16px;line-height:1}
.mrow .swipeacts .sa-star{background:#d97706}.mrow .swipeacts .sa-edit{background:#0891b2}.mrow .swipeacts .sa-del{background:#dc2626}
.mrow.swiping{transition:none!important;z-index:4}
.mrow.swipe-open{transition:transform .18s ease}
.mrow .swipehint{position:absolute;top:50%;transform:translateY(-50%);font-size:13px;font-weight:700;pointer-events:none;z-index:3;white-space:nowrap}
#rowMenu .rmitem{display:flex;width:100%;align-items:center;gap:9px;border:none;background:none;text-align:left;
padding:11px 12px;min-height:46px;font-size:15px;border-radius:11px;color:var(--text)}
#rowMenu .rmitem:active{background:var(--hover)}
#rowMenu .rmitem.del{color:var(--danger)}
#rowMenu .rmsep{border-top:1px solid var(--border);margin:4px 6px}
.mrow{-webkit-touch-callout:none;user-select:none;-webkit-user-select:none}
#detailPage{display:block;position:fixed;inset:0;z-index:80;background:var(--bg);overflow-y:auto;overflow-x:hidden;
transform:translateX(102%);visibility:hidden;transition:transform .26s ease,visibility .26s}
#detailPage.open{transform:translateX(0);visibility:visible}
#detailBody{max-width:640px;margin:0 auto;padding:0 16px calc(28px + env(safe-area-inset-bottom));box-sizing:border-box}
.dpbar{position:sticky;top:0;z-index:5;display:flex;align-items:center;justify-content:space-between;
padding:10px 0 8px;background:var(--bg)}
.dpback{border:none;background:none;color:var(--accent);font-size:16px;font-weight:600;padding:6px 8px 6px 0;min-height:40px}
#detailPage .dphead{display:flex;gap:10px;align-items:center;margin-top:2px}
#detailPage .avatar{width:48px;height:48px;border-radius:14px;font-size:24px}
#detailPage .autostamp{display:none}
#detailPage .dpheadmain{min-width:0;flex:1}
#detailPage .dptitlerow{display:flex;align-items:center;gap:6px;min-width:0}
#detailPage h3{margin:0;font-size:1.15rem;line-height:1.25;overflow-wrap:anywhere;min-width:0}
#detailPage .dsummary{margin-top:4px;color:var(--muted);font-size:13.5px;line-height:1.55;overflow-wrap:anywhere}
#detailPage .dpstar{font-size:15px;opacity:.55;flex:none;padding:2px}
#detailPage .dpstar.on{opacity:1}
#detailPage .dpauto{color:var(--faint);flex:none;display:inline-flex;align-items:center}
#detailPage .dpauto svg{width:14px;height:14px}
#detailPage .dpfacts{display:grid;grid-template-columns:repeat(4,1fr);gap:10px 4px;margin-top:12px;text-align:center}
#detailPage .dpfact{min-width:0}
#detailPage .dpfact .k{color:var(--faint);font-size:11px;margin-bottom:2px;white-space:nowrap}
#detailPage .dpfact .v{font-size:13px;font-weight:700;line-height:1.3;white-space:nowrap;
overflow:hidden;text-overflow:ellipsis;padding:0 2px}
#detailPage .dpfact .sub{color:var(--faint);font-size:10.5px;font-weight:400;line-height:1.35;margin-top:2px;
white-space:nowrap;width:max-content;max-width:46vw;overflow:hidden;text-overflow:ellipsis;
position:relative;left:50%;transform:translateX(-50%)}
#detailPage .dpeval .sub{color:var(--faint);font-size:11.5px;font-weight:400}
#detailPage .dpsec{margin-top:8px;border-top:1px solid var(--border);padding-top:6px}
#detailPage .dpsec>h4{margin:0 0 3px;font-size:12.5px;font-weight:700;color:var(--muted);letter-spacing:.04em}
#detailPage .dplink{display:flex;align-items:center;gap:10px;padding:7px 2px;min-height:40px;
color:var(--text);text-decoration:none;font-size:14px;border-bottom:1px solid var(--border)}
#detailPage .dplink:last-child{border-bottom:none}
#detailPage .dplink .lb{flex:none;font-weight:600}
#detailPage .dplink .sub{flex:1;min-width:0;color:var(--faint);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#detailPage .dplink .act{flex:none;color:var(--accent);font-size:13.5px;font-weight:600}
#detailPage .dpnas{display:flex;align-items:center;gap:10px;padding:7px 2px;min-height:40px;font-size:14px;border-bottom:1px solid var(--border)}
#detailPage .dpnas:last-child{border-bottom:none}
#detailPage .dpnas .lb{flex:none;font-weight:600}
#detailPage .dpnas .sub{flex:1;min-width:0;color:var(--muted);font-size:12.5px;overflow-wrap:anywhere}
#detailPage .dprate{display:flex;align-items:center;gap:10px;flex-wrap:nowrap;min-width:0}
#detailPage .dprate>h4{margin:0;flex:none;font-size:12.5px;font-weight:700;color:var(--muted);letter-spacing:.04em}
#detailPage .dprate .rate{font-size:17px;letter-spacing:2px;flex:none;white-space:nowrap}
#detailPage .dpeval{margin-top:2px;color:var(--muted);font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#detailPage .dpeval .sub{color:var(--faint);font-weight:400}
#detailPage .ctags{display:flex;flex-wrap:wrap;gap:4px;align-items:center}
#detailPage .ctags .tag{font-size:11px;padding:1px 8px;margin:0;line-height:1.6}
#detailPage .ctags .tagadd{width:20px;height:20px;font-size:12px}
#detailPage .dpplats .plat{font-size:10.5px;padding:1px 7px;line-height:1.55}
#detailPage .dpplats .plat .pv{font-size:9.5px}
#detailPage .dpplats{display:flex;flex-wrap:wrap;gap:4px}
#detailPage .dpnote{color:color-mix(in srgb,var(--text) 86%,var(--muted));font-size:13.5px;line-height:1.6;overflow-wrap:anywhere}
#detailPage .notelink.plain{background:var(--side);border-color:var(--border);color:var(--muted)}
#detailPage .notelink{display:inline-flex;align-items:center;padding:1px 9px;border-radius:99px;background:color-mix(in srgb,var(--accent) 10%,var(--card));border:1px solid color-mix(in srgb,var(--accent) 30%,transparent);color:var(--accent);font-size:12px;font-weight:600;text-decoration:none;white-space:nowrap}
#detailPage a{overflow-wrap:anywhere}
.naspath{overflow-wrap:anywhere;word-break:break-all;min-width:0}
body.noscroll{overflow:hidden}
.emptybox{text-align:center;padding:28px 12px;color:var(--muted)}
.emptybox button{margin-top:10px}
}

html.embed header{display:none}html.embed main{padding-top:10px}@media(max-width:700px){html.embed main{padding:10px 10px 12px}.foot-note{display:none}}
</style></head><body><script>if(new URLSearchParams(location.search).get('embed'))document.documentElement.classList.add('embed')</script>
<header><a id="apptitle" href="/" title="回到首页"><span class="brandicon"><img src="/icon.svg?v=teal2" alt=""></span><span class="wm"><span class="wm-en">Markway<span class="wm-ver">__MARKWAY_VERSION__</span></span><span class="wm-line"></span><span class="wm-zh"><span>书</span><span>途</span><span>同</span><span>归</span></span></span></a><nav>
<a href="/?view=home">首页</a><a href="/?view=bookmarks">书签</a><a class="on" href="/?view=software">软件</a><a href="/?view=settings">设置</a>
</nav></header>
<main>
<div class="toolbar">
<input type="search" id="q" name="bm-sw-search" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="搜索软件">
<span class="modeswitch"><button id="mList" onclick="setMode('list')">列表</button><button id="mCard" onclick="setMode('card')">卡片</button></span>
<button class="primary addbtn" onclick="openAdd()" title="快速添加" aria-label="快速添加">＋<span class="addlabel"> 快速添加</span></button>
</div>
<div class="filterhead"><div class="cats" id="cats"><span class="pflabel" id="catLabel">分类</span></div><button id="filterToggle" onclick="toggleFilters()" aria-expanded="false">筛选 ▾</button></div>
<div id="sheetBackdrop" onclick="closeFilters()"></div>
<div id="moreFilters"><div class="sheethead"><b>筛选</b><button onclick="closeFilters()">完成</button></div>
<div class="plats-filter" id="platsFilter"><span class="pflabel">平台</span></div>
<div class="plats-filter" id="srcFilter"><span class="pflabel">来源</span></div>
<div class="plats-filter" id="nasFilter"><span class="pflabel">备份</span></div>
<div class="plats-filter" id="tagFilter"></div>
</div>
<div class="meta" id="count" style="display:none">加载中…</div>
<div id="activeFilters"></div>
<div id="view"></div>
<p class="small foot-note">包大小为收录时快照（标日期）；评价为 GitHub Star / App Store 评分 / 论坛热度快照（标日期，每周自动收录时顺带刷新）；自动抓取不对时点「改」人工修正，改过的字段以后自动刷新不再覆盖。</p>
</main>
<div class="toast" id="toast"></div>
<div id="detailPage" role="dialog" aria-modal="true" aria-label="软件详情"><div id="detailBody"></div></div>
<div id="rowMenuBackdrop" onclick="if(Date.now()<_suppressClick)return;closeRowMenu()"></div><div id="rowMenu" role="menu" aria-label="软件操作"></div>
<dialog id="dlg"><h3 id="dlgTitle" style="margin:0">＋ 新增软件</h3>
<div id="dlgBody"></div>
<div class="row"><button onclick="document.getElementById('dlg').close()">取消</button>
<button class="primary" id="dlgOk">保存</button></div></dialog>
<script>
const PLAT={win:'⊞ Windows',android:'安卓',ios:'iOS',linux:'Linux',mac:'⌘ macOS',web:'网页',ext:'扩展',docker:'Docker'};
const PLAT_SHORT={win:'⊞ Win',android:'安卓',ios:'iOS',linux:'Linux',mac:'⌘ Mac',web:'网页',ext:'扩展',docker:'Docker'};
const PLAT_ICON={win:'⊞',android:'安',ios:'iOS',linux:'L',mac:'⌘',web:'网',ext:'扩',docker:'D'};
const isMobile=()=>matchMedia('(max-width:700px)').matches;
const CATS=['全部','系统工具','办公学习','效率启动','网络通信','影音图片','AI工具','手机App','浏览器扩展'];
let DATA=[],mode=localStorage.bm_software_mode==='card'?'card':'list',cat='全部',plat='all',src='all',nasf='all',tagf='全部',editing=null;
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const linkify=s=>esc(s).replace(/(https?:\/\/[^\s<；，。、）]+|(?:[a-z0-9-]+\.)+(?:com|cn|do|net|org|io|top|xyz)(?:\/[^\s<；，。、）]*)?)/gi,m=>{let t=m.replace(/[；，。、）)]+$/,'');let tail=m.slice(t.length);let href=/^https?:\/\//.test(t)?t:'https://'+t;return `<a href="${href}" target="_blank" rel="noopener">${t}</a>`+tail});
let toastTimer;function toast(msg){let el=$('toast');el.textContent=msg;el.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove('show'),3200)}
const hasNas=d=>!!d.nas&&!String(d.nas).includes('未存包')&&!String(d.nas).includes('未备份');
async function api(body){const r=await fetch('/api/software',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.error||('请求失败 '+r.status));return d}
async function load(){try{const r=await fetch('/api/software');const d=await r.json();DATA=d.items||[];render()}
catch(e){$('count').textContent='加载失败：'+e.message}}
const catsEl=$('cats');
CATS.forEach(c=>{let b=document.createElement('button');b.textContent=c;if(c==='全部')b.className='on';
b.onclick=()=>{cat=c;[...catsEl.children].forEach(x=>x.classList.toggle('on',x.textContent===c));render()};catsEl.appendChild(b)});
const PLAT_ORDER=['win','android','ios','linux','mac','web','ext','docker'];
const pfEl=$('platsFilter');
function buildPlatChips(){[...pfEl.querySelectorAll('button')].forEach(b=>b.remove());
[['all','全部'],...PLAT_ORDER.map(k=>[k,{win:'Win',android:'安卓',ios:'iOS',linux:'Linux',mac:'Mac',web:'网页',ext:'扩展',docker:'Docker'}[k]])].forEach(([k,label])=>{
let n=k==='all'?DATA.length:DATA.filter(d=>(d.platforms||{})[k]!==undefined).length;
let b=document.createElement('button');b.innerHTML=esc(label)+`<span class="pfcount">${n}</span>`;
if(k===plat)b.className='on';
b.onclick=()=>{plat=k;buildPlatChips();render()};pfEl.appendChild(b)})}
buildPlatChips();
function srcMatch(d,k){const note=d.note||'';
if(k==='all')return true;
if(k==='official')return d.source==='官网';
if(k==='github')return d.source==='开源'||(d.url||'').includes('github.com');
if(k==='forum')return d.source==='论坛分享'||/linux\.do|52pojie|吾爱|appinn/.test(note);
if(k==='linuxdo')return note.includes('linux.do');
if(k==='wuai')return /52pojie|吾爱/.test(note);
if(k==='appinn')return note.includes('appinn');
return true}
const SRC_DEFS=[['all','全部'],['official','官网'],['github','开源/GitHub'],['forum','论坛'],['linuxdo','linux.do'],['wuai','吾爱破解'],['appinn','小众软件']];
const sfEl=$('srcFilter');
function buildSrcChips(){[...sfEl.querySelectorAll('button')].forEach(b=>b.remove());
SRC_DEFS.forEach(([k,label])=>{
let n=DATA.filter(d=>srcMatch(d,k)).length;
let b=document.createElement('button');b.innerHTML=esc(label)+`<span class="pfcount">${n}</span>`;
if(k===src)b.className='on';
b.onclick=()=>{src=k;buildSrcChips();render()};sfEl.appendChild(b)})}
buildSrcChips();
const nfEl=$('nasFilter');
function buildNasChips(){[...nfEl.querySelectorAll('button')].forEach(b=>b.remove());
[['all','全部'],['has','已备份'],['none','未备份']].forEach(([k,label])=>{
let n=k==='all'?DATA.length:DATA.filter(d=>hasNas(d)===(k==='has')).length;
let b=document.createElement('button');b.innerHTML=esc(label)+`<span class="pfcount">${n}</span>`;
if(k===nasf)b.className='on';
b.onclick=()=>{nasf=k;buildNasChips();render()};nfEl.appendChild(b)})}
buildNasChips();
const tfEl=$('tagFilter');
function buildTagChips(){[...tfEl.querySelectorAll('button')].forEach(b=>b.remove());
let counts={};DATA.forEach(d=>(d.tags||[]).forEach(t=>{if(!['自动收录','待试','正在用','已弃用'].includes(t))counts[t]=(counts[t]||0)+1}));
let names=Object.keys(counts).sort((a,b)=>counts[b]-counts[a]).slice(0,15);
if(!names.includes('装机必备'))names.unshift('装机必备');else names=['装机必备',...names.filter(t=>t!=='装机必备')];
['全部',...names].forEach(t=>{
let n=t==='全部'?DATA.length:(counts[t]||0);
let b=document.createElement('button');b.innerHTML=esc(t)+`<span class="pfcount">${n}</span>`;
if(t===tagf)b.className='on';
b.onclick=()=>{tagf=t;buildTagChips();render()};tfEl.appendChild(b)})}
buildTagChips();
$('q').addEventListener('input',render);
function setMode(m){mode=m;localStorage.bm_software_mode=m;render()}
function toggleFilters(){let el=$('moreFilters');el.classList.contains('open')?closeFilters():openFilters()}
function openFilters(){let el=$('moreFilters');el.classList.add('open');$('sheetBackdrop').classList.add('show');
document.body.classList.add('noscroll');let b=$('filterToggle');b.setAttribute('aria-expanded','true');markFilterToggle()}
function closeFilters(){let el=$('moreFilters');el.classList.remove('open');$('sheetBackdrop').classList.remove('show');
if(!$('detailPage').classList.contains('open'))document.body.classList.remove('noscroll');
let b=$('filterToggle');b.setAttribute('aria-expanded','false');markFilterToggle()}
function activeFilterCount(){return (plat!=='all')+(src!=='all')+(nasf!=='all')}
function markFilterToggle(){let b=$('filterToggle');if(!b)return;let n=activeFilterCount();
b.classList.toggle('on',n>0);
b.innerHTML='筛选'+(n?` <span class="fbadge">${n}</span>`:'')+' ▾'}
let _layoutMobile=null;
function layoutFilters(){let m=isMobile();if(m===_layoutMobile)return;_layoutMobile=m;
let head=document.querySelector('.filterhead'),more=$('moreFilters'),cats=$('cats'),pf=$('platsFilter'),tf=$('tagFilter'),tog=$('filterToggle');
// 手机：分类一行、标签一行直接露出来；平台/来源/存包三态留在筛选弹层。桌面恢复原样
if(m){head.insertBefore(cats,tog);head.after(tf);more.insertBefore(pf,more.children[1]||null)}
else{head.insertBefore(cats,tog);more.insertBefore(pf,more.children[1]||null);more.appendChild(tf);closeFilters()}}
let _wasMobile=isMobile();
addEventListener('resize',()=>{let m=isMobile();if(m!==_wasMobile){_wasMobile=m;layoutFilters();render()}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeDetail();closeFilters()}});
function plats(d){const order=['win','android','ios','mac','linux','web','ext','docker'];
let es=Object.entries(d.platforms||{}).sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]));
if(!es.length)return '<span class="small">平台待确认</span>';
const chip=([k,v])=>`<span class="plat plat-${k}">${PLAT[k]||k}${v?` <span class="pv">${esc(v)}</span>`:''}</span>`;
if(es.length<=3)return es.map(chip).join('');
return es.slice(0,3).map(chip).join('')+
`<button class="moreplat" title="展开其余平台" onclick="this.nextElementSibling.style.display='inline';this.remove()">+${es.length-3}</button>`+
`<span style="display:none">${es.slice(3).map(chip).join('')}</span>`}
function isAuto(d){return (d.tags||[]).includes('自动收录')}
function autoMark(d){return '<span class="automark">自动收录</span>'}
function tags(d){return (d.tags||[]).filter(t=>!['自动收录','待试','正在用','已弃用'].includes(t)).map(t=>`<span class="tag">${esc(t)}<button class="tagx" title="删标签" data-tag="${esc(t)}" onclick="removeTag('${d.id}',this.dataset.tag,this)">×</button></span>`).join('')+
`<button class="tagadd" title="加标签" onclick="addTag('${d.id}',this)">＋</button>`}
function addTag(id,btn){let inp=document.createElement('input');inp.className='taginput';inp.placeholder='新标签';inp.maxLength=20;inp.name='bm-sw-tag';inp.autocomplete='off';inp.setAttribute('autocorrect','off');inp.setAttribute('autocapitalize','off');inp.spellcheck=false;inp.dataset.lpignore='true';inp.dataset.formType='other';inp.readOnly=true;inp.onfocus=()=>inp.removeAttribute('readonly');
btn.replaceWith(inp);inp.focus();let done=false;
const save=async()=>{if(done)return;done=true;let v=inp.value.trim();if(!v){render();return}
try{DATA=(await api({action:'add_tag',id,tag:v})).items;render();refreshDetail()}catch(e){toast(e.message);render()}};
inp.addEventListener('keydown',e=>{if(e.key==='Enter')save();if(e.key==='Escape'){done=true;render()}});
inp.addEventListener('blur',save)}
async function removeTag(id,tag,btn){try{DATA=(await api({action:'remove_tag',id,tag})).items;render();refreshDetail()}catch(e){toast(e.message)}}
function rateHtml(d){let h='';for(let i=1;i<=5;i++)h+=`<span class="${i<=(d.rating||0)?'on':''}" onclick="rate('${d.id}',${i})" title="${i===(d.rating||0)?'再点取消评分':'评分 '+i}">★</span>`;
return `<span class="rate">${h}</span>`}
const AVCOLORS=[['#dbeafe','#2563eb'],['#dcfce7','#16a34a'],['#fef3c7','#d97706'],['#fce7f3','#db2777'],['#ede9fe','#7c3aed'],['#ccfbf1','#0d9488'],['#fee2e2','#dc2626'],['#e0e7ff','#4f46e5']];
function avatar(d){const name=(d.name||'?').trim();let h=0;for(const c of name)h=(h*31+c.charCodeAt(0))>>>0;
const [bg,fg]=AVCOLORS[h%AVCOLORS.length];let img='';
try{const u=new URL(d.url);const gh=u.hostname==='github.com'&&u.pathname.split('/').filter(Boolean)[0];
if(gh)img=`<img class="ghavatar" src="https://github.com/${encodeURIComponent(gh)}.png?size=96" alt="" loading="lazy" onerror="this.remove()">`;
else if(/^https?:$/.test(u.protocol))img=`<img src="/api/favicon?u=${encodeURIComponent(u.origin)}" alt="" loading="lazy" onerror="this.remove()">`}catch(e){}
return `<span class="avatarwrap"><span class="avatar" style="background:${bg};color:${fg}">${esc(name.charAt(0).toUpperCase())}${img}</span><span class="autostamp">自动收录</span></span>`}
function platsAll(d){const order=['win','android','ios','mac','linux','web','ext','docker'];
return Object.entries(d.platforms||{}).sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]))
.map(([k,v])=>`<span class="plat plat-${k}">${PLAT[k]||k}${v?` <span class="pv">${esc(v)}</span>`:''}</span>`).join('')||'—'}
function platsIcons(d){const order=['win','android','ios','mac','linux','web','ext','docker'];
return Object.entries(d.platforms||{}).sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]))
.map(([k,v])=>`<span class="platicon" title="${esc(PLAT[k]||k)}${v?' '+esc(v):''}" aria-label="${esc(PLAT[k]||k)}">${PLAT_ICON[k]||'•'}</span>`).join('')}
function srcLabel(host){return (host.includes('openlist')||host.startsWith('alist.'))?'备份':host==='github.com'?'GitHub':host.includes('52pojie')?'吾爱':host.includes('linux.do')?'linux.do':'链接'}
function isDupLink(d,href,host){if(!d)return false;
if(srcLabel(host)==='备份')return true;
const c=canonUrl(href);
const anc=(a,b)=>a.host===b.host&&(a.path===''||b.path===a.path||b.path.startsWith(a.path+'/'));
if(d.url){const mc=canonUrl(d.url);if(anc(mc,c)||(mc.host===c.host&&c.path===''))return true}
return noteLinks(d).some(l=>anc(l.c,c)||(l.c.host===c.host&&c.path===''))}
function noteHtml(s,d){s=String(s||'');let out='',last=0;
const re=/(https?:\/\/[^\s<；，。、）]+|(?:[a-z0-9-]+\.)+(?:com|cn|do|net|org|io|top|xyz)(?:\/[^\s<；，。、）]*)?)/gi;let m;
while((m=re.exec(s))){let raw=m[0],t=raw.replace(/[；，。、）)]+$/,''),tail=raw.slice(t.length);
out+=esc(s.slice(last,m.index));
let href=/^https?:\/\//.test(t)?t:'https://'+t,host='';
try{host=new URL(href).hostname}catch(e){}
if(isDupLink(d,href,host)){let pl=srcLabel(host);if(pl==='链接'&&d&&d.url&&canonUrl(d.url).host===canonUrl(href).host)pl='官网';
out+=(/^https?:\/\//.test(t)?`<span class="notelink plain" title="${esc(t)}">${pl}</span>`:esc(t))+esc(tail)}
else{let label=srcLabel(host)+' ↗';
out+=`<a class="notelink" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(t)}">${label}</a>`+esc(tail)}
last=m.index+raw.length}
return out+esc(s.slice(last))}
function metaHtml(d,cls){return `<div class="mainmeta ${cls||''}"><span>${esc(d.category)}</span><span class="sep">·</span>
<span>${esc(d.price)||'免费'} · ${d.open_source?'开源':'闭源'}</span>
<span class="sep">·</span>${rateHtml(d)}${d.eval?`<span class="sep">·</span><span class="evaltxt" title="评价联动${d.eval_date?'，'+esc(d.eval_date):''}">${esc(d.eval)}</span>`:''}</div>`}
function shortPath(p){p=String(p||'');if(p.length<=44)return p;
let parts=p.split('/').filter(Boolean);
if(parts.length>=3){let tail=parts.slice(-2).join('/');if(tail.length<=52)return '…/'+tail}
return p.slice(0,20)+'…'+p.slice(-24)}
function detailHtml(d){return `<div class="detailbox"><div class="dgrid">
<span><span class="k">包大小</span>${d.size?esc(String(d.size).replace(/约\s*(?=\d)/g,''))+(d.size_date?'（'+esc(d.size_date)+' 快照）':''):'—'}</span>
<span><span class="k">来源</span>${esc(d.source)}</span>
${d.eval?`<span><span class="k">评价</span>${esc(d.eval)}${d.eval_date?'（'+esc(d.eval_date)+'）':''}</span>`:''}
<span><span class="k">备份</span>${hasNas(d)?`<span class="naspath" title="${esc(d.nas)}">${esc(shortPath(d.nas))}</span>`:'无'}</span>
</div><div class="drow"><span class="k">全部平台</span><span class="plats">${platsAll(d)}</span>
${d.note?`<span><span class="k">备注</span> ${noteHtml(d.note,d)}</span>`:''}</div><div class="dops">
<button onclick="openEdit('${d.id}')" title="人工干预：改自动抓错的字段">✎ 改</button>
<button onclick="refreshItem('${d.id}')" title="重新自动抓取（人工改过的不覆盖）">↻ 抓取</button>
<button class="del" onclick="delItem('${d.id}')">删</button></div></div>`}
function toggleDetail(id,btn){let el=document.getElementById('det-'+id);let open=el.style.display==='none';
el.style.display=open?'':'none';btn.textContent=open?'收起 ▴':'详情 ▾'}
function mainOps(d){return `<div class="ops listops">
${d.url?`<button class="installpill" onclick="window.open('${esc(d.url)}','_blank')" title="打开官网/下载页，快速安装">↗ 安装</button>`:''}
<button class="detailbtn" onclick="toggleDetail('${d.id}',this)">详情 ▾</button>
${hasNas(d)?`<span class="nasmark" title="${esc(d.nas)}">📦 已备份</span>`:''}</div>`}
function filtered(){let q=$('q').value.trim().toLowerCase();
return DATA.filter(d=>srcMatch(d,src)&&(tagf==='全部'||(d.tags||[]).includes(tagf))&&(nasf==='all'||hasNas(d)===(nasf==='has'))&&(plat==='all'||(d.platforms||{})[plat]!==undefined)&&(cat==='全部'||d.category===cat)&&
(!q||(d.name+' '+d.summary+' '+(d.tags||[]).join(' ')+' '+Object.keys(d.platforms||{}).map(k=>PLAT[k]).join(' ')+' '+d.category+' '+(d.source||'')+' '+(d.note||'')).toLowerCase().includes(q)))
.sort((a,b)=>(b.star-a.star)||((b.rating||0)-(a.rating||0)))}
function clearFilters(){cat='全部';plat='all';src='all';nasf='all';tagf='全部';
[...catsEl.children].forEach(x=>x.classList.toggle('on',x.textContent==='全部'));render()}
function renderActive(){let el=$('activeFilters');if(!el)return;let chips=[];
const chip=(label,fn)=>chips.push(`<span class="afchip">${esc(label)}<button onclick="${fn}" aria-label="清除">×</button></span>`);
if(plat!=='all')chip(PLAT_SHORT[plat]||plat,"plat='all';render()");
if(cat!=='全部')chip(cat,"cat='全部';[...catsEl.children].forEach(x=>x.classList.toggle('on',x.textContent==='全部'));render()");
if(src!=='all')chip((SRC_DEFS.find(x=>x[0]===src)||[])[1]||src,"src='all';render()");
if(nasf!=='all')chip(nasf==='has'?'已备份':'未备份',"nasf='all';render()");
if(tagf!=='全部')chip(tagf,"tagf='全部';render()");
el.innerHTML=chips.length?chips.join('')+'<button class="afclear" onclick="clearFilters()">清掉筛选</button>':''}
function render(){layoutFilters();markFilterToggle();renderActive();if(DATA.length){buildPlatChips();buildSrcChips();buildNasChips();buildTagChips()}$('mList').classList.toggle('on',mode==='list');$('mCard').classList.toggle('on',mode==='card');
let rows=filtered();$('count').textContent=`共 ${rows.length} 个软件`;
if(!rows.length){$('view').innerHTML=isMobile()
?'<div class="emptybox">没有符合的软件。<br><button onclick="clearFilters()">清掉筛选</button></div>'
:'<p class="small">没有符合的软件。</p>';return}
if(isMobile()){$('view').innerHTML='<div class="mlist">'+rows.map(mrowHtml).join('')+'</div>'}
else if(mode==='list'){$('view').innerHTML=`<table><tbody>`+
rows.map(d=>`<tr>
<td class="namecell"><div class="rowgrid">
<div class="apphead">${avatar(d)}
<div style="min-width:0"><div class="name">${d.url?`<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.name)}</a>`:esc(d.name)}
<button class="star ${d.star?'on':''}" onclick="toggleStar('${d.id}')" title="星标">★</button></div>
<div class="subtitle">${esc(d.summary)}</div>${metaHtml(d,'lmeta')}</div></div>
<div class="rowmid"><div class="rowtags">${tags(d)}</div>
<div class="rowplats">${plats(d)}</div></div>
<div class="rowright">${mainOps(d)}</div>
</div></td></tr>
<tr class="detailrow" id="det-${d.id}" style="display:none"><td>${detailHtml(d)}</td></tr>`).join('')+`</tbody></table>`}
else{$('view').innerHTML=`<div class="grid">`+rows.map(d=>`<div class="card">
<div class="apphead">${avatar(d)}<h3 style="margin:0">
${d.url?`<a href="${esc(d.url)}" target="_blank" rel="noopener" style="color:var(--text);text-decoration:none">${esc(d.name)}</a>`:esc(d.name)}
<button class="star ${d.star?'on':''}" onclick="toggleStar('${d.id}')" title="星标">★</button></h3></div>
<div class="csummary subtitle" style="margin-top:10px">${esc(d.summary)}</div>${metaHtml(d,'cmeta-main')}
<div class="ctags">${tags(d)}</div>
<div class="cplats">${plats(d)}</div>
<div id="det-${d.id}" style="display:none">${detailHtml(d)}</div>
<div class="ops">${d.url?`<button class="installpill" onclick="window.open('${esc(d.url)}','_blank')" title="打开官网/下载页，快速安装">↗ 安装</button>`:''}
<button class="detailbtn" onclick="toggleDetail('${d.id}',this)">详情 ▾</button>
${hasNas(d)?`<span class="nasmark" title="${esc(d.nas)}">📦 已备份</span>`:''}</div></div>`).join('')+`</div>`}}
function mrowHtml(d){
return `<div class="mrow ${d.star?'starred':''}" data-id="${d.id}" onclick="if(Date.now()<_suppressClick)return;openDetail('${d.id}')" onkeydown="if(event.key==='Enter')openDetail('${d.id}')" role="button" tabindex="0">
${d.star?'<span class="mstarstamp" role="img" aria-label="已星标" title="已星标">★</span>':''}
${avatar(d)}<div class="mmid">
<div class="mline1"><span class="mname">${esc(d.name)}</span></div>
<div class="mline2"><span class="msummary">${esc(d.summary)}</span></div>
</div><span class="mchev">›</span></div>`}
let detailId=null,_detailScrollY=0,_detailPushed=false;
function canonUrl(u){try{let x=new URL(u);let host=x.hostname.toLowerCase().replace(/^www\./,'');
let path=x.pathname;try{path=decodeURIComponent(path)}catch(e){}
path=path.replace(/\/{2,}/g,'/').replace(/\/$/,'');
return{host,path,key:host+path+(x.search||'')}}catch(e){return{host:'',path:'',key:String(u||'').replace(/\/$/,'')}}}
function noteLinks(d){let out=[];
const main=d.url?canonUrl(d.url):null;
const re=/(https?:\/\/[^\s<；，。、）]+)/gi;let m;
while((m=re.exec(String(d.note||'')))){let t=m[0].replace(/[；，。、）)]+$/,'');
if(!t)continue;const c=canonUrl(t);
const isAnc=(a,b)=>a.host===b.host&&(a.path===''||b.path===a.path||b.path.startsWith(a.path+'/'));
if(main&&isAnc(main,c))continue;
if(out.some(o=>isAnc(o.c,c)))continue;
out=out.filter(o=>!isAnc(c,o.c));
let label=srcLabel(c.host);
const tail=c.path.split('/').filter(Boolean).pop()||'';
out.push({href:t,label,host:c.host,sub:c.host+(tail&&tail.length<=24?'/'+tail:''),c})}
return out}
function detailPageHtml(d){
const platsE=Object.entries(d.platforms||{});
const versions=[...new Set(platsE.map(([,v])=>v).filter(v=>v&&/\d/.test(v)))];
const platNames=platsE.map(([k])=>(PLAT_SHORT[k]||k).replace(/^\S+\s/,''));
const facts=[];
if(versions.length)facts.push(['版本',versions.join(' / ')]);
if(platNames.length)facts.push(['平台',platNames.length>=5?'全平台':platNames.join(' · ')]);
facts.push(['来源',d.source||'—']);
const links=noteLinks(d);
const bakLinks=links.filter(l=>l.label==='备份');
const hasBak=hasNas(d)||bakLinks.length>0;
facts.push(['备份',hasBak?'有':'无']);
if(d.category)facts.push(['分类',d.category]);
if(d.price)facts.push(['收费',d.price]);
if(d.size){const sm=String(d.size).match(/(\d+(?:\.\d+)?)\s*(KB|MB|GB|TB|B)\b/i);
if(sm){let cap=sm[1]+sm[2].toUpperCase();
let note=(String(d.size).slice(0,sm.index)+' '+String(d.size).slice(sm.index+sm[0].length))
.replace(/\s+/g,' ').replace(/^[\s，；：、·\-—()（）]+|[\s，；：、·\-—()（）]+$/g,'');
if(/(^|\s)约(\s|$)|约\s*起?$/.test(note)){note=note.replace(/(^|\s)约\s*起?(?=\s|$)|约\s*起?$/g,' ').replace(/\s+/g,' ').trim()}
facts.push(['大小',cap,[note,d.size_date].filter(Boolean).join(' · ')])}
else facts.push(['大小',d.size,d.size_date||''])}
facts.push(['授权',d.open_source?'开源':'闭源']);
let mainHost='';try{mainHost=new URL(d.url).hostname}catch(e){}
const mainLabel=!d.url?'':srcLabel(mainHost)==='链接'?'官网':srcLabel(mainHost);
const mainAct=mainLabel==='GitHub'?'看新版 ↗':'打开 ↗';
const row=(href,lb,sub,act)=>href?`<a class="dplink" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(href)}"><span class="lb">${lb}</span><span class="sub">${esc(sub)}</span><span class="act">${act}</span></a>`
:`<div class="dpnas"><span class="lb">${lb}</span><span class="sub">${esc(sub)}</span></div>`;
const bakSub=hasNas(d)?shortPath(d.nas):(bakLinks[0]?(bakLinks[0].sub||bakLinks[0].host):'');
const getRows=(d.url?row(d.url,mainLabel,mainHost,mainAct):'')
+(hasBak?row(bakLinks[0]?bakLinks[0].href:'','备份',bakSub,'打开 ↗'):'')
+links.filter(l=>l.label!=='备份').map(l=>row(l.href,l.label,l.sub||l.host,'打开 ↗')).join('');
return `<div class="dpbar"><button class="dpback" onclick="closeDetail()" aria-label="返回软件列表">‹ 软件</button></div>
<div class="dphead">${avatar(d)}<div class="dpheadmain"><div class="dptitlerow"><h3>${esc(d.name)}</h3>
<button class="star dpstar ${d.star?'on':''}" onclick="toggleStar('${d.id}')" title="星标" aria-label="星标">★</button>${isAuto(d)?'<span class="dpauto" title="自动收录" aria-label="自动收录"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.7 4.6L18 9.2l-4.3 1.6L12 15.4l-1.7-4.6L6 9.2l4.3-1.6z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg></span>':''}</div>
${d.summary?`<div class="dsummary">${esc(d.summary)}</div>`:''}</div></div>
<div class="dpfacts">${facts.map(([k,v,sub])=>{const w=[...String(v)].reduce((a,ch)=>a+(ch.charCodeAt(0)>255?2:1),0);
const fs=w<=7?13:w<=10?12:w<=13?11:10;
return `<div class="dpfact"><div class="k">${k}</div><div class="v" style="font-size:${fs}px" title="${esc(v)}">${esc(v)}</div>${sub?`<div class="sub" title="${esc(sub)}">${esc(sub)}</div>`:''}</div>`}).join('')}</div>
${getRows?`<div class="dpsec"><h4>下载</h4>${getRows}</div>`:''}
<div class="dpsec dpratesec"><div class="dprate"><h4>评分</h4>${rateHtml(d)}</div>${d.eval?`<div class="dpeval">${esc(d.eval)}${d.eval_date?' <span class="sub">'+esc(d.eval_date)+'</span>':''}</div>`:''}</div>
${platsE.length?`<div class="dpsec"><h4>平台版本</h4><div class="dpplats">${platsAll(d)}</div></div>`:''}
<div class="dpsec"><h4>标签</h4><div class="ctags">${tags(d)}</div></div>
${d.note?`<div class="dpsec"><h4>备注</h4><div class="dpnote" id="detailNote">${noteHtml(d.note,d)}</div></div>`:''}`}
function setParentFloat(hidden){try{if(window.parent!==window){
let el=window.parent.document.getElementById('mobFloat');
if(el)el.style.visibility=hidden?'hidden':''}}catch(e){}}
try{if(window.parent!==window){
window.parent.document.addEventListener('click',e=>{
if(e.target.closest&&e.target.closest('#bottomnav button'))setParentFloat(false)},true);
addEventListener('pagehide',()=>setParentFloat(false))}}catch(e){}
function openDetail(id){let d=DATA.find(x=>x.id===id);if(!d)return;detailId=id;
_detailScrollY=window.scrollY;$('detailBody').innerHTML=detailPageHtml(d);
let pg=$('detailPage');pg.classList.add('open');pg.scrollTop=0;
document.body.classList.add('noscroll');setParentFloat(true);
try{history.pushState({bmDetail:id},'');_detailPushed=true}catch(e){_detailPushed=false}}
function closeDetail(fromPop){if(!detailId)return;detailId=null;
$('detailPage').classList.remove('open');setParentFloat(false);
if(!$('moreFilters').classList.contains('open'))document.body.classList.remove('noscroll');
window.scrollTo(0,_detailScrollY);
if(_detailPushed&&!fromPop){_detailPushed=false;try{history.back()}catch(e){}}else _detailPushed=false}
addEventListener('popstate',()=>{if(detailId)closeDetail(true)});
function refreshDetail(){if(!detailId)return;let d=DATA.find(x=>x.id===detailId);
if(!d){closeDetail();return}
let st=$('detailPage').scrollTop;$('detailBody').innerHTML=detailPageHtml(d);
$('detailPage').scrollTop=st}
let _suppressClick=0,_lpTimer=null,_lpXY=null;
function closeRowMenu(){$('rowMenu').classList.remove('open');$('rowMenuBackdrop').classList.remove('show');
if(!$('detailPage').classList.contains('open')&&!$('moreFilters').classList.contains('open'))document.body.classList.remove('noscroll')}
function openRowMenu(id){let d=DATA.find(x=>x.id===id);if(!d)return;
$('rowMenu').innerHTML=`<div class="rmtitle">${esc(d.name)}</div>
<button class="rmitem" onclick="closeRowMenu();refreshItem('${d.id}')">↻ 重新抓取</button>`;
$('rowMenu').classList.add('open');$('rowMenuBackdrop').classList.add('show');document.body.classList.add('noscroll')}
document.addEventListener('pointerdown',e=>{if(!isMobile())return;
let row=e.target.closest&&e.target.closest('.mrow');if(!row)return;
_lpXY=[e.clientX,e.clientY];clearTimeout(_lpTimer);
_lpTimer=setTimeout(()=>{_suppressClick=Date.now()+800;
try{navigator.vibrate&&navigator.vibrate(12)}catch(err){}
openRowMenu(row.dataset.id)},550)});
document.addEventListener('pointermove',e=>{if(_lpXY&&Math.hypot(e.clientX-_lpXY[0],e.clientY-_lpXY[1])>12){
clearTimeout(_lpTimer);_lpXY=null}});
['pointerup','pointercancel'].forEach(ev=>document.addEventListener(ev,()=>{
clearTimeout(_lpTimer);_lpXY=null}));
document.addEventListener('contextmenu',e=>{if(isMobile()&&e.target.closest&&e.target.closest('.mrow'))e.preventDefault()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeRowMenu()});

/* 手机手势（同书签页）：点按详情、右滑打开官网/下载、左滑星标/改/删除、长按重新抓取 */
function closeSwipe(except){document.querySelectorAll('.mrow.swipe-open').forEach(el=>{if(el!==except){el.style.transform='';el.classList.remove('swipe-open');el.querySelector('.swipeacts')?.remove()}})}
function ensureActs(el,id){if(el.querySelector('.swipeacts'))return;
const d=DATA.find(x=>x.id===id);const starred=d&&d.star;
const box=document.createElement('div');box.className='swipeacts';
box.innerHTML=`<button type="button" class="sa-star"><span class="sa-ico">${starred?'☆':'⭐'}</span><span>${starred?'取消':'星标'}</span></button><button type="button" class="sa-edit"><span class="sa-ico">✎</span><span>改</span></button><button type="button" class="sa-del"><span class="sa-ico">🗑</span><span>删除</span></button>`;
box.querySelector('.sa-star').onclick=e=>{e.stopPropagation();closeSwipe();toggleStar(id)};
box.querySelector('.sa-edit').onclick=e=>{e.stopPropagation();closeSwipe();openEdit(id)};
box.querySelector('.sa-del').onclick=e=>{e.stopPropagation();closeSwipe();delItem(id)};
el.appendChild(box)}
let _sx=0,_sy=0,_cur=null,_curId=null,_dx=0,_locked=null;
document.addEventListener('touchstart',e=>{if(!isMobile())return;
const el=e.target.closest&&e.target.closest('.mrow');if(!el)return;
if(e.target.closest('.swipeacts'))return;
_cur=el;_curId=el.dataset.id;_sx=e.touches[0].clientX;_sy=e.touches[0].clientY;_dx=0;_locked=null;
closeSwipe(el)},{passive:true});
document.addEventListener('touchmove',e=>{if(!_cur)return;
const x=e.touches[0].clientX,y=e.touches[0].clientY,ddx=x-_sx,ddy=y-_sy;
if(!_locked){if(Math.abs(ddx)>10&&Math.abs(ddx)>Math.abs(ddy)*1.4){_locked='h';clearTimeout(_lpTimer)}
else if(Math.abs(ddy)>12){_locked='v';clearTimeout(_lpTimer);_cur=null;return}else return}
if(_locked!=='h')return;
e.preventDefault();_dx=Math.max(-156,Math.min(110,ddx));
_cur.classList.add('swiping');_cur.classList.remove('swipe-open');
if(_dx<-20)ensureActs(_cur,_curId);
_cur.style.transform=`translateX(${_dx}px)`;
let hint=_cur.querySelector('.swipehint');
if(_dx>24){if(!hint){hint=document.createElement('span');hint.className='swipehint';hint.textContent='↗ 打开';_cur.appendChild(hint)}
hint.style.left='-64px';hint.style.color='var(--accent)';hint.style.opacity=Math.min(1,_dx/80)}
else if(hint)hint.remove()},{passive:false});
function endSwipe(){if(!_cur)return;const el=_cur,id=_curId;_cur=null;
el.classList.remove('swiping');el.querySelector('.swipehint')?.remove();
if(_locked==='h'&&Math.abs(_dx)>8)_suppressClick=Date.now()+450;
if(_dx<=-64){el.classList.add('swipe-open');el.style.transform='translateX(-150px)';ensureActs(el,id)}
else if(_dx>=84){el.style.transform='';const d=DATA.find(x=>x.id===id);
if(d&&d.url)window.open(d.url,'_blank','noopener');else if(d)openDetail(id)}
else{el.classList.add('swipe-open');el.style.transform='';setTimeout(()=>{el.classList.remove('swipe-open');el.querySelector('.swipeacts')?.remove()},200)}
_dx=0;_locked=null}
document.addEventListener('touchend',endSwipe,{passive:true});
document.addEventListener('touchcancel',endSwipe,{passive:true});
document.addEventListener('touchstart',e=>{if(isMobile()&&!(e.target.closest&&e.target.closest('.mrow')))closeSwipe()},{passive:true});
async function toggleStar(id){DATA=(await api({action:'star',id})).items;render();refreshDetail()}
async function rate(id,n){let d=DATA.find(x=>x.id===id);let v=(d&&(d.rating||0)===n)?0:n;DATA=(await api({action:'rate',id,rating:v})).items;render();refreshDetail()}
async function delItem(id){let d=DATA.find(x=>x.id===id);if(!confirm('删除「'+d.name+'」？'))return;
DATA=(await api({action:'delete',id})).items;closeDetail();render()}
async function refreshItem(id){try{DATA=(await api({action:'refresh',id})).items;render();refreshDetail()}catch(e){toast(e.message)}}
function openAdd(preset){editing=null;$('dlgTitle').textContent='＋ 新增软件';
$('dlgBody').innerHTML=`<label>网址<span class="req" title="必填">*</span>（官网 / GitHub，自动抓名称、平台、包大小）</label><input id="f_url" name="bm-sw-add-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" required aria-required="true" placeholder="https://…" value="${esc(preset||'')}">
<label>一句话总结（可空，自动抓）</label><input id="f_summary" name="bm-sw-add-summary" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" placeholder="如：局域网互传，全平台">`;
$('dlgOk').textContent='添加';
$('dlgOk').onclick=async()=>{try{let d=await api({action:'add_url',url:$('f_url').value.trim(),summary:$('f_summary').value.trim()});
DATA=d.items;render();$('dlg').close();if(d.duplicate)toast('已经收藏过了，不用再存。')}catch(e){toast(e.message)}};
$('dlg').showModal()}
function openEdit(id){let d=DATA.find(x=>x.id===id);editing=d;$('dlgTitle').textContent='改软件（人工干预）';
let mf=new Set(d.manual_fields||[]);const mark=k=>mf.has(k)?' <span class="manual">人工改过，自动不覆盖</span>':'';
$('dlgBody').innerHTML=`
<label>名称${mark('name')}</label><input id="f_name" name="bm-sw-name" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.name)}">
<label>分类</label><select id="f_category">${[...CATS.slice(1),...(CATS.includes(d.category)?[]:[d.category])].map(c=>`<option ${c===d.category?'selected':''}>${c}</option>`).join('')}</select>
<label>总结（几个词）${mark('summary')}</label><input id="f_summary" name="bm-sw-summary" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.summary)}">
<label>标签（逗号分隔）${mark('tags')}</label><input id="f_tags" name="bm-sw-tags" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc((d.tags||[]).filter(t=>!['自动收录','待试','正在用','已弃用'].includes(t)).join(','))}">
<label>链接（官网/下载，快速安装直达）</label><input id="f_url" name="bm-sw-url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.url)}">
<label>平台 / 版本（只填有的，空着不显示）${mark('platforms')}</label>
<div class="platgrid">${Object.entries(PLAT).map(([k,v])=>`<label>${v}<input id="fp_${k}" name="bm-sw-plat-${k}" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc((d.platforms||{})[k]||'')}" placeholder="版本"></label>`).join('')}</div>
<label>收费</label><input id="f_price" name="bm-sw-price" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.price)}">
<label>来源</label><select id="f_source">${['官网','开源','论坛分享'].map(s=>`<option ${s===d.source?'selected':''}>${s}</option>`).join('')}</select>
<label>包大小 / 快照日期</label><input id="f_size" name="bm-sw-size" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.size)}"><input id="f_size_date" name="bm-sw-size-date" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.size_date)}" placeholder="2026-12-19" style="margin-top:6px">
<label>NAS 安装包关联</label><input id="f_nas" name="bm-sw-nas" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.nas)}">
<label>备注</label><input id="f_note" name="bm-sw-note" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-form-type="other" readonly onfocus="this.removeAttribute('readonly')" value="${esc(d.note)}">
<label><input type="checkbox" id="f_open" ${d.open_source?'checked':''} style="width:auto"> 开源
<input type="checkbox" id="f_star" ${d.star?'checked':''} style="width:auto"> 星标</label>`;
$('dlgOk').textContent='保存';
$('dlgOk').onclick=async()=>{let plats={};Object.keys(PLAT).forEach(k=>{let v=$('fp_'+k).value.trim();if(v)plats[k]=v});
let item={id:d.id,name:$('f_name').value,category:$('f_category').value,summary:$('f_summary').value,
tags:$('f_tags').value,url:$('f_url').value,platforms:plats,price:$('f_price').value,
source:$('f_source').value,status:d.status,size:$('f_size').value,
size_date:$('f_size_date').value,nas:$('f_nas').value,note:$('f_note').value,
open_source:$('f_open').checked,star:$('f_star').checked,rating:d.rating||0};
try{DATA=(await api({action:'save',item})).items;render();refreshDetail();$('dlg').close()}catch(e){toast(e.message)}};
$('dlg').showModal()}

/* 搜索框粘贴链接自动识别添加（与书签页一致）：粘贴完整链接弹快速添加并预填，普通关键词正常搜索 */
let _sqPrev='';
function handleSoftPaste(text){const m=String(text||'').match(/https?:\/\/[^\s<>"'，。；、）】]+|(?:[a-z0-9-]+\.)+(?:com|cn|net|org|io|top|xyz|dev|app|me|cc|tv|co|site|online|info|biz|gov|edu|ai|so|do)(?:\/[^\s<>"'，。；、）】]*)?/i);
if(!m||$('dlg').open)return false;let u=m[0].replace(/[.,;:!?，。；：！？、)）\]}>]+$/,'');
if(!/^https?:\/\//i.test(u))u='https://'+u;
const dup=DATA.find(d=>String(d.url||'').replace(/\/$/,'')===u.replace(/\/$/,''));
$('q').value='';_sqPrev='';render();
if(dup){toast('已经收藏过了，不用再存。');return true}
openAdd(u);return true}
$('q').addEventListener('paste',e=>{const t=(e.clipboardData||window.clipboardData)?.getData('text')||'';
if(handleSoftPaste(t)){e.preventDefault();e.stopPropagation()}});
$('q').addEventListener('beforeinput',e=>{if(e.inputType==='insertFromPaste'&&e.data&&handleSoftPaste(e.data))e.preventDefault()});
$('q').addEventListener('input',e=>{const v=$('q').value,delta=v.length-_sqPrev.length;_sqPrev=v;
if(e.inputType==='insertFromPaste'||delta>=12)handleSoftPaste(v)});
load();
</script></body></html>
"""
SOFTWARE_PAGE = SOFTWARE_PAGE.replace('__MARKWAY_VERSION__', 'v' + VERSION)
