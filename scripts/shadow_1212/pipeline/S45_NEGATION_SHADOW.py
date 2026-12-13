"""S45_NEGATION_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2, п.3). Только отчёт.

Пересчёт по масштабу риска S45 (_recompute_severity -> _disaster_scale_floor/_metric_floors) не видит отрицаний.
Контроль - пожар в ТЦ в Иркутске: «погибших нет, двух спасли пожарные» -> метрика deaths = 2 -> пол 65
(вместо 53). Отрицание прочитано как потери, а число «двух» взято из соседней фразы про спасённых.
Тень: фразы с отрицанием убираются из текста перед тем же расчётом, и пересчёт повторяется
с тем же исходным значением, что было у scale_recompute в журнале.
Два вида отрицаний не смешиваются:
- «подтверждено отсутствие»: «погибших нет», «без пострадавших», «никто не пострадал», «обошлось без жертв»,
  «эвакуация не потребовалась»;
- «нет подтверждения»: «данных о погибших нет», «информации о пострадавших не поступало», «о жертвах не
  сообщается». Это не ноль, а неизвестность: в отчёте отдельной меткой, число из такой фразы тоже не берётся.
Формулы, пороги и S45 не меняются."""
import re

_KIND = r'(?:погибш\w*|жертв\w*|пострадавш\w*|раненых|ранены[хй]?|убитых|эвакуац\w*|эвакуированн\w*|разрушени\w*|госпитализ\w*)'
ABSENT = re.compile(
    r'(?:' + _KIND + r'\s+(?:нет|не было|не выявлено|не зафиксировано|не имеется|избежать удалось)'
    r'|без\s+' + _KIND +
    r'|обошлось\s+без\s+' + _KIND +
    r'|никто\s+не\s+(?:погиб|пострадал|ранен|госпитализирован)'
    r'|не\s+(?:погиб|пострадал)\w*\s+(?:никто|ни один)'
    r'|(?:люди|жители|сотрудники|посетители)\s+не\s+пострадали'
    r'|эвакуаци\w*\s+не\s+(?:потребовал\w*|проводил\w*|понадобил\w*))', re.I)
UNCONF = re.compile(
    r'(?:(?:данных|информации|сведений|сообщений)\s+о\s+' + _KIND + r'\s+(?:нет|пока нет|не поступало|не поступает|не имеется)'
    r'|о\s+' + _KIND + r'\s+(?:не сообщается|не уточняется|пока не сообщается|не известно|неизвестно)'
    r'|' + _KIND + r'\s+(?:не уточняется|уточняется|устанавливается))', re.I)
# фраза-соседка с числом людей, которых спасли/вывели: число не должно уходить в погибших
SAVED = re.compile(r'(?:спасл\w*|вывел\w*|эвакуировал\w*\s+самостоятельно)\s+(\d+|\w+)\s*(?:человек)?', re.I)


def _neutral(text, rx):
    return rx.sub(' ', text or '')


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        blob = t + ' ' + s
        a = [m.group(0) for m in ABSENT.finditer(blob)]
        u = [m.group(0) for m in UNCONF.finditer(blob)]
        if not a and not u:
            continue
        b0 = blob.lower()
        try:
            m0 = fe._metric_floors(b0, return_metrics=True)[1]
            f0 = fe._disaster_scale_floor(b0)
        except Exception:
            m0, f0 = {}, None
        t1 = _neutral(_neutral(t, ABSENT), UNCONF)
        s1 = _neutral(_neutral(s, ABSENT), UNCONF)
        b1 = (t1 + ' ' + s1).lower()
        try:
            m1 = fe._metric_floors(b1, return_metrics=True)[1]
            f1 = fe._disaster_scale_floor(b1)
        except Exception:
            m1, f1 = {}, None
        ap = (e.get('severity_decision') or {}).get('applied') or []
        sr = next((x for x in ap if isinstance(x, dict) and x.get('rule') == 'scale_recompute'), None)
        rec0 = rec1 = None
        if sr:
            try:
                x0 = dict(e); x0['severity'] = sr.get('from')
                x1 = dict(e); x1['severity'] = sr.get('from'); x1['title'] = t1; x1['summary'] = s1
                rec0, rec1 = fe._recompute_severity(x0), fe._recompute_severity(x1)
            except Exception as ex:
                rec0 = rec1 = 'ошибка: %s' % str(ex)[:60]
        changed = (m0 != m1) or (f0 != f1) or (rec0 != rec1)
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'домен': e.get('domain'),
                     'подтверждено_отсутствие': a[:4], 'нет_подтверждения': u[:4],
                     'метрики_сейчас': m0, 'метрики_тень': m1, 'пол_масштаба_сейчас': f0, 'пол_масштаба_тень': f1,
                     'scale_recompute_журнал': (sr.get('from'), sr.get('to')) if sr else None,
                     'пересчёт_сейчас': rec0, 'пересчёт_тень': rec1,
                     'индекс': e.get('severity'), 'меняется': changed,
                     'спасённые_рядом': [m.group(0) for m in SAVED.finditer(blob)][:3]})
    ch = [r for r in rows if r['меняется']]
    return {'карточек_с_отрицанием': len(rows),
            'подтверждено_отсутствие': sum(1 for r in rows if r['подтверждено_отсутствие']),
            'нет_подтверждения': sum(1 for r in rows if r['нет_подтверждения']),
            'расчёт_изменился_бы': len(ch), 'видимых_изменился_бы': sum(1 for r in ch if r['видима']),
            'контроль_Иркутск': next(({'журнал': r['scale_recompute_журнал'], 'тень': r['пересчёт_тень'],
                                       'метрики': [r['метрики_сейчас'], r['метрики_тень']]}
                                      for r in rows if 'Иркутск' in r['title'] and 'ТЦ' in r['title']), 'нет в ленте'),
            'карточки': sorted(rows, key=lambda r: (not r['меняется'], not r['видима']))}
