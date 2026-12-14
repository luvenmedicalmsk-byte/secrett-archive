"""MILITARY_STRIKE_TRANSLATION_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, п.3).

Только отчёт: заголовок, домен, страна и индекс в ленте не меняются.
Английское strike переводится машинно как «забастовка». Оригинал в карточке не хранится, поэтому проверка
идёт по русскому тексту:
- военный контекст (ракеты, авиация, армия, хуситы, коалиция, удар по объекту, погибшие от удара) и нет
  трудового -> «забастовка» -> «удар» (в тени);
- трудовой контекст (профсоюз, рабочие, зарплата, бастующие, сотрудники, водители, врачи, учителя) -> не трогать;
- оба контекста или ни одного -> неоднозначно, не исправлять.
Последствия исправления считаются тем же кодом конвейера на исправленном тексте: тип по реестру
(_canon_type_of), домен (detect_domain), класс (_sic_class), лексическая оценка (estimate_severity).
Страна: исправление слова на страну не влияет; показывается текущая страна и упомянутые страны."""
import re

STRIKE = re.compile(r'забастовк(\w*)', re.I)
MIL = re.compile(r'ракет\w*|авиа\w*|авиаудар\w*|ВВС|армия|армии|армией|военн\w*|хусит\w*|коалици\w*|бомб\w*|дрон\w*|беспилот\w*|'
                 r'обстрел\w*|артиллер\w*|истребител\w*|ПВО|боевик\w*|ХАМАС|Хезболл\w*|ЦАХАЛ|убит\w*|погиб\w*|ранен\w*|'
                 r'взрыв\w*|танкер\w*', re.I)
LABOR = re.compile(r'профсоюз\w*|рабоч\w*|работник\w*|сотрудник\w*|зарплат\w*|заработн\w*|бастующ\w*|бастовал\w*|бастуют|'
                   r'трудов\w*|водител\w*|учител\w*|врач\w*|медик\w*|медсест\w*|шахтёр\w*|шахтер\w*|докер\w*|пилот\w* авиакомпани\w*|'
                   r'требовани\w* повышени|остановили работу|прекратили работу|пикет\w*|голодовк\w*', re.I)
# «голодовка в тюрьме» - не удар: тюремные протесты остаются трудовым/протестным контекстом
_FORMS = {'': 'удар', 'а': 'удар', 'и': 'удара', 'у': 'удар', 'ой': 'ударом', 'е': 'ударе', 'ам': 'ударам', 'ах': 'ударах', 'ами': 'ударами'}


def _fix(t):
    t = re.sub(r'забастовк\w*\s+в\s+тюрьм\w*', 'удар по тюрьме', t, flags=re.I)
    return STRIKE.sub(lambda m: _FORMS.get(m.group(1).lower(), 'удар'), t)


def _consequences(fe, t, s):
    out = {}
    try:
        out['тип'] = fe._canon_type_of(t, s)
        if isinstance(out['тип'], tuple):
            out['тип'] = out['тип'][0]
    except Exception as ex:
        out['тип'] = 'ошибка: %s' % str(ex)[:60]
    try:
        out['домен'] = fe.detect_domain(t, s)
    except Exception as ex:
        out['домен'] = 'ошибка: %s' % str(ex)[:60]
    try:
        out['класс'] = fe._sic_class(t, s)
        if isinstance(out['класс'], tuple):
            out['класс'] = out['класс'][0]
    except Exception as ex:
        out['класс'] = 'ошибка: %s' % str(ex)[:60]
    try:
        out['оценка'] = fe.estimate_severity(t, s)
    except Exception as ex:
        out['оценка'] = 'ошибка: %s' % str(ex)[:60]
    return out


CHAIN = ('_scale_revert', '_strike_weight', '_mil_escalation', '_human_scale', '_casualty_floor', '_sev_caps_0411',
         '_feed_hygiene', '_sev_post_hyg_0511')


def _chain(fe, e, t2, s2, cons):
    """v2 (Мия 14.12, вечер): изменение домена, типа и индекса проверяется одной цепочкой. Копия карточки с исправленным
    текстом, доменом и типом проходит те же шаги индекса, что и в production (по порядку прогона), начиная с лексической
    оценки исправленного текста. Только копия; журнал шагов - из самой копии."""
    import contextlib, copy, io
    x = copy.deepcopy(e)
    x['title'], x['summary'] = t2, s2
    if isinstance(cons.get('домен'), str):
        x['domain'] = cons['домен']
    base = cons.get('оценка')
    if not isinstance(base, (int, float)):
        return {'итог': None, 'почему': 'нет лексической оценки исправленного текста'}
    x['severity'] = base
    x['severity_decision'] = {'v': 1, 'base': base, 'applied': []}
    for k in ('severity_hygiene_from', 'severity_hygiene_trace', 'severity_hygiene_first_from'):
        x.pop(k, None)
    steps, errs = [], []
    for fn in CHAIN:
        f = getattr(fe, fn, None)
        if not f:
            continue
        before = x.get('severity')
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                f([x])
        except Exception as ex:
            errs.append('%s: %s' % (fn, str(ex)[:60]))
            continue
        if x.get('severity') != before:
            steps.append({'шаг': fn, 'с': before, 'на': x.get('severity')})
    prod = e.get('severity_decision') or {}
    return {'лексическая_оценка': base, 'итог': x.get('severity'), 'шаги': steps, 'ошибки_шагов': errs,
            'домен': x.get('domain'),
            'production_сейчас': {'база': prod.get('base'), 'итог': e.get('severity'),
                                  'шаги': [(a.get('rule'), a.get('from'), a.get('to')) for a in (prod.get('applied') or [])
                                           if isinstance(a, dict)],
                                  'гигиена_с': e.get('severity_hygiene_from')},
            'примечание': 'приближённо: шаги индекса по порядку прогона на одной копии; шаги, зависящие от соседних '
                          'карточек (кластеры, потолки ленты), на одной копии не воспроизводятся'}


FULL = ('_accomplished_apply', '_unverified_feed_gate', '_scale_revert', '_strike_weight', '_mil_escalation', '_human_scale',
        '_casualty_floor', '_sev_caps_0411', '_agri_output', '_econ_scale', '_gas_storage', '_macro_signal', '_tail_caps',
        '_incident_reset', '_decency_filter', '_official_event_class', '_cap_feed_gate', '_context_feed_gate',
        '_incident_collapse', '_market_shock_2511', '_clim_pulse_floor_2511', '_feed_hygiene', '_sev_post_hyg_0511')


def _reset(evs):
    for x in evs:
        sd = x.get('severity_decision') if isinstance(x.get('severity_decision'), dict) else None
        if sd and isinstance(sd.get('base'), (int, float)):
            x['severity'] = sd['base']
            x['severity_decision'] = {'v': 1, 'base': sd['base'], 'route': sd.get('route'), 'applied': []}
        for k in ('severity_hygiene_from', 'severity_hygiene_trace', 'severity_hygiene_first_from'):
            x.pop(k, None)


def _run_full(fe, evs):
    import contextlib, io
    errs = []
    for fn in FULL:
        f = getattr(fe, fn, None)
        if not f:
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                f(evs)
        except Exception as ex:
            errs.append('%s: %s' % (fn, str(ex)[:60]))
    return errs


def _journal(x):
    return [(a.get('rule'), a.get('from'), a.get('to')) for a in ((x.get('severity_decision') or {}).get('applied') or [])
            if isinstance(a, dict)]


def _chain_full(fe, events, cid, t2, s2, cons):
    """v3 (Мия 15.12): расчёт на полном наборе карточек. Все карточки возвращаются к базе своего журнала и проходят
    шаги индекса в порядке прогона дважды: контроль (как есть) и с исправленной карточкой. Контроль сверяется с
    production (сколько карточек воспроизведено), шаги исправленной карточки - с production-журналом,
    влияние на соседние карточки - разница контроля и исправленного прогона по всем остальным карточкам."""
    import copy
    prod = {x.get('id'): x.get('severity') for x in events}
    prod_j = next((_journal(x) for x in events if x.get('id') == cid), [])
    A = copy.deepcopy(events); _reset(A); ea = _run_full(fe, A)
    B = copy.deepcopy(events); _reset(B)
    for x in B:
        if x.get('id') == cid:
            x['title'], x['summary'] = t2, s2
            if isinstance(cons.get('домен'), str):
                x['domain'] = cons['домен']
            if isinstance(cons.get('оценка'), (int, float)):
                x['severity'] = cons['оценка']
                x['severity_decision']['base'] = cons['оценка']
    eb = _run_full(fe, B)
    a = {x.get('id'): x for x in A}; b = {x.get('id'): x for x in B}
    same = sum(1 for i, v in prod.items() if i in a and a[i].get('severity') == v)
    neigh = [{'id': i, 'title': (a[i].get('title') or '')[:80], 'контроль': a[i].get('severity'), 'с_исправлением': b[i].get('severity')}
             for i in a if i != cid and i in b and a[i].get('severity') != b[i].get('severity')]
    return {'production': {'итог': prod.get(cid), 'шаги': prod_j},
            'контроль_полный_набор': {'итог': a.get(cid, {}).get('severity'), 'шаги': _journal(a.get(cid, {})),
                                      'совпадает_с_production': a.get(cid, {}).get('severity') == prod.get(cid)},
            'исправленный_полный_набор': {'итог': b.get(cid, {}).get('severity'), 'шаги': _journal(b.get(cid, {})),
                                          'домен': b.get(cid, {}).get('domain')},
            'воспроизведение_production_по_всем_карточкам': '%d из %d' % (same, len(prod)),
            'соседние_карточки_изменились': neigh[:20], 'соседних_изменилось': len(neigh),
            'ошибки_шагов': ea + eb}


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        if not STRIKE.search(t + ' ' + s):
            continue
        ctx = t + ' ' + s[:600]
        mil, lab = bool(MIL.search(ctx)), bool(LABOR.search(ctx))
        if mil and not lab:
            verdict = 'удар'
        elif lab and not mil:
            verdict = 'забастовка'
        else:
            verdict = 'неоднозначно'
        row = {'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'решение': verdict,
               'военные_признаки': sorted(set(m.group(0).lower() for m in MIL.finditer(ctx)))[:8],
               'трудовые_признаки': sorted(set(m.group(0).lower() for m in LABOR.finditer(ctx)))[:8],
               'сейчас': {'домен': e.get('domain'), 'тип': (e.get('domain_decision') or {}).get('canon_type') or e.get('canon_type'),
                          'класс': e.get('sic_class'), 'страна': e.get('country_code'),
                          'упомянуты': e.get('mentioned_countries'), 'индекс': e.get('severity')}}
        if verdict == 'удар':
            t2, s2 = _fix(t), _fix(s)
            row['заголовок_shadow'] = t2[:140]
            row['до_исправления'] = _consequences(fe, t, s)
            row['после_исправления'] = _consequences(fe, t2, s2)
            row['страна'] = 'исправление слова страну не меняет'
            row['цепочка_индекса'] = _chain(fe, e, t2, s2, row['после_исправления'])
            try:
                row['цепочка_полный_набор'] = _chain_full(fe, events, e.get('id'), t2, s2, row['после_исправления'])
            except Exception as ex:
                row['цепочка_полный_набор'] = {'ошибка': str(ex)[:200]}
        rows.append(row)
    return {'версия': 'MILITARY_STRIKE_TRANSLATION v3 (15.12.2026, полный набор карточек)',
            'неоднозначные_не_меняются': all('цепочка_индекса' not in r for r in rows if r['решение'] != 'удар'),
            'карточек': len(rows), 'исправлено_бы': sum(1 for r in rows if r['решение'] == 'удар'),
            'забастовка_оставлена': sum(1 for r in rows if r['решение'] == 'забастовка'),
            'неоднозначно': sum(1 for r in rows if r['решение'] == 'неоднозначно'),
            'карточки': rows}
