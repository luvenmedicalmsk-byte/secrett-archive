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
Решение 12.12 вечер (FEED_AUDIT_1212_DAY, п.5): два уровня.
Уровень A - распознавание жертв: не зависит ни от домена, ни от типа. Третий счётчик «расширенный» -
окно «число погибших … до N» 120 знаков вместо 60 (Таганрог: «увеличилось до 16» не читалось).
Уровень B - применение: по типам событий (удар, промышленный взрыв, обрушение, пожар, авария/ДТП/крушение,
стихия, другое) отдельная сводка. Шкала ударов на другие типы НЕ переносится: индекс_shadow для не-ударов -
только справочная величина «по шкале ударов», не предложение. По каждой карточке - почему casualty_floor
не сработал (домен, нет признака удара, нет совершённого действия, заявление, прогноз).
Контрольные карточки (Сербия 62, колледж 61, Таганрог 76) - отдельным блоком с базой, правилами,
вкладом жертв и shadow. Действующие потолки сохраняются, учтённые другим правилом жертвы не начисляются.
Исключены: прогнозы, фейерверки, накопленные итоги эпидемий, «жертвы» кибератак и мошенничества. Сводки-дайджесты помечены и не считаются."""
import os, re, importlib.util

_TYPES = (('взрыв', r'взрыв|детонац'), ('пожар', r'пожар|возгоран|горит|загорел'),
          ('авария', r'авари|утечк|выброс'), ('обрушение', r'обруш|рухнул'),
          ('крушение', r'круш|катастроф|разбил|сошёл с рельс|сошел с рельс'), ('ДТП', r'\bДТП\b|столкнов'),
          ('стрельба', r'стрельб|расстрел|открыл огонь'), ('удар', r'удар|обстрел|атак|бомбардир'),
          ('стихия', r'наводнен|землетрясен|оползн|ураган|тайфун|циклон|ливн'))
_CYBER = re.compile(r'вымогател|хакер|кибер|мошенни|фишинг|утечк\w* данных', re.I)
_EPI = re.compile(r'эбол|эпидеми|вспышк|холер|\bкор[иь]\b|лихорад|вирус|пандеми|оспа', re.I)
_DIGEST = re.compile(r'^(?:Мониторинг|Мониторинговые каналы|Сводка|Дайджест)', re.I)
_TYPE_B = (('удар', r'удар|обстрел|атак|бомбардир|ракет|беспилот|дрон'),
           ('промышленный взрыв', r'взрыв|детонац'), ('обрушение', r'обруш|рухнул'),
           ('пожар', r'пожар|возгоран|загорел'), ('авария, ДТП, крушение', r'авари|утечк|выброс|ДТП|столкнов|круш|катастроф|сошёл с рельс|сошел с рельс|опрокин|переворот'),
           ('стихия', r'наводнен|землетрясен|оползн|ураган|тайфун|циклон|ливн|шторм'))
_REV_WIDE = re.compile(r'(?:число|количество)\s+(?P<kind>погибш\w*|жертв\w*|убит\w*|пострадавш\w*|ранен\w*)'
                       r'[^.\d]{0,120}?(?:до|составило|достигло|превысило)\s+(?P<n>\d{1,5})', re.I)
_CONTROL = (('Сербия', r'госпитализ\w*.{0,40}взрыв\w*.{0,30}завод'), ('колледж', r'обруш\w*.{0,60}колледж'),
            ('Таганрог', r'Таганрог.{0,40}|погибш\w*.{0,80}Таганрог'))
_CASUALTY_RULES = ('casualty_floor', 'human_scale', 'strike_weight')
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

def _wide(fe, t, c):
    d, h = c
    for m in _REV_WIDE.finditer(t):
        n = int(m.group('n'))
        if fe._HS_YEAR.match(str(n)):
            continue
        both = re.match(r'\s*и\s+(?:пострадавш|ранен)', t[m.end('kind'):], re.I)   # «погибших и пострадавших» - сумма, считается пострадавшими
        if m.group('kind').lower().startswith(('погиб', 'жертв', 'убит')) and not both:
            d = max(d, n)
        else:
            h = max(h, n)
    return (d, h)

def _type_b(t):
    for n, rx in _TYPE_B:
        if re.search(rx, t, re.I):
            return n
    return 'другое'

def _why_not_cf(fe, e, t):
    why = []
    if e.get('domain') != 'geopolitics':
        why.append('домен не геополитика')
    if e.get('sic_class') not in (None, '', 'EVENT'):
        why.append('класс не событие')
    if not fe._SW_STRIKE.search(t + ' ' + (e.get('summary') or '')):
        why.append('нет признака удара')
    if fe._SW_TALK.search(t) and not fe._SW_CLAIM.search(t):
        why.append('заявление, не событие')
    if not fe._SW_ACTED.search(t):
        why.append('нет совершённого действия')
    if fe._HS_FCAST.search(t):
        why.append('прогноз')
    return why

def run(events, fe):
    s3 = _load_s3()
    rows, by_dom, by_type = [], {}, {}
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        if fe._HS_FCAST.search(t) or re.search(r'фейерверк|пиротехн', t, re.I):
            continue
        if _EPI.search(t):     # накопленный итог эпидемии - не один эпизод, пол по происшествию к нему не относится
            continue
        if _CYBER.search(t):   # «жертвы» вымогателей и мошенников - не люди, пострадавшие физически
            continue
        c0 = fe._cf_counts(t)
        c3 = fe._cf_counts(s3(t))
        cw = _wide(fe, t, c3)
        f0, f3, fw = _floor(fe, c0), _floor(fe, c3), _floor(fe, cw)
        if not f0 and not f3 and not fw:
            continue
        sd = e.get('severity_decision') or {}
        ap = sd.get('applied') or []
        cur = e.get('severity') or 0
        acc = [a.get('rule') for a in ap if a.get('rule') in _ACCOUNTED
               or (a.get('rule') == 'sev_post_hyg_0511' and re.search(r'жертв|погиб|пострад', a.get('why') or '', re.I))]
        caps = [a.get('rule') for a in ap if a.get('rule') == 'sev_caps_0411'
                and re.search(r'погибш|пострадавш', a.get('why') or '', re.I)]
        fl = max(f0, f3, fw)
        sw = [a for a in ap if a.get('rule') == 'strike_weight' and re.search(r'жертв', a.get('why') or '', re.I)]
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
               'тип_B': _type_b(t),
               'жертвы_счётчик': c0, 'жертвы_со_S3': c3, 'жертвы_расширенный': cw,
               'пол_счётчик': f0, 'пол_со_S3': f3, 'пол_расширенный': fw,
               'шкала': 'шкала ударов' if _type_b(t) == 'удар' else 'справочно по шкале ударов, не предложение',
               'casualty_floor_не_сработал': [] if 'casualty_floor' in acc else _why_not_cf(fe, e, t),
               'вклад_жертв_сейчас': [(a.get('rule'), a.get('delta', (a.get('to') or 0) - (a.get('from') or 0))) for a in ap
                                      if a.get('rule') in _CASUALTY_RULES or re.search(r'жертв|погиб|пострад', a.get('why') or '', re.I)],
               'вклад_жертв_shadow': alt - cur,
               'strike_weight_по_жертвам': bool(sw),   # пол = max(), не сумма: прибавка strike_weight не повторяется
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
    by_b = {}
    for r in rows:
        if r.get('дайджест'):
            continue
        b = by_b.setdefault(r['тип_B'], {'карточек': 0, 'поднялись_бы': 0, 'сумма_разницы': 0, 'не_сработал_почему': {}})
        b['карточек'] += 1
        if r['состояние'] == 'поднялся бы':
            b['поднялись_бы'] += 1
            b['сумма_разницы'] += r['индекс_shadow'] - r['индекс']
            for w in r['casualty_floor_не_сработал']:
                b['не_сработал_почему'][w] = b['не_сработал_почему'].get(w, 0) + 1
    for b in by_b.values():
        sm = b.pop('сумма_разницы')
        b['средняя_разница'] = round(sm / b['поднялись_бы'], 1) if b['поднялись_бы'] else 0
    ctrl = {}
    for name, rx in _CONTROL:
        hit = [r for r in rows if re.search(rx, r['title'], re.I)]
        ctrl[name] = [{k: r[k] for k in ('id', 'title', 'домен', 'тип_B', 'lineage', 'вклад_жертв_сейчас', 'жертвы_счётчик',
                                          'жертвы_со_S3', 'жертвы_расширенный', 'индекс', 'индекс_shadow', 'вклад_жертв_shadow',
                                          'состояние', 'casualty_floor_не_сработал', 'шкала')} for r in hit] or 'нет в ленте'
    up = [r for r in rows if r['состояние'] == 'поднялся бы' and not r.get('дайджест')]
    return {'карточек_с_жертвами': len(rows), 'поднялись_бы': len(up),
            'уже_учтено': sum(1 for r in rows if r['состояние'] == 'уже учтено'),
            'потолок': sum(1 for r in rows if r['состояние'] == 'потолок по числу жертв'),
            'дайджестов_исключено': sum(1 for r in rows if r.get('дайджест') and r['состояние'] == 'поднялся бы'),
            'вне_геополитики_поднялись_бы': sum(1 for r in up if r['домен'] != 'geopolitics'),
            'по_доменам': by_dom, 'по_типам_B': by_b, 'контрольные': ctrl,
            'распознано_только_расширенным': sum(1 for r in rows if r['пол_расширенный'] > max(r['пол_счётчик'], r['пол_со_S3'])), 'по_типам': by_type,
            'карточки': sorted(rows, key=lambda r: (r['состояние'] != 'поднялся бы', -(r['индекс_shadow'] - r['индекс'])))}
