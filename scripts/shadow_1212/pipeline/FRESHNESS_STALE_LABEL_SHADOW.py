"""FRESHNESS_STALE_LABEL_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2, п.5). Только отчёт.

Метка «Без подтверждённого обновления более 24 часов» для карточек ленты. Ставится только когда Atlas сам
наблюдал запись не меньше 24 часов (с first_seen по учёту observe.py) и все эти 24 часа не видел изменения
содержания. Время обновления у источника в карточке не хранится, поэтому метка говорит о наблюдении Atlas,
а не утверждает, что источник ничего не публиковал. Если наблюдения меньше 24 часов (в том числе сразу
после начала учёта) - метки нет, статус «наблюдения недостаточно». Официальные сигналы (meta.verified)
помечаются отдельно: их актуальность проверяет OFFICIAL_SIGNAL_UPDATE_SHADOW."""
import os, importlib.util
from datetime import datetime, timezone, timedelta

_HERE = os.path.dirname(os.path.abspath(__file__))
_DOCS = os.path.join(_HERE, '..', '..', '..', 'docs')
LABEL = 'Без подтверждённого обновления более 24 часов'


def _obs():
    spec = importlib.util.spec_from_file_location('sh_observe_f', os.path.join(_HERE, '..', 'observe.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def run(events, fe):
    ob = _obs()
    now = getattr(fe, '_SHADOW_NOW', None) or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    prev, status = ob.load_prev(_DOCS)
    state, _ = ob.compute(events, prev, now)
    recs = state['записи']
    nowd = ob._ts(now)
    rows = []
    for e in events:
        if not e.get('feed_visible') or e.get('alerts_only') or not e.get('id'):
            continue
        r = recs.get(e['id']) or {}
        fs, ch = ob._ts(r.get('fs')), ob._ts(r.get('ch'))
        obs_h = round((nowd - fs).total_seconds() / 3600, 1) if fs else 0
        unch_h = round((nowd - ch).total_seconds() / 3600, 1) if ch else 0
        official = bool((e.get('meta') or {}).get('verified'))
        if obs_h < 24:
            st = 'наблюдения недостаточно'
        elif unch_h >= 24:
            st = LABEL
        else:
            st = 'изменение содержания за последние 24 часа'
        rows.append({'id': e['id'], 'title': (e.get('title') or '')[:120], 'индекс': e.get('severity'),
                     'дата_события': str(e.get('date') or '')[:10], 'наблюдение_ч': obs_h, 'без_изменений_ч': unch_h,
                     'учёт_с_начала': bool(r.get('boot')), 'официальный_сигнал': official, 'статус': st})
    lab = [x for x in rows if x['статус'] == LABEL]
    return {'состояние_учёта': status,
            'примечание': None if status in ('ok', 'перенесено из отчёта') else
            'состояние наблюдений недоступно (%s): учёт начат заново, метка не ставится, пока не наберётся 24 ч' % status,
            'карточек': len(rows), 'с_меткой': len(lab),
            'наблюдения_недостаточно': sum(1 for x in rows if x['статус'] == 'наблюдения недостаточно'),
            'с_изменением_за_24ч': sum(1 for x in rows if x['статус'].startswith('изменение')),
            'метка': LABEL, 'карточки': sorted(rows, key=lambda x: (x['статус'] != LABEL, -(x['индекс'] or 0)))}
