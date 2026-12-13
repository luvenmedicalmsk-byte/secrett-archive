"""SEV_TRACE_DEDUP_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, п.1).

Только отчёт: журнал severity_decision.applied и сам severity не меняются, история не переписывается.
Правила под проверкой: sev_post_hyg_0511, scale_revert.
Повтор = запись того же правила с теми же from/to, что и предыдущая запись ЭТОГО же правила, при этом
между ними значение индекса не менялось другим шагом журнала, кроме записей, которые ведут ровно к from
повтора (переходящая карточка: прогон заново снижает индекс, правило заново поднимает - одно состояние).
Новое изменение значения (другие from/to) сохраняется. Записи разных правил не объединяются.
По каждой карточке: исходное число записей, повторы, уникальные изменения, сколько осталось бы,
переходы без объяснения (from записи не совпадает с to предыдущей; итог не совпадает с последней записью)."""

RULES = ('sev_post_hyg_0511', 'scale_revert')


def _dedup(ap):
    keep, rep = [], 0
    last = {}          # правило -> (from, to) последней сохранённой записи
    for a in ap:
        if not isinstance(a, dict):
            keep.append(a)
            continue
        r = a.get('rule')
        sig = (a.get('from'), a.get('to'))
        if r in RULES and last.get(r) == sig:
            rep += 1
            continue
        if r in RULES:
            last[r] = sig
        keep.append(a)
    return keep, rep


def _gaps(ap, final):
    out, prev = [], None
    for i, a in enumerate(ap):
        if not isinstance(a, dict):
            continue
        f = a.get('from')
        if prev is not None and isinstance(f, (int, float)) and f != prev:
            out.append({'шаг': i, 'правило': a.get('rule'), 'ожидалось_from': prev, 'from': f})
        if isinstance(a.get('to'), (int, float)):
            prev = a.get('to')
    if prev is not None and isinstance(final, (int, float)) and final != prev:
        out.append({'шаг': 'итог', 'последняя_запись': prev, 'индекс': final})
    return out


def run(events, fe):
    rows, tot_in, tot_rep = [], 0, 0
    by_rule = {r: 0 for r in RULES}
    for e in events:
        ap = (e.get('severity_decision') or {}).get('applied') or []
        if not ap:
            continue
        keep, rep = _dedup(ap)
        tot_in += len(ap)
        tot_rep += rep
        if not rep:
            continue
        for r in RULES:
            n_all = sum(1 for a in ap if isinstance(a, dict) and a.get('rule') == r)
            n_keep = sum(1 for a in keep if isinstance(a, dict) and a.get('rule') == r)
            by_rule[r] += n_all - n_keep
        uniq = len({(a.get('rule'), a.get('from'), a.get('to')) for a in ap if isinstance(a, dict)})
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:120], 'видима': bool(e.get('feed_visible')),
                     'индекс': e.get('severity'), 'записей': len(ap), 'повторов': rep,
                     'уникальных_изменений': uniq, 'осталось_бы': len(keep),
                     'журнал_после': [(a.get('rule'), a.get('from'), a.get('to')) for a in keep if isinstance(a, dict)],
                     'без_объяснения': _gaps(keep, e.get('severity')),
                     'индекс_не_меняется': True})
    # переходы без объяснения во всей оперативной ленте (журнал после дедупликации, чтобы повторы не множили разрывы)
    unexpl = []
    for e in events:
        if not e.get('feed_visible'):
            continue
        sd = e.get('severity_decision') or {}
        g = _gaps(_dedup(sd.get('applied') or [])[0], e.get('severity'))   # по журналу после дедупликации
        if g:
            unexpl.append({'id': e.get('id'), 'title': (e.get('title') or '')[:100], 'база': sd.get('base'),
                           'индекс': e.get('severity'), 'разрывы': g})
    return {'записей_всего': tot_in, 'повторов': tot_rep, 'по_правилам': by_rule,
            'карточек_с_повторами': len(rows),
            'видимых_с_разрывом_журнала': len(unexpl),
            'карточки': sorted(rows, key=lambda r: -r['повторов']),
            'разрывы_журнала_в_ленте': unexpl}
