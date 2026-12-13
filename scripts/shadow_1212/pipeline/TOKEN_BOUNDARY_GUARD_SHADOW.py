"""TOKEN_BOUNDARY_GUARD_SHADOW (13.12.2026, Мия). Только shadow: формулы, веса, пороги, INDEX_RULES и словари
estimate_severity и _recompute_severity не меняются; индекс в ленте не меняется.

Проблема: словарные маркеры ищутся подстрокой (`w in text`), поэтому срабатывают внутри других слов:
  «санкц» в «несанкционированного», «аэс» в «ЕАЭС», «ядерн» в «неядерных», «удар» в «государство».
Граница слова: маркер должен начинать слово (перед ним не буква). Окончания разрешены - словоформы
(«санкции», «санкционный», «ударили», «ядерного») распознаются как раньше; строгого равенства слов нет.
Отрицательная форма: «не»/«без»/«анти» слитно перед маркером («неядерных», «безъядерной») - отдельный класс,
не засчитывается. Маркер из нескольких слов («martial law») проверяется по границе первого слова.

Два механизма проверяются независимо:
  estimate_severity - словари high/med (берутся из исходника функции через AST, без копирования);
  SCALE_RECOMPUTE   - словари стратегических, экономических, глобальных слов и слов риска (как в аудите масштаба).
Оценка «что было бы»: в тексте маскируются только слова с ложным совпадением, затем вызывается та же функция
без изменений. Регрессия: ложные совпадения и корректные положительные примеры (REGRESSION ниже)."""
import ast
import inspect
import re

LETTER = 'a-zа-яё'
NEG = re.compile(r'(?:не|без|безъ|бес|non|un)$', re.I)   # «анти» - не отрицание: антисанкционный закон про санкции
# Части сложных слов, после которых маркер - настоящее упоминание: «авиаудары», «кибератака», «кибервойна»,
# «контрудар», «ракетоносец». Внутри таких слов совпадение засчитывается как верное (составное слово).
COMPOUND = re.compile(r'(?:авиа|кибер|контр|анти|anti|ракетно|ракето|бомбо|мега|гипер|сверх|микро|нано|гео|био|термо|радио|электро|cyber|air|counter)$', re.I)
SCALE_LISTS = {
    'стратегические': ('газопровод', 'нефтепровод', 'санкц', 'sanction', 'ядерн', 'nuclear', 'аэс', 'пролив', 'strait',
                       'коридор', 'энергосист', 'power grid', 'блэкаут', 'blackout', 'supply chain', 'swift', 'дефолт', 'default'),
    'экономические': ('обвал', 'дефолт', 'рецесс', 'девальвац', 'госдолг'),
    'риск': ('кризис', 'crisis', 'война', 'войн', 'war', 'санкц', 'sanction', 'дефицит', 'обвал', 'крах', 'эпидеми',
             'дефолт', 'default', 'коллапс', 'collapse', 'рецесс', 'recession', 'блэкаут', 'blackout', 'катастроф', 'эвакуац'),
    'глобальные': ('глобальн', 'по всему миру', 'worldwide', 'несколько стран', 'пандеми', 'pandemic'),
}
REGRESSION = [
    # (текст, маркер, ожидание): ожидание - 'ложное' (внутри слова), 'отрицание', 'верное'
    ('доступ несанкционированного пользователя', 'санкц', 'отрицание'),
    ('торговля в рамках ЕАЭС выросла', 'аэс', 'ложное'),
    ('страны неядерных государств', 'ядерн', 'отрицание'),
    ('государство объявило траур', 'удар', 'ложное'),
    ('безъядерная зона', 'ядерн', 'отрицание'),
    ('ЕС ввёл новые санкции', 'санкц', 'верное'),
    ('санкционный список расширен', 'санкц', 'верное'),
    ('Запорожская АЭС обесточена', 'аэс', 'верное'),
    ('угроза ядерного удара', 'ядерн', 'верное'),
    ('удары по энергосистеме', 'удар', 'верное'),
    ('дроны ударили по НПЗ', 'удар', 'верное'),
    ('war in Ukraine', 'war', 'верное'),
    ('software update', 'war', 'ложное'),
    ('reward program', 'war', 'ложное'),
    ('израильские авиаудары по Газе', 'удар', 'верное'),
    ('кибератака на ФБР', 'атак', 'верное'),
    ('кибервойна идёт полным ходом', 'войн', 'верное'),
    ('министерство здравоохранения', 'ранен', 'ложное'),
    ('двое раненых', 'ранен', 'верное'),
    ('антисанкционное законодательство', 'санкц', 'верное'),
    ('многогосударственная система', 'удар', 'ложное'),
]


def classify(text, marker):
    """Все вхождения маркера: 'верное' (начало слова), 'отрицание' (слитная частица не/без перед маркером),
    'ложное' (внутри слова)."""
    low = text.lower()
    out = []
    for m in re.finditer(re.escape(marker.lower()), low):
        i = m.start()
        pre = low[max(0, i - 4):i]
        tok_start = i
        while tok_start > 0 and re.match('[%s]' % LETTER, low[tok_start - 1]):
            tok_start -= 1
        prefix = low[tok_start:i]
        if not prefix or COMPOUND.search(prefix):
            out.append('верное')
        elif NEG.search(prefix) and len(prefix) <= 4:
            out.append('отрицание')
        else:
            out.append('ложное')
    return out


def _dict_from_estimate(fe):
    src = inspect.getsource(fe.estimate_severity)
    tree = ast.parse(src)
    words = {'high': [], 'med': []}
    for node in ast.walk(tree):
        tgt = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            tgt = node.targets[0].id
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            tgt = node.target.id
        if tgt in words and isinstance(getattr(node, 'value', None), (ast.List, ast.Tuple)):
            words[tgt] += [c.value for c in node.value.elts if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    return words


def _mask(text, bad_markers):
    """Маскирует только слова, где маркер найден ложно или в отрицательной форме; остальной текст не меняется."""
    out = text
    for mk in bad_markers:
        out = re.sub(r'[%s]+%s[%s]*' % (LETTER, re.escape(mk), LETTER),
                     lambda m: m.group(0) if not re.match('[%s]' % LETTER, m.group(0)[0]) else 'Ж' * len(m.group(0)),
                     out, flags=re.I)
    return out


def _bad_hits(text, markers):
    bad, rows = set(), []
    for mk in markers:
        if ' ' in mk:
            continue
        cl = classify(text, mk)
        if any(c != 'верное' for c in cl):
            ctx = [m.group(0) for m in re.finditer(r'[%s]*%s[%s]*' % (LETTER, re.escape(mk.lower()), LETTER), text.lower())]
            rows.append({'маркер': mk, 'классы': cl, 'слова': ctx[:4]})
            if 'верное' not in cl:
                bad.add(mk)
    return bad, rows


def run(events, fe):
    est = _dict_from_estimate(fe)
    est_markers = est['high'] + est['med']
    scale_markers = sorted({w for v in SCALE_LISTS.values() for w in v})
    reg = []
    for text, mk, exp in REGRESSION:
        got = classify(text, mk)
        g = got[0] if got else 'нет'
        reg.append({'текст': text, 'маркер': mk, 'ожидание': exp, 'получено': g, 'совпало': g == exp})
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t, s = e.get('title') or '', e.get('summary') or ''
        bad_e, rows_e = _bad_hits(t + ' ' + s, est_markers)
        bad_s, rows_s = _bad_hits(t + ' ' + s, scale_markers)
        if not (rows_e or rows_s):
            continue
        r = {'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'индекс': e.get('severity'),
             'estimate_severity_совпадения': rows_e, 'scale_recompute_совпадения': rows_s, 'индекс_не_меняется': True}
        try:
            if bad_e:
                r['оценка_сейчас'] = fe.estimate_severity(t, s, e.get('source_bias') or 0, e.get('source_weight') or 1.0)
                r['оценка_с_границей_слова'] = fe.estimate_severity(_mask(t, bad_e), _mask(s, bad_e),
                                                                    e.get('source_bias') or 0, e.get('source_weight') or 1.0)
            if bad_s:
                x = dict(e)
                x['severity'] = (e.get('severity_decision') or {}).get('base') or e.get('severity')
                r['пересчёт_сейчас'] = fe._recompute_severity(x)
                y = dict(x)
                y['title'], y['summary'] = _mask(t, bad_s), _mask(s, bad_s)
                r['пересчёт_с_границей_слова'] = fe._recompute_severity(y)
        except Exception as ex:
            r['ошибка_оценки'] = str(ex)[:120]
        rows.append(r)
    ch_e = [r for r in rows if r.get('оценка_сейчас') is not None and r.get('оценка_сейчас') != r.get('оценка_с_границей_слова')]
    ch_s = [r for r in rows if r.get('пересчёт_сейчас') is not None and r.get('пересчёт_сейчас') != r.get('пересчёт_с_границей_слова')]
    return {'регрессия_совпало': sum(1 for x in reg if x['совпало']), 'регрессия_из': len(reg), 'регрессия': reg,
            'маркеров_estimate_severity': len(est_markers), 'маркеров_scale_recompute': len(scale_markers),
            'карточек_с_ложными_или_отрицательными': len(rows),
            'estimate_severity_изменилась_бы': len(ch_e), 'scale_recompute_изменился_бы': len(ch_s),
            'видимых_изменилось_бы': len({r['id'] for r in ch_e + ch_s if r['видима']}),
            'карточки': sorted(rows, key=lambda r: (not r['видима'], -(r['индекс'] or 0)))}
