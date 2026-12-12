"""DOMAIN_TRACE: последовательность записей домена до опубликованного значения для видимых карточек, где
опубликованный домен расходится с итогом арбитра (final != published), или запись после арбитра меняла домен,
или canon_type «Киберугроза» при домене не «технологии». Раздельно по механизмам: ARBITER (канон),
W17_canary (запись после арбитра), D5_PRIVACY (предохранитель), CLASSIFIER без арбитра.
Ничего не исправляет: при расхождении final/published сначала выясняется право последнего записывающего."""

def run(events, fe):
    rows = []
    for e in events:
        if not e.get('feed_visible') or e.get('alerts_only'):
            continue
        dd = e.get('domain_decision') or {}
        tr = dd.get('trace') or []
        stages = [x.get('stage') for x in tr]
        after_arb = False
        if 'ARBITER' in stages:
            i = stages.index('ARBITER')
            after_arb = any(x.get('from') != x.get('to') for x in tr[i + 1:])
        mech = None
        if dd.get('final') and dd.get('published') and dd.get('final') != dd.get('published'):
            mech = 'W17_canary' if 'W17_canary' in stages else ('D5_PRIVACY' if any(x.get('rule') == 'D5_PRIVACY' for x in tr) else 'расхождение final/published')
        elif after_arb:
            mech = 'запись после арбитра'
        elif e.get('canon_type') == 'Киберугроза' and e.get('domain') != 'technology':
            mech = 'канон «Киберугроза», домен не технологии' + (' (арбитр не вызывался)' if not dd.get('arbiter') else '')
        elif dd.get('arbiter') and dd.get('reason') == 'canon_type precedence' and stages and dd.get('original') != dd.get('final'):
            mech = 'ARBITER по канону «%s»' % e.get('canon_type')
        if not mech:
            continue
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'домен': e.get('domain'), 'canon_type': e.get('canon_type'),
                     'механизм': mech, 'final': dd.get('final'), 'published': dd.get('published'), 'last_writer': dd.get('last_writer'),
                     'stale': dd.get('stale'), 'трасса': [(x.get('stage'), x.get('rule'), x.get('from'), x.get('to')) for x in tr]})
    import collections
    return {'карточек': len(rows), 'по_механизмам': dict(collections.Counter(r['механизм'].split(' (')[0] for r in rows)), 'карточки': rows}
