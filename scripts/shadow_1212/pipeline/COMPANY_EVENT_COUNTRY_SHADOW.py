"""COMPANY_EVENT_COUNTRY_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_DAY, п.6). Проверка происхождения страны, только отчёт:
опубликованная карточка и её страна не меняются (Volvo вручную не исправляется).

Вопросы по каждой карточке о компании:
  - какой этап назначил страну (geo_decision.source, why_primary, fallback.rule) и последняя запись (basis.geo.how);
  - откуда страна: упоминание места, прилагательное («китайскими автопроизводителями»), страна-подлежащее;
  - есть ли конфликт между страной компании и страной события.
Понятия разделены: company_country - страна регистрации/штаб-квартиры компании из словаря ниже;
event_country - страна, где произошло событие (как сейчас в карточке). Для новости о шведской компании
company_country = SE, а event_country может быть другой (продажи в Китае -> CN допустимо как рынок события).
Контрольный случай - «Volvo переживает серьёзный кризис…» (CN).
Три понятия не подменяют друг друга (Мия, 13.12 вечер): company_country, event_country, source_country."""
import re

COMPANIES = {
    'Volvo': 'SE', 'Вольво': 'SE', 'Geely': 'CN', 'Volkswagen': 'DE', 'Фольксваген': 'DE', 'BMW': 'DE', 'Mercedes': 'DE',
    'Siemens': 'DE', 'Toyota': 'JP', 'Тойота': 'JP', 'Honda': 'JP', 'Nissan': 'JP', 'Sony': 'JP', 'Samsung': 'KR',
    'Hyundai': 'KR', 'Apple': 'US', 'Microsoft': 'US', 'Google': 'US', 'Amazon': 'US', 'Tesla': 'US', 'Boeing': 'US',
    'Intel': 'US', 'Nvidia': 'US', 'Meta': 'US', 'OpenAI': 'US', 'Anthropic': 'US', 'Airbus': 'FR', 'Renault': 'FR',
    'Stellantis': 'NL', 'Nokia': 'FI', 'Ericsson': 'SE', 'Spotify': 'SE', 'IKEA': 'SE', 'H&M': 'SE', 'Shell': 'GB',
    'BP': 'GB', 'Huawei': 'CN', 'BYD': 'CN', 'Alibaba': 'CN', 'TSMC': 'TW', 'Газпром': 'RU', 'Роснефть': 'RU',
    'Сбербанк': 'RU', 'Сбер': 'RU', 'Яндекс': 'RU', 'Аэрофлот': 'RU', 'Райффайзенбанк': 'AT', 'Raiffeisen': 'AT',
    'Megaport': 'AU', 'Orange': 'FR',
}
ADJ = re.compile(r'(китайск|американск|российск|немецк|японск|корейск|французск|британск|шведск|индийск|турецк|итальянск|'
                 r'испанск|украинск|израильск|иранск)\w*\s+\w+', re.I)


def _company(t):
    for name, cc in COMPANIES.items():
        if re.search(r'(?<![\w-])' + re.escape(name) + r'(?![\w-])', t):
            return name, cc
    return None, None


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        name, ccc = _company(t)
        if not name:
            continue
        gd = e.get('geo_decision') or {}
        ev_cc = e.get('country_code') or ''
        adj = [m.group(0) for m in ADJ.finditer(t + ' ' + (e.get('summary') or '')[:300])]
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')),
                     'компания': name, 'company_country': ccc, 'event_country': ev_cc,
                     'source_country': None, 'источник': e.get('source'),
                     'примечание_source_country': 'в карточке нет поля страны источника; заводить только если оно нужно системе (решение Мии)',
                     'конфликт': bool(ev_cc and ev_cc != ccc),
                     'этап': gd.get('source'), 'почему': gd.get('why_primary'), 'точность': gd.get('precision'),
                     'рассмотрены': gd.get('considered'), 'отклонены': gd.get('rejected'),
                     'запасное_правило': (gd.get('fallback') or {}).get('rule'),
                     'последняя_запись': ((e.get('basis') or {}).get('geo') or {}).get('how'),
                     'упомянуты': e.get('mentioned_countries'),
                     'прилагательные_страны_в_тексте': adj[:4],
                     'страна_от_прилагательного': bool(adj and ev_cc and ev_cc != ccc and
                                                       any(ev_cc == 'CN' and a.lower().startswith('китайск') or
                                                           ev_cc == 'US' and a.lower().startswith('американск') or
                                                           ev_cc == 'RU' and a.lower().startswith('российск') for a in adj)),
                     'страна_не_меняется': True})
    ctrl = next((r for r in rows if r['компания'] in ('Volvo', 'Вольво')), 'нет в срезе')
    return {'карточек_о_компаниях': len(rows), 'конфликт_страны_компании_и_события': sum(1 for r in rows if r['конфликт']),
            'страна_от_прилагательного': sum(1 for r in rows if r['страна_от_прилагательного']),
            'контроль_Volvo': ctrl,
            'карточки': sorted(rows, key=lambda r: (not r['конфликт'], not r['видима']))}
