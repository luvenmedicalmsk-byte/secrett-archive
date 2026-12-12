"""GLOBAL_SCOPE_GEO: явный глобальный охват в заголовке («по всему миру», «в мире», «глобальн…», «в N странах»,
«крупнейшие экономики мира») - страна null, признак is_global. Страна сохраняется, если в заголовке названа страна,
национальная принадлежность субъекта («южнокорейская компания») или международная организация с местом.
Lineage: geo_decision + страна сейчас/shadow."""
import re
GLOB = re.compile(r'по\s+всему\s+миру|во\s+вс[её]м\s+мире|в\s+мире\b|мировы\w+\s+(?:рынк|экономик)|глобальн\w+|в\s+\d+\s+стран|десятк\w+\s+стран|крупнейш\w+\s+экономик\w+\s+мира', re.I)
CTRY = re.compile(r'\b(?:Росси|США|Украин|Китай|Китая|Китае|Герман|Франц|Британ|Япони|Инди|Иран|Израил|Турци|Казахстан|Греци|Польш|Серби|Молдов|Канад|Бразил|Газ[аеуы]|Сири|Ливан)\w*', re.I)
ADJ = re.compile(r'(?:южно|северо)?(?:корейск|российск|американск|китайск|японск|германск|немецк|французск|британск|украинск|турецк|иранск|израильск|индийск|казахстанск|сербск|греческ|польск)\w*\s+(?:компани|оператор|банк|завод|правительств|арми|власт)', re.I)

def run(events, fe):
    rows = []
    for e in events:
        if not e.get('feed_visible') or e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        if not GLOB.search(t) or not e.get('country_code'):
            continue
        keep = bool(CTRY.search(t) or ADJ.search(t))
        gd = e.get('geo_decision') or {}
        rows.append({'id': e.get('id'), 'title': t[:140], 'страна_сейчас': e.get('country_code'), 'страна_shadow': e.get('country_code') if keep else None,
                     'is_global': True, 'почему_оставлена': (CTRY.search(t) or ADJ.search(t)).group(0) if keep else None,
                     'resolve_geo': {'primary': gd.get('primary'), 'why': gd.get('why_primary'), 'precision': gd.get('precision')}})
    return {'карточек': len(rows), 'снято': sum(1 for r in rows if r['страна_shadow'] is None), 'карточки': rows}
