"""NOISE_ACTION_EXT (13.12.2026, Мия FEED_AUDIT_1312_MORNING, п.2). Расширение NOISE_ACTION отдельными
подправилами; сам NOISE_ACTION (N1-N6) не меняется. Только отчёт, лента не меняется.

NX1 переносное «засуха» (спорт: «засуха с голами», «безвыигрышная засуха») -> не присваивать климат по этому слову.
NX2 игровой контент: видеоигра/компьютерная игра - предмет заголовка -> контекст. Реальное военное событие,
    даже в игровом издании, оценивается по содержанию: если в заголовке есть погибшие/удар как факт, а игра
    не названа предметом, правило не срабатывает.
NX3 развлекательная публикация (персонаж, мультфильм, сериал, шоу, «прощальный хит») без события -> контекст.
    Признак в заголовке или не меньше 2 разных признаков в начале текста.
NX4 бытовой репортаж в климате: праздник/семья/цены в заголовке, в заголовке нет стихии, в тексте нет погодного
    воздействия -> не климатическое событие.
Ни одно подправило не скрывает «всё развлекательное»: срабатывание требует, чтобы игра/шоу/спорт было
предметом сообщения, а не упоминанием рядом с событием.
Отдельно - происхождение индекса у сработавших карточек: база, журнал, оценка по русскому тексту
(estimate_severity) - чтобы видеть, откуда высокий индекс у шума (видеоигра про ПВО Киева: 75)."""
import re

SPORT = re.compile(r'нападающ\w*|защитник\w*|вратар\w*|хокке\w*|НХЛ|НБА|НФЛ|КХЛ|футбол\w*|баскетбол\w*|теннис\w*|матч\w*|'
                   r'гол(?:ом|ами|ов|ы)?\b|шайб\w*|плей-офф|сезон\w*|чемпионат\w*|турнир\w*|клуб\w*|«[^»]*(?:Лифс|Рейнджерс|Кингз|Брюинз|Ойлерз)»', re.I)
FIG_DROUGHT = re.compile(r'засух\w*', re.I)
WEATHER = re.compile(r'осадк|дожд|жар[аыу]\b|аномальн\w* жар|температур|°|урожа|посев|водохранилищ|маловод|гектар|реки обмелел|уровень воды|неурожа', re.I)
GAME = re.compile(r'видеоигр\w*|компьютерн\w* игр\w*|мобильн\w* игр\w*|игр[аеуы] (?:про|о|об|в которой)|геймер\w*|\bSteam\b|игров\w+ студи\w*', re.I)
FACT = re.compile(r'погиб\w*|убит\w*|ранен\w*|пострадал\w*|сбит\w*|взрыв\w*|обстрел\w*|задержан\w*', re.I)
ENT = re.compile(r'мультфильм\w*|мультсериал\w*|персонаж\w*|режисс[её]р\w*|сериал\w*|комикс\w*|шоу\b|прощальн\w* (?:рок-)?хит|'
                 r'талисман\w*|маскот\w*|клип\w*|выпуск\w* (?:шоу|подкаст)', re.I)
HOUSEHOLD = re.compile(r'семь[яиюе]\b|семьи из|праздни\w*|праздновани\w*|Рождеств\w*|Новый год|новогодн\w*|рождественск\w*|цены на (?:ёлк|елк|подарк|шоколад)', re.I)
HAZARD = re.compile(r'наводн|паводк|пожар|огн[еяю]|шторм|ливн|снегопад|циклон|тайфун|ураган|землетряс|смерч|торнадо|оползн|жара|засух\w* охватил|эвакуац|погиб', re.I)


def _origin(e, fe):
    sd = e.get('severity_decision') or {}
    try:
        ru = fe.estimate_severity(e.get('title') or '', e.get('summary') or '', e.get('source_bias') or 0, e.get('source_weight') or 1.0)
    except Exception:
        ru = None
    ap = sd.get('applied') or []
    return {'база': sd.get('base'), 'правил_в_журнале': len(ap), 'оценка_по_русскому_тексту': ru,
            'разница_базы_и_оценки': (sd.get('base') - ru) if isinstance(sd.get('base'), (int, float)) and isinstance(ru, (int, float)) else None,
            'примечание': ('база посчитана до перевода (по оригиналу); оригинал в карточке не хранится, '
                           'разницу записать некому') if not ap and isinstance(ru, (int, float)) and sd.get('base') != ru else None}


def classify(e):
    t = e.get('title') or ''
    s = e.get('summary') or ''
    dom = e.get('domain')
    if FIG_DROUGHT.search(t) and SPORT.search(t + ' ' + s) and not WEATHER.search(t + ' ' + s):
        return 'NX1', 'не присваивать климат по слову «засуха»'
    if GAME.search(t) and not FACT.search(t):
        return 'NX2', 'контекст'
    if (ENT.search(t) or len(set(m.group(0).lower()[:6] for m in ENT.finditer(s[:500]))) >= 2) and not FACT.search(t) and not GAME.search(t):
        return 'NX3', 'контекст'
    if dom == 'climate' and HOUSEHOLD.search(t) and not HAZARD.search(t) and not WEATHER.search(t + ' ' + s[:600]):
        return 'NX4', 'не климатическое событие'
    return None, None


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        rule, act = classify(e)
        if not rule:
            continue
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'видима': bool(e.get('feed_visible')),
                     'правило': rule, 'действие': act, 'домен': e.get('domain'),
                     'canon_type': (e.get('domain_decision') or {}).get('canon_type') or e.get('canon_type'),
                     'индекс': e.get('severity'), 'происхождение_индекса': _origin(e, fe)})
    cnt = {}
    for r in rows:
        cnt[r['правило']] = cnt.get(r['правило'], 0) + 1
    return {'карточек': len(rows), 'видимых': sum(1 for r in rows if r['видима']), 'по_правилам': cnt,
            'карточки': sorted(rows, key=lambda r: (not r['видима'], r['правило']))}
