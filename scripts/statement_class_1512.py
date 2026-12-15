"""ЗАМОРОЖЕННАЯ КОПИЯ для production STATEMENT_TITLE_INDEX_1512 и STATEMENT_CANON_DOMAIN_1512 (15.12.2026). STATEMENT_BASE_INDEX_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_DAY, п.1). Только отчёт: лента, severity,
формулы и INDEX_RULES не меняются, потолков для заявлений нет.

Вопрос: почему заявление политика или сводка уже произошедших событий сразу получает высокий базовый индекс
(контрольный случай - «Зеленский: Россию с радостью принимают на международной арене…», база 92, правил нет).

Классы (по заголовку и началу текста):
  S1 сводка за период - заявление с числами за неделю/месяц/сутки/с начала года, без нового инцидента;
  S2 пересказ прошлого - «напомнил», «ранее», ссылка на уже известное событие;
  S3 заявление о ходе войны - речь говорящего без описания нового инцидента;
  S4 оценка/комментарий стороны - «считает», «назвал», «по мнению», «обвинил».
Новый инцидент (ночью/сегодня/в результате удара + место + число) - признак события, класс не ставится.

Для каждой карточки - какие признаки сформировали базу: оценка estimate_severity по заголовку и по полному тексту,
слова высокой тяжести из заголовка и из текста, фактор basis.severity, метрики текста (_metric_floors)."""
import re

SPEAKER_T = re.compile(r'^[А-ЯЁA-Z][\w\-ёЁ]+(?:\s[А-ЯЁA-Z][\w\-ёЁ]+)?\s*:|\b(?:заявил[аи]?|сообщил[аи]?|подчеркнул[аи]?|'
                       r'отметил[аи]?|напомнил[аи]?|считает|назвал[аи]?|обвинил[аи]?|по словам)\b', re.I)
SPEAKER_S = re.compile(r'\b(?:сообщил[аи]?|заявил[аи]?|напомнил[аи]?|подчеркнул[аи]?|отметил[аи]?|по словам|'
                       r'считает|назвал[аи]?|обвинил[аи]?)\s+(?:президент|премьер|министр|глава|спикер|командующ|генсек|'
                       r'представител|пресс-секретар|канцлер|лидер|[А-ЯЁ])', re.I)
PERIOD = re.compile(r'\bза (?:прошедш\w+ |эту |минувш\w+ |последн\w+ )?(?:неделю|месяц|сутки|год|квартал|\d+ (?:дн|недел|месяц))|'
                    r'с начала (?:года|месяца|недели|войны|вторжения)|в общей сложности|всего с\b|за время войны', re.I)
RECALL = re.compile(r'\bнапомнил[аи]?\b|\bранее\b|\bкак (?:уже )?сообщалось\b|\bв прошлом\b', re.I)
OPINION = re.compile(r'\bсчитает\b|\bпо (?:его|её|их) мнению\b|\bназвал[аи]?\b|\bобвинил[аи]?\b|\bоценил[аи]?\b|\bпредупредил[аи]?\b', re.I)
NEW_INCIDENT = re.compile(r'\b(?:этой |прошлой |сегодня |минувшей )?ноч[ьию]\b|\bсегодня\b|\bутром\b|\bвечером\b|\bднём\b|\bднем\b|'
                          r'\b\d{1,2} (?:декабря|ноября)\b|\bв результате (?:удара|атаки|обстрела|взрыва)\b', re.I)


def _hits(fe, text):
    """Слова высокой тяжести из словаря estimate_severity (точный список не экспортирован - берём из исходника функции)."""
    try:
        import inspect
        src = inspect.getsource(fe.estimate_severity)
        m = re.search(r"high = \[(.*?)\]\n", src, re.S)
        words = re.findall(r"'([^']+)'", m.group(1)) if m else []
    except Exception:
        words = []
    t = text.lower()
    return sorted({w for w in words if w in t})


SPEECH_T = re.compile(r'\b(?:заявил[аи]?|сообщил[аи]?|подчеркнул[аи]?|отметил[аи]?|напомнил[аи]?|считает|назвал[аи]?|'
                      r'обвинил[аи]?|по словам|предупредил[аи]?|призвал[аи]?)\b', re.I)
PREFIX = re.compile(r'^([А-ЯЁA-Z][\w\-ёЁ]+(?:\s[А-ЯЁA-Z][\w\-ёЁ]+)?)\s*:')
SPEECH_S = r'(?:сообщил|заявил|напомнил|подчеркнул|отметил|считает|назвал|обвинил|по словам|предупредил|призвал)'
INCIDENT_T = re.compile(r'\b\d[\d\s]*\s*(?:человек\w*\s+)?(?:погиб|убит|ранен|пострадал)\w*|(?:погиб|убит|ранен|пострадал)\w*\s+\d|'
                        r'сообщил\w*\s+о\s+(?:\w+\s+){0,2}(?:кибератак|утечк|взлом|атак|взрыв|пожар|авари)\w*|'
                        r'авиауд\w+|\bудар\w* по\b|\bатак\w+ (?:на|по)\b|\bвзрыв\w*', re.I)


def _speaker_title(t, s):
    """Говорящий в заголовке: глагол речи в заголовке или «Имя:», если это имя в тексте стоит рядом с глаголом речи
    (так «Пакистан:» или «Украина:» - рубрика места, а не говорящий)."""
    if SPEECH_T.search(t):
        return True
    m = PREFIX.match(t)
    if not m:
        return False
    stem = re.escape(m.group(1).split()[-1][:5])
    return bool(re.search(SPEECH_S + r'\w*[^.]{0,60}' + stem + '|' + stem + r'\w*[^.]{0,40}' + SPEECH_S, s, re.I))


def classify(e):
    t = e.get('title') or ''
    s = (e.get('summary') or '')[:600]
    if not _speaker_title(t, s):
        return None
    period = bool(PERIOD.search(t + ' ' + s))
    recall = bool(RECALL.search(s))
    new_inc = bool(NEW_INCIDENT.search(t)) or bool(INCIDENT_T.search(t))
    if period and not NEW_INCIDENT.search(t):
        return 'S1'          # сводка за период: даже если в тексте есть числа погибших, это сумма прошлых событий
    if new_inc:
        return None          # заявление сообщает о новом инциденте - оценивается как событие
    if recall:
        return 'S2'
    if OPINION.search(t + ' ' + s[:200]):
        return 'S4'
    return 'S3'


def _ablation(fe, e, full):
    """Вклад каждого предложения текста в оценку: оценка без этого предложения. Падение = предложение поднимало базу.
    Числа и слова тяжести предложения выписываются, чтобы было видно, какие формулировки сводки дали прибавку."""
    t, s = e.get('title') or '', e.get('summary') or ''
    sents = [x.strip() for x in re.split(r'(?<=[.!?])\s+', s) if x.strip()]
    out = []
    for i, x in enumerate(sents[:12]):
        rest = ' '.join(sents[:i] + sents[i + 1:])
        try:
            v = fe.estimate_severity(t, rest, e.get('source_bias') or 0, e.get('source_weight') or 1.0)
        except Exception:
            continue
        if isinstance(full, (int, float)) and isinstance(v, (int, float)) and full - v > 0:
            out.append({'предложение': x[:160], 'без_него': v, 'вклад': full - v,
                        'числа': re.findall(r'\d[\d\s.,]*\d|\d', x)[:6], 'слова_тяжести': _hits(fe, x)})
    return sorted(out, key=lambda r: -r['вклад'])


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only') or e.get('_sev_route', (e.get('severity_decision') or {}).get('route')) not in (None, 'news'):
            continue
        cls = classify(e)
        if not cls:
            continue
        sd = e.get('severity_decision') or {}
        t, s = e.get('title') or '', e.get('summary') or ''
        try:
            est_t = fe.estimate_severity(t, '', e.get('source_bias') or 0, e.get('source_weight') or 1.0)
            est_f = fe.estimate_severity(t, s, e.get('source_bias') or 0, e.get('source_weight') or 1.0)
        except Exception:
            est_t = est_f = None
        try:
            mx = fe._metric_floors((t + ' ' + s).lower(), return_metrics=True)[1]
        except Exception:
            mx = {}
        sev_basis = ((e.get('basis') or {}).get('severity') or {})
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'класс': cls,
                     'индекс': e.get('severity'), 'база': sd.get('base'), 'правил': len(sd.get('applied') or []),
                     'факторы_basis': sev_basis.get('factors'), 'как_basis': sev_basis.get('how'),
                     'оценка_по_заголовку': est_t, 'оценка_по_полному_тексту': est_f,
                     'слова_тяжести_в_заголовке': _hits(fe, t), 'слова_тяжести_в_тексте': _hits(fe, s),
                     'метрики_текста': {k: v for k, v in (mx or {}).items() if v},
                     'вклад_предложений': _ablation(fe, e, est_f),
                     'вывод': ('база поднята текстом сводки: по заголовку %s, по полному тексту %s' % (est_t, est_f))
                              if isinstance(est_t, (int, float)) and isinstance(est_f, (int, float)) and est_f - est_t >= 10 else None,
                     'индекс_не_меняется': True})
    cnt = {}
    for r in rows:
        cnt[r['класс']] = cnt.get(r['класс'], 0) + 1
    vis_hi = [r for r in rows if r['видима'] and isinstance(r['индекс'], (int, float)) and r['индекс'] >= 75]
    return {'карточек': len(rows), 'видимых': sum(1 for r in rows if r['видима']), 'по_классам': cnt,
            'видимых_75_и_выше': len(vis_hi),
            'база_поднята_текстом': sum(1 for r in rows if r['вывод']),
            'контроль_Зеленский_92': next((r for r in rows if 'Зеленский: Россию' in r['title']), 'нет в срезе'),
            'карточки': sorted(rows, key=lambda r: (not r['видима'], -(r['индекс'] or 0)))}
