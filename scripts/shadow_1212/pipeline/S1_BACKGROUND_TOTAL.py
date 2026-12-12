"""S1_BACKGROUND_TOTAL: фразы накопленного итога («война унесла жизни 74 826», «с начала войны»,
«спустя N месяцев после», «в результате которых погибли») не участвуют в количественных полах.
Показывает: estimate_severity (база) по полному тексту и без фоновой фразы, пол _metric_floors до/после,
журнал severity_decision. Итоговый индекс после всех правил конвейера этим пакетом не пересчитывается."""
import re
BG = re.compile(r'[^.]*(?:унесл\w* жизни (?:как минимум |более |свыше )?\d[\d\s]{3,}|с начала (?:войны|конфликта|вторжения|года)|с 7 октября|за вс[её] время|в результате которых погибл|спустя \w+ (?:месяц|лет|год)\w* после|всего с начала|общее число погибших|общее число жертв|с октября 2023)[^.]*\.?', re.I)

def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''; sm = e.get('summary') or ''
        if not BG.search(t + ' ' + sm):
            continue
        full = (t + ' ' + sm).lower(); bare = BG.sub(' ', t + ' ' + sm).lower()
        f0 = fe._metric_floors(full); f1 = fe._metric_floors(bare)
        f0 = max(f0) if f0 else 0; f1 = max(f1) if f1 else 0
        if f0 == f1:
            continue
        sd = e.get('severity_decision') or {}
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'индекс': e.get('severity'),
                     'пол_было': f0, 'пол_shadow': f1,
                     'база_estimate_было': fe.estimate_severity(t, sm, e.get('source_bias') or 0),
                     'база_estimate_shadow': fe.estimate_severity(t, BG.sub(' ', sm), e.get('source_bias') or 0),
                     'фоновая_фраза': (BG.search(t + ' ' + sm).group(0).strip())[:200],
                     'lineage': {'база': sd.get('base'), 'правила': [(a.get('rule'), a.get('from'), a.get('to')) for a in (sd.get('applied') or [])], 'итог': sd.get('final'),
                                 'пробел': None if sd.get('applied') or sd.get('base') == e.get('severity') else 'итог не совпадает с журналом'}})
    return {'изменений': len(rows), 'карточки': rows}
