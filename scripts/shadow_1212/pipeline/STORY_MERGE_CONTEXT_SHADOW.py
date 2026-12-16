"""STORY_MERGE_CONTEXT_SHADOW (16.12.2026, Мия, пакет 1 после аудита 16.12 ночь). Только shadow: лента, склейки,
маршрутизация в контекст и индексы в production не меняются.

Проверяет результат ПОСЛЕ всех этапов склейки и маршрутизации (на опубликованном наборе).
А. Сюжет не должен исчезать из ленты. Группа склейки = основная карточка + скрытые дубли (story_merge_1512 → merge_1512.into,
   story_merge → incident_of). Если ни одна карточка группы не видна в ленте, а основная ушла в контекст, предлагается
   вернуть в ленту лучший из скрытых дублей: сообщение о самом событии (не о последствии), затем больше погибших, затем свежее, затем больше пострадавших. Новая карточка не
   создаётся, индекс не переносится (у возвращённой карточки - её собственный), ссылки на исходные сохраняются.
   Защита от цикла: не возвращается дубль, который сам старше порога устаревания (дата появления старше 3 суток; last_update обновляется каждым прогоном),
   и не возвращается карточка, у которой уже есть собственная причина контекста.
Б. Последствие события - не дубль самого события. Скрытый дубль с признаками последствия (дефицит, цены, рынок, поставки,
   расследование, саботаж, санкции) при основной карточке о жертвах/разрушениях помечается: «последствие, не дубль» -
   кандидат в отдельную карточку той же сюжетной группы.
В. Обратная ситуация: в ленте старые карточки сюжета, а более свежая карточка с большим числом погибших ушла в контекст."""
import importlib.util
import os
import re
from datetime import datetime

VERSION = 'STORY_MERGE_CONTEXT_SHADOW v1 (16.12.2026)'
CONSEQ = re.compile(r'дефицит\w*|цен[аыуе]\w*\b|рост\w* цен|рын(?:ок|к)\w*|поставк\w*|экспорт\w*|импорт\w*|акци[ий]\b|котировк\w*|'
                    r'расследу\w*|расследовани\w*|саботаж\w*|санкци\w*|страхов\w*|биржев\w*', re.I)
STALE_DAYS = 3


def _sc():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STORY_CLUSTER_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sc_for_smctx', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _d(s):
    try:
        return datetime.strptime(str(s)[:10], '%Y-%m-%d')
    except Exception:
        return None


def _vis(e):
    return e.get('feed_visible') is not False


def _row(e, f=None):
    r = {'id': e.get('id'), 'title': (e.get('title') or '')[:120], 'индекс': e.get('severity'), 'домен': e.get('domain'),
         'first_seen': e.get('first_seen'), 'last_update': e.get('last_update'), 'в_ленте': _vis(e),
         'скрыта_по': e.get('hide_reason')}
    if f:
        r['погибших'] = f.get('погибших')
        r['пострадавших'] = f.get('пострадавших')
    return r


def run(events, fe):
    sc = _sc()
    by = {e.get('id'): e for e in events}
    groups = {}
    for e in events:
        hr = e.get('hide_reason')
        main = None
        if hr == 'story_merge_1512':
            main = (e.get('merge_1512') or {}).get('into')
        elif hr == 'story_merge':
            main = e.get('incident_of')
        if main and main in by:
            groups.setdefault(main, []).append(e)
    newest = max((_d(e.get('first_seen') or e.get('date')) for e in events if _d(e.get('first_seen') or e.get('date'))), default=None)
    a_rows, b_rows = [], []
    for mid, members in groups.items():
        m = by[mid]
        cards = [m] + members
        if any(_vis(c) for c in cards):
            pass
        elif m.get('context_only') or m.get('hide_reason') == 'context_gate':
            feats = {c.get('id'): sc.feat(c) for c in cards}
            cand = []
            for c in members:
                lu = _d(c.get('first_seen') or c.get('date'))
                if newest and lu and (newest - lu).days > STALE_DAYS:
                    continue
                own = [h for h in (c.get('hide_reasons') or []) if h.get('code') not in ('story_merge', 'story_merge_1512') and not h.get('diag')]
                if own:
                    continue
                cand.append(c)
            best = None
            if cand:
                best = max(cand, key=lambda c: (not CONSEQ.search(c.get('title') or ''), (feats[c['id']].get('погибших') or -1), str(c.get('first_seen') or ''),
                                                (feats[c['id']].get('пострадавших') or -1)))
            a_rows.append({'основная': _row(m, feats[mid]), 'причина_контекста': [h.get('why') or h.get('src') for h in (m.get('hide_reasons') or []) if h.get('code') == 'context_gate'],
                           'скрытых_дублей': len(members), 'вернуть_в_ленту': _row(best, feats[best['id']]) if best else None,
                           'возвращаемая_это_последствие': bool(best and CONSEQ.search(best.get('title') or '')),
                           'почему_нет_кандидата': None if best else 'все дубли устарели или имеют собственную причину скрытия - сюжет остаётся в контексте',
                           'ссылки_сохраняются': [c.get('id') for c in cards]})
        fm = sc.feat(m)
        for c in members:
            t = c.get('title') or ''
            if CONSEQ.search(t) and not CONSEQ.search(m.get('title') or ''):
                b_rows.append({'дубль': _row(c), 'основная': _row(m, fm), 'признак_последствия': CONSEQ.search(t).group(0),
                               'предложение': 'последствие, не дубль: показывать отдельной карточкой той же сюжетной группы'})
    # В. обратная ситуация - через связи STORY_CLUSTER (confirmed/probable)
    c_rows = []
    pool = [e for e in events if (_vis(e) or e.get('hide_reason') == 'context_gate') and not e.get('alerts_only')]
    f = {e.get('id'): sc.feat(e) for e in pool}
    vis = [e for e in pool if _vis(e)]
    ctx = [e for e in pool if not _vis(e)]
    for c in ctx:
        fc = f[c['id']]
        if fc.get('погибших') is None:
            continue
        linked = []
        for v in vis:
            lv, _ = sc.link(fc, f[v['id']])
            if lv in ('confirmed_same_event', 'probable_same_event'):
                linked.append((v, lv))
        if not linked:
            continue
        older = [(v, lv) for v, lv in linked if str(v.get('first_seen') or '') <= str(c.get('first_seen') or '')
                 and (f[v['id']].get('погибших') or -1) < fc['погибших']]
        if older and len(older) == len(linked):
            c_rows.append({'в_контексте': _row(c, fc), 'причина_контекста': [h.get('why') or h.get('src') for h in (c.get('hide_reasons') or []) if h.get('code') == 'context_gate'],
                           'в_ленте_старее_и_меньше': [dict(_row(v, f[v['id']]), уровень_связи=lv) for v, lv in older],
                           'предложение': 'свежая карточка с большим числом погибших должна быть в ленте вместо старых'})
    return {'версия': VERSION, 'групп_склейки': len(groups), 'сюжет_исчез_из_ленты': len(a_rows), 'вернуть': sum(1 for r in a_rows if r['вернуть_в_ленту']),
            'последствие_не_дубль': len(b_rows), 'свежая_в_контексте': len(c_rows), 'А': a_rows, 'Б': b_rows, 'В': c_rows,
            'примечание': 'проверка на опубликованном наборе после всех этапов; новая карточка не создаётся, индекс не переносится'}
