"""REAPPEARANCE_TRACKING_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2, п.6). Только отчёт.

Отличает повторное поступление старой записи от нового события. Источник (RSS, окно Telegram-канала) снова
отдаёт запись, которой не было в нескольких прогонах; она приходит с прежней датой и прежним содержанием
(Megaport 11.12: не было 36 ч, вернулась 13.12). Учёт по каждой записи - first_seen, last_seen, last_absent,
fingerprint (scripts/shadow_1212/observe.py); состояние переходит в следующий прогон через отдельный файл
docs/_feed_audit_observations_state.json. Если файла нет, он повреждён или его срез не совпадает с отчётом -
учёт начинается заново, и это видно в поле «состояние_учёта»: выводов о возвратах в таком прогоне нет.
Актуальность автоматически не продлевается: возраст считается по дате события, а не по last_seen.
Новый id с fingerprint уже известной записи тоже помечается (повтор под новым id)."""
import os, sys, importlib.util
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_DOCS = os.path.join(_HERE, '..', '..', '..', 'docs')


def _obs():
    spec = importlib.util.spec_from_file_location('sh_observe', os.path.join(_HERE, '..', 'observe.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def _now(events, fe):
    return getattr(fe, '_SHADOW_NOW', None) or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def run(events, fe):
    ob = _obs()
    now = _now(events, fe)
    prev, status = ob.load_prev(_DOCS)
    state, evs = ob.compute(events, prev, now)
    vis = {e['id']: e for e in events if e.get('feed_visible') and not e.get('alerts_only') and e.get('id')}
    rows = []
    for x in evs:
        e = vis.get(x['id'])
        if not e:
            continue
        x = dict(x)
        x.update({'title': (e.get('title') or '')[:120], 'индекс': e.get('severity'),
                  'возраст_по_дате_события': str(e.get('date') or '')[:10],
                  'актуальность': 'не продлевается: возраст по дате события'})
        rows.append(x)
    recs = state['записи']
    ever = [{'id': k, 'title': (vis[k].get('title') or '')[:120], 'возвратов': r.get('rp'), 'first_seen': ob.iso(r.get('fs')),
             'last_seen': ob.iso(r.get('ls')), 'last_absent': ob.iso(r.get('la')), 'fingerprint': r.get('fp'),
             'дата_события': r.get('d')}
            for k, r in recs.items() if k in vis and r.get('rp')]
    return {'состояние_учёта': status, 'начало_учёта': not (prev or {}).get('записи'), 'срез': now, 'предыдущий_срез': ob.iso((prev or {}).get('срез')),
            'записей_в_учёте': len(recs), 'вернулись_в_этом_прогоне': len(evs),
            'видимых_вернулись_в_этом_прогоне': len(rows), 'видимых_с_возвратами': len(ever),
            'карточки': rows, 'видимые_с_возвратами': ever,
            '_state': state}   # обвязка забирает и пишет в docs/_feed_audit_observations_state.json, в отчёт не попадает
