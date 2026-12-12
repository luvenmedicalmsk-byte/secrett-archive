"""GEO_PROTECT: защита результата resolve_geo от поздней перезаписи FEED_FIX_2511_A.
Если resolve_geo распознал место ниже уровня страны (регион не равен названию страны, точность
centroid/point, уверенность 0,8+), перезапись страны по актору удара не применяется.
Запорожье, Таиланд, Иран (ошибки самого resolve_geo) этим пакетом не трогаются.
Lineage: geo_decision (primary, why, precision, confidence, region) + geo.source + итоговая страна."""
CN = {'RU': 'Россия', 'UA': 'Украина', 'LY': 'Ливия', 'EE': 'Эстония', 'FI': 'Финляндия'}

def run(events, fe):
    rows, untouched = [], []
    for e in events:
        if e.get('alerts_only'):
            continue
        g = e.get('geo') or {}; gd = e.get('geo_decision') or {}
        if 'FEED_FIX_2511_A' not in str(g.get('source')):
            continue
        prim, cc = gd.get('primary'), e.get('country_code')
        if not prim or prim == cc:
            continue
        sub = gd.get('region') and gd.get('region') not in (CN.get(prim), prim, (fe._CNRU.get(prim) if fe and hasattr(fe, '_CNRU') else None))
        protect = bool(sub and gd.get('precision') in ('centroid', 'point') and (gd.get('confidence') or 0) >= 0.8)
        item = {'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'видима': bool(e.get('feed_visible')),
                'resolve_geo': {'primary': prim, 'why': gd.get('why_primary'), 'precision': gd.get('precision'), 'confidence': gd.get('confidence'), 'region': gd.get('region')},
                'поздняя_запись': g.get('source'), 'страна_сейчас': cc, 'страна_shadow': prim if protect else cc}
        (rows if protect else untouched).append(item)
    return {'изменений': len(rows), 'карточки': rows, 'перезаписи_без_защиты': untouched}
