"""ROAD_ACCIDENT_SOCIAL_SHADOW (15.12.2026, Мия, аудит ленты 15.12 п.3). Только shadow: домен, страна, индекс
в production не меняются.

ДТП и транспортные аварии с жертвами - домен «Социум», а не «Геополитика». Страна - по региону из заголовка
(штаты Индии, провинции и т.п.), без страны по умолчанию. Военные «столкновения» не затрагиваются."""
import re

VERSION = 'ROAD_ACCIDENT_SOCIAL_SHADOW v1 (15.12.2026)'
ROAD = re.compile(r'\bДТП\b|столкновени\w+\s+(?:мини-)?(?:грузовик\w*|автобус\w*|автомобил\w*|легков\w+|фур\w*|маршрутк\w*|темпо|тук-тук\w*)|'
                  r'(?:автобус|грузовик|мини-грузовик|маршрутк\w*|фур\w*)\s+(?:упал\w*|перевернул\w*|сорвал\w*|врезал\w*|столкнул\w*)|'
                  r'авари\w+\s+(?:автобус\w*|грузовик\w*|на трассе|на дороге)', re.I)
MIL = re.compile(r'военн\w+|боев\w+|вооружённ\w+|вооруженн\w+|армии|войск\w*', re.I)
REGION = {'IN': r'Карнатак\w*|Махараштр\w*|Уттар-Прадеш\w*|Бихар\w*|Раджастхан\w*|Тамилнад\w*|Тамил-Наду|Керал\w*|Гуджарат\w*|'
                r'Телангана\w*|Андхра-Прадеш\w*|Одиш\w*|Мадхья-Прадеш\w*|Ассам\w*|Джаркханд\w*|Харьян\w*|Химачал-Прадеш\w*|'
                r'Уттаракханд\w*|Западн\w+ Бенгали\w*|Инди[яи]\b',
          'PK': r'Белуджистан\w*|Синд\w*|Хайбер-Пахтунхв\w*|Пакистан\w*', 'NG': r'Нигери\w*', 'KE': r'Кени\w*',
          'BD': r'Бангладеш\w*', 'NP': r'Непал\w*', 'EG': r'Египт\w*|Египет', 'ZA': r'ЮАР\b', 'MX': r'Мексик\w*',
          'BR': r'Бразили\w*', 'PE': r'Перу\b', 'BO': r'Боливи\w*', 'RU': r'Росси\w*'}


def run(events, fe):
    rows = []
    for e in events:
        if not (e.get('feed_visible') or e.get('context_only')):
            continue
        t = e.get('title') or ''
        if not ROAD.search(t) or MIL.search(t):
            continue
        hits = {cc for cc, rx in REGION.items() if re.search(rx, t)}
        cc = hits.pop() if len(hits) == 1 else None
        cur_d, cur_c = e.get('domain'), e.get('country_code') or None
        if cur_d == 'social' and (cc is None or cc == cur_c):
            continue
        rows.append({'id': e.get('id'), 'title': t[:130], 'лента': bool(e.get('feed_visible')), 'индекс': e.get('severity'),
                     'домен_сейчас': cur_d, 'домен_предложение': 'social', 'страна_сейчас': cur_c,
                     'страна_предложение': cc if cc and cc != cur_c else None,
                     'основание_страны': ('регион в заголовке' if cc else 'регион не найден - страна не назначается')})
    return {'версия': VERSION, 'предложено': len(rows), 'карточки': rows}
