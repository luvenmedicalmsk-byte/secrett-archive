"""HAZARD_SCALE_DEATHS_SHADOW (14.12.2026, Мия, аудит 14.12 утро). Только shadow.
_hazard_scale, формулы, пороги, INDEX_RULES и production не меняются; индекс в ленте не меняется.

Проблема: в _hazard_scale (гигиена ленты, ветка «масштаб ЧС») погибшие дают не больше +12 (порог 20 и больше),
затем индекс зажимается в коридор [оценка - 4; оценка + 8]. Поэтому землетрясение с 39 погибшими получает 74,
а со 100 и с 1000 погибших - тоже не выше 74 (оценка 66).

Сравниваются варианты одной ветки гигиены (коридор [оценка - 4; оценка + 8] и потолок оценки 84 те же):
  действующий  - за погибших +4 / +8 / +12 (от 1 / 5 / 20);
  ступени      - +4 / +8 / +12 / +16 / +20 / +26 (от 1 / 5 / 20 / 50 / 100 / 500);
  непрерывный  - +round(4 + 7 * log10(погибших)), не больше +30 (1 → 4, 20 → 13, 39 → 15, 100 → 18, 1000 → 25);
  ступени + раненые - вариант «ступени» и +2 / +4 / +6 за 50 / 500 / 5000 раненых (сейчас раненые не учитываются).
Для каждой карточки: индекс до гигиены, оценка и индекс после гигиены по каждому варианту, затем итог после
следующего правила конвейера _sev_post_hyg_0511 на копии (взаимодействие с другими правилами).
Двойной учёт: какие правила журнала уже использовали число погибших (casualty_floor, disaster_scale, strike_weight,
sev_caps_0411 и др.) - если такое правило подняло индекс, а потом гигиена снова учитывает тех же погибших, это помечается.
Выборка - все карточки с природной ЧС (и вне домена климата - отдельно: туда ветка не применяется),
по типам: землетрясения, наводнения, циклоны, природные пожары, другие. Плюс контрольный ряд «землетрясение
с N погибшими» для N = 1, 5, 14, 39, 50, 100, 500, 1000."""
import copy
import io
import contextlib
import math
import re

VERSION = 'HAZARD_SCALE_DEATHS_SHADOW v1 (14.12.2026)'
# Фоновый итог прошлых событий («спустя шесть месяцев после землетрясений, в результате которых погибли более 6000»)
# не должен работать как текущие погибшие: та же фраза, что в пакете S1_BACKGROUND_TOTAL. Варианты со ступенями
# считаются и по тексту без фоновой фразы - чтобы рост ступеней не усиливал ошибку фона.
BG = re.compile(r'[^.]*(?:унесл\w* жизни (?:как минимум |более |свыше )?\d[\d\s]{3,}|с начала (?:войны|конфликта|вторжения|года)|за вс[её] время|в результате которых погибл|спустя \w+ (?:месяц|лет|год)\w* после|всего с начала|общее число погибших|общее число жертв)[^.]*\.?', re.I)
B = r'(?<![а-яё])'
KIND = [('землетрясения', B + r'(?:землетрясен|подземн\w+ толч|сейсмическ)'),
        ('циклоны', B + r'(?:циклон|ураган|тайфун|шторм|торнадо|смерч)'),
        ('наводнения', B + r'(?:наводнен|паводк|подтоплен|ливн|оползн|сел[ьяи](?![а-яё]))'),
        ('природные пожары', B + r'(?:лесн\w+ пожар|природн\w+ пожар|степн\w+ пожар|пожар\w* (?:в|на) (?:лесу|лесах|степи))'),
        ('другие', B + r'(?:засух|жар[аы](?![а-яё])|снегопад|метел[ьи]|буран|град(?![а-яё])|извержен|вулкан|лавин|цунами|аномальн\w+ холод)')]
DEATH_RULES = ('casualty', 'disaster', 'strike_weight', 'sev_caps', 'human_scale', 'deaths', 'mil_escalation')
INJ_RE = re.compile(r'(\d[\d\s]{0,7})\s*(тыс\w*\.?)?\s+(?:человек\s+)?(?:ранен\w*|пострадавш\w*|пострадал\w*|получил\w* ранени\w*|травм\w*)', re.I)
INJ_RE2 = re.compile(r'(?:ранен\w*|пострадал\w*|пострадавш\w*)\s+(?:более|свыше|около|не менее|по меньшей мере)?\s*(\d[\d\s]{0,7})\s*(тыс\w*)?', re.I)


def _kind(t):
    low = t.lower()
    for name, rx in KIND:
        if re.search(rx, low):
            return name
    return None


def _num(s, mult):
    try:
        n = int(re.sub(r'\D', '', s))
    except ValueError:
        return 0
    return n * (1000 if mult else 1)


def _injured(t):
    best = 0
    for rx in (INJ_RE, INJ_RE2):
        for m in rx.finditer(t):
            best = max(best, _num(m.group(1), m.group(2)))
    return best


def _bonus(d, mode):
    if not d:
        return 0
    if mode == 'действующий':
        return 12 if d >= 20 else 8 if d >= 5 else 4
    if mode in ('ступени', 'ступени + раненые'):
        return 26 if d >= 500 else 20 if d >= 100 else 16 if d >= 50 else 12 if d >= 20 else 8 if d >= 5 else 4
    if mode == 'непрерывный':
        return min(30, int(round(4 + 7 * math.log10(d))))
    return 0


def _base_without_deaths(fe, text):
    """Оценка _hazard_scale без вклада погибших и без потолка 84: та же функция, у которой на время
    вызова подсчёт погибших возвращает 0 (fe восстанавливается сразу). Если других фактов нет -
    54 + надбавки за мегаполис и «паралич / режим ЧС», как в _hazard_scale."""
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


def _variant(fe, text, mode):
    """Та же оценка _hazard_scale, но с другим вкладом погибших (и раненых). fe не меняется."""
    if fe._hazard_scale(text) is None:
        return None, None
    d = fe._hyg_deaths(text) or 0
    sc = _base_without_deaths(fe, text) + _bonus(d, mode)
    if mode == 'ступени + раненые':
        inj = _injured(text)
        sc += 6 if inj >= 5000 else 4 if inj >= 500 else 2 if inj >= 50 else 0
    return min(sc, 84), d


def _clamp(cur, hz):
    return max(hz - 4, min(cur, hz + 8))


def _post(fe, e, sev):
    x = copy.deepcopy(e)
    x['severity'] = sev
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            fe._sev_post_hyg_0511([x])
    except Exception:
        return None
    return x.get('severity')


MODES = ('действующий', 'ступени', 'непрерывный', 'ступени + раненые')


def run(events, fe):
    rows, out_scope = [], []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = (e.get('title') or '') + ' ' + (e.get('summary') or '')[:600]
        k = _kind(t)
        if not k:
            continue
        d = fe._hyg_deaths(t) or 0
        inj = _injured(t)
        in_scope = bool(getattr(fe, 'HAZARD_SCALE', False) and e.get('domain') == 'climate' and fe._HZ_KIND.search(e.get('title') or ''))
        if not in_scope:
            if d or inj:
                out_scope.append({'id': e.get('id'), 'title': (e.get('title') or '')[:120], 'тип': k, 'домен': e.get('domain'),
                                  'индекс': e.get('severity'), 'погибших': d, 'раненых': inj,
                                  'почему_вне_ветки': 'домен не климат' if e.get('domain') != 'climate' else 'в заголовке нет признака природной ЧС'})
            continue
        if fe._hazard_scale(t) is None:
            continue
        cur = e.get('severity_hygiene_from') if e.get('severity_hygiene_from') is not None else e.get('severity')
        sd = e.get('severity_decision') or {}
        death_rules = [(a.get('rule'), a.get('from'), a.get('to')) for a in (sd.get('applied') or [])
                       if any(r in str(a.get('rule') or '') for r in DEATH_RULES)]
        applied = ('hazard_scale' in e) or (e.get('severity_hygiene_from') is not None)
        r = {'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'тип': k, 'видима': bool(e.get('feed_visible')),
             'ветка_применялась': applied,
             'погибших': d, 'раненых': inj, 'индекс_до_гигиены': cur, 'индекс_в_ленте': e.get('severity'), 'варианты': {}}
        for mode in MODES:
            hz, _ = _variant(fe, t, mode)
            after = _clamp(cur, hz)
            r['варианты'][mode] = {'оценка': hz, 'после_гигиены': after, 'итог_после_sev_post_hyg_0511': _post(fe, e, after)}
        bg = BG.search(t)
        if bg:
            tb = BG.sub(' ', t)
            r['фоновая_фраза'] = bg.group(0).strip()[:200]
            r['погибших_без_фона'] = fe._hyg_deaths(tb) or 0
            r['варианты_без_фона'] = {}
            for mode in MODES:
                hzb, _ = _variant(fe, tb, mode)
                r['варианты_без_фона'][mode] = None if hzb is None else {'оценка': hzb, 'после_гигиены': _clamp(cur, hzb)}
        r['правила_журнала_с_погибшими'] = death_rules
        r['противоречие_правил'] = [x for x in death_rules if (x[2] or 0) > r['варианты']['действующий']['после_гигиены'] + 8]
        r['двойной_учёт'] = bool(d and any((to or 0) > (fr or 0) for _, fr, to in death_rules))
        rows.append(r)
    ctl = []
    for n in (1, 5, 14, 39, 50, 100, 500, 1000):
        txt = 'Землетрясение магнитудой 6,1: погибли %d человек' % n
        ctl.append({'погибших': n, **{m: _clamp(90, _variant(fe, txt, m)[0]) for m in MODES},
                    'оценка_действующая': fe._hazard_scale(txt)})
    typ = []
    for k, txt in (('землетрясения', 'Землетрясение магнитудой 6,4: погибли 120 человек, ранены 800'),
                   ('наводнения', 'Наводнения: погибли 52 человека, эвакуированы 20 тысяч жителей'),
                   ('циклоны', 'Тайфун: погибли 230 человек, 1 млн человек остались без света'),
                   ('природные пожары', 'Лесные пожары: погибли 12 человек, эвакуированы 5 тысяч'),
                   ('другие', 'Лавина: погибли 7 человек')):
        typ.append({'тип': k, 'текст': txt, **{m: _variant(fe, txt, m)[0] for m in MODES}})
    by = {}
    for r in rows:
        b = by.setdefault(r['тип'], {'карточек': 0, 'с_погибшими': 0, 'изменилось_бы_ступени': 0, 'изменилось_бы_непрерывный': 0})
        b['карточек'] += 1
        b['с_погибшими'] += 1 if r['погибших'] else 0
        b['изменилось_бы_ступени'] += 1 if r['варианты']['ступени']['после_гигиены'] != r['варианты']['действующий']['после_гигиены'] else 0
        b['изменилось_бы_непрерывный'] += 1 if r['варианты']['непрерывный']['после_гигиены'] != r['варианты']['действующий']['после_гигиены'] else 0
    return {'версия': VERSION, 'карточек_в_ветке': len(rows), 'ветка_применялась': sum(1 for r in rows if r['ветка_применялась']),
            'примечание': 'ветка не применялась - карточка была скрыта из ленты на шаге гигиены (обычно старше окна); для неё показан только расчёт «что было бы»', 'видимых': sum(1 for r in rows if r['видима']),
            'с_погибшими': sum(1 for r in rows if r['погибших']), 'двойной_учёт': sum(1 for r in rows if r['двойной_учёт']),
            'с_фоновой_фразой': sum(1 for r in rows if r.get('фоновая_фраза')),
            'противоречие_правил': sum(1 for r in rows if r.get('противоречие_правил')),
            'по_типам': by, 'контроль_землетрясение_индекс_90': ctl, 'контроль_по_типам_оценка': typ,
            'природные_ЧС_с_жертвами_вне_ветки': len(out_scope), 'вне_ветки': out_scope[:40],
            'карточки': sorted(rows, key=lambda r: (-(r['погибших'] or 0), -(r['индекс_в_ленте'] or 0)))}
