"""Общий помощник для SOURCE_*_SHADOW (16.12.2026): загрузка ленты теми же заголовками, что у fetch_tech_rss, разбор RSS/Atom,
отчёт о статусе. В production ничего не добавляет."""
import re
import time
import xml.etree.ElementTree as ET

UAS = [{'User-Agent': 'Mozilla/5.0 (compatible; Googlebot/2.1)'}, {'User-Agent': 'feedparser/6.0'},
       {'User-Agent': 'ArchiveBot/2.0 (+https://secrett-archive.com)'},
       {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}]


def hourly(fe):
    """Сетевые проверки - 1 раз в час (прогон в первые 20 минут часа), чтобы не удлинять каждый прогон."""
    now = str(getattr(fe, '_SHADOW_NOW', '') or '')
    m = re.search(r'T\d\d:(\d\d)', now)
    return (int(m.group(1)) < 20) if m else True


def probe(fe, url, limit=20, uas=None):
    t0 = time.time()
    data, ua_ok, tried = None, None, []
    for h in (uas or UAS[:2]):
        try:
            data = fe.fetch_url(url, headers=h, timeout=8)
        except Exception as ex:
            data = None
            tried.append('%s: %s' % (h['User-Agent'][:20], str(ex)[:60]))
        if data:
            ua_ok = h['User-Agent'][:40]
            break
        tried.append('%s: пусто' % h['User-Agent'][:20])
    res = {'url': url, 'получено': bool(data), 'заголовок_браузера': ua_ok, 'попытки': tried if not data else None,
           'секунд': round(time.time() - t0, 1), 'записей': 0, 'последние': []}
    if not data:
        return res, []
    items = []
    try:
        if isinstance(data, bytes):
            data = data.decode('utf-8', 'replace')
        root = ET.fromstring(data.encode('utf-8') if isinstance(data, str) else data)
        ns = {'atom': 'http://www.w3.org/2005/Atom'}
        for it in root.findall('.//item')[:limit]:
            items.append({'title': (it.findtext('title') or '').strip(), 'date': (it.findtext('pubDate') or '').strip(),
                          'desc': re.sub(r'<[^>]+>', ' ', it.findtext('description') or '')[:200]})
        for it in root.findall('atom:entry', ns)[:limit]:
            items.append({'title': (it.findtext('atom:title', namespaces=ns) or '').strip(),
                          'date': (it.findtext('atom:published', namespaces=ns) or it.findtext('atom:updated', namespaces=ns) or '').strip(),
                          'desc': re.sub(r'<[^>]+>', ' ', it.findtext('atom:summary', namespaces=ns) or '')[:200]})
    except Exception as ex:
        res['ошибка_разбора'] = str(ex)[:120]
        res['начало_ответа'] = str(data)[:160]
    res['записей'] = len(items)
    res['последние'] = [{'title': i['title'][:110], 'date': i['date'][:31]} for i in items[:5]]
    return res, items
