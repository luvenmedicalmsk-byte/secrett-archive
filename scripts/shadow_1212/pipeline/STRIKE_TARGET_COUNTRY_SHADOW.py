"""STRIKE_TARGET_COUNTRY_SHADOW (15.12.2026, Мия, аудит ленты 15.12 п.3). Только shadow: страна, точка и индекс
в production не меняются.

Удар по другой стране: страной события должна быть страна места удара, а не страна стороны, которая его нанесла.
Пример: «…авиаудар Саудовской Аравии, в результате которого погибли 57 человек — Йемен» - сейчас SA, место - YE.
Место удара берётся только из заголовка: 1) хвост после тире («— Йемен»); 2) «по/в/на <место>» после слова удара.
Предложение - только если текущая страна совпадает со стороной удара (найдена в заголовке) и отличается от места.
Если место не названо или названо несколько стран - не предлагается."""
import re

VERSION = 'STRIKE_TARGET_COUNTRY_SHADOW v1 (15.12.2026)'
STRIKE = re.compile(r'удар\w*|авиаудар\w*|атак\w*|обстрел\w*|бомбардир\w*|ракетн\w+ удар|беспилотник\w*|дрон\w*', re.I)
PLACE = [('YE', r'Йемен\w*|Ходейд\w*|Таиз\w*|Сан[аеуы]\b|Аден\w*|Мариб\w*'), ('PS', r'Газ[аеуы]\b|сектор\w* Газа|Джабали\w*|Хан-Юнис\w*|Рафах\w*'),
         ('LB', r'Ливан\w*|Бейрут\w*'), ('SY', r'Сири[яиюей]\w*|Дамаск\w*'), ('IQ', r'Ирак\w*|Багдад\w*|Эрбил\w*'),
         ('KW', r'Кувейт\w*'), ('UA', r'Украин\w*|Киев\w*|Днепропетровск\w*|Харьков\w*|Одесс\w*|Запорож\w*|Сум[ыах]\b|Херсон\w*'),
         ('RU', r'Белгород\w*|Курск\w*|Брянск\w*|Ростов\w*|Краснодар\w*|Воронеж\w*'), ('IL', r'Израил\w*|Тель-Авив\w*|Хайф\w*'),
         ('IR', r'Иран[аеу]?\b|Тегеран\w*|Исфахан\w*'), ('SD', r'Судан\w*|Хартум\w*|Дарфур\w*'), ('PK', r'Пакистан\w*'),
         ('AF', r'Афганистан\w*|Кабул\w*'), ('SO', r'Сомали\b'), ('QA', r'Катар\w*'), ('AE', r'ОАЭ\b'), ('BH', r'Бахрейн\w*')]
ACTOR = [('SA', r'Саудовск\w+ Арави\w*|саудовск\w+'), ('IL', r'израильск\w+|Израил[ья]\b'), ('RU', r'российск\w+|Росси[ия]\b'),
         ('UA', r'украинск\w+|Украин[аы]\b'), ('IR', r'иранск\w+|Иран\b'), ('US', r'американск\w+|США\b'),
         ('GB', r'британск\w+|Великобритани\w+'), ('YE', r'хусит\w*')]


def _places(t):
    return {cc for cc, rx in PLACE if re.search(rx, t)}


def target(t):
    t = t or ''
    parts = re.split(r'\s[—-]\s', t)
    if len(parts) > 1:
        tail = parts[-1]
        hits = _places(tail)
        before = _places(' '.join(parts[:-1]))
        if len(hits) == 1 and not (before - hits):      # до тире нет мест другой страны (сводки с несколькими событиями - нет)
            return hits.pop(), 'место после тире: «%s»' % tail.strip()[:40]
        if len(hits) == 1:
            return None, 'в заголовке места разных стран - не предлагается'
    m = STRIKE.search(t)
    if m:
        after = t[m.end():m.end() + 80]
        lm = re.search(r'\b(?:по|в|во|на)\s+([^,.;]{2,50})', after)
        if lm:
            hits = _places(lm.group(1))
            if len(hits) == 1:
                return hits.pop(), 'место удара: «%s»' % lm.group(0)[:50]
    return None, None


def _stmt(t):
    try:
        import importlib.util, os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STATEMENT_COUNTRY_SHADOW.py')
        sp = importlib.util.spec_from_file_location('_sc_for_strike', p); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
        return bool(m.speaker(t)[0])
    except Exception:
        return False


def actors(t):
    return {cc for cc, rx in ACTOR if re.search(rx, t or '')}


def run(events, fe):
    rows = []
    for e in events:
        if not (e.get('feed_visible') or e.get('context_only')):
            continue
        t = e.get('title') or ''
        if not STRIKE.search(t):
            continue
        if isinstance(e.get('country_assign'), dict) or _stmt(t):
            continue                       # заявление: страна - заявителя (STATEMENT_COUNTRY), не место удара
        tc, why = target(t)
        cur = e.get('country_code') or None
        if not tc or tc == cur:
            continue
        act = actors(t)
        if cur and cur not in act:
            continue                       # текущая страна - не сторона удара: не трогаем (другая причина)
        rows.append({'id': e.get('id'), 'title': t[:130], 'лента': bool(e.get('feed_visible')), 'индекс': e.get('severity'),
                     'сейчас': cur, 'предложение': tc, 'основание': why, 'сторона_удара': sorted(act),
                     'упомянутые': e.get('mentioned_countries') or []})
    return {'версия': VERSION, 'предложено': len(rows), 'карточки': rows}
