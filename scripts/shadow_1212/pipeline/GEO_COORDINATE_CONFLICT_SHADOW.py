"""GEO_COORDINATE_CONFLICT_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_DAY, п.3 решений). Только фиксация конфликта:
точка на карте и страна не перемещаются и не исправляются - ни автоматически по текстовой стране, ни иначе.

Конфликт A - точка карточки вне рамки страны карточки (geo_contract.BBOX, рамки с запасом).
Конфликт B - место из заголовка (resolve_geo_v2 только по заголовку) имеет координаты, а точка карточки
              от него дальше порога (300 км). Пример из регрессии: «— Запорожье» с точкой Таганрога, 425 км.
Конфликт C - страна места из заголовка не совпадает со страной карточки, а точка лежит в рамке страны места.
Рамки соседних стран перекрываются (Таганрог попадает и в рамку UA), поэтому A без B не считается доказательством."""
import math

LIMIT_KM = 300


def _km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(min(1, math.sqrt(h)))


def _in(bb, lat, lng):
    return bb[0] <= lat <= bb[1] and bb[2] <= lng <= bb[3]


def run(events, fe):
    try:
        from geo_contract import BBOX
        from geo_contract_v2 import resolve_geo_v2 as rg
    except Exception as ex:
        return {'ошибка': 'geo_contract: %s' % ex}
    rows, checked = [], 0
    for e in events:
        if e.get('alerts_only') or not e.get('feed_visible'):
            continue
        lat, lng = e.get('lat'), e.get('lng')
        if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or (lat == 0 and lng == 0):
            continue
        checked += 1
        cc = e.get('country_code') or ''
        kinds, info = [], {}
        if cc in BBOX and not _in(BBOX[cc], lat, lng):
            kinds.append('A')
        try:
            g = rg(e.get('title') or '', '', domain=e.get('domain'))
            tp = (g.lat, g.lng) if isinstance(g.lat, (int, float)) and isinstance(g.lng, (int, float)) else None
            info = {'место_по_заголовку': g.region, 'страна_по_заголовку': g.country, 'точность': g.precision}
        except Exception:
            tp = None
        if tp and info.get('точность') not in ('centroid', 'none', None):
            d = _km((lat, lng), tp)
            info['расстояние_км'] = round(d)
            if d > LIMIT_KM:
                kinds.append('B')
        tc = info.get('страна_по_заголовку')
        if tc and cc and tc != cc and tc in BBOX and _in(BBOX[tc], lat, lng):
            kinds.append('C')
        if kinds:
            rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'конфликт': kinds,
                         'страна_карточки': cc, 'точка': [lat, lng], **info,
                         'точность_карточки': (e.get('geo_decision') or {}).get('precision'),
                         'индекс': e.get('severity'), 'точка_не_перемещается': True, 'страна_не_меняется': True})
    cnt = {}
    for r in rows:
        for k in r['конфликт']:
            cnt[k] = cnt.get(k, 0) + 1
    return {'проверено_видимых_с_точкой': checked, 'с_конфликтом': len(rows), 'по_видам': cnt,
            'порог_км': LIMIT_KM, 'карточки': sorted(rows, key=lambda r: -len(r['конфликт']))}
