"""HAZARD_SCALE_DEATHS_SHADOW (14.12.2026, Мия). Только shadow.
_hazard_scale, ветка «массовая гибель ↑», формулы, пороги, INDEX_RULES и production не меняются.

v2 (решение Мии 14.12, после отчёта): направление - непрерывный рост вклада погибших (не ступени 50/100/500).
Это выбор направления исследования, не утверждённая формула. Обязательные условия, которые проверяет пакет:
 1. фоновые накопленные числа (прошлые события) исключаются ДО оценки - фразой BG из пакета S1_BACKGROUND_TOTAL
    (импорт, а не свой конкурирующий фильтр);
 2. одно число погибших не учитывается дважды - в оценке масштаба ЧС и в ветке «массовая гибель ↑»:
    показываются оба итога - «как сейчас взаимодействуют ветки» и «погибшие учтены один раз»
    (подробный разбор - пакет HAZARD_CASUALTY_INTERACTION_SHADOW);
 3. вклад погибших, раненых и эвакуированных считается и показывается отдельно;
 4. эвакуированные - масштаб события, а не человеческий ущерб: они не входят во вклад погибших и раненых
    и не запускают нижнюю границу за гибель;
 5. показывается, упёрлась ли оценка в потолок 84 и в границу коридора [оценка - 4; оценка + 8];
 6. все карточки ветки в срезе и контрольные примеры (сравнение на 15 реальных карточках месяца отчёт
    собирает теми же функциями по срезам истории).

Непрерывный вклад погибших: round(4 + 7 * log10(погибших)), не больше 30 (1 → 4, 14 → 12, 39 → 15, 61 → 16,
100 → 18, 500 → 23, 1000 → 25). Раненые (только вариант «+ раненые»): +2 / +4 / +6 за 50 / 500 / 5000.
Остальные слагаемые (подтопления, эвакуированные, без света, мегаполис, режим ЧС) и коридор - как в _hazard_scale."""
import importlib.util
import math
import os
import re

VERSION = 'HAZARD_SCALE_DEATHS_SHADOW v3 (14.12.2026)'
# v3 (решение Мии 14.12, вечер): фон - общий механизм S1 (BG + объявление пропавших погибшими + пересмотр итога
# при таком объявлении); агрегированная статистика (S1.is_aggregate: загрязнение воздуха, преждевременные смерти,
# смертность за период) не даёт погибших ни оценке масштаба, ни нижней границе; основной кандидат - O4:
# итог = большее из (непрерывный масштаб ЧС в коридоре) и (нижняя граница за гибель), не сумма.
O4_EXPECTED = {14: 74, 37: 76, 39: 75, 61: 80}   # контрольные значения выборки 14.12 (не универсальная таблица)


def _s1():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'S1_BACKGROUND_TOTAL.py')
    spec = importlib.util.spec_from_file_location('_s1_bg_for_hazard', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S1 = _s1()
BG = S1.BG                      # совместимость; фон снимается S1.strip_background (BG + DECL + REV)
B = r'(?<![а-яё])'
KIND = [('землетрясения', B + r'(?:землетрясен|подземн\w+ толч|сейсмическ)'),
        ('циклоны', B + r'(?:циклон|ураган|тайфун|шторм|торнадо|смерч)'),
        ('наводнения', B + r'(?:наводнен|паводк|подтоплен|ливн|оползн|сел[ьяи](?![а-яё]))'),
        ('природные пожары', B + r'(?:лесн\w+ пожар|природн\w+ пожар|степн\w+ пожар|пожар\w* (?:в|на) (?:лесу|лесах|степи))'),
        ('другие', B + r'(?:засух|жар[аы](?![а-яё])|снегопад|метел[ьи]|буран|град(?![а-яё])|извержен|вулкан|лавин|цунами|аномальн\w+ холод)')]
INJ = [re.compile(r'(\d[\d\s]{0,7})\s*(тыс\w*\.?)?\s+(?:человек\s+)?(?:ранен\w*|пострадавш\w*|пострадал\w*|получил\w* ранени\w*|травм\w*)', re.I),
       re.compile(r'(?:ранен\w*|пострадал\w*|пострадавш\w*)\s+(?:более|свыше|около|не менее|по меньшей мере)?\s*(\d[\d\s]{0,7})\s*(тыс\w*)?', re.I)]


def _kind(t):
    low = t.lower()
    return next((n for n, rx in KIND if re.search(rx, low)), None)


def _num(s, mult):
    try:
        return int(re.sub(r'\D', '', s)) * (1000 if mult else 1)
    except ValueError:
        return 0


def injured(t):
    return max([0] + [_num(m.group(1), m.group(2)) for rx in INJ for m in rx.finditer(t)])


def evacuated(fe, t):
    low, ev = t.lower(), 0
    for m in re.finditer(r'эвакуир\w*\s+(?:более|около|свыше|до)?\s*(\d[\d\s,.]{0,7})\s*(тыс\w*|млн)?', low):
        ev = max(ev, fe._hz_num(m.group(1).split(',')[0].split('.')[0]) * fe._hz_mult(m.group(2)))
    for m in re.finditer(r'(\d[\d\s]{0,7})\s*(тыс\w*\.?|млн)?\s+(?:человек|жителей)\s+(?:были\s+)?эвакуир', low):
        ev = max(ev, fe._hz_num(m.group(1)) * fe._hz_mult(m.group(2)))
    return ev


def death_bonus(d, mode):
    if not d:
        return 0
    if mode == 'действующий':
        return 12 if d >= 20 else 8 if d >= 5 else 4
    return min(30, int(round(4 + 7 * math.log10(d))))


def inj_bonus(n):
    return 6 if n >= 5000 else 4 if n >= 500 else 2 if n >= 50 else 0


def base_without_deaths(fe, text):
    """Оценка _hazard_scale без вклада погибших и без потолка: та же функция с подсчётом погибших = 0
    на время вызова (fe восстанавливается сразу). Если других фактов нет - 54 + мегаполис + режим ЧС."""
    orig = fe._hyg_deaths
    try:
        fe._hyg_deaths = lambda _t: 0
        hz0 = fe._hazard_scale(text)
    finally:
        fe._hyg_deaths = orig
    low = text.lower()
    if hz0 is None:
        hz0 = 54 + (6 if fe._HZ_MEGA.search(low) else 0) + (4 if re.search(r'парализ|режим\w* (?:чс|чрезвычайн)|чрезвычайн\w+ положен', low) else 0)
    return hz0


def score(fe, text, mode, with_inj=False):
    """(оценка, разбивка) или (None, None), если _hazard_scale не видит фактов."""
    if fe._hazard_scale(text) is None:
        return None, None
    d = fe._hyg_deaths(text) or 0
    base = base_without_deaths(fe, text)
    db = death_bonus(d, mode)
    ib = inj_bonus(injured(text)) if with_inj else 0
    raw = base + db + ib
    return min(raw, 84), {'база_и_масштаб': base, 'погибшие': db, 'раненые': ib, 'сумма': raw, 'упёрлось_в_84': raw > 84}


def clamp(cur, hz):
    new = max(hz - 4, min(cur, hz + 8))
    edge = ('нижняя граница коридора' if new == hz - 4 and cur < hz - 4 else
            'верхняя граница коридора' if new == hz + 8 and cur > hz + 8 else 'внутри коридора')
    return new, edge


def death_floor(fe, title, sev):
    """Ветка «массовая гибель ↑» как в production (по заголовку, с исключением накопленных итогов)."""
    if fe._HYG_CUM.search(title) or (fe.DEATH_FLOOR_2910 and fe._D29_CUM.search(title)):
        return sev, None
    d = fe._hyg_deaths(title)
    if not d:
        return sev, None
    fl = ((84 if d >= 100 else 80 if d >= 50 else 68 if d >= 20 else 0) if fe.DEATH_FLOOR_2910
          else (78 if d >= 100 else 74 if d >= 50 else 68 if d >= 20 else 0))
    return (fl if fl and sev < fl else sev), (fl or None)


def clean(fe, title, t):
    """(текст без фона, заголовок без фона, агрегат): S1 снимает фон; агрегат - погибшие не событие."""
    return S1.strip_background(t), S1.strip_background(title), S1.is_aggregate(t)


def o4(fe, title, tc, tt, agg, cur):
    """O4: непрерывный масштаб ЧС в коридоре и нижняя граница за гибель - большее из двух, без сложения."""
    if agg:
        txt, ttl = re.sub(r'\d', '', tc), re.sub(r'\d', '', tt)    # агрегат: числа погибших не используются
    else:
        txt, ttl = tc, tt
    hz, parts = score(fe, txt, 'непрерывный')
    a = clamp(cur, hz)[0] if hz is not None else cur
    fl_val = death_floor(fe, ttl, 0)[1] if not agg else None
    return max(a, fl_val or 0), {'масштаб_в_коридоре': a, 'нижняя_граница': fl_val, 'оценка': hz,
                                 'ветка_не_применяется': hz is None and not fl_val}


def card(fe, e):
    title = e.get('title') or ''
    t = title + ' ' + (e.get('summary') or '')[:600]
    tc, tt, agg = clean(fe, title, t)
    bgp = S1.background_phrase(t)
    bg = bgp is not None
    cur = e.get('severity_hygiene_first_from', e.get('severity_hygiene_from'))
    if cur is None:
        cur = e.get('severity')
    out = {'показатели': {'погибших': fe._hyg_deaths(tc) or 0, 'раненых': injured(tc), 'эвакуированных': evacuated(fe, tc)},
           'фоновая_фраза_S1': bgp, 'агрегированная_статистика': agg,
           'погибших_с_фоном': (fe._hyg_deaths(t) or 0) if bg else None,
           'индекс_до_гигиены': cur, 'варианты': {}}
    for mode, inj in (('действующий', False), ('непрерывный', False), ('непрерывный + раненые', True)):
        hz, parts = score(fe, tc, 'действующий' if mode == 'действующий' else 'непрерывный', inj)
        if hz is None:
            out['варианты'][mode] = {'оценка': None, 'примечание': 'без фоновой фразы фактов ЧС нет - ветка не применяется'}
            continue
        after, edge = clamp(cur, hz)
        fl_after, fl = death_floor(fe, tt, after)
        out['варианты'][mode] = {'оценка': hz, 'разбивка': parts, 'после_масштаба_ЧС': after, 'коридор': [hz - 4, hz + 8],
                                 'где': edge, 'итог_ветки_как_сейчас': fl_after, 'нижняя_граница_гибели': fl,
                                 'итог_погибшие_учтены_один_раз': after,
                                 'двойной_учёт': bool(fl and fl_after != after and parts['погибшие'])}
    v, why = o4(fe, title, tc, tt, agg, cur)
    out['O4'] = {'итог': v, **why}
    out['O4_как_сейчас'] = death_floor(fe, title, clamp(cur, score(fe, t, 'действующий')[0])[0])[0] if fe._hazard_scale(t) is not None else None
    return out


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        title = e.get('title') or ''
        t = title + ' ' + (e.get('summary') or '')[:600]
        k = _kind(t)
        if not k or not (e.get('domain') == 'climate' and fe._HZ_KIND.search(title)) or (fe._hazard_scale(t) is None and not S1.is_aggregate(t)):
            continue
        rows.append({'id': e.get('id'), 'title': title[:140], 'тип': k, 'видима': bool(e.get('feed_visible')),
                     'ветка_применялась': ('hazard_scale' in e) or (e.get('severity_hygiene_from') is not None),
                     'индекс_в_ленте': e.get('severity'), **card(fe, e)})
    ctl = []
    for n in (1, 5, 14, 39, 61, 100, 500, 1000):
        txt = 'Землетрясение магнитудой 6,1: погибли %d человек' % n
        ctl.append({'погибших': n, 'действующий': clamp(90, score(fe, txt, 'действующий')[0])[0],
                    'непрерывный': clamp(90, score(fe, txt, 'непрерывный')[0])[0],
                    'O4_от_90': o4(fe, txt, txt, txt, None, 90)[0]})
    typ = []
    for k, txt in (('землетрясение', 'Землетрясение магнитудой 6,4: погибли 120 человек, ранены 800'),
                   ('наводнение', 'Наводнения: погибли 52 человека, эвакуированы 20 тысяч жителей'),
                   ('наводнение без жертв', 'Наводнения: эвакуированы 20 тысяч жителей'),
                   ('циклон', 'Тайфун: погибли 230 человек, 1 млн человек остались без света'),
                   ('природный пожар', 'Лесные пожары: погибли 12 человек, эвакуированы 5 тысяч'),
                   ('другое', 'Лавина: погибли 7 человек'),
                   ('фон S1', 'Тремор возрождает страх: спустя шесть месяцев после землетрясений, в результате которых погибли более 6000 человек, новый толчок'),
                   ('Непал, пропавшие признаны погибшими', 'В среду правительство Непала официально объявило 3 915 человек, пропавших без вести в результате наводнения 26 августа, погибшими. По данным издания, число жертв наводнения выросло до 5 379 человек.'),
                   ('агрегат: загрязнение воздуха', 'Более 3,500 человек погибли от загрязнения воздуха из-за лесных пожаров в Индонезии')):
        tb = S1.strip_background(txt)
        ag = S1.is_aggregate(txt)
        if ag:
            tb = re.sub(r'\d', '', tb)
        typ.append({'пример': k, 'текст': txt, 'агрегат': ag, 'действующий_без_S1': score(fe, txt, 'действующий')[0],
                    'действующий': score(fe, tb, 'действующий')[0], 'непрерывный': score(fe, tb, 'непрерывный')[0],
                    'непрерывный + раненые': score(fe, tb, 'непрерывный', True)[0]})
    chg = lambda r: r['варианты']['непрерывный'].get('после_масштаба_ЧС') != r['варианты']['действующий'].get('после_масштаба_ЧС')
    return {'версия': VERSION, 'карточек_в_ветке': len(rows), 'ветка_применялась': sum(1 for r in rows if r['ветка_применялась']),
            'видимых': sum(1 for r in rows if r['видима']), 'изменилось_бы_непрерывный': sum(1 for r in rows if chg(r)),
            'с_фоновой_фразой_S1': sum(1 for r in rows if r['фоновая_фраза_S1']),
            'двойной_учёт_как_сейчас': sum(1 for r in rows if r['варианты']['действующий'].get('двойной_учёт')),
            'контроль_землетрясение_индекс_90': ctl, 'контроль_по_типам_оценка': typ,
            'O4_контроль_выборки_14_12': [{'погибших': r['показатели']['погибших'], 'title': r['title'][:70], 'O4': r['O4']['итог'],
                                           'ожидалось': O4_EXPECTED.get(r['показатели']['погибших']),
                                           'совпало': O4_EXPECTED.get(r['показатели']['погибших']) in (None, r['O4']['итог'])}
                                          for r in rows if r['показатели']['погибших'] in O4_EXPECTED],
            'агрегатов': sum(1 for r in rows if r.get('агрегированная_статистика')),
            'карточки': sorted(rows, key=lambda r: (-(r['показатели']['погибших'] or 0), -(r['индекс_в_ленте'] or 0)))}
