"""CONFLICT_PARTY_CLAIM_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_DAY, п.3). Только отчёт: severity не обнуляется
и не снижается, страна не меняется. Происхождение информации - отдельная характеристика достоверности
источника, а не тяжести события.

Статусы:
  independently_confirmed      - сюжет подтверждают не меньше 2 независимых источников и ни один не ссылается
                                 только на сторону конфликта;
  single_party_claim           - заявление одной стороны конфликта, другие источники сюжета не найдены;
  multiple_sources_unverified  - несколько источников, но все пересказывают заявление стороны;
  disputed                     - есть противоречащие сведения (опровержение, «отрицает», «не подтвердил»);
  unknown                      - статус установить нельзя.
Контрольный случай - заявление КСИР о трёх танкерах в Ормузском проливе.
Дополнительно: страна события не должна назначаться по стране источника заявления - отмечаются карточки, где
страна карточки совпадает со страной заявителя, а место события в тексте другое."""
import re

# сторона конфликта как источник утверждения (кто сказал), а не как участник
PARTY = [
    (re.compile(r'Армия Йемена|правительствен\w+ войск\w* Йемена|агентств\w+ новостей Йемена|\bСаба\b', re.I), 'правительство Йемена', 'YE'),
    (re.compile(r'губернатор\w*', re.I), 'власти региона', ''),
    (re.compile(r'КСИР|Корпус\w* стражей|иранск\w+ (?:военн|армии|минобороны)|Тегеран\w* заявил', re.I), 'Иран (КСИР/армия)', 'IR'),
    (re.compile(r'хусит\w*|Ансар Алла|Сари\b|контролируем\w+ хусит', re.I), 'хуситы', 'YE'),
    (re.compile(r'Минобороны России|Минобороны РФ|российск\w+ (?:военн|минобороны)|Кремл\w*', re.I), 'Россия (МО/Кремль)', 'RU'),
    (re.compile(r'ВСУ\b|Генштаб\w* (?:ВСУ|Украины)|Минобороны Украины|украинск\w+ (?:военн|командовани)|Зеленск\w+', re.I), 'Украина (ВСУ/власти)', 'UA'),
    (re.compile(r'ЦАХАЛ|армия обороны Израиля|израильск\w+ (?:военн|армии)', re.I), 'Израиль (ЦАХАЛ)', 'IL'),
    (re.compile(r'ХАМАС|Минздрав\w* Газ', re.I), 'ХАМАС / Минздрав Газы', 'PS'),
    (re.compile(r'Пентагон\w*|CENTCOM|ЦЕНТКОМ|американск\w+ военн', re.I), 'США (Пентагон)', 'US'),
    (re.compile(r'саудовск\w+ (?:коалици|военн)|коалици\w+ во главе с Саудовской', re.I), 'Саудовская коалиция', 'SA'),
]
CLAIM = re.compile(r'заявил\w*|утвержда\w*|по утверждению|по (?:его|их|её) данным|по данным|сообща\w*|сообщил\w*|'
                   r'по словам|объявил\w*|информирует|контролируем\w+', re.I)
DISPUTE = re.compile(r'опроверг\w*|отрица\w*|не подтвердил\w*|не подтверждает|назвал\w* (?:ложь|фейк)|ложн\w+ (?:информаци|заявлени)|'
                     r'не соответству\w+ действительности|оспарива\w*', re.I)
STOP = set('украина украины россия россии сообщает сообщили человек погибли погибших атаки удара удары более около после результате число '
           'заявил заявили данным'.split())


def _toks(t):
    return set(w.lower()[:6] for w in re.findall(r'[А-ЯЁA-Z][а-яёa-z]{3,}', t or '') if w.lower() not in STOP) \
        | set(re.findall(r'\b\d{2,5}\b', t or ''))


INDEPENDENT = re.compile(r'\bООН\b|\bВОЗ\b|МАГАТЭ|Красн\w+ Крест|\bМККК\b|Human Rights Watch|Amnesty|UKMTO|Lloyd', re.I)


def _party(text):
    """Заявитель - сторона, стоящая перед глаголом сообщения (подлежащее) или после «по данным / по словам / сообщают».
    Сторона как объект («убитых хуситах», «по Йемену») заявителем не считается."""
    out = []
    for rx, name, cc in PARTY:
        for m in rx.finditer(text):
            before = text[max(0, m.start() - 25): m.start()]
            after = text[m.end(): m.end() + 60]
            if re.search(r'(?:по данным|по словам|по утверждению|сообща\w*|заявил\w*|утвержда\w*)\s*$', before, re.I) or \
               re.search(r'^[\s,]*(?:\w+[\s,]+){0,4}?(?:заявил\w*|утвержда\w*|сообщ\w*|объявил\w*|информирует)', after, re.I) or \
               re.search(r'контролируем\w+\s*$', before, re.I):
                out.append((name, cc))
                break
    return out


def status(e, cluster):
    t = (e.get('title') or '') + ' ' + (e.get('summary') or '')[:500]
    parties = _party(t)
    if INDEPENDENT.search(t) and not parties:
        return 'independently_confirmed', parties, {c.get('source') for c in cluster}
    srcs = {c.get('source') for c in cluster}
    if any(DISPUTE.search((c.get('title') or '') + ' ' + (c.get('summary') or '')[:500]) for c in cluster):
        return 'disputed', parties, srcs
    party_all = all(_party((c.get('title') or '') + ' ' + (c.get('summary') or '')[:500]) for c in cluster)
    if parties and len(srcs) <= 1:
        return 'single_party_claim', parties, srcs
    if parties and party_all:
        return 'multiple_sources_unverified', parties, srcs
    if len(srcs) >= 2:
        return 'independently_confirmed', parties, srcs
    return 'unknown', parties, srcs


def run(events, fe):
    pool = [e for e in events if not e.get('alerts_only') and e.get('domain') == 'geopolitics']
    vis = [e for e in pool if e.get('feed_visible')]
    toks = {e.get('id'): _toks(e.get('title')) for e in pool}
    rows, cnt = [], {}
    for e in vis:
        tk = toks[e.get('id')]
        cluster = [e] + [c for c in pool if c.get('id') != e.get('id') and len(tk & toks[c.get('id')]) >= 2]
        st, parties, srcs = status(e, cluster)
        cnt[st] = cnt.get(st, 0) + 1
        if st == 'independently_confirmed' or (st == 'unknown' and not parties):
            continue
        cc = e.get('country_code') or ''
        text = (e.get('title') or '') + ' ' + (e.get('summary') or '')[:500]
        claimant_cc = {p[1] for p in parties}
        geo_from_claimant = bool(cc and cc in claimant_cc and
                                 (e.get('geo_decision') or {}).get('precision') in ('single_mention', 'centroid', 'none', None))
        try:
            from geo_contract_v2 import resolve_geo_v2 as _rg
            _g = _rg(e.get('title') or '', '', domain=e.get('domain'))
            place_cc, place = _g.country, _g.region
        except Exception:
            place_cc, place = None, None
        rows.append({'id': e.get('id'), 'title': (e.get('title') or '')[:140], 'индекс': e.get('severity'),
                     'страна_заявителя': sorted(c for c in claimant_cc if c), 'место_по_заголовку': place,
                     'страна_места_по_заголовку': place_cc,
                     'страна_карточки_равна_заявителю_а_место_другое': bool(cc and cc in claimant_cc and place_cc and place_cc != cc),
                     'статус': st, 'заявитель': [p[0] for p in parties], 'источники_сюжета': sorted(s for s in srcs if s),
                     'карточек_сюжета': len(cluster), 'страна': cc,
                     'страна_может_быть_по_заявителю': geo_from_claimant,
                     'индекс_не_меняется': True, 'страна_не_меняется': True})
    ctrl = next((r for r in rows if 'танкер' in r['title'] and 'Ормуз' in r['title']), 'нет в срезе')
    return {'видимых_геополитика': len(vis), 'по_статусам': cnt, 'карточек_в_отчёте': len(rows),
            'страна_может_быть_по_заявителю': sum(1 for r in rows if r['страна_может_быть_по_заявителю']),
            'страна_равна_заявителю_а_место_другое': sum(1 for r in rows if r['страна_карточки_равна_заявителю_а_место_другое']),
            'контроль_КСИР_танкеры': ctrl,
            'карточки': sorted(rows, key=lambda r: -(r['индекс'] or 0))}
