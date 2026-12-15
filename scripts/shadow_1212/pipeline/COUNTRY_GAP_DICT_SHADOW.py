"""COUNTRY_GAP_DICT_SHADOW (15.12.2026, Мия, аудит ленты 15.12 вечер пп.2-3). Только shadow: страна в production
не меняется.

Видимые карточки без страны, где заголовок однозначно указывает одну страну по словарю:
- российские органы и лица под санкциями ЕС/Великобритании/США (Кириенко, Проханов, Readovka, Совет Думы, Госдума,
  администрация президента России, «российск…» как объект санкций) - RU;
- Гаити (гаитянск…, Карфур), Пудукоттай и другие округа Тамилнада - IN; хуситы + саудовский удар - YE.
Страна не назначается при совпадении двух и более стран."""
import re

VERSION = 'COUNTRY_GAP_DICT_SHADOW v1 (15.12.2026)'
SANC = re.compile(r'санкц\w*|санкционн\w*|ограничени\w+|запрет\w*', re.I)
DICT = [
    ('RU', re.compile(r'Кириенк\w*|Проханов\w*|Readovka|Совет\w* Думы|Госдум\w*|\bГД РФ\b|Администраци\w+ президента России|'
                      r'кремлев\w+ чиновник\w*|кремлёв\w+ чиновник\w*|российск\w+ спутников\w+|турвиз\w* россиян\w*|'
                      r'против (?:России|российск\w+)', re.I), 'российский орган, лицо или объект санкций в заголовке'),
    ('HT', re.compile(r'Гаити|гаитянск\w*|Порт-о-Пренс\w*', re.I), 'Гаити в заголовке'),
    ('IN', re.compile(r'Пудукоттай\w*|Ченна\w+|Мадура\w+|Коимбатур\w*|Тиручирапалл\w*|Салем\w*', re.I), 'округ или город Индии'),
    ('YE', re.compile(r'(?=.*хусит)(?=.*(?:саудовск\w+ удар|удар\w* Саудовск))', re.I | re.S), 'хуситы о саудовском ударе - Йемен'),
]


def run(events, fe):
    rows = []
    for e in events:
        if e.get('feed_visible') is not True or e.get('country_code'):
            continue
        t = e.get('title') or ''
        hits = {}
        for cc, rx, why in DICT:
            if cc == 'RU' and not SANC.search(t) and not re.search(r'Дум', t):
                continue
            if rx.search(t):
                hits[cc] = why
        if len(hits) != 1:
            if hits:
                rows.append({'id': e.get('id'), 'title': t[:130], 'индекс': e.get('severity'), 'предложение': None,
                             'основание': 'несколько стран: ' + ', '.join(sorted(hits))})
            continue
        cc, why = hits.popitem()
        rows.append({'id': e.get('id'), 'title': t[:130], 'индекс': e.get('severity'), 'домен': e.get('domain'),
                     'предложение': cc, 'основание': why})
    return {'версия': VERSION, 'предложено': sum(1 for r in rows if r['предложение']), 'карточки': rows}
