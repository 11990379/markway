import html as _html, json, os, re, secrets, threading, time
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
from .config import *
from .store import *
from .tree import *

NOTE_MAX = 100  # 备注短：一句话总结用途，参与搜索不能太长

# 与前端 extractUrls 同口径：裸域名/端口/内网地址/中文域名都认
_URL_SUFFIX = ('com|cn|net|org|io|xyz|top|me|cc|tv|co|app|dev|site|online|info|biz|gov|edu|'
    'club|vip|store|tech|ai|so|la|fm|gg|sh|ac|uk|jp|kr|de|fr|do|wiki|blog|news|pro|name|'
    'mobi|asia|tel|int|mil|museum|travel|jobs|cat|post|geo|wang|ren|xin|pub|red|kim|life|'
    'world|today|live|video|games|group|zone|city|cool|fun|space|website|host|press|social|'
    'network|systems|solutions|company|center|agency|digital|media|design|studio|works|tools|'
    'cloud|email|link|click|download|stream|chat|date|loan|men|party|racing|review|science|'
    'trade|webcam|win|bid|faith|accountant|cricket|work|ninja|rocks|guru|expert|gifts|land|'
    'house|homes|properties|rentals|estate|builders|construction|contractors|plumbing|repair|'
    'cleaning|care|health|clinic|dental|doctor|hospital|school|college|university|academy|'
    'training|courses|education|family|kids|baby|toys|pets|dog|cat|fish|farm|garden|flowers|'
    'food|recipes|restaurant|cafe|bar|pub|beer|wine|coffee|pizza|kitchen|fitness|yoga|run|bike|'
    'car|cars|auto|motorcycles|boats|flights|hotels|vacations|tours|guide|reviews|support|help|'
    'faq|中国|公司|网络|在线|网址|商城|店铺|集团|科技|娱乐|游戏|时尚|食品|健康|教育|旅游|'
    '新闻|博客|论坛|社区|信息|服务|中心|平台|品牌|购物|酒店|餐厅|咖啡|啤酒|中文|公益|政务|'
    '军事|移动|联通|电信')
_URL_TAIL = r'(?::\d{1,5})?(?:[/?#][^\s<>"\'，。；、）】》」]*)?'
_URL_RE = re.compile(
    r'(?:https?://|www\.)[^\s<>"\'，。；、）】》」]+'
    r'|(?<![A-Za-z0-9_@./-])(?:localhost|(?:[a-z0-9\u3400-\u9fff](?:[a-z0-9\u3400-\u9fff-]*[a-z0-9\u3400-\u9fff])?\.)+(?:local|lan|home|internal)'
    r'|(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})'
    r'|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})' + _URL_TAIL +
    r'|(?<![A-Za-z0-9_@./-])(?:[a-z0-9\u3400-\u9fff](?:[a-z0-9\u3400-\u9fff-]*[a-z0-9\u3400-\u9fff])?\.)+(?:'
    + _URL_SUFFIX + r')(?![A-Za-z0-9_-]|\.[a-z]{2,})' + _URL_TAIL,
    re.I)

def _normalize_url(u):
    u = re.sub(r'[.,;:!?，。；：！？、)）\]}>]+$', '', (u or '').strip())
    if not u:
        return ''
    if re.match(r'^https?://', u, re.I):
        out = u
    else:
        host = re.sub(r':\d+$', '', u.split('/')[0].split('?')[0].split('#')[0]).lower()
        local = (host == 'localhost' or re.search(r'\.(local|lan|home|internal)$', host)
                 or re.match(r'^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)', host))
        out = ('http://' if local else 'https://') + u
    if not re.match(r'^https?://[^\s]+$', out, re.I):
        return ''
    if re.match(r'^https?://\d+\.\d+\.\d+$', out, re.I):
        return ''
    return out

def extract_urls_pos(text):
    """返回 [(规范化链接, 原文片段, 起, 止)]，与前端 extractUrls 同口径。"""
    out, seen = [], set()
    for m in _URL_RE.finditer(text or ''):
        u = _normalize_url(m.group(0))
        if u and u not in seen:
            seen.add(u)
            out.append((u, m.group(0), m.start(), m.end()))
    return out

# ---------- 多链接拆分 + 短链接解析 ----------
# 一条消息可带多个链接（如微博复制的「名称：短链」逐行列表）：逐条拆开、
# 名称作标题、短链解析成最终地址再存，不再只收第一条、其余塞备注截断。
COLLECT_MAX = 50
_SHORT_HOSTS = {'t.cn', 'url.cn', 'dwz.cn', 'bit.ly', 'tinyurl.com', 'goo.gl',
                'ow.ly', 'is.gd', 'v.gd', 'rebrand.ly', 'rb.gy', 's.id', 'x.co'}

def _host(url):
    return (urlparse(url or '').hostname or '').lower().removeprefix('www.')

def _interstitial_target(body):
    """短链中间页（如微博 t.cn「将要访问」页）里抠最终地址。"""
    m = re.search(r'id=["\']textline["\'][^>]*>(.*?)</', body, re.I | re.S)
    cands = []
    if m:
        cands.append(re.sub(r'<[^>]+>', '', m.group(1)).strip())
    cands += re.findall(r'(?:url=|location(?:\.href)?\s*=\s*["\'])(https?://[^\s"\'<>]+)', body, re.I)
    cands += re.findall(r'class=["\'][^"\']*desc-overflow[^"\']*["\'][^>]*>\s*(https?://[^\s<]+)', body, re.I)
    for c in cands:
        u = _normalize_url(_html.unescape(c.strip()))
        if u and _host(u) not in _SHORT_HOSTS:
            return u
    return ''

def resolve_short_url(url, timeout=5):
    """已知短链域名才解析：跟随跳转，中间页再抠目标；失败原样返回。"""
    if _host(url) not in _SHORT_HOSTS:
        return url
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36',
            'Accept-Language': 'zh-CN,zh;q=0.9'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            final = r.geturl() or url
            if _host(final) not in _SHORT_HOSTS and norm_url(final) != norm_url(url):
                return _normalize_url(final) or url
            body = r.read(262144).decode(r.headers.get_content_charset() or 'utf-8', errors='replace')
        return _interstitial_target(body) or url
    except urllib.error.HTTPError as e:
        loc = (e.headers or {}).get('Location', '') if e.headers else ''
        u = _normalize_url(loc)
        return u if u and _host(u) not in _SHORT_HOSTS else url
    except Exception:
        return url

def _clean_label(seg):
    """链接前的名称：取最后一行，去编号/项目符号/尾冒号；太长不像名称则弃。"""
    s = re.split(r'[\n\r；;]', seg or '')[-1]
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(?:)', '', s)
    s = re.sub(r'^(?:[-*•·、，,]\s*|\d+\s*[.、)）]\s*)', '', s)
    s = s.strip(' \t:：-—·,，。;；')
    if not s or len(s) > 60 or 'http' in s.lower():
        return ''
    return s

def parse_collect_items(text, url_field='', title_field=''):
    """拆成 [{url(原始), raw, label, note}]；名称在链接前，备注在链接后同行。"""
    text = re.sub(r'^', '', (text or '').strip())
    found = extract_urls_pos(text)[:COLLECT_MAX]
    items, seen = [], set()
    for i, (url, raw, start, end) in enumerate(found):
        if norm_url(url) in seen:
            continue
        seen.add(norm_url(url))
        prev_end = found[i - 1][3] if i else 0
        label = _clean_label(text[prev_end:start])
        nxt = found[i + 1][2] if i + 1 < len(found) else len(text)
        post = text[end:nxt]
        if i + 1 < len(found):
            # 下一条名称在下一行：备注只取本行剩余；同行则整段是下一条名称
            post = post.split('\n')[0] if '\n' in post else ''
        note = re.sub(r'\s+', ' ', post).strip(' \t:：-—·,，。;；')[:NOTE_MAX]
        items.append({'url': url, 'raw': raw, 'label': label, 'note': note})
    uf = _normalize_url(url_field or '')
    if uf and norm_url(uf) not in seen:
        items.insert(0, {'url': uf, 'raw': uf, 'label': '', 'note': ''})
        items = items[:COLLECT_MAX]
    if title_field and items:
        items[0]['label'] = re.sub(r'\s+', ' ', title_field).strip()[:200]
    if len(items) == 1 and not items[0]['note']:
        items[0]['note'] = _collect_note(text, items[0]['raw'])
    return items

def _prepare_items(items):
    """并行解析短链 + 抓标题（有名称的不抓，名称即标题）；回填 url/title。"""
    def prep(it):
        final = resolve_short_url(it['url'])
        it['original_url'] = it['url']
        it['url'] = final
        title = it.get('label') or ''
        if not title:
            title = _fetch_title_quick(final, wait=4)
            if title:
                title = clean_title(title, final) or title
        host = _host(final)
        if not title or _host(title) in _SHORT_HOSTS or title.lower() in _SHORT_HOSTS:
            title = host or final
        it['title'] = title[:200]
        # 单条时备注若以已用作标题的名称开头，去掉避免重复
        if it.get('label') and it['title'] == it['label'] and it.get('note', '').startswith(it['label']):
            it['note'] = it['note'][len(it['label']):].strip(' \t:：-—·,，。;；')[:NOTE_MAX]
        return it
    if len(items) <= 1:
        return [prep(it) for it in items]
    with ThreadPoolExecutor(max_workers=min(8, len(items))) as ex:
        return list(ex.map(prep, items))

def collect_preview(text):
    """页面添加弹窗批量预览：拆分+解析+逐条标题，不落盘。"""
    items = _prepare_items(parse_collect_items(str(text or '')[:8000]))
    return [{'url': it['url'], 'original_url': it['original_url'],
             'title': it['title'], 'label': it.get('label', '')} for it in items]


__all__ = ['extract_urls_pos', 'parse_collect_items', 'collect_preview', 'resolve_short_url']
