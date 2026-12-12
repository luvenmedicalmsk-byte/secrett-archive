"""CASUALTY_DOMAIN_SHADOW (12.12.2026, Мия FEED_AUDIT_1212_DAY, решение по «Прва Искра»).

Только отчёт. Домен, формула, S3, casualty_floor и production не меняются.
Для каждой карточки с жертвами в заголовке (пол по полосам _CF_DEATH_BANDS/_CF_HURT_BANDS > 0):
1. почему домен такой: первый домен классификатора, кто его сменил (трасса domain_decision), canon_type;
2. индекс сейчас и индекс при учёте жертв независимо от домена (max(индекс, пол));
3. тип события по заголовку: взрыв, пожар, авария, обрушение, крушение, стрельба, удар и др.;
4. двойное начисление не допускается: если жертвы уже учтены другим правилом (casualty_floor,
   human_scale, пол sev_post_hyg_0511) или стоит потолок по числу жертв (sev_caps_0411),
   индекс shadow = текущий, ставится признак «уже учтено» или «потолок».
Числа считаются двумя способами раздельно: текущий счётчик _cf_counts и он же после разбора S3
(чтобы этот пакет не менял S3 незаметно - видно, какой вклад даёт S3).
Исключены: прогнозы, фейерверки, «жертвы» кибератак и мошенничества. Сводки-дайджесты помечены и не считаются."""
import os, re, importlib.util

_TYPES = (('взрыв', r'взрыв|детонац'), ('пожар', r'пожар|возгоран|горит|загорел'),
          ('авария', r'авари|утечк|выброс'), ('обрушение', r'обруш|рухнул'),
          ('крушение', r'круш|катастроф|разбил|сошёл с рельс|сошел с рельс'), ('ДТП', r'\bДТП\b|столкнов'),
          ('стрельба', r'стрельб|расстрел|открыл огонь'), ('удар', r'удар|обстрел|атак|бомбардир'),
          ('стихия', r'наводнен|землетрясен|оползн|ураган|тайфун|циклон|ливн'))
_CYBER = re.compile(r'вымогател|хакер|кибер|мошенни|фишинг|утечк\w* данных', re.I)
_DIGEST = re.compile(r'^(?:Мониторинг|Мониторинговые каналы|Сводка|Дайджест)', re.I)
_ACCOUNTED = ('casualty_floor', 'human_scale')

def _load_s3():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'S3_ACTIVE_VOICE.py')
    spec = importlib.util.spec_from_file_location('sh_s3_for_cd', p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.s3

def _floor(fe, c):
    fl = 0
    for edge, v in fe._CF_DEATH_BANDS:
        if c[0] >= edge: fl = v; break
    for edge, v in fe._CF_HURT_BANDS:
        if c[1] >= edge: fl = max(fl, v); break
    return fl

def run(events, fe):
    s3 = _load_s3()
    rows, by_dom, by_type = [], {}, {}
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        if fe._HS_FCAST.search(t) or re.search(r'фейерверк|пиротехн', t, re.I):
            continue
        if _CYBER.search(t):   # «жертвы» вымогателей и мошенников - не люди, пострадавшие физически
            continue
        c0 = fe._cf_counts(t)
        c3 = fe._cf_counts(s3(t))
        f0, f3 = _floor(fe, c0), _floor(fe, c3)
        if not f0 and not f3:
            continue
        sd = e.get('severity_decision') or {}
        ap = sd.get('applied') or []
        cur = e.get('severity') or 0
        acc = [a.get('rule') for a in ap if a.get('rule') in _ACCOUNTED
               or (a.get('rule') == 'sev_post_hyg_0511' and re.search(r'жертв|погиб|пострад', a.get('why') or '', re.I))]
        caps = [a.get('rule') for a in ap if a.get('rule') == 'sev_caps_0411'
                and re.search(r'погибш|пострадавш', a.get('why') or '', re.I)]
        fl = max(f0, f3)
        if acc:
            alt, state = cur, 'уже учтено'
        elif caps:
            alt, state = cur, 'потолок по числу жертв'
        else:
            alt = max(cur, fl)
            state = 'поднялся бы' if alt > cur else 'не ниже пола'
        dd = e.get('domain_decision') or {}
        tr = dd.get('trace') or []
        types = [n for n, rx in _TYPES if re.search(rx, t, re.I)]
        dom = e.get('domain')
        row = {'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'домен': dom,
               'домен_классификатора': (tr[0].get('to') if tr else dd.get('original')),
               'сменил_домен': [(x.get('stage'), x.get('from'), x.get('to')) for x in tr[1:]],
               'canon_type': dd.get('canon_type'), 'тип_по_заголовку': types,
               'жертвы_счётчик': c0, 'жертвы_со_S3': c3, 'пол_счётчик': f0, 'пол_со_S3': f3,
               'индекс': cur, 'индекс_shadow': alt, 'состояние': state, 'учтено_правилом': acc + caps,
               'lineage': {'база': sd.get('base'), 'правила': [(a.get('rule'), a.get('from'), a.get('to')) for a in ap],
                           'итог': sd.get('final')}}
        if 'casualty_floor' in acc and dom != 'geopolitics':
            row['примечание'] = 'casualty_floor применён до смены домена: на его шаге карточка была geopolitics'
        if _DIGEST.search(t):
            row['дайджест'] = True   # сводка нескольких эпизодов: число не относится к одному событию
        rows.append(row)
        if state == 'поднялся бы' and not row.get('дайджест'):
            by_dom[dom] = by_dom.get(dom, 0) + 1
            for x in (types or ['другое']):
                by_type[x] = by_type.get(x, 0) + 1
    up = [r for r in rows if r['состояние'] == 'поднялся бы' and not r.get('дайджест')]
    return {'карточек_с_жертвами': len(rows), 'поднялись_бы': len(up),
            'уже_учтено': sum(1 for r in rows if r['состояние'] == 'уже учтено'),
            'потолок': sum(1 for r in rows if r['состояние'] == 'потолок по числу жертв'),
            'дайджестов_исключено': sum(1 for r in rows if r.get('дайджест') and r['состояние'] == 'поднялся бы'),
            'вне_геополитики_поднялись_бы': sum(1 for r in up if r['домен'] != 'geopolitics'),
            'по_доменам': by_dom, 'по_типам': by_type,
            'карточки': sorted(rows, key=lambda r: (r['состояние'] != 'поднялся бы', -(r['индекс_shadow'] - r['индекс'])))}
