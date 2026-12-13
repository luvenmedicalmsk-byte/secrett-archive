"""ZAPORIZHZHIA_GEO_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, п.4). Только отчёт, страна в ленте не меняется.

Первичная ошибка - в resolve_geo_v2, не в поздних правилах (разбор на карточке «Украина сообщает о 25 погибших
в двух российских атаках на общественный транспорт — Запорожье»):
1) место стоит в конце после тире («… — Запорожье»; так переводятся заголовки Anadolu, Middle East Eye,
   Times of India). resolve_geo_v2 такое место не читает: страна не определена;
2) «российских атаках» - прилагательное нападающей стороны - попадает в impact_countries (RU), а «Украина
   сообщает» - в actor_country (UA): роли перевёрнуты;
3) дальше срабатывает запасной вариант «страны упомянуты, место действия не установлено» -> первая
   упомянутая страна RU.
Тень: место из хвоста после тире ищется в словаре мест конвейера (geo_contract.GAZ_PLACE, тот же словарь,
что у resolve_geo; самая длинная основа, с которой начинается название). resolve_geo_v2 место в именительном
падеже без предлога не читает («Запорожье» отдельно -> пусто), поэтому повторный прогон резолвера не годится:
на «Газа: …» он дал бы IL. Если словарь даёт страну и она расходится с лентой - карточка в отчёте.
Механизм проверяется для всех заголовков с местом после тире, не только для Запорожья.
Дополнительно: украинские города в ленте со страной не UA и Запорожье в невоенном контексте (ЗАЭС, область) -
для сравнения. Поздние записи страны: geo.source в ленте и что записал бы поздний шаг FEED_FIX_2511_A на этом заголовке -
если он дал бы страну, отличную от тени, исправление было бы перезаписано.
FEED_FIX_2511_A сам Запорожье не исправляет: в его списке нападения нет «атак» («российских атаках»)."""
import re

TAIL = re.compile(r'\s[—–-]\s*([А-ЯЁA-Z][\w\-’\']+(?:[\s\-][А-ЯЁA-Z][\w\-’\']+){0,2})\s*$')
ATTACKER_ADJ = re.compile(r'(российск|украинск|израильск|американск|иранск|саудовск|турецк|пакистанск|индийск)\w*\s+'
                          r'(?:атак|удар|обстрел|авиаудар|бомбардир|ракет|дрон|беспилот)', re.I)
UA_CITY = re.compile(r'Запорож|Харьк|Киев|Одесс|Днепр|Херсон|Николаев|Сум[ыах]\b|Чернигов|Полтав|Житомир|Винниц|Черкас|'
                     r'Кривой Рог|Кривом Роге|Краматорск|Славянск|Хмельниц|Львов|Ровно|Луцк|Тернопол|Кременчуг|Павлоград', re.I)
NONMIL = re.compile(r'АЭС|атомн|МАГАТЭ|облэнерго|урожа|зерн|область\b|областн', re.I)


def _geo(rg, t, s, dom):
    try:
        g = rg(t, s, domain=dom)
        return {'страна': g.country, 'регион': g.region, 'точность': g.precision, 'источник': g.source,
                'нападающий': g.actor_country, 'затронуты': list(g.impact_countries or ()),
                'координаты': [g.lat, g.lng]}
    except Exception as ex:
        return {'ошибка': str(ex)[:120]}


def _late_ff_a(fe, t, s):
    """Что записал бы поздний шаг FEED_FIX_2511_A на этом заголовке (та же логика, без записи)."""
    try:
        tx = t + ' ' + s[:300]
        for rx, c2, nm in fe._FF_CITY:
            if rx.search(t):
                return c2
        if re.search(fe._FF_ATK, tx, re.I):
            if fe._FF_BY_RU.search(tx) and fe._FF_UA_PLACE.search(t) and not fe._FF_RU_PLACE.search(t):
                return 'UA'
            if fe._FF_BY_UA.search(tx) and fe._FF_RU_PLACE.search(t) and not fe._FF_UA_PLACE.search(t):
                return 'RU'
    except Exception:
        return 'ошибка'
    return None


def _gaz(place):
    try:
        import geo_contract as gc
        p = place.lower().replace('ё', 'е')
        best = None
        for st, g in gc.GAZ_PLACE.items():
            if p.startswith(st) and (best is None or len(st) > len(best[0])):
                best = (st, g)
        if best:
            g = best[1]
            return {'страна': g[0], 'место': g[1], 'координаты': [g[2], g[3]], 'основа': best[0]}
    except Exception as ex:
        return {'ошибка': str(ex)[:120]}
    return {}


def run(events, fe):
    try:
        from geo_contract_v2 import resolve_geo_v2 as rg
    except Exception as ex:
        return {'ошибка': 'geo_contract_v2: %s' % ex}
    tail_rows, city_rows, nonmil = [], [], []
    tails = 0
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        dom = e.get('domain')
        cur = e.get('country_code')
        gd = e.get('geo_decision') or {}
        m = TAIL.search(t)
        if m:
            tails += 1
            place = m.group(1)
            now = _geo(rg, t, s, dom)
            sh = _gaz(place)
            if sh.get('страна') and sh.get('страна') != cur:
                # в теле заголовка резолвер уже нашёл место другой страны -> конфликт мест, не исправлять
                conflict = bool(now.get('страна') and now.get('страна') != sh.get('страна'))
                tail_rows.append({'решение': 'конфликт мест, не исправлять' if conflict else 'исправить в тени','id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')),
                                  'место_после_тире': place, 'страна_в_ленте': cur,
                                  'решение_в_ленте': {'primary': gd.get('primary'), 'почему': gd.get('why_primary'),
                                                      'source': gd.get('source')},
                                  'resolve_geo_v2_сейчас': now, 'тень_по_словарю': sh,
                                  'прилагательное_нападающего': [x.group(0) for x in ATTACKER_ADJ.finditer(t)][:3],
                                  'поздняя_запись_в_ленте': (e.get('geo') or {}).get('source'),
                                  'поздний_FEED_FIX_2511_A_записал_бы': _late_ff_a(fe, t, s),
                                  'поздний_шаг_вернёт_ошибку': (lambda w: bool(w and w != sh.get('страна')))(_late_ff_a(fe, t, s)),
                                  'индекс': e.get('severity')})
        if e.get('feed_visible') and UA_CITY.search(t) and cur and cur != 'UA':
            city_rows.append({'id': e.get('id'), 'title': t[:120], 'страна': cur, 'почему': gd.get('why_primary'),
                              'тень_по_хвосту': bool(m)})
        if e.get('feed_visible') and re.search(r'Запорож', t) and NONMIL.search(t + ' ' + s[:300]):
            nonmil.append({'id': e.get('id'), 'title': t[:120], 'страна': cur, 'почему': gd.get('why_primary')})
    fix = [r for r in tail_rows if r['решение'] == 'исправить в тени']
    return {'заголовков_с_местом_после_тире': tails, 'страна_изменилась_бы': len(fix),
            'видимых_изменилась_бы': sum(1 for r in fix if r['видима']),
            'конфликт_мест': len(tail_rows) - len(fix),
            'контроль_Запорожье_25': next(({'было': r['страна_в_ленте'], 'тень': r['тень_по_словарю'].get('страна')}
                                          for r in fix if 'Запорож' in r['место_после_тире']), 'нет в ленте'),
            'карточки': tail_rows, 'украинские_города_не_UA': city_rows, 'Запорожье_невоенный_контекст': nonmil}
