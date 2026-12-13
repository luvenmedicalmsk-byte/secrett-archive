"""SCALE_RECOMPUTE_NON_DAMAGE_AUDIT (13.12.2026, Мия FEED_AUDIT_1312_DAY, п.2). Forensic + shadow, только отчёт.
scale_recompute, econ_scale, INDEX_RULES и формулы не меняются.

Для карточек, у которых индекс подняли правила масштаба (scale_recompute, econ_scale, disaster_scale), а ущерба
нет (нет погибших, раненых, эвакуированных, разрушений и повреждённой инфраструктуры):
  1. какие признаки дали прибавку - разложение _recompute_severity по веткам;
  2. какой масштаб определён - метрики текста (_metric_floors: население, жертвы, здания, инфраструктура);
  3. какие правила применялись последовательно - журнал severity_decision.applied;
  4. не учтён ли признак дважды - одно и то же число/слово в двух правилах;
  5. почему неущербное событие стоит выше событий с погибшими - список видимых карточек с жертвами ниже него.
Контрольные случаи: Канада - Индия (48 -> 86), Volvo (48 -> 63), Эрик Трамп (49 -> 60)."""
import re

BOOST_RULES = ('scale_recompute', 'econ_scale', 'disaster_scale')
DAMAGE = re.compile(r'погиб\w*|убит\w*|жертв\w*|ранен\w*|пострадал\w*|эвакуир\w*|разрушен\w*|обрушил\w*|'
                    r'поврежден\w*|сгорел\w*|затоплен\w*|обесточ\w*|без света|без электричества', re.I)
GLOBAL = ('глобальн', 'по всему миру', 'worldwide', 'несколько стран', 'страны ес', 'мировой рынок', 'пандеми', 'pandemic')
RISKN = ('кризис', 'crisis', 'война', 'войн', 'war', 'санкц', 'sanction', 'дефицит', 'обвал', 'крах', 'эпидеми', 'дефолт',
         'default', 'коллапс', 'collapse', 'рецесс', 'recession', 'блэкаут', 'blackout', 'катастроф', 'эвакуац')
STRAT = ('газопровод', 'нефтепровод', 'санкц', 'sanction', 'ядерн', 'nuclear', 'аэс', 'пролив', 'strait', 'коридор',
         'энергосист', 'power grid', 'блэкаут', 'blackout', 'цепочк поставок', 'supply chain', 'swift', 'дефолт', 'default')
ECON = ('мосбирж', 'индекс ртс', 'обвал', 'дефолт', 'рецесс', 'девальвац', 'фнб', 'ликвидных активов', 'кредитный рейтинг пониз',
        'понизил кредитный рейтинг', 'понизило кредитный рейтинг', 'минимума с 20', 'дефицит бюджет', 'госдолг', 'распродаж на рынк')
CONTROL = (('Канада и Индия', 'Канада - Индия', 48, 86), ('Volvo', 'Volvo', 48, 63), ('сын Трампа', 'Эрик Трамп', 49, 60))


def _branches(e, fe):
    t = (e.get('title') or '')
    b = (t + ' ' + (e.get('summary') or '')).lower()
    out = {}
    try:
        fl = fe._disaster_scale_floor(b)
        out['пол_масштаба_текста'] = fl
        out['пол_после_аналитики'] = fe._sa_scale_floor(e, b, fl)
    except Exception as x:
        out['пол_масштаба_текста'] = 'ошибка: %s' % x
    try:
        f2, mx = fe._metric_floors(b, return_metrics=True)
        out['метрики_масштаба'] = {k: v for k, v in mx.items() if v}
        out['полы_метрик'] = f2
    except Exception:
        out['метрики_масштаба'] = {}
    out['глобальный_охват_и_риск_76'] = [w for w in GLOBAL if w in b] and [w for w in RISKN if w in b] or []
    out['стратегические_слова_62'] = [w for w in STRAT if w in b]
    out['экономические_слова_60'] = [w for w in ECON if w in b] if e.get('domain') == 'economy' else []
    try:
        x = dict(e)
        x['severity'] = (e.get('severity_decision') or {}).get('base') or e.get('severity')
        out['пересчёт_полный_текст'] = fe._recompute_severity(x)
        y = dict(x)
        y['summary'] = ''
        out['пересчёт_только_заголовок'] = fe._recompute_severity(y)
    except Exception as x:
        out['пересчёт_полный_текст'] = 'ошибка: %s' % x
    return out


def _why(br):
    w = []
    mx = br.get('метрики_масштаба') or {}
    if isinstance(br.get('пол_масштаба_текста'), (int, float)) and br['пол_масштаба_текста']:
        w.append('пол масштаба %s из чисел текста %s' % (br['пол_масштаба_текста'], mx))
    if br.get('глобальный_охват_и_риск_76'):
        w.append('глобальный охват + слово риска -> 76')
    if br.get('экономические_слова_60'):
        w.append('экономический пол 60 по словам %s' % br['экономические_слова_60'])
    if br.get('стратегические_слова_62'):
        w.append('стратегические слова -> 62: %s' % br['стратегические_слова_62'])
    if isinstance(br.get('пересчёт_только_заголовок'), (int, float)) and isinstance(br.get('пересчёт_полный_текст'), (int, float)) \
            and br['пересчёт_полный_текст'] > br['пересчёт_только_заголовок']:
        w.append('прибавку дал текст, а не заголовок: %s -> %s' % (br['пересчёт_только_заголовок'], br['пересчёт_полный_текст']))
    return w


def _double(ap, br):
    """Признак учтён дважды: два правила масштаба подряд подняли индекс, или пол масштаба держится на числе населения/денег,
    которое уже дало прибавку экономическому правилу."""
    rules = [a.get('rule') for a in ap if isinstance(a, dict) and a.get('rule') in BOOST_RULES and (a.get('to') or 0) > (a.get('from') or 0)]
    d = []
    if len(rules) >= 2:
        d.append('несколько правил масштаба подняли индекс: %s' % rules)
    mx = br.get('метрики_масштаба') or {}
    if 'econ_scale' in rules and mx.get('pop'):
        d.append('население %s и экономическое движение учтены разными правилами' % mx.get('pop'))
    return d


def run(events, fe):
    vis = [e for e in events if e.get('feed_visible') and not e.get('alerts_only')]
    dmg_vis = [e for e in vis if DAMAGE.search((e.get('title') or '') + ' ' + (e.get('summary') or '')[:400])]
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        ap = (e.get('severity_decision') or {}).get('applied') or []
        up = [a for a in ap if isinstance(a, dict) and a.get('rule') in BOOST_RULES
              and isinstance(a.get('from'), (int, float)) and isinstance(a.get('to'), (int, float)) and a['to'] > a['from']]
        if not up:
            continue
        text = (e.get('title') or '') + ' ' + (e.get('summary') or '')[:400]
        if DAMAGE.search(text):
            continue
        br = _branches(e, fe)
        sev = e.get('severity') or 0
        lower = [d for d in dmg_vis if (d.get('severity') or 0) < sev]
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'видима': bool(e.get('feed_visible')),
                     'домен': e.get('domain'), 'индекс': sev, 'база': (e.get('severity_decision') or {}).get('base'),
                     'журнал': [(a.get('rule'), a.get('from'), a.get('to'), (a.get('why') or '')[:80]) for a in ap if isinstance(a, dict)],
                     'прибавка': sum(a['to'] - a['from'] for a in up),
                     'ветки_пересчёта': br,
                     'что_дало_прибавку': _why(br) + ['%s: %s' % (a.get('rule'), a.get('why')) for a in up if a.get('rule') != 'scale_recompute'],
                     'двойной_учёт': _double(ap, br),
                     'видимых_с_жертвами_ниже': len(lower),
                     'примеры_ниже': [(d.get('severity'), (d.get('title') or '')[:70]) for d in sorted(lower, key=lambda d: -(d.get('severity') or 0))[:3]],
                     'индекс_не_меняется': True})
    ctrl = {}
    for key, name, f, t in CONTROL:
        r = next((r for r in rows if key in r['title']), None)
        ctrl[name] = r if r else 'нет в срезе (ожидалось %s -> %s)' % (f, t)
    # сравнение с реальными происшествиями: медиана видимых неущербных с прибавкой и видимых с жертвами
    def med(xs):
        xs = sorted(xs)
        return xs[len(xs) // 2] if xs else None
    nd_vis = [r['индекс'] for r in rows if r['видима']]
    return {'неущербных_с_прибавкой': len(rows), 'видимых': len(nd_vis),
            'медиана_видимых_неущербных_с_прибавкой': med(nd_vis),
            'медиана_видимых_с_жертвами': med([d.get('severity') or 0 for d in dmg_vis]),
            'видимых_с_жертвами': len(dmg_vis),
            'с_двойным_учётом': sum(1 for r in rows if r['двойной_учёт']),
            'контроль': ctrl,
            'карточки': sorted(rows, key=lambda r: (not r['видима'], -r['прибавка']))}
