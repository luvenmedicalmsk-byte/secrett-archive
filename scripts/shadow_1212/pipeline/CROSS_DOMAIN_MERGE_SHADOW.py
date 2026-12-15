"""CROSS_DOMAIN_MERGE_SHADOW (15.12.2026, Мия, аудит ленты 15.12 вечер п.1). Только shadow: лента, домены,
индексы в production не меняются.

Пары видимых карточек, которые STORY_CLUSTER связывает как probable_same_event (одно событие, место есть не у обеих),
но с разными доменами - поэтому STORY_MERGE_1512 (только confirmed) их не склеивает. Для каждой пары - какая карточка
осталась бы основной по правилу STORY_MERGE_1512 (больше погибших, затем меньший индекс, затем больше пострадавших)."""
import importlib.util
import os

VERSION = 'CROSS_DOMAIN_MERGE_SHADOW v1 (15.12.2026)'


def _sc():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STORY_CLUSTER_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sc_for_xdom', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    sc = _sc()
    v = [e for e in events if e.get('feed_visible') is True]
    f = {e.get('id'): sc.feat(e) for e in v}
    rows = []
    for i, a in enumerate(v):
        for b in v[i + 1:]:
            if (a.get('domain') or '') == (b.get('domain') or ''):
                continue
            try:
                lv, why = sc.link(f[a.get('id')], f[b.get('id')])
            except Exception:
                continue
            if lv != 'probable_same_event':
                continue
            fa, fb = f[a.get('id')], f[b.get('id')]

            def key(e, ff):
                d, h = ff.get('погибших'), ff.get('пострадавших')
                return (-(d if d is not None else -1), int(e.get('severity') or 0), -(h if h is not None else -1), str(e.get('id')))
            keep, hide = (a, b) if key(a, fa) <= key(b, fb) else (b, a)
            rows.append({'основная': {'id': keep.get('id'), 'title': (keep.get('title') or '')[:120], 'домен': keep.get('domain'),
                                      'индекс': keep.get('severity'), 'источник': keep.get('source')},
                         'скрылась_бы': {'id': hide.get('id'), 'title': (hide.get('title') or '')[:120], 'домен': hide.get('domain'),
                                         'индекс': hide.get('severity'), 'источник': hide.get('source')},
                         'основание': '; '.join(why)[:300]})
    return {'версия': VERSION, 'пар': len(rows), 'пары': rows,
            'примечание': 'probable_same_event с разными доменами; в production не склеиваются (STORY_MERGE_1512 - только confirmed)'}
