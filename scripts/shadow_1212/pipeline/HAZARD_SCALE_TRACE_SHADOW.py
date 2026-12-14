"""HAZARD_SCALE_TRACE_SHADOW (14.12.2026, Мия, аудит 14.12 утро). Пакет наблюдаемости, только shadow.
Расчётный результат, _feed_hygiene, _hazard_scale, формулы, пороги и production не меняются.

Проблема: гигиена ленты (_feed_hygiene) меняет индекс без записи в журнал severity_decision. Сейчас это видно
только как запись E1 («изменение без записи в журнал; поле severity_hygiene_from») - без правила, признаков и чисел.

Что делает пакет: для каждой карточки, где гигиена меняла индекс (есть severity_hygiene_from или hazard_scale),
повторяет _feed_hygiene на копии этой карточки (индекс возвращён к значению до гигиены) и трассирует строки
fetch_events.py, на которых индекс изменился. По строке определяется ветка гигиены (счётчик cnt[...] рядом).
Для ветки «масштаб ЧС» дополнительно разбираются входные признаки и числа _hazard_scale.
Запись: правило и версия, исходный индекс, индекс после, ветка, признаки, показатели, этап, время среза, причина.
Затем - что сделали с индексом следующие правила (журнал после записи гигиены) и полный lineage:
база → правила журнала → гигиена → итог в ленте. Реконструкция идёт на одной карточке, поэтому ветки,
зависящие от соседних карточек, помечаются как «не воспроизведено»."""
import copy
import contextlib
import hashlib
import inspect
import io
import re
import sys

VERSION = 'HAZARD_SCALE_TRACE_SHADOW v1 (14.12.2026)'
STAGE = '_feed_hygiene - гигиена ленты: после SIC и правил масштаба, до _sev_post_hyg_0511'


def _branch_map(fe):
    """Номер строки fetch_events.py → (функция, ветка) для каждого присваивания e['severity'].
    Читается сам файл: функции конвейера обёрнуты трассировщиком E1, inspect видит обёртку.
    Ветка - ближайший счётчик cnt['...'] в 3 строках после присваивания, иначе ключ поля *_why рядом."""
    with open(fe.__file__, encoding='utf-8') as f:
        src = f.read().split('\n')
    labels, func = {}, None
    for i, line in enumerate(src):
        m = re.match(r'def (\w+)\(', line)
        if m:
            func = m.group(1)
        if "e['severity']" in line and '=' in line.split("e['severity']", 1)[1][:3]:
            lab = None
            for j in range(i, min(i + 4, len(src))):
                mm = re.search(r"cnt\[(['\"])(.+?)\1", src[j]) or re.search(r"e\['(severity_\w+_why)'\]", src[j])
                if mm:
                    lab = mm.group(mm.lastindex)
                    break
            labels[i + 1] = (func, lab or 'без метки')
    return labels


def _hazard_inputs(fe, t):
    """Разбор входов _hazard_scale по тем же выражениям (только чтение)."""
    low = t.lower()
    inc = 0
    for m in re.finditer(r'(\d[\d\s]{0,7})\s+(?:случа\w+\s+)?(?:подтоплен\w*|наводнен\w*|оползн\w*|обрушен\w*|вызов\w*)', low):
        inc += fe._hz_num(m.group(1))
    ev = 0
    for m in re.finditer(r'эвакуир\w*\s+(?:более|около|свыше|до)?\s*(\d[\d\s,.]{0,7})\s*(тыс\w*|млн)?', low):
        ev = max(ev, fe._hz_num(m.group(1).split(',')[0].split('.')[0]) * fe._hz_mult(m.group(2)))
    for m in re.finditer(r'(\d[\d\s]{0,7})\s*(тыс\w*\.?|млн)?\s+(?:человек|жителей)\s+(?:были\s+)?эвакуир', low):
        ev = max(ev, fe._hz_num(m.group(1)) * fe._hz_mult(m.group(2)))
    pw = 0
    for m in re.finditer(r'(\d[\d\s]{0,7})\s*(тыс\w*\.?|млн)?\s+(?:человек|домов|домохозяйств|жителей|абонентов|потребителей)\s+(?:остал\w+\s+)?без\s+(?:света|электричеств)', low):
        pw = max(pw, fe._hz_num(m.group(1)) * fe._hz_mult(m.group(2)))
    d = fe._hyg_deaths(t) or 0
    mega = fe._HZ_MEGA.search(low)
    par = re.search(r'парализ|режим\w* (?:чс|чрезвычайн)|чрезвычайн\w+ положен', low)
    parts = {'база': 54,
             'подтоплений/обрушений': 6 if inc >= 1000 else 4 if inc >= 100 else 2 if inc >= 10 else 0,
             'эвакуированных': 6 if ev >= 100_000 else 4 if ev >= 10_000 else 2 if ev >= 1000 else 0,
             'без света': 6 if pw >= 1_000_000 else 4 if pw >= 100_000 else 2 if pw >= 10_000 else 0,
             'погибших': 12 if d >= 20 else 8 if d >= 5 else 4 if d >= 1 else 0,
             'мегаполис': 6 if mega else 0, 'паралич / режим ЧС': 4 if par else 0}
    k = fe._HZ_KIND.search(t)
    return {'признак_ЧС_в_заголовке': k.group(0) if k else None,
            'показатели': {'подтоплений_обрушений': inc, 'эвакуированных': ev, 'без_света': pw, 'погибших': d,
                           'мегаполис': mega.group(0) if mega else None, 'паралич_режим_ЧС': par.group(0) if par else None},
            'слагаемые_оценки': parts, 'сумма': sum(parts.values()), 'потолок_оценки': 84,
            'оценка': min(sum(parts.values()), 84), 'оценка_функцией': fe._hazard_scale(t),
            'коридор': 'индекс зажимается в [оценка - 4; оценка + 8]'}


def _lab(labels, ln):
    for k in (ln - 1, ln - 2, ln, ln - 3):
        if k in labels:
            f, lab = labels[k]
            return '%s: %s' % (f, lab)
    return None


def _trace(fe, e, labels):
    x = copy.deepcopy(e)
    before = e.get('severity_hygiene_from')
    if before is None:
        before = e.get('severity')
    x['severity'] = before
    x.pop('severity_hygiene_from', None)
    x['feed_visible'] = True
    hits, st = [], {'v': before}
    fn = getattr(fe, '__file__', '') or ''

    def tr(frame, event, arg):
        if frame.f_code.co_filename == fn:
            if x.get('severity') != st['v']:
                hits.append({'строка': frame.f_lineno, 'функция': frame.f_code.co_name,
                             'ветка': _lab(labels, frame.f_lineno),
                             'было': st['v'], 'стало': x.get('severity')})
                st['v'] = x.get('severity')
            return tr
        return None
    old = sys.gettrace()
    sys.settrace(tr)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            fe._feed_hygiene([x])
    finally:
        sys.settrace(old)
    return before, x.get('severity'), hits


def run(events, fe):
    labels = _branch_map(fe)
    try:
        code_ver = hashlib.sha256(inspect.getsource(fe._feed_hygiene).encode('utf-8')).hexdigest()[:12]
    except Exception:
        code_ver = None
    when = getattr(fe, '_SHADOW_NOW', None)
    rows = []
    _ = labels
    for e in events:
        if e.get('alerts_only'):
            continue
        if e.get('severity_hygiene_from') is None and 'hazard_scale' not in e:
            continue
        t = (e.get('title') or '') + ' ' + (e.get('summary') or '')[:600]
        try:
            before, after, hits = _trace(fe, e, labels)
        except Exception as ex:
            rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:120], 'ошибка': str(ex)[:150]})
            continue
        sd = e.get('severity_decision') or {}
        ap = sd.get('applied') or []
        hyg_i = next((i for i, a in enumerate(ap) if a.get('rule') == '_feed_hygiene'), None)
        later = [(a.get('rule'), a.get('from'), a.get('to')) for a in (ap[hyg_i + 1:] if hyg_i is not None else [])]
        rec = {'правило': '_feed_hygiene', 'версия_кода_гигиены': code_ver, 'пакет': VERSION, 'этап': STAGE,
               'время_среза': when, 'исходный_индекс': before, 'индекс_после_гигиены': after,
               'ветки': hits or None}
        if any((h.get('ветка') or '').endswith('масштаб ЧС') for h in hits):
            hi = _hazard_inputs(fe, t)
            rec['входы_масштаба_ЧС'] = hi
            if before != after:
                rec['причина'] = ('масштаб ЧС: оценка %s по фактам текста (погибших %s, эвакуированных %s, без света %s); '
                                  'индекс %s вне коридора [%s; %s] → %s' % (hi['оценка'], hi['показатели']['погибших'],
                                  hi['показатели']['эвакуированных'], hi['показатели']['без_света'], before,
                                  hi['оценка'] - 4, hi['оценка'] + 8, after))
        elif hits:
            rec['причина'] = '; '.join('%s: %s → %s' % (h['ветка'], h['было'], h['стало']) for h in hits)
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'видима': bool(e.get('feed_visible')),
                     'запись_гигиены': rec,
                     'lineage': {'база': sd.get('base'),
                                 'правила_журнала': [(a.get('rule'), a.get('from'), a.get('to'), (a.get('why') or '')[:60]) for a in ap],
                                 'после_гигиены_правила': later, 'итог_в_ленте': e.get('severity'),
                                 'итог_совпадает_с_реконструкцией': (after == e.get('severity')) if not later else None}})
    ok = [r for r in rows if 'запись_гигиены' in r]
    return {'версия': VERSION, 'версия_кода_гигиены': code_ver, 'карточек_с_изменением_в_гигиене': len(ok),
            'видимых': sum(1 for r in ok if r['видима']),
            'по_веткам': _count(ok),
            'не_воспроизведено': sum(1 for r in ok if r['lineage']['итог_совпадает_с_реконструкцией'] is False),
            'после_гигиены_меняли_другие_правила': sum(1 for r in ok if r['lineage']['после_гигиены_правила']),
            'карточки': sorted(rows, key=lambda r: (not r.get('видима'), r.get('title') or ''))}


def _count(rows):
    c = {}
    for r in rows:
        for h in (r['запись_гигиены'].get('ветки') or []):
            k = h.get('ветка') or 'неизвестно'
            c[k] = c.get(k, 0) + 1
    return c
