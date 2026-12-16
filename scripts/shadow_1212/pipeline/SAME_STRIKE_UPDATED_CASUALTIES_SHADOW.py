"""SAME_STRIKE_UPDATED_CASUALTIES_SHADOW (16.12.2026, Мия, пакет 2). Только shadow.

Сообщения об одном ударе с растущим числом погибших. Одно событие подтверждается, только если совпадают: тип (удар/атака),
город в заголовке, время суток удара («вечерн», «ночн», «утренн», «дневн») в заголовке или описании обеих карточек, даты
не дальше 1 суток, и ни в одной карточке нет других городов в заголовке. Если совпадение только вероятное (нет общего времени
суток, в заголовке несколько городов) - не склеивается, только отчёт.
Актуальная карточка группы - самая свежая (дата, затем большее число погибших). В ленте показывается её собственный индекс:
максимальный индекс группы не сохраняется, индекс не переносится, числа не складываются. Отдельно проверяется, отражён ли рост
числа погибших в собственной цепочке индекса актуальной карточки."""
import importlib.util
import os
import re
from datetime import datetime

VERSION = 'SAME_STRIKE_UPDATED_CASUALTIES_SHADOW v1 (16.12.2026)'
STRIKE = re.compile(r'удар\w*|атак\w*|обстрел\w*|ракет\w*|беспилотн\w*|дрон\w*|бомбардир\w*', re.I)
TOD = {'вечер': re.compile(r'вечер\w*', re.I), 'ночь': re.compile(r'ночн\w*|ночью|в ночь', re.I),
       'утро': re.compile(r'утрен\w*|утром', re.I), 'день': re.compile(r'дневн\w*|днём|днем', re.I)}
CITIES = ['Киев', 'Днепр', 'Харьков', 'Одесс', 'Запорож', 'Львов', 'Херсон', 'Сум', 'Николаев', 'Белгород', 'Курск', 'Брянск',
          'Таганрог', 'Воронеж', 'Москв', 'Газ', 'Бейрут', 'Тегеран', 'Ходейд', 'Сана', 'Таиз', 'Кувейт']


def _sc():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STORY_CLUSTER_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sc_for_strike_upd', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _d(s):
    try:
        return datetime.strptime(str(s)[:10], '%Y-%m-%d')
    except Exception:
        return None


def _cities(t):
    return {c for c in CITIES if re.search(r'\b' + c, t)}


def _tod(t):
    return {k for k, rx in TOD.items() if rx.search(t)}


def run(events, fe):
    sc = _sc()
    pool = [e for e in events if not e.get('alerts_only') and (e.get('feed_visible') is not False or e.get('hide_reason') in ('story_merge', 'story_merge_1512', 'context_gate'))]
    cards = []
    for e in pool:
        t = e.get('title') or ''
        if not STRIKE.search(t):
            continue
        cs = _cities(t)
        if not cs:
            continue
        f = sc.feat(e)
        cards.append({'e': e, 'города': cs, 'время': _tod(t + ' ' + (e.get('summary') or '')[:400]), 'погибших': f.get('погибших'),
                      'd': _d(e.get('first_seen') or e.get('date'))})
    groups, prob = [], []
    used = set()
    for i, a in enumerate(cards):
        if a['e']['id'] in used or len(a['города']) != 1 or not a['время']:
            continue
        g = [a]
        for b in cards[i + 1:]:
            if b['e']['id'] in used:
                continue
            same_city = a['города'] & b['города']
            if not same_city or not a['d'] or not b['d'] or abs((a['d'] - b['d']).days) > 1:
                continue
            if len(b['города']) == 1 and b['время'] and (a['время'] & b['время']):
                g.append(b)
            else:
                prob.append({'a': a['e']['title'][:100], 'b': b['e']['title'][:100],
                             'почему_не_склеено': 'в заголовке несколько городов' if len(b['города']) > 1 else
                             ('нет общего времени суток удара' if b['время'] else 'время суток удара не указано')})
        if len(g) < 2:
            continue
        for x in g:
            used.add(x['e']['id'])
        act = max(g, key=lambda x: (x['d'], x['погибших'] if x['погибших'] is not None else -1))
        mx = max(g, key=lambda x: int(x['e'].get('severity') or 0))
        sd = act['e'].get('severity_decision') or {}
        reflected = any('гибел' in str(r.get('why', '')) or 'погиб' in str(r.get('why', '')) for r in (sd.get('applied') or []))
        groups.append({'город': sorted(a['города'])[0], 'время_суток': sorted(a['время']),
                       'карточки': [{'id': x['e']['id'], 'title': x['e']['title'][:110], 'дата': str(x['d'])[:10], 'погибших': x['погибших'],
                                     'индекс': x['e'].get('severity'), 'в_ленте': x['e'].get('feed_visible') is not False,
                                     'скрыта_по': x['e'].get('hide_reason')} for x in g],
                       'актуальная': {'id': act['e']['id'], 'индекс': act['e'].get('severity'), 'погибших': act['погибших']},
                       'максимальный_индекс_группы': {'id': mx['e']['id'], 'индекс': mx['e'].get('severity')},
                       'показывать_индекс': act['e'].get('severity'),
                       'рост_числа_в_цепочке_индекса_актуальной': reflected,
                       'примечание': 'индекс не переносится; числа не складываются'})
    return {'версия': VERSION, 'групп': len(groups), 'группы': groups, 'вероятные_не_склеены': prob[:30]}
