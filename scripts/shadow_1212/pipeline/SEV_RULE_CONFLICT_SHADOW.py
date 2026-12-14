"""SEV_RULE_CONFLICT_SHADOW (13.12.2026, Мия: решение по Белгороду). Forensic + shadow, только отчёт.
Формулы, порядок production-правил, индекс карточек и дедупликация журнала не меняются; правила конфликта
в SEV_TRACE_DEDUP не включаются.

Конфликт: одно правило повышает индекс, другое в том же прогоне ограничивает его, и в следующем прогоне всё
повторяется (контроль - Белгород «2 человека погибли, 16 ранены…»: strike_weight 85 -> 90, sev_caps_0411 90 -> 78).

Что проверяется:
  1. кто запускается первым и кто последним - порядок проходов в production (RUN_ORDER ниже, из fetch_events);
  2. почему повышающее правило повторно поднимает уже ограниченное значение - его база и условие срабатывания;
  3. на каком основании ограничивающее правило ставит потолок - причина из журнала;
  4. один ли исходный индекс у обоих правил - from повышения и from ограничения;
  5. есть ли такой же конфликт на других карточках - поиск по журналам всех записей.
Дополнительно - один прогон двух правил на копии карточки (лента не трогается), чтобы показать цикл.

14.12.2026 (Мия, решение по аудиту 14.12 утро п.3) - два подхода в тени, на копии карточки, 3 прогона подряд:
  A. идемпотентность strike_weight: если правило уже применило ровно это повышение и следующий потолок
     sev_caps_0411 вернул индекс к текущему значению, повторное повышение не выполняется;
  B. разделение базового и итогового индекса - снят 14.12 (Мия выбрала A; B требовал нового хранимого поля).
14.12 (решение Мии): подход A, 4 условия пропуска - правило уже применило именно это повышение; текущий индекс
изменён последующим ограничителем; повтор снова привёл бы к тому же циклу; исходные условия правила не изменились.
Новых хранимых полей нет. Регрессия - на всех карточках с strike_weight в журнале (с потолком и без).
Критерий: индекс остаётся прежним (Белгород 78), журнал не растёт повторяющимися переходами, а реальное новое
изменение (контроль: другое число погибших в заголовке, при котором потолок не действует) записывается.
Порядок правил, потолок 78 и общая дедупликация не меняются; функции fetch_events вызываются как есть."""
import copy
import re
import io
import contextlib

# порядок проходов после SIC в production (fetch_events, блок enriched): первым идёт scale_revert,
# затем strike_weight ... sev_caps_0411 ... econ_scale; sev_caps_0411 вызывается ещё раз из _sev_post_hyg_0511
RUN_ORDER = ['scale_revert', 'strike_weight', 'mil_escalation', 'human_scale', 'casualty_floor', 'sev_caps_0411',
             'agri_output', 'econ_scale', 'gas_storage', 'sev_post_hyg_0511 (повторный sev_caps_0411)']


def _cycles(ap):
    """Цикл: ограничение правила B с X до Z повторено в журнале не меньше 2 раз, а повышающее правило A доводит
    индекс до X. Повышающее правило может удалять свою прежнюю строку (strike_weight, retain_recompute), поэтому
    соседство строк не требуется - считаются повторы ограничения и наличие повышения до того же X."""
    rows = [a for a in ap if isinstance(a, dict) and isinstance(a.get('from'), (int, float)) and isinstance(a.get('to'), (int, float))]
    caps = {}
    for a in rows:
        if a['to'] < a['from']:
            caps.setdefault((a.get('rule'), a['from'], a['to']), []).append((a.get('why') or '')[:90])
    out = {}
    for (rule_b, x, z), whys in caps.items():
        if len(whys) < 2:
            continue
        ups = [a for a in rows if a['to'] > a['from'] and a['to'] == x and a.get('rule') != rule_b]
        for a in ups[-1:]:
            out[(str(a.get('rule')), str(rule_b))] = [(a['from'], x, z, whys[-1])] * len(whys)
    return out, caps


def _simulate(fe, e):
    """Один прогон strike_weight и sev_caps_0411 на копии карточки."""
    x = copy.deepcopy(e)
    trace = [('до прогона', x.get('severity'))]
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            fe._strike_weight([x])
            trace.append(('после strike_weight', x.get('severity')))
            fe._sev_caps_0411([x])
            trace.append(('после sev_caps_0411', x.get('severity')))
    except Exception as ex:
        trace.append(('ошибка', str(ex)[:120]))
    return trace


def _jlen(x):
    return len(((x.get('severity_decision') or {}).get('applied')) or [])


def _dry_sw(fe, x):
    y = copy.deepcopy(x)
    with contextlib.redirect_stderr(io.StringIO()):
        fe._strike_weight([y])
    return y.get('severity')


def _last_sw_cap(x):
    """Последнее повышение strike_weight и следующий за ним потолок sev_caps_0411 из журнала."""
    ap = ((x.get('severity_decision') or {}).get('applied')) or []
    for i in range(len(ap) - 1, -1, -1):
        a = ap[i]
        if isinstance(a, dict) and a.get('rule') == 'strike_weight':
            cap = next((b for b in ap[i + 1:] if isinstance(b, dict) and b.get('rule') == 'sev_caps_0411'
                        and b.get('from') == a.get('to')), None)
            return a, cap
    return None, None


def _dry_sw_row(fe, x):
    """strike_weight на копии: (итоговый индекс, его последняя запись в журнале копии)."""
    y = copy.deepcopy(x)
    with contextlib.redirect_stderr(io.StringIO()):
        fe._strike_weight([y])
    ap = ((y.get('severity_decision') or {}).get('applied')) or []
    row = next((a for a in reversed(ap) if isinstance(a, dict) and a.get('rule') == 'strike_weight'), None)
    return y.get('severity'), row


def _a_skip(fe, x):
    """14.12 (Мия, подход A): SW_IDEMPOTENT пропускает повторное применение strike_weight, только если
    выполнены все 4 условия. Новых хранимых полей нет - всё берётся из журнала и прогона на копии."""
    sw, cap = _last_sw_cap(x)
    new, row = _dry_sw_row(fe, x)
    y = copy.deepcopy(x)
    y['severity'] = new
    with contextlib.redirect_stderr(io.StringIO()):
        fe._sev_caps_0411([y])
    c1 = bool(sw and row and row.get('from') == sw.get('from') and row.get('to') == sw.get('to'))   # уже применило именно это повышение
    c2 = bool(cap and cap.get('to') == x.get('severity') and x.get('severity') != (sw or {}).get('to'))  # индекс изменён последующим ограничителем
    c3 = y.get('severity') == x.get('severity')                                                        # повтор снова привёл бы к тому же циклу
    c4 = bool(row and sw and row.get('why') == sw.get('why'))                                         # исходные условия правила не изменились
    return {'пропустить': c1 and c2 and c3 and c4, 'уже_применено': c1, 'изменено_ограничителем': c2,
            'тот_же_цикл': c3, 'условия_не_изменились': c4}


def _one_run(fe, x, mode):
    j0, s0 = _jlen(x), x.get('severity')
    with contextlib.redirect_stderr(io.StringIO()):
        if mode == 'действующий':
            fe._strike_weight([x])
            fe._sev_caps_0411([x])
        elif mode == 'A':
            if not _a_skip(fe, x)['пропустить']:
                fe._strike_weight([x])
            fe._sev_caps_0411([x])
    ap = ((x.get('severity_decision') or {}).get('applied')) or []
    return {'индекс': x.get('severity'), 'новых_записей': _jlen(x) - j0, 'было': s0,
            'журнал_кончается_на_индексе': bool(ap) and ap[-1].get('to') == x.get('severity')}


def _approaches(fe, e):
    out = {}
    for mode in ('действующий', 'A'):
        x = copy.deepcopy(e)
        out[mode] = [_one_run(fe, x, mode) for _ in range(3)]
    t = e.get('title') or ''
    m = re.search(r'\d+(?= человек[а]? погиб)', t)
    ctl = {}
    if m:
        for mode in ('действующий', 'A'):
            x = copy.deepcopy(e)
            _one_run(fe, x, mode)
            x['title'] = t.replace(m.group(0), '25', 1)
            r = _one_run(fe, x, mode)
            ctl[mode] = {'заголовок': x['title'][:80], **r,
                         'изменение_отражено': r['индекс'] != r['было'] and r['журнал_кончается_на_индексе']}
    ok = {mode: (all(r['индекс'] == e.get('severity') for r in out[mode]) and all(r['новых_записей'] == 0 for r in out[mode][1:])
                 and (not ctl or ctl[mode]['изменение_отражено'])) for mode in out}
    return {'условия_A_на_первом_прогоне': _a_skip(fe, copy.deepcopy(e)),
            '3_прогона_на_копии': out, 'контроль_реального_изменения': ctl or 'в заголовке нет числа погибших',
            'критерий_выполнен': ok}


def _regression(fe, events):
    """Регрессия подхода A на всех карточках, где strike_weight есть в журнале (с потолком и без):
    индекс после 3 прогонов на копии должен совпасть с действующим порядком, повторные строки - не появляться."""
    out = []
    for e in events:
        ap = (e.get('severity_decision') or {}).get('applied') or []
        if e.get('alerts_only') or not any(isinstance(a, dict) and a.get('rule') == 'strike_weight' for a in ap):
            continue
        cur, a_ = copy.deepcopy(e), copy.deepcopy(e)
        rc = [_one_run(fe, cur, 'действующий') for _ in range(3)]
        ra = [_one_run(fe, a_, 'A') for _ in range(3)]
        capped = any(isinstance(x, dict) and x.get('rule') == 'sev_caps_0411' for x in ap)
        out.append({'id': e.get('id'), 'title': (e.get('title') or '')[:110], 'видима': bool(e.get('feed_visible')),
                    'есть_потолок_sev_caps_0411': capped, 'индекс': e.get('severity'),
                    'действующий_индексы': [r['индекс'] for r in rc], 'A_индексы': [r['индекс'] for r in ra],
                    'действующий_новых_строк': [r['новых_записей'] for r in rc], 'A_новых_строк': [r['новых_записей'] for r in ra],
                    'индекс_совпадает': [r['индекс'] for r in rc] == [r['индекс'] for r in ra],
                    'A_пропускал': _a_skip(fe, copy.deepcopy(e))['пропустить']})
    return {'карточек_с_strike_weight': len(out), 'с_потолком': sum(1 for r in out if r['есть_потолок_sev_caps_0411']),
            'индекс_совпал_у_всех': all(r['индекс_совпадает'] for r in out),
            'A_пропускал_повтор': sum(1 for r in out if r['A_пропускал']),
            'строк_за_3_прогона_действующий': sum(sum(r['действующий_новых_строк']) for r in out),
            'строк_за_3_прогона_A': sum(sum(r['A_новых_строк']) for r in out), 'карточки': out}


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        ap = (e.get('severity_decision') or {}).get('applied') or []
        cyc, caps = _cycles(ap)
        rep = {k: v for k, v in cyc.items() if len(v) >= 2}
        if not rep:
            continue
        t = e.get('title') or ''
        try:
            dead, hurt = fe._cf_counts(t)
        except Exception:
            dead, hurt = None, None
        sw = [a for a in ap if isinstance(a, dict) and a.get('rule') == 'strike_weight']
        for (up, cap), seq in rep.items():
            last = seq[-1]
            rows.append({
                'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'индекс': e.get('severity'),
                'повышает': up, 'ограничивает': cap, 'повторов_цикла': len(seq),
                '1_порядок': {'первым': up if (up in RUN_ORDER and cap in RUN_ORDER and RUN_ORDER.index(up) < RUN_ORDER.index(cap)) else cap,
                              'последним': cap if (up in RUN_ORDER and cap in RUN_ORDER and RUN_ORDER.index(up) < RUN_ORDER.index(cap)) else up,
                              'примечание': 'sev_caps_0411 вызывается дважды: в блоке после SIC и из _sev_post_hyg_0511'},
                '2_почему_повышение_повторяется': (
                    'strike_weight берёт базой from своей первой записи (%s), а не текущий индекс; '
                    'новое значение %s отличается от индекса прошлого прогона %s - правило снова пишет повышение'
                    % (sw[0].get('from') if sw else '?', last[1], e.get('severity'))) if up == 'strike_weight' else
                    'повышающее правило не видит потолок предыдущего прогона',
                '3_основание_потолка': last[3], 'погибших_по_заголовку': dead, 'пострадавших_по_заголовку': hurt,
                '4_исходные_индексы': {'from_повышения': last[0], 'from_ограничения': last[1],
                                       'один_исходный_индекс': last[0] == last[1]},
                'цикл_в_журнале': seq[-4:],
                'один_прогон_на_копии': _simulate(fe, e),
                'подход_A': _approaches(fe, e) if (up, cap) == ('strike_weight', 'sev_caps_0411') else 'пара правил другая - подход A для неё не строился',
                'индекс_не_меняется': True, 'порядок_правил_не_меняется': True})
    pairs = {}
    for r in rows:
        k = '%s -> %s' % (r['повышает'], r['ограничивает'])
        pairs[k] = pairs.get(k, 0) + 1
    ctrl = next((r for r in rows if 'украинская атака дронов' in r['title'] or 'Белгород' in r['title']), 'нет в срезе')
    return {'порядок_проходов': RUN_ORDER, 'карточек_с_циклом': len(rows),
            'видимых': sum(1 for r in rows if r['видима']), '5_пары_правил': pairs,
            'контроль_Белгород': ctrl, 'регрессия_A': _regression(fe, events),
            'карточки': sorted(rows, key=lambda r: -r['повторов_цикла'])}
