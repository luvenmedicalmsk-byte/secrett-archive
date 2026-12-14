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

VERSION = 'FEED_STORY_MERGE_SHADOW v4 (15.12.2026, другие сообщения)'
# v4 (решение Мии 15.12): число из скрытой карточки, которого нет у основной (или оно больше), показывается
# у основной отдельной строкой «В других сообщениях: 88 пострадавших (источник)». Это не подтверждённое и не
# суммарное значение; индекс основной карточки не меняется и не переносится.
# v3 (решение Мии 15.12): выбор основной карточки:
#   1) больше погибших по заголовку (числа различаются - выбор по числу, не по индексу);
#   2) при одинаковом числе погибших - меньший индекс;
#   3) затем больше пострадавших; более позднее обновление преимущества не даёт (последний порядок - по id).
# Проверка потери содержания: у скрытой карточки нет чисел или мест, которых нет у основной.
# v2 (решение Мии 14.12, вечер): у каждой скрытой карточки - lineage: в какую карточку объединена, уровень связи,
# основание (тип, место, даты, числа из STORY_CLUSTER), исходный источник, индекс, домен и first_seen; исходная
# карточка не удаляется и не меняется. Проверка обратимости: восстановление по lineage возвращает исходный набор
# видимых карточек без потерь (те же id, источники, индексы).


def _sc():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STORY_CLUSTER_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sc_for_merge', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    scm = _sc()
    sc = scm.run(events, fe)
    by = {e.get('id'): e for e in events}
    vis = [e for e in events if e.get('feed_visible')]
    rows, hidden, lineage = [], set(), {}
    pairs = {}
    for _name, mp in (sc.get('контрольные_сюжеты') or {}).items():
        for pr in mp.get('пары', []) if isinstance(mp, dict) else []:
            if isinstance(pr, dict) and pr.get('a') and pr.get('b'):
                pairs[frozenset((pr['a'], pr['b']))] = pr
    for g in sc.get('группы', []):
        lv = g.get('уровни_участников', {})
        nums = {n['id']: n for n in g.get('числа_по_карточкам', [])}
        conf = [i for i, l in lv.items() if l == 'confirmed_same_event' and i in by]
        prob = [i for i, l in lv.items() if l == 'probable_same_event' and i in by]
        if len(conf) < 2:
            continue

        def key(i):
            n, e = nums.get(i, {}), by[i]
            d = n.get('погибших')
            return (-(d if d is not None else -1), e.get('severity') or 0,
                    -(n.get('пострадавших') if n.get('пострадавших') is not None else -1), str(i))
        keep = min(conf, key=key)
        kn = nums.get(keep, {})
        kpl = set(scm.feat(by[keep])['места'])
        gone = [i for i in conf if i != keep]
        hidden.update(gone)
        for i in gone:
            try:
                _lv, _why = scm.link(scm.feat(by[i]), scm.feat(by[keep]))
            except Exception as ex:
                _lv, _why = None, ['ошибка расчёта связи: %s' % str(ex)[:80]]
            pr = {'почему': '; '.join(_why), 'связь_с_остающейся': _lv}
            hn = nums.get(i, {})
            loss = []
            for fld in ('погибших', 'пострадавших'):
                if hn.get(fld) is not None and (kn.get(fld) is None or hn[fld] > kn[fld]):
                    loss.append('%s: у скрытой %s, у основной %s' % (fld, hn[fld], kn.get(fld)))
            AGENCY = {'танюг', 'синьхуа', 'тасс', 'риа', 'рейтер', 'reuters', 'ап', 'афп', 'анадолу', 'интерфакс'}
            same = set().union(*[g_ for g_ in scm.SAME if g_ & kpl]) if any(g_ & kpl for g_ in scm.SAME) else set()
            extra = sorted(set(scm.feat(by[i])['места']) - kpl - same - AGENCY)
            if extra:
                loss.append('места только у скрытой: ' + ', '.join(extra))
            lineage[i] = {'объединена_в': keep, 'возможная_потеря_содержания': loss, 'уровень': lv.get(i), 'связь_с_остающейся': pr['связь_с_остающейся'],
                          'тип': g.get('тип'),
                          'основание': pr.get('почему') or pr.get('основание') or
                          'одна группа STORY_CLUSTER, уровень confirmed_same_event у обеих карточек',
                          'источник': by[i].get('source'), 'индекс': by[i].get('severity'), 'домен': by[i].get('domain'),
                          'first_seen': by[i].get('first_seen'), 'title': by[i].get('title', '')[:140],
                          'остающаяся_выбрана_по': 'больше погибших; при равном числе - меньший индекс; затем больше пострадавших; время обновления не учитывается'}
        c = lambda i: {'id': i, 'title': by[i].get('title', '')[:110], 'индекс': by[i].get('severity'),
                       'домен': by[i].get('domain'), 'страна': by[i].get('country_code') or None,
                       'источник': by[i].get('source'), 'погибших': nums.get(i, {}).get('погибших'),
                       'пострадавших': nums.get(i, {}).get('пострадавших')}
        other = {}
        for i in gone:
            hn = nums.get(i, {})
            for fld, word in (('погибших', 'погибших'), ('пострадавших', 'пострадавших')):
                v = hn.get(fld)
                if v is not None and (kn.get(fld) is None or v > kn[fld]):
                    o = other.setdefault((fld, v), {'число': v, 'что': word, 'источники': [], 'id': []})
                    if by[i].get('source') not in o['источники']:
                        o['источники'].append(by[i].get('source'))
                    o['id'].append(i)
        other_lines = ['В других сообщениях: %s %s (%s)' % (o['число'], (o['что'][:-2] + 'ий') if (o['число'] % 10 == 1 and o['число'] % 100 != 11) else o['что'], ', '.join(str(x) for x in o['источники']))
                       for o in sorted(other.values(), key=lambda o: o['что'])]
        rows.append({'другие_сообщения_у_основной': other_lines,
                     'тип': g.get('тип'), 'карточек_в_группе': g.get('карточек'),
                     'остаётся': c(keep), 'скрылись_бы': [c(i) for i in gone],
                     'probable_остаются_отдельно': [c(i) for i in prob],
                     'домены_в_группе': sorted({by[i].get('domain') for i in conf + prob}),
                     'индексы_в_группе': sorted({by[i].get('severity') for i in conf + prob}),
                     'остающаяся_не_максимальная_по_индексу': by[keep].get('severity') < max(by[i].get('severity') or 0 for i in conf)})
    # обратимость: лента после объединения + восстановление по lineage == исходная лента
    after = [e for e in vis if e.get('id') not in hidden]
    restored = after + [by[i] for i in lineage]
    sig = lambda xs: sorted((e.get('id'), e.get('source'), e.get('severity'), e.get('domain')) for e in xs)
    rev = {'восстановлено_карточек': len(lineage), 'совпадает_с_исходной_лентой': sig(restored) == sig(vis),
           'исходные_источники_сохранены': all(by[i].get('source') == lineage[i]['источник'] for i in lineage),
           'все_скрытые_указывают_на_видимую': all(lineage[i]['объединена_в'] not in hidden for i in lineage)}
    return {'версия': VERSION, 'lineage': lineage, 'обратимость': rev, 'видимых': len(vis), 'видимых_после_объединения': len(vis) - len(hidden),
            'скрылось_бы': len(hidden), 'групп_объединено': len(rows),
            'строк_других_сообщений': sum(len(r['другие_сообщения_у_основной']) for r in rows),
            'потеря_после_строк': sum(1 for i, v in lineage.items()
                                      if any(not l.startswith('места') for l in v['возможная_потеря_содержания'])
                                      and not any(str(by[i].get('source')) in ' '.join(r['другие_сообщения_у_основной']) for r in rows)),
            'скрытых_с_возможной_потерей': sum(1 for v in lineage.values() if v['возможная_потеря_содержания']),
            'группы': rows}
