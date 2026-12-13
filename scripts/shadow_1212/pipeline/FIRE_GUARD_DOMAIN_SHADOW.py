"""FIRE_GUARD_DOMAIN_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2, п.4). Только отчёт.

Почему после отклонения типа «Пожарная активность» остаётся климат (контроль - пожар в ТЦ в Иркутске):
1) классификатор: detect_domain по заголовку и началу текста -> climate (ключ «пожар» в DOMAIN_RULES климата);
   по полному тексту тот же detect_domain дал бы social;
2) канон: тип «Пожарная активность» -> fire-guard отклоняет (нет природного контекста) -> canon_type = unknown;
3) инвариант IDR-008: при unknown canon_domain = домен ленты, то есть climate из шага 1;
4) W17 копирует canon_domain -> published = climate.
Guard отменяет тип, но не домен, выбранный тем же словом «пожар». Тень меняет домен только в этой цепочке:
опубликован climate, тип отклонён guard-ом, домен ставили только правила по ключевым словам (в трассе
CLASSIFIER и S44_reclass - второй путь: S44 переводит social -> climate по тому же «пожару»), в тексте нет природного контекста (лес, тундра, гектары…). Теневой домен - detect_domain
по полному тексту, если это social, technology или economy. Геополитику тень не назначает, иначе - без изменений.
Карточки, где домен потом поставили другие правила (GPS - геополитика), не трогаются.
Вариант «detect_domain без слов пожара» оставлен в отчёте для сравнения: на регрессии он ошибочен
(лесная пожарная бригада -> геополитика, GPS -> технологии).
То же для heat-guard («жара» в переносном или бытовом смысле)."""
import re

FIRE_WORDS = re.compile(r'пожар\w*|возгоран\w*|горел\w*|горит|загорел\w*|огн[еяюё]\w*|пламен\w*', re.I)
# авторы домена по ключевым словам; решения аудитов (AUDIT_DOMAIN_FIX и др.) тень не перебивает
KEYWORD_WRITERS = ('CLASSIFIER', 'S44_reclass')
NATURE = re.compile(r'лес\w*|тундр\w*|степ[ьи]\w*|природн\w*|гектар\w*|торф\w*|Амазон\w*|заповедник\w*|саванн\w*|засух\w*', re.I)
HEAT_WORDS = re.compile(r'жар[аыуе]\b|жарк\w*|зно[йя]\w*', re.I)


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        g = e.get('canon_reason')
        if g not in ('fire-guard', 'heat-guard'):
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        rx = FIRE_WORDS if g == 'fire-guard' else HEAT_WORDS
        try:
            d_short = fe.detect_domain(t, s[:60])
            d_full = fe.detect_domain(t, s)
            d_mask = fe.detect_domain(rx.sub(' ', t), rx.sub(' ', s))
        except Exception as ex:
            d_short = d_full = d_mask = 'ошибка: %s' % str(ex)[:60]
        dd = e.get('domain_decision') or {}
        cd = e.get('canon_decision') or {}
        pub = e.get('domain')
        only_cls = all(x.get('stage') in KEYWORD_WRITERS for x in (dd.get('trace') or []))
        eligible = pub == 'climate' and only_cls and not NATURE.search(t + ' ' + s[:400])
        shadow = d_full if (eligible and d_full in ('social', 'technology', 'economy')) else pub
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'guard': g,
                     'цепочка': {'classifier(заголовок+60)': d_short, 'detect_domain(полный текст)': d_full,
                                 'canon_type': e.get('canon_type'),
                                 'отклонён_тип': [x.get('type') for x in (cd.get('rejected') or [])],
                                 'canon_domain': e.get('canon_domain'),
                                 'трасса': [(x.get('stage'), x.get('from'), x.get('to')) for x in (dd.get('trace') or [])],
                                 'published': pub},
                     'detect_domain_без_слов_пожара': d_mask, 'только_классификатор': only_cls, 'природный_контекст': bool(NATURE.search(t + ' ' + s[:400])),
                     'домен_тень': shadow, 'меняется': shadow != pub,
                     'индекс': e.get('severity')})
    ch = [r for r in rows if r['меняется']]
    return {'карточек_с_guard': len(rows), 'в_климате': sum(1 for r in rows if r['цепочка']['published'] == 'climate'),
            'домен_изменился_бы': len(ch), 'видимых_изменился_бы': sum(1 for r in ch if r['видима']),
            'контроль_Иркутск': next(({'цепочка': r['цепочка'], 'тень': r['домен_тень']} for r in rows
                                      if 'Иркутск' in r['title']), 'нет в ленте'),
            'карточки': sorted(rows, key=lambda r: (not r['меняется'], not r['видима']))}
