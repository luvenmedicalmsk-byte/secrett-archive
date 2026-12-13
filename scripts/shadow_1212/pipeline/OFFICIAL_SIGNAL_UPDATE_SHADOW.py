"""OFFICIAL_SIGNAL_UPDATE_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2, п.7). Только отчёт.

Официальные сигналы (meta.kind из _OFFICIAL_SIGNAL_KINDS) освобождены от возрастного окна ленты, поэтому их
актуальность проверяется отдельно, по трём датам:
- дата бюллетеня: для ВОЗ - дата выпуска DON (поле date карточки ВОЗ не переписывается); для ФАО, GPSJam,
  JTWC, EUROCONTROL поле date ставится датой прогона, поэтому оно не годится: ФАО - first_seen (выход
  индекса), GPSJam - meta.day; у JTWC и EUROCONTROL даты выпуска в карточке нет - статус «не определяется»
  (first_seen - это первое появление шторма или FIR, а не дата последнего выпуска);
- дата данных: meta.month (ФАО), meta.day (GPSJam), «по состоянию на …» в тексте; если в карточке её нет -
  так и пишется, без догадок;
- периодичность выпуска по виду сигнала (таблица ниже) и, если в тексте указан предыдущий бюллетень
  («с момента публикации … 20 ноября»), фактический интервал.
Статус: «в пределах периодичности» / «ожидается новый выпуск» (прошло больше периода, меньше 1,5 периода) /
«выпуск просрочен» (больше 1,5 периода) / «разовое действие» (санкции, сбой облака - периода нет).
Контроль - Эбола, бюллетень ВОЗ DON632."""
import re
from datetime import datetime, date, timezone

PERIOD = {'outbreak': 14, 'food_prices': 35, 'gps_jamming': 1, 'airspace': 1, 'tropical_cyclone': 1,
          'space_weather': 1, 'tsunami': 1, 'sanctions': None, 'cloud_outage': None}
PERIOD_WHY = {'outbreak': 'ВОЗ: бюллетени DON по крупной вспышке - раз в 2 недели',
              'food_prices': 'ФАО: индекс цен - ежемесячно, в начале месяца', 'gps_jamming': 'GPSJam: ежедневно',
              'airspace': 'EUROCONTROL NOTAM: ежедневно', 'tropical_cyclone': 'JTWC: каждые 6 часов',
              'space_weather': 'ежедневно', 'tsunami': 'по событию, обновления в течение суток',
              'sanctions': 'разовое действие', 'cloud_outage': 'разовое событие'}
MON = {'января': 1, 'февраля': 2, 'марта': 3, 'апреля': 4, 'мая': 5, 'июня': 6, 'июля': 7, 'августа': 8,
       'сентября': 9, 'октября': 10, 'ноября': 11, 'декабря': 12}
PREV_RX = re.compile(r'(?:с момента|после)\s+публикации\s+предыдущ\w+[^.]{0,80}?(\d{1,2})\s+(' + '|'.join(MON) + r')\s+(\d{4})', re.I)
ASOF_RX = re.compile(r'по состоянию на\s+(\d{1,2})\s+(' + '|'.join(MON) + r')(?:\s+(\d{4}))?', re.I)


def _d(x):
    try:
        return date.fromisoformat(str(x)[:10])
    except Exception:
        return None


def run(events, fe):
    kinds = set(getattr(fe, '_OFFICIAL_SIGNAL_KINDS', ()) or PERIOD.keys())
    now = getattr(fe, '_SHADOW_NOW', None)
    today = _d(now) or datetime.now(timezone.utc).date()
    rows = []
    for e in events:
        m = e.get('meta') or {}
        k = m.get('kind')
        if k not in kinds or e.get('alerts_only'):
            continue
        s = e.get('summary') or ''
        if k in ('outbreak', 'sanctions'):
            bul = _d(e.get('date'))
            bul_how = 'дата выпуска (поле date)'
        elif k == 'gps_jamming' and m.get('day'):
            bul = _d(m.get('day'))
            bul_how = 'meta.day: день данных GPSJam'
        elif k == 'food_prices':
            bul = _d(e.get('first_seen'))
            bul_how = 'first_seen: выход индекса (поле date ставится датой прогона)'
        else:
            bul = None
            bul_how = 'дата выпуска в карточке не хранится; поле date - дата прогона, first_seen - первое появление шторма/FIR'
        data, data_how = None, 'в карточке не указана'
        if m.get('month'):
            try:
                y, mo = str(m['month']).split('-')[:2]
                data, data_how = date(int(y), int(mo), 1), 'meta.month (месяц данных)'
            except Exception:
                pass
        elif m.get('day'):
            data, data_how = _d(m.get('day')), 'meta.day (день данных)'
        else:
            a = ASOF_RX.search(s)
            if a:
                try:
                    data = date(int(a.group(3) or today.year), MON[a.group(2).lower()], int(a.group(1)))
                    data_how = '«по состоянию на» в тексте'
                except Exception:
                    pass
        prev = None
        p = PREV_RX.search(s)
        if p:
            try:
                prev = date(int(p.group(3)), MON[p.group(2).lower()], int(p.group(1)))
            except Exception:
                prev = None
        per = PERIOD.get(k)
        interval = (bul - prev).days if (bul and prev) else None
        eff = interval or per
        age = (today - bul).days if bul else None
        if per is None:
            st = 'разовое действие'
        elif age is None:
            st = 'не определяется: нет даты выпуска'
        elif age <= eff:
            st = 'в пределах периодичности'
        elif age <= eff * 1.5:
            st = 'ожидается новый выпуск'
        else:
            st = 'выпуск просрочен'
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:120], 'видима': bool(e.get('feed_visible')),
                     'вид': k, 'выпуск': m.get('don_id') or m.get('month') or m.get('day') or m.get('storm_id'),
                     'дата_бюллетеня': bul.isoformat() if bul else None, 'как_определена': bul_how,
                     'дата_данных': data.isoformat() if data else None, 'источник_даты_данных': data_how,
                     'предыдущий_бюллетень': prev.isoformat() if prev else None, 'фактический_интервал_дн': interval,
                     'периодичность_дн': per, 'периодичность_почему': PERIOD_WHY.get(k),
                     'возраст_бюллетеня_дн': age, 'следующий_ожидается': (bul.toordinal() + eff) if (bul and eff) else None,
                     'статус': st, 'индекс': e.get('severity'), 'поле_date': str(e.get('date') or '')[:10]})
    for r in rows:
        if r['следующий_ожидается']:
            r['следующий_ожидается'] = date.fromordinal(r['следующий_ожидается']).isoformat()
    vis = [r for r in rows if r['видима']]
    return {'официальных_в_ленте': len(vis), 'по_статусам': {s: sum(1 for r in vis if r['статус'] == s) for s in set(r['статус'] for r in vis)},
            'контроль_Эбола': next(({k2: r[k2] for k2 in ('выпуск', 'дата_бюллетеня', 'предыдущий_бюллетень', 'фактический_интервал_дн',
                                                        'дата_данных', 'источник_даты_данных', 'возраст_бюллетеня_дн', 'следующий_ожидается', 'статус')}
                                    for r in rows if 'Эбол' in r['title'] and r['видима']), 'нет в ленте'),
            'карточки': sorted(rows, key=lambda r: (not r['видима'], r['статус']))}
