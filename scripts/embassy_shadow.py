#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EMBASSY_SHADOW (02.01.2027, решение Мии «Да подключи») - теневой замер
официальных предупреждений безопасности посольств США и рекомендаций
Госдепартамента по поездкам.

ЗАЧЕМ. 2 января дипмиссия США в Турции перевела 4 учреждения на минимальный
персонал - Atlas узнал об этом не из ленты. До подключения в ленту нужно знать:
какие ленты посольств доступны с раннеров, сколько сообщений в сутки, какая доля
предупреждений безопасности против рутины (часы работы, праздники, выборы).

ЧТО ДЕЛАЕТ. Пробует RSS сайтов посольств США (несколько вариантов адреса на
страну) и ленту рекомендаций travel.state.gov. Классифицирует заголовки:
security (Security Alert, Demonstration Alert, Alert), advisory (Travel
Advisory), routine (Routine Message, Holiday, часы работы). Копит записи
за 14 дней по ссылке. Пишет docs/_embassy_shadow.json.
ЛЕНТУ НЕ МЕНЯЕТ: событий не создаёт, на EWS/GRI не влияет.

НАГРУЗКА. Пропуск, если отчёт свежее 2 часов; бюджет 60 с; 6 запросов параллельно.
Откат: убрать шаг из workflow или EMBASSY_SHADOW = False.
"""
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

EMBASSY_SHADOW = True
OUT = os.path.join(os.path.dirname(__file__), '..', 'docs', '_embassy_shadow.json')
MIN_AGE_H = 2
BUDGET_S = 60
KEEP_DAYS = 14
UA = {'User-Agent': 'AtlasSignals-embassy-shadow/1.0 (+https://a-atlas.com)'}

# Страны Atlas с повышенным вниманием: Турция, Залив, Израиль, Кипр, Кавказ, Центральная Азия, Россия.
COUNTRIES = ['tr', 'ae', 'il', 'cy', 'sa', 'qa', 'bh', 'kw', 'om', 'jo', 'iq', 'lb', 'eg',
             'az', 'am', 'ge', 'kz', 'uz', 'ru', 'ua', 'gr']
PATHS = ['/category/alert/feed/', '/category/security-alert/feed/', '/feed/']
STATE_FEEDS = {'travel_advisories': 'https://travel.state.gov/_res/rss/TAsTWs.xml'}

RX_SEC = re.compile(r'security alert|demonstration alert|emergency alert|health alert|\balert\b', re.I)
RX_ADV = re.compile(r'travel advisory', re.I)
RX_ROUT = re.compile(r'routine message|holiday|closure for|hours|closed on|election|voting|tax|passport|visa appointment', re.I)


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def _fresh_enough():
    try:
        d = json.load(open(OUT, encoding='utf-8'))
        ts = datetime.fromisoformat(d.get('дата'))
        return datetime.now(timezone.utc) - ts < timedelta(hours=MIN_AGE_H)
    except Exception:
        return False


def _kind(title):
    t = title or ''
    if RX_ROUT.search(t) and not re.search(r'security alert', t, re.I):
        return 'routine'
    if RX_ADV.search(t):
        return 'advisory'
    if RX_SEC.search(t):
        return 'security'
    return 'other'


def _parse(raw):
    out = []
    root = ET.fromstring(raw)
    for it in root.iter('item'):
        title = (it.findtext('title') or '').strip()
        link = (it.findtext('link') or '').strip()
        pub = it.findtext('pubDate') or ''
        try:
            pub_iso = parsedate_to_datetime(pub).astimezone(timezone.utc).isoformat()
        except Exception:
            pub_iso = ''
        cats = [c.text for c in it.findall('category') if c.text]
        out.append({'title': title, 'link': link, 'pub': pub_iso, 'cats': cats[:6]})
    return out


def _probe_country(cc, deadline):
    tried = []
    for p in PATHS:
        if time.time() > deadline:
            break
        url = 'https://%s.usembassy.gov%s' % (cc, p)
        try:
            st, raw = _get(url)
            items = _parse(raw)
            tried.append({'url': url, 'status': st, 'items': len(items)})
            if items:
                return cc, url, items, tried
        except Exception as e:
            tried.append({'url': url, 'error': type(e).__name__ + ': ' + str(e)[:80]})
    return cc, None, [], tried


def main():
    if not EMBASSY_SHADOW:
        print('[EMBASSY_SHADOW] выключен'); return
    if _fresh_enough():
        print('[EMBASSY_SHADOW] отчёт свежее %d ч - пропуск' % MIN_AGE_H); return
    now = datetime.now(timezone.utc)
    deadline = time.time() + BUDGET_S
    try:
        prev = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        prev = {}
    store = {x['link']: x for x in prev.get('записи', []) if x.get('link')}
    sources = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_probe_country, cc, deadline) for cc in COUNTRIES]
        for f in as_completed(futs):
            cc, url, items, tried = f.result()
            sources[cc] = {'лента': url, 'попытки': tried, 'записей_в_ленте': len(items)}
            for x in items:
                if not x['link']:
                    continue
                k = _kind(x['title'])
                rec = store.get(x['link']) or {'first_seen': now.isoformat()}
                rec.update({'cc': cc.upper(), 'source': 'US Embassy ' + cc.upper(), 'kind': k, **x})
                store[x['link']] = rec
    for name, url in STATE_FEEDS.items():
        try:
            st, raw = _get(url)
            items = _parse(raw)
            sources[name] = {'лента': url, 'status': st, 'записей_в_ленте': len(items)}
            for x in items:
                if not x['link']:
                    continue
                rec = store.get(x['link']) or {'first_seen': now.isoformat()}
                rec.update({'cc': '', 'source': 'travel.state.gov', 'kind': 'advisory', **x})
                store[x['link']] = rec
        except Exception as e:
            sources[name] = {'лента': url, 'error': type(e).__name__ + ': ' + str(e)[:80]}
    cut = now - timedelta(days=KEEP_DAYS)

    def _ts(r):
        try:
            return datetime.fromisoformat(r.get('pub') or r.get('first_seen'))
        except Exception:
            return now
    recs = [r for r in store.values() if _ts(r) >= cut]
    recs.sort(key=_ts, reverse=True)
    d24 = [r for r in recs if _ts(r) >= now - timedelta(hours=24)]
    cnt = lambda rs, k: sum(1 for r in rs if r.get('kind') == k)
    rep = {
        'дата': now.isoformat(),
        'назначение': 'shadow: предупреждения посольств США и рекомендации Госдепартамента; лента Atlas не меняется',
        'доступные_ленты': sorted(k for k, v in sources.items() if v.get('лента') and (v.get('записей_в_ленте') or 0) > 0),
        'недоступные': sorted(k for k, v in sources.items() if not (v.get('записей_в_ленте') or 0)),
        'за_24ч': {'всего': len(d24), 'security': cnt(d24, 'security'), 'advisory': cnt(d24, 'advisory'),
                   'routine': cnt(d24, 'routine'), 'other': cnt(d24, 'other')},
        'за_14д': {'всего': len(recs), 'security': cnt(recs, 'security'), 'advisory': cnt(recs, 'advisory'),
                   'routine': cnt(recs, 'routine'), 'other': cnt(recs, 'other')},
        'источники': sources,
        'записи': recs[:600],
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(rep, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('[EMBASSY_SHADOW] лент: %d доступно, %d недоступно; 24ч: %s' % (
        len(rep['доступные_ленты']), len(rep['недоступные']), rep['за_24ч']))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('[EMBASSY_SHADOW] ошибка: %s' % e)
