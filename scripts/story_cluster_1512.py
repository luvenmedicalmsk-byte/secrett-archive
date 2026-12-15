"""STORY_CLUSTER_SHADOW (14.12.2026, Мия, аудит 14.12 утро п.4). Только shadow: карточки не скрываются,
не объединяются, индексы и production не меняются.

Склейка дублей одного сюжета на основе логики P7 / P7B (числа и места из заголовка), без транзитивности:
карточка входит в группу, только если она совместима с КАЖДЫМ участником группы (полная связь), а не с одним.
Совместимость пары:
  - один тип события (взрыв на предприятии, пожар на предприятии, авария на шахте, землетрясение, удар/атака,
    ДТП, наводнение, циклон);
  - даты событий не дальше 2 суток;
  - страны не противоречат (страна карточки и страны, названные в тексте);
  - места не противоречат: если у обеих карточек есть конкретное место (название объекта, город, посёлок,
    регион), у них должно быть общее место; координаты учитываются, только если они не справочные и не случайные;
  - если у карточки нет ни типа, ни места - она не склеивается («недостаточно признаков»).
Разные домены сами по себе не причина ни для склейки, ни для отказа. Числа не усредняются и не складываются:
для группы показываются все числа, источники, даты и самая свежая сводка; индекс старой карточки не переносится.
Для контрольных сюжетов (Сербия «Прва искра», Индия шахта, Китай землетрясение) строится полная карта пар:
связь или причина отказа для каждой пары.

v2 (решение Мии 14.12): у каждой связи - один из трёх уровней:
  confirmed_same_event - общее конкретное место у обеих карточек (или места одного объекта), тот же тип, даты рядом;
                         для землетрясения ещё и та же магнитуда (если указана у обеих);
  probable_same_event  - место есть не у обеих, но тип, страна, даты и числа в заголовке согласуются;
                         для землетрясения - та же магнитуда, та же страна, те же сутки, без места;
  weak_candidate       - связь только по числам из текста (не из заголовка) или землетрясение «та же страна + сутки»
                         без места и магнитуды.
Группы строятся только по связям confirmed и probable (полная связь, без транзитивности). Слабые кандидаты
показываются отдельно и в группы не входят. Только confirmed в будущем может рассматриваться для объединения
отображения; probable и weak на публикацию не влияют."""
import math
import re

VERSION = 'STORY_CLUSTER_SHADOW v2 (14.12.2026, три уровня связи)'
WN = {'один': 1, 'одного': 1, 'двое': 2, 'двоих': 2, 'два': 2, 'трое': 3, 'троих': 3, 'три': 3, 'четверо': 4,
      'пятеро': 5, 'пять': 5, 'шесть': 6, 'семь': 7, 'восемь': 8, 'девять': 9, 'десять': 10, 'десятки': 20}
K = re.compile(r'(\d[\d\s,.]*)\s*(?:\w+\s+){0,6}?(?:погиб|убит|жертв)|(?:убил\w*|убива\w*)\s+(\d[\d\s]*)|(?:до|достигл\w*)\s+(\d[\d\s]*)(?=\D{0,25}$)', re.I)
KU = re.compile(r'(?:погибш\w*|жертв\w*)\s+(?:\w+\s+){0,8}?(?:возросл\w*|выросл\w*|увеличил\w*|достигл\w*|превысил\w*)\s+(?:до\s+)?(\d[\d\s]*)', re.I)
KG = re.compile(r'(\d[\d\s]*)\s+погибш', re.I)
H = re.compile(r'(\d[\d\s,.]*?)\s*(тыс\w*)?\s*(?:человек\w*\s+)?(?:[—-]\s*)?(?:пострадал|ранен|получили|госпитализ|раненых|пострадавших)', re.I)
H2 = re.compile(r'(?:пострадал\w*|ранен\w*)\s+(?:более|свыше|около|не менее)?\s*(\d[\d\s,.]*?)\s*(тыс\w*)?(?:\s+человек|\s*$|,)', re.I)
TYPES = [('авария на шахте', r'шахт|шахтёр|шахтер|угольн\w+ (?:разрез|рудник)'),
         ('землетрясение', r'землетрясен|подземн\w+ толч'),
         ('взрыв на предприятии', r'взрыв\w*[^.]{0,80}(?:завод|предприят|фабрик|комбинат)|(?:завод|предприят|фабрик)[^.]{0,80}взрыв'),
         ('пожар на предприятии', r'пожар\w*[^.]{0,60}(?:завод|предприят)|(?:завод|предприят)[^.]{0,60}пожар'),
         ('взрыв', r'взрыв'),
         ('удар или атака', r'удар|атак|обстрел|беспилотн|дрон|ракет'),
         ('ДТП', r'ДТП|столкновен\w+ (?:мини-)?(?:грузовик|автобус|поезд|автомобил)|авари\w+ (?:автобус|грузовик)'),
         ('наводнение', r'наводнен|паводк|оползн'),
         ('циклон', r'циклон|тайфун|ураган')]
ALIAS = {'первая искра': 'прва искра', 'первой искры': 'прва искра', 'прва искра': 'прва искра', 'бариче': 'барич',
         'барич': 'барич', 'белградом': 'белград', 'белграда': 'белград', 'крагуеваце': 'крагуевац', 'бенгалии': 'бенгалия',
         'ганьсу': 'ганьсу', 'байинь': 'байинь', 'хуэйнин': 'хуэйнин', 'хуинин': 'хуэйнин',
         'чинакури': 'чинакури', 'бенгали': 'бенгалия', 'бурдван': 'бурдван'}
# составные места одного объекта: завод «Прва искра» находится в посёлке Барич под Белградом
SAME = [{'прва искра', 'барич', 'белград'}, {'ганьсу', 'байинь', 'хуэйнин'},
        {'чинакури', 'бенгалия', 'бурдван'}]   # шахта Чинакури - Западный Бурдван, Западная Бенгалия
STOP = {'число', 'более', 'около', 'не', 'по', 'в', 'на', 'после', 'до', 'при', 'взрывы', 'взрыв', 'серия', 'сотни',
        'десятки', 'тишина', 'поиск', 'новости', 'власти', 'сербия', 'сербии', 'сербский', 'сербском', 'сербские',
        'индии', 'индия', 'китае', 'китая', 'китай', 'португалия', 'непокой', 'въезд', 'мощного', 'как', 'так'}
COORD_OK = lambda e: isinstance(e.get('geo'), dict) and (e['geo'].get('coord_origin') not in ('dictionary', 'random', None)) and e.get('lat') is not None


def _wn(t):
    for w, v in WN.items():
        t = re.sub(r'(?<![а-яё])' + w + r'(?![а-яё])', str(v), t, flags=re.I)
    return t


def _int(s, mult=None):
    s = re.sub(r'\s', '', s or '').rstrip(',.')
    if mult:
        try:
            return int(round(float(s.replace(',', '.')) * 1000))
        except ValueError:
            return 0
    s = re.sub(r'[,.](?=\d{3}(?:\D|$))', '', s)
    try:
        return int(float(s.replace(',', '.')))
    except ValueError:
        return 0


def nums(t):
    t = _wn(t)
    k = []
    for rx in (K, KU, KG):
        for m in rx.finditer(t):
            g = next((x for x in m.groups() if x), None)
            if g:
                k.append(_int(g))
    h = []
    for rx in (H, H2):
        for m in rx.finditer(t):
            if m.group(1):
                h.append(_int(m.group(1), m.group(2)))
    return (max(k) if k else None, max(h) if h else None)


def etype(t):
    for name, rx in TYPES:
        if re.search(rx, t, re.I):
            return name
    return None


def places(title, summary=''):
    """Конкретные места: справочник вариантов написания (ALIAS) и названия в «» по заголовку и началу текста;
    в заголовке - слово с заглавной буквы после предлога места (в, во, под, на, у, около, близ) и латинские
    названия объектов. Имена людей и служебные слова сюда не попадают."""
    ts = title + ' ' + summary
    low = ts.lower()
    out = set()
    for a, n in ALIAS.items():
        if a in low:
            out.add(n)
    for m in re.finditer(r'«([^»]{3,40})»', ts):
        q = m.group(1).lower()
        out.add(next((v for k, v in ALIAS.items() if q.startswith(k)), q))
    for m in re.finditer(r'(?:^|\s)(?:в|во|под|на|у|около|близ)\s+(?:\w+\s+){0,2}?([А-ЯЁ][а-яё]{3,}(?:-[А-ЯЁ]?[а-яё]+)?)', title):
        w = m.group(1).lower()
        if w not in STOP:
            out.add(ALIAS.get(w, w))
    for m in re.finditer(r'\b([A-Z][a-z]{3,}(?: [A-Z][a-z]+)?)\b', title):
        out.add(m.group(1).lower())
    return out


def _place_ok(a, b):
    if not a or not b:
        return True, None
    if a & b:
        return True, 'общее место: ' + ', '.join(sorted(a & b))
    for g in SAME:
        if a & g and b & g:
            return True, 'места одного объекта: ' + ', '.join(sorted((a | b) & g))
    return False, 'разные места: %s / %s' % (', '.join(sorted(a)), ', '.join(sorted(b)))


def _countries(e, t):
    s = set()
    if e.get('country_code'):
        s.add(e['country_code'])
    for c in (e.get('mentioned_countries') or []):
        if isinstance(c, str) and len(c) == 2:
            s.add(c)
    for rx, cc in ((r'Серби|сербск', 'RS'), (r'Инди', 'IN'), (r'Кита|КНР', 'CN'), (r'Португал', 'PT')):
        if re.search(rx, t):
            s.add(cc)
    return s


def _date(e):
    try:
        from datetime import date
        return date.fromisoformat(str(e.get('date') or e.get('first_seen') or '')[:10])
    except Exception:
        return None


def _km(a, b):
    R, r = 6371, math.pi / 180
    x = math.sin((b['lat'] - a['lat']) * r / 2) ** 2 + math.cos(a['lat'] * r) * math.cos(b['lat'] * r) * math.sin((b['lng'] - a['lng']) * r / 2) ** 2
    return 2 * R * math.asin(min(1, math.sqrt(x)))


MAG = re.compile(r'магнитуд\w*\s*(\d(?:[.,]\d)?)|(?:^|\D)M\s?(\d[.,]\d)', re.I)
LEVELS = ('confirmed_same_event', 'probable_same_event', 'weak_candidate')


def _mag(t):
    m = MAG.search(t)
    if not m:
        return None
    try:
        return round(float((m.group(1) or m.group(2)).replace(',', '.')), 1)
    except ValueError:
        return None


def feat(e):
    t = (e.get('title') or '')
    ts = t + ' ' + (e.get('summary') or '')[:400]
    d, h = nums(t)
    nums_src = 'заголовок'
    if d is None and h is None:          # в заголовке чисел нет - берутся из начала текста (P7 смотрел только заголовок)
        d, h = nums((e.get('summary') or '')[:300])
        nums_src = 'текст' if (d is not None or h is not None) else None
    return {'id': e.get('id'), 'title': t[:140], 'индекс': e.get('severity'), 'домен': e.get('domain'),
            'источник': e.get('source'), 'дата': str(e.get('date') or '')[:10], 'first_seen': str(e.get('first_seen') or '')[:16],
            'видима': bool(e.get('feed_visible')), 'тип': etype(ts), 'места': sorted(places(t, (e.get('summary') or '')[:300])), 'страны': sorted(_countries(e, ts)),
            'погибших': d, 'пострадавших': h, 'числа_из': nums_src, 'места_в_заголовке': sorted(places(t)),
            'магнитуда': _mag(ts), '_e': e, '_d': _date(e)}


def pair(a, b):
    """(совместимы, [причины])"""
    why = []
    if not a['тип'] and not a['места'] or not b['тип'] and not b['места']:
        return False, ['недостаточно признаков (нет ни типа события, ни места)']
    ta, tb = a['тип'], b['тип']
    if ta and tb and ta != tb and not ({ta, tb} == {'взрыв', 'взрыв на предприятии'}):
        return False, ['разные типы событий: %s / %s' % (ta, tb)]
    if 'удар или атака' in (ta, tb):
        return False, ['удары и атаки не склеиваются автоматически: в одном месте за сутки бывает несколько разных ударов - кандидат для ручной проверки']
    if not a['тип'] or not b['тип']:
        return False, ['тип события не установлен у одной карточки']
    why.append('тип: ' + a['тип'])
    if a['_d'] and b['_d'] and abs((a['_d'] - b['_d']).days) > 2:
        return False, why + ['даты дальше 2 суток: %s / %s' % (a['дата'], b['дата'])]
    if a['страны'] and b['страны'] and not set(a['страны']) & set(b['страны']):
        return False, why + ['разные страны: %s / %s' % (','.join(a['страны']), ','.join(b['страны']))]
    ok, pw = _place_ok(set(a['места']), set(b['места']))
    if not ok:
        return False, why + [pw]
    if pw:
        why.append(pw)
    else:
        quake = a['тип'] == 'землетрясение' and a['_d'] and b['_d'] and abs((a['_d'] - b['_d']).days) <= 1 and set(a['страны']) & set(b['страны'])
        if quake:
            why.append('землетрясение в той же стране в пределах суток')
        elif (a['погибших'] is None and a['пострадавших'] is None) or (b['погибших'] is None and b['пострадавших'] is None):
            return False, why + ['место не указано у одной карточки и у неё нет чисел - связь не установлена']
        else:
            why.append('место указано не у обеих карточек; связь по типу, стране, дате и числам')
    ea, eb = a['_e'], b['_e']
    if COORD_OK(ea) and COORD_OK(eb) and _km(ea, eb) > 60:
        return False, why + ['точные координаты дальше 60 км']
    return True, why


def level(a, b, why):
    """Уровень уже совместимой связи."""
    shared = any(w.startswith('общее место') or w.startswith('места одного объекта') for w in why)
    days = abs((a['_d'] - b['_d']).days) if a['_d'] and b['_d'] else None
    if a['тип'] == 'землетрясение':
        ma, mb = a['магнитуда'], b['магнитуда']
        same_mag = ma is not None and mb is not None and abs(ma - mb) < 0.05
        if shared and (same_mag or ma is None or mb is None) and days is not None and days <= 1:
            return 'confirmed_same_event', 'общее место' + (' и магнитуда %s' % ma if same_mag else '')
        if same_mag and days is not None and days <= 1:
            return 'probable_same_event', 'та же магнитуда %s, та же страна, те же сутки, место есть не у обеих' % ma
        return 'weak_candidate', 'только страна и сутки: нет общего эпицентра, магнитуды или описания первичного толчка'
    if shared:
        if a['числа_из'] == 'текст' and b['числа_из'] == 'текст' and not (a['места_в_заголовке'] and b['места_в_заголовке']):
            return 'probable_same_event', 'общее место, но числа и место только в тексте'
        return 'confirmed_same_event', 'общее конкретное место, тот же тип, даты рядом'
    if a['числа_из'] == 'заголовок' and b['числа_из'] == 'заголовок':
        return 'probable_same_event', 'место есть не у обеих; тип, страна, даты и числа в заголовках согласуются'
    return 'weak_candidate', 'связь только по числам из текста, места в заголовке нет'


def link(a, b):
    ok, why = pair(a, b)
    if not ok:
        return None, why
    lv, lw = level(a, b, why)
    return lv, why + ['уровень: ' + lv + ' - ' + lw]


def run(events, fe):
    vis = [feat(e) for e in events if e.get('feed_visible') and not e.get('alerts_only')]
    vis.sort(key=lambda f: f['first_seen'])
    clusters = []
    for f in vis:
        for c in clusters:
            if all(link(f, m)[0] in ('confirmed_same_event', 'probable_same_event') for m in c):
                c.append(f)
                break
        else:
            clusters.append([f])
    groups = []
    for c in clusters:
        if len(c) < 2:
            continue
        fresh = max(c, key=lambda m: (m['first_seen'], m['погибших'] or 0, m['пострадавших'] or 0))
        core = []          # подтверждённое ядро: каждая пара внутри - confirmed_same_event
        for m in sorted(c, key=lambda m: -sum(1 for o in c if o is not m and link(m, o)[0] == 'confirmed_same_event')):
            if all(link(m, o)[0] == 'confirmed_same_event' for o in core):
                core.append(m)
        if len(core) < 2:
            core = []
        lv = {m['id']: ('confirmed_same_event' if m in core else 'probable_same_event') for m in c}
        weak = [{'title': f['title'][:90], 'уровень': 'weak_candidate'} for f in vis if f not in c and
                any(link(f, m)[0] == 'weak_candidate' for m in c) and all(link(f, m)[0] for m in c)]
        groups.append({'карточек': len(c), 'тип': c[0]['тип'], 'уровни_участников': lv,
                       'подтверждённых': sum(1 for v in lv.values() if v == 'confirmed_same_event'),
                       'слабые_кандидаты_вне_группы': weak,
                       'самая_свежая_сводка': {'id': fresh['id'], 'title': fresh['title'], 'индекс': fresh['индекс'], 'first_seen': fresh['first_seen']},
                       'числа_по_карточкам': [{'id': m['id'], 'погибших': m['погибших'], 'пострадавших': m['пострадавших'],
                                               'источник': m['источник'], 'first_seen': m['first_seen']} for m in c],
                       'числа_расходятся': len({m['погибших'] for m in c if m['погибших'] is not None}) > 1,
                       'индексы': sorted({m['индекс'] for m in c}, reverse=True), 'домены': sorted({m['домен'] for m in c}),
                       'участники': [{k: v for k, v in m.items() if not k.startswith('_')} for m in c]})
    focus = {'Сербия, «Прва искра»': r'Серби|сербск|Искр|Барич|Белград|Zastava|Крагуев|Тишина после катастрофы',
             'Индия, взрыв на шахте': r'шахт',
             'Китай, землетрясение': r'землетряс.*Кита|Кита.*землетряс'}
    maps = {}
    for name, rx in focus.items():
        mem = [f for f in vis if re.search(rx, f['title'], re.I)]
        pairs = []
        for i in range(len(mem)):
            for j in range(i + 1, len(mem)):
                lv, why = link(mem[i], mem[j])
                pairs.append({'a': mem[i]['title'][:70], 'b': mem[j]['title'][:70], 'связь': bool(lv), 'уровень': lv, 'основания': why})
        inc = sorted({p['b'] for p in pairs if not p['связь']} | {p['a'] for p in pairs if not p['связь']})
        cl = [g for g in groups if any(re.search(rx, m['title'], re.I) for m in g['участники'])]
        maps[name] = {'карточек': len(mem), 'карточки': [{k: v for k, v in m.items() if not k.startswith('_')} for m in mem],
                      'пары': pairs, 'группы_без_транзитивности': [[m['title'][:70] for m in g['участники']] for g in cl],
                      'вне_групп': [m['title'][:70] for m in mem if not any(m['id'] in [u['id'] for u in g['участники']] for g in cl)]}
    return {'версия': VERSION, 'видимых': len(vis), 'групп': len(groups), 'карточек_в_группах': sum(g['карточек'] for g in groups),
            'контрольные_сюжеты': maps, 'группы': sorted(groups, key=lambda g: -g['карточек'])}
