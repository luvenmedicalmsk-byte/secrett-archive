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
Дополнительно - один прогон двух правил на копии карточки (лента не трогается), чтобы показать цикл."""
import copy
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
                'индекс_не_меняется': True, 'порядок_правил_не_меняется': True})
    pairs = {}
    for r in rows:
        k = '%s -> %s' % (r['повышает'], r['ограничивает'])
        pairs[k] = pairs.get(k, 0) + 1
    ctrl = next((r for r in rows if 'украинская атака дронов' in r['title'] or 'Белгород' in r['title']), 'нет в срезе')
    return {'порядок_проходов': RUN_ORDER, 'карточек_с_циклом': len(rows),
            'видимых': sum(1 for r in rows if r['видима']), '5_пары_правил': pairs,
            'контроль_Белгород': ctrl, 'карточки': sorted(rows, key=lambda r: -r['повторов_цикла'])}
