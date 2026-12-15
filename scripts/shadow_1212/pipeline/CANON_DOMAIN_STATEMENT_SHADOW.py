"""CANON_DOMAIN_STATEMENT_SHADOW (15.12.2026, Мия, п.3 после разбора «Зеленский 92»). Только shadow: домены
в production и на сайте не меняются.

Радар и аналитика берут канонический домен (canon_domain), если он есть. У заявлений канонический тип ставится по
одному слову («блэкаут» → Технологии, «энергоблэкаут»), хотя карточка - политическое заявление. Правило-кандидат:
если карточка - заявление (классы S1-S4) и канонический домен отличается от домена ленты, на радаре остаётся домен
ленты."""
import importlib.util
import os

VERSION = 'CANON_DOMAIN_STATEMENT_SHADOW v1 (15.12.2026)'


def _sb():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STATEMENT_BASE_INDEX_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sb_for_canon', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    sb = _sb()
    rows = []
    for e in events:
        cd, d = e.get('canon_domain'), e.get('domain')
        if not cd or cd == d or not e.get('canon_type') or e.get('canon_type') == 'unknown':
            continue
        cls = sb.classify(e)
        if not cls:
            continue
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:130], 'лента': e.get('feed_visible') is True,
                     'индекс': e.get('severity'), 'класс': cls, 'домен_ленты': d, 'домен_радара_сейчас': cd,
                     'канонический_тип': e.get('canon_type'), 'по_слову': e.get('canon_reason'),
                     'предложение_радар': d})
    return {'версия': VERSION, 'предложено': len(rows), 'карточки': rows}
