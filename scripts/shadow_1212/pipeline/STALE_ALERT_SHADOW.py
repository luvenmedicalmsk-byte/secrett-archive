"""STALE_ALERT_SHADOW (15.12.2026, Мия, аудит ленты 15.12 вечер п.4). Только shadow: карточки не удаляются и не
скрываются (правило FEED_AUDIT: без автоматического удаления по возрасту) - только предложение пометки «устарело».

1) Тревоги и первые сообщения (ракетная опасность, воздушная тревога, «сообщают о взрывах», «прогремел взрыв» без
   чисел) старше 2 суток по дате first_seen (дата без времени).
2) Прогноз погоды на конкретный день недели («на понедельник/вторник…»), если этот день уже прошёл.
3) Карточка с меньшим числом погибших того же сюжета (STORY_CLUSTER, любой уровень связи), если есть более поздняя
   карточка с большим числом - «число обновлено»."""
import importlib.util
import os
import re
from datetime import datetime, timedelta

VERSION = 'STALE_ALERT_SHADOW v1 (15.12.2026)'
ALERT = re.compile(r'ракетн\w+ опасност\w*|воздушн\w+ тревог\w*|угроз\w+ (?:атаки )?БПЛА|сообщают о взрыв\w*|слышны взрыв\w*', re.I)
WD = {'понедельник': 0, 'вторник': 1, 'среду': 2, 'среда': 2, 'четверг': 3, 'пятницу': 4, 'пятница': 4, 'субботу': 5, 'суббота': 5,
      'воскресенье': 6}
WX = re.compile(r'погод\w*|снег\w*|метел\w*|гололед\w*|гололёд\w*|дожд\w*|мороз\w*', re.I)


def _d(s):
    try:
        return datetime.strptime(str(s)[:10], '%Y-%m-%d')
    except Exception:
        return None


def _sc():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STORY_CLUSTER_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sc_for_stale', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    now = datetime.utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    v = [e for e in events if e.get('feed_visible') is True]
    rows = []
    for e in v:
        t = e.get('title') or ''
        fs = _d(e.get('first_seen') or e.get('date'))
        if fs is None:
            continue
        if ALERT.search(t) and now - fs > timedelta(hours=48):
            rows.append({'id': e.get('id'), 'title': t[:120], 'first_seen': e.get('first_seen'), 'причина': 'тревога или первое сообщение старше 2 суток'})
            continue
        m = re.search(r'\bна (понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье)\b|\bв (понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье)\b', t, re.I)
        if m and WX.search(t):
            wd = WD[(m.group(1) or m.group(2)).lower()]
            target = fs + timedelta(days=(wd - fs.weekday()) % 7)
            if target < today:
                rows.append({'id': e.get('id'), 'title': t[:120], 'first_seen': e.get('first_seen'),
                             'причина': 'прогноз на %s - день прошёл' % target.strftime('%d.%m')})
    try:
        sc = _sc()
        f = {e.get('id'): sc.feat(e) for e in v}
        for i, a in enumerate(v):
            for b in v[i + 1:]:
                lv, _ = sc.link(f[a.get('id')], f[b.get('id')])
                if not lv or lv == 'weak':
                    continue
                da, db = f[a.get('id')].get('погибших'), f[b.get('id')].get('погибших')
                if da is None or db is None or da == db:
                    continue
                old, new = (a, b) if da < db else (b, a)
                if (_d(old.get('first_seen')) or now) <= (_d(new.get('first_seen')) or now):
                    rows.append({'id': old.get('id'), 'title': (old.get('title') or '')[:120], 'first_seen': old.get('first_seen'),
                                 'причина': 'число обновлено: в карточке %s - %s погибших' % (new.get('id'), max(da, db)), 'уровень_связи': lv})
    except Exception as ex:
        rows.append({'ошибка_сюжетов': str(ex)[:120]})
    return {'версия': VERSION, 'предложено': len(rows), 'карточки': rows,
            'примечание': 'только пометка «устарело»; удаление по возрасту не вводится'}
