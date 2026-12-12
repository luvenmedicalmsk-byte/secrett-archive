"""S2_AREA_UNITS: число с единицей площади м² / кв. м / квадратных метров не считается количественной
метрикой (здания, пострадавшие, эвакуированные, население, инфраструктура, погибшие).
Сравнивает _metric_floors(..., return_metrics=True) по исходному тексту и по тексту с вырезанной площадью.
Lineage: severity_decision (база, правила, итог)."""
import re
AREA = re.compile(r'(\d[\d\s,.]*)\s*(тыс\.?\s*|млн\.?\s*)?(?:кв\.?\s*м\b|м²|м2\b|квадратн\w*\s+метр\w*)', re.I)

def _lin(e):
    sd = e.get('severity_decision') or {}
    return {'база': sd.get('base'), 'правила': [(a.get('rule'), a.get('from'), a.get('to')) for a in (sd.get('applied') or [])], 'итог': sd.get('final')}

def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = (e.get('title') or '') + ' ' + (e.get('summary') or '')
        if not AREA.search(t):
            continue
        f0, m0 = fe._metric_floors(t.lower(), return_metrics=True)
        f1, m1 = fe._metric_floors(AREA.sub(' [площадь] ', t).lower(), return_metrics=True)
        if (max(f0) if f0 else 0) != (max(f1) if f1 else 0) or m0 != m1:
            rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'видима': bool(e.get('feed_visible')),
                         'индекс': e.get('severity'), 'пол_было': max(f0) if f0 else 0, 'пол_shadow': max(f1) if f1 else 0,
                         'метрики_было': {k: v for k, v in m0.items() if v}, 'метрики_shadow': {k: v for k, v in m1.items() if v},
                         'lineage': _lin(e)})
    return {'изменений': len(rows), 'карточки': rows}
