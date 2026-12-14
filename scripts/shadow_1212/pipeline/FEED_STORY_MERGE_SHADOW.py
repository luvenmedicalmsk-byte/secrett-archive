"""FEED_STORY_MERGE_SHADOW (14.12.2026, Мия, аудит ленты 14.12 вечер п.1). Только shadow: карточки не скрываются,
индексы, домены и production не меняются.

Что было бы с лентой, если бы одно событие показывалось одной карточкой. Группы берутся из STORY_CLUSTER_SHADOW
без изменений. Объединяются только участники уровня confirmed_same_event (решение Мии 14.12: probable и weak
на публикацию не влияют); probable остаются отдельными карточками и перечисляются рядом.
Какая карточка остаётся в ленте (одна на группу confirmed):
  1) больше погибших по заголовку; 2) больше пострадавших; 3) позже first_seen / last_update.
Индекс остающейся карточки не меняется и не берётся у других; числа не складываются и не усредняются.
Отчёт: размер ленты до и после, по каждой группе - какая карточка остаётся, какие скрылись бы, их индексы и домены."""
import importlib.util
import os

VERSION = 'FEED_STORY_MERGE_SHADOW v1 (14.12.2026)'


def _sc():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STORY_CLUSTER_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sc_for_merge', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    sc = _sc().run(events, fe)
    by = {e.get('id'): e for e in events}
    vis = [e for e in events if e.get('feed_visible')]
    rows, hidden = [], set()
    for g in sc.get('группы', []):
        lv = g.get('уровни_участников', {})
        nums = {n['id']: n for n in g.get('числа_по_карточкам', [])}
        conf = [i for i, l in lv.items() if l == 'confirmed_same_event' and i in by]
        prob = [i for i, l in lv.items() if l == 'probable_same_event' and i in by]
        if len(conf) < 2:
            continue

        def key(i):
            n, e = nums.get(i, {}), by[i]
            return (n.get('погибших') or -1, n.get('пострадавших') or -1,
                    str(e.get('last_update') or e.get('first_seen') or ''))
        keep = max(conf, key=key)
        gone = [i for i in conf if i != keep]
        hidden.update(gone)
        c = lambda i: {'id': i, 'title': by[i].get('title', '')[:110], 'индекс': by[i].get('severity'),
                       'домен': by[i].get('domain'), 'страна': by[i].get('country_code') or None,
                       'источник': by[i].get('source'), 'погибших': nums.get(i, {}).get('погибших'),
                       'пострадавших': nums.get(i, {}).get('пострадавших')}
        rows.append({'тип': g.get('тип'), 'карточек_в_группе': g.get('карточек'),
                     'остаётся': c(keep), 'скрылись_бы': [c(i) for i in gone],
                     'probable_остаются_отдельно': [c(i) for i in prob],
                     'домены_в_группе': sorted({by[i].get('domain') for i in conf + prob}),
                     'индексы_в_группе': sorted({by[i].get('severity') for i in conf + prob}),
                     'остающаяся_не_максимальная_по_индексу': by[keep].get('severity') < max(by[i].get('severity') or 0 for i in conf)})
    return {'версия': VERSION, 'видимых': len(vis), 'видимых_после_объединения': len(vis) - len(hidden),
            'скрылось_бы': len(hidden), 'групп_объединено': len(rows), 'группы': rows}
