import base64, gzip, hashlib, hmac, html, json, os, re, secrets, struct, sys, threading, time, zlib
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, parse_qsl, urlencode, quote
from .config import *

def _fetch_json(url, timeout=12, referer='https://www.nmc.cn/'):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36', 'Referer': referer})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))

def _weather_fetch(lat, lon, city, admin, district=''):
    """天气聚合：Open-Meteo 多模式预报(ECMWF等) + CAMS 空气质量 + 中央气象台官方预警；失败时中央气象台站点备用。
    三路互不依赖，并行抓取，冷启动不再串行等 9 秒。"""
    out = {'source': 'Open-Meteo 多模式预报 · 中央气象台预警', 'warnings': []}
    def _aqi():
        try:
            a = _fetch_json('https://air-quality-api.open-meteo.com/v1/air-quality?latitude=%s&longitude=%s'
                            '&current=us_aqi,pm2_5,pm10&timezone=Asia%%2FShanghai' % (lat, lon))
            out['aqi'] = a.get('current')
        except Exception:
            pass
    def _warnings():
        city_core = (city or '').rstrip('市')
        dist_core = (district or '').rstrip('区县市')
        if not (city_core or dist_core or admin):
            return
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
    _threads = [threading.Thread(target=f, daemon=True) for f in (_aqi, _warnings)]
    for t in _threads: t.start()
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
    for t in _threads: t.join()
    out['fetched_at'] = int(time.time())
    return out

def _cache_swr(cache, key, ttl, fetch):
    """新鲜直接回；过期先回旧值、后台刷新（stale-while-revalidate），新标签页不等上游。"""
    hit = cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    if hit:
        tag = (id(cache), key)
        with _CACHE_REFRESH_LOCK:
            if tag not in _CACHE_REFRESHING:
                _CACHE_REFRESHING.add(tag)
                def _refresh():
                    try:
                        out = fetch()
                        cache[key] = (time.time() - (ttl - 300 if out.get('error') else 0), out)
                    except Exception:
                        pass
                    finally:
                        with _CACHE_REFRESH_LOCK:
                            _CACHE_REFRESHING.discard(tag)
                threading.Thread(target=_refresh, daemon=True).start()
        return hit[1]
    out = fetch()
    cache[key] = (time.time() - (ttl - 300 if out.get('error') else 0), out)
    return out

def weather_payload(lat, lon, city, admin, district=''):
    key = (round(lat, 2), round(lon, 2), city, district)
    return _cache_swr(WEATHER_CACHE, key, 1800,
                      lambda: _weather_fetch(lat, lon, city, admin, district))

def _hotlist_fetch(source):
    """热榜服务端抓取：微博/知乎/百度/头条/IT之家，失败返回 error 不编造。
    吾爱破解(403)/赚客吧(证书链不全)/V2EX(连接重置) VPS 实测不稳，按锦上添花原则不硬抓。"""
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
        return out
    now=int(time.time()); out = {'source': label, 'items': items[:30], 'fetched_at': now, 'updated': now}
    if not items: out['error'] = f'{label}暂时抓不到，稍后再试'
    return out

def hotlist_payload(source):
    # 服务端缓存10分钟，过期先回旧值后台刷新；失败只缓存5分钟（_cache_swr 内处理）
    return _cache_swr(HOT_CACHE, source, 600, lambda: _hotlist_fetch(source))


__all__ = ['_fetch_json', '_weather_fetch', '_cache_swr', 'weather_payload', '_hotlist_fetch', 'hotlist_payload']
