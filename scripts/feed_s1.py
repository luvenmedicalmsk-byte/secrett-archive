# -*- coding: utf-8 -*-
"""FEED_S1_0812: этап 1 аудита ленты 07.12.2026 - P1 (протокол), P2 (ночные удары), P3 (один киберинцидент),
P11 (названия вооружений). P4 (география) - в коде, но выключен (FEED_S1_P4 = False). Принято в shadow 08.12.2026 (решение Мии, вариант 1: правила
применяются к events.json до сборки signals.json). Вызов из fetch_events.py под флагом FEED_S1_0812.
Индексы событий, домены, формулы не меняются. Повторный прогон идемпотентен.
Отладочный запуск на копии: python3 scripts/feed_s1.py вход.json выход.json
"""
import json, re, sys, copy

SHADOW = 'SHADOW_S1_0812'
# P4 (география) исключён из релиза 08.12.2026 (решение Мии): исправление места создаёт новый процесс и теряет
# преемственность. Отдельная задача GEO_PROCESS_IDENTITY_CONTINUITY. Не включать до проверки на реальной истории.
FEED_S1_P4 = False

def vis(e):
    if e.get('alerts_only'): return 'warn'
    if e.get('merged_into'): return 'merged'
    if e.get('context_only'): return 'ctx'
    if e.get('feed_visible') is False: return 'hidden'
    return 'feed'

def note(e, rule, why):
    a = e.setdefault('shadow_s1', [])
    m = '%s: %s' % (rule, why)
    if m not in a: a.append(m)

def hide(e, rule, why):
    e['feed_visible'] = False; e['context_only'] = False; e['hide_reason'] = 'sh_s1_' + rule.lower()   # префикс sh_: сборка процессов исключает такие записи из доказательств
    e.setdefault('hide_reasons', []).append({'code': e['hide_reason'], 'src': SHADOW, 'why': why})
    note(e, rule, why)

def merge(master, x, rule, why, role='эпизод'):
    x['merged_into'] = master['id']; x['feed_visible'] = False; x['context_only'] = False
    x['hide_reason'] = 'dupe_story'
    x.setdefault('hide_reasons', []).append({'code': 'dupe_story', 'src': SHADOW, 'why': why, 'keep': master['id']})
    ms = master.setdefault('merged_sources', [])
    if not any(m.get('id') == master['id'] for m in ms):
        ms.insert(0, {'id': master['id'], 'source': master.get('source'), 'title': master.get('title'), 'date': master.get('date'),
                      'severity': master.get('severity'), 'url': master.get('url'), 'role': 'основная'})
    if not any(m.get('id') == x['id'] for m in ms):
        ms.append({'id': x['id'], 'source': x.get('source'), 'title': x.get('title'), 'date': x.get('date'),
                   'severity': x.get('severity'), 'url': x.get('url'), 'role': role})
    # перенос уже склеенных в x источников - история не теряется
    for m in (x.get('merged_sources') or []):
        if not any(z.get('id') == m.get('id') for z in ms): ms.append(dict(m, role=m.get('role') or 'дополнение'))
    note(master, rule, why); note(x, rule, why)

# ── P1: протокол глав государств ──────────────────────────────────────────
P1_RX = re.compile(r'^Наш Президент|встретил(?:ся|ась) с (?:корол|президент|премьер|канцлер|генсек|глав|эмир|султан|наследн)'
                   r'|прибыл[аи]? с (?:официальным|государственным|рабочим) визитом|(?:второй|третий) день в [А-ЯЁ]'
                   r'|обменялись поздравлениями|вручил[аи]? верительн|принял[аи]? участие в работе', re.I)
P1_KEEP = re.compile(r'подписал|подписали|соглашени|договор|меморандум', re.I)
P1_KEEP2 = re.compile(r'безопасн|оборон|энерг|нефт|газ|ядерн|АЭС', re.I)

def p1(ev, log):
    for e in ev:
        if vis(e) not in ('feed', 'ctx'): continue
        t = e.get('title') or ''
        if not P1_RX.search(t): continue
        txt = t + ' ' + (e.get('summary') or '')
        if P1_KEEP.search(txt) and P1_KEEP2.search(txt):
            log.append(('P1', 'оставлено', e, 'подписан документ по безопасности или энергетике')); continue
        was = vis(e); hide(e, 'P1', 'протокол без подписанного соглашения по безопасности или энергетике')
        log.append(('P1', 'скрыто (было: %s)' % ('лента' if was == 'feed' else 'контекст'), e, 'протокольный визит или встреча'))

# ── P2: ночные удары по Украине - одна итоговая карточка за ночь ──────────
P2_STRIKE = re.compile(r'удар|атак|обстрел|ракет|беспилотник|дрон', re.I)
P2_RU = re.compile(r'Росси|ВС РФ|российск', re.I)
P2_CAS = re.compile(r'погиб|ранен|ранят|убива|убил|пострадал|жертв', re.I)
P2_NIGHT = re.compile(r'ночн|ночью|за ночь|в ночь|поздней пятницы|поздн\w+ вечер|с (?:пятницы|субботы|воскресенья|понедельника|вторника|среды|четверга) на', re.I)
P2_WIDE = re.compile(r'по Украине|Украина сообщает|Украине убива|удары по Украине|атаки по Украине', re.I)

def p2(ev, log):
    groups = {}
    for e in ev:
        if vis(e) != 'feed' or e.get('primary_country') != 'UA' or e.get('domain') != 'geopolitics': continue
        t = e.get('title') or ''; s = e.get('summary') or ''
        if not (P2_STRIKE.search(t) and P2_RU.search(t) and P2_CAS.search(t + ' ' + s)): continue
        if not P2_NIGHT.search(t + ' ' + s): continue
        groups.setdefault(e.get('date'), []).append(e)
    for d, g in groups.items():
        if len(g) < 2: continue
        wide = [e for e in g if P2_WIDE.search(e.get('title') or '')]
        if not wide: log.append(('P2', 'не склеено', g[0], 'за ночь %s нет итоговой карточки по всей Украине - склейка только при итоговой' % d)); continue
        master = max(wide, key=lambda e: e.get('severity') or 0)
        for x in g:
            if x is master: continue
            merge(master, x, 'P2', 'ночь %s: городской эпизод добавлен в итоговую карточку, источник и цифры сохранены' % d)
            ep = master.setdefault('shadow_episodes', [])
            if not any(z.get('id') == x['id'] for z in ep):
                ep.append({'id': x['id'], 'title': x.get('title'), 'source': x.get('source'), 'date': x.get('date'), 'severity': x.get('severity')})
            log.append(('P2', 'склеено в «%s»' % (master.get('title') or '')[:70], x, 'та же ночь, та же кампания ударов, Украина'))

# ── P3: один киберинцидент одной компании ─────────────────────────────────
P3_CYBER = re.compile(r'кибератак|взлом|вымогател|хакер', re.I)
P3_DISRUPT = re.compile(r'нарушил\w* работу|остановил\w*|приостановил\w*|закрывает заводы|прекратил\w* производств|сбо[йи]', re.I)
P3_STOP = {'CVE', 'AI', 'ИИ', 'US', 'USA', 'EU', 'UN', 'IT', 'CEO', 'CVSS', 'OWA', 'RCE', 'DDoS', 'API', 'VPN', 'Reuters', 'Telegram', 'The', 'Register'}
def _companies(txt):
    return {w for w in re.findall(r'\b[A-Z][A-Za-z&]{1,}\b', txt) if w not in P3_STOP}

P3_DIGEST = re.compile(r'компаний|[Вв]олна|[Сс]ери[яи] |[Рр]яд |несколько|десятк|обзор|дайджест', re.I)

def p3(ev, log):
    cand = [e for e in ev if vis(e) in ('feed', 'ctx') and e.get('domain') == 'technology'
            and P3_CYBER.search((e.get('title') or '') + ' ' + (e.get('summary') or ''))
            and P3_DISRUPT.search((e.get('title') or '') + ' ' + (e.get('summary') or ''))]
    # обзор нескольких инцидентов («Волна кибератак … компаний») не склеивается с отдельным инцидентом:
    # совпадение компании в тексте не доказывает тождество событий
    for e in cand:
        if P3_DIGEST.search(e.get('title') or ''): log.append(('P3', 'не склеено', e, 'обзор нескольких инцидентов, а не один инцидент'))
    cand = [e for e in cand if not P3_DIGEST.search(e.get('title') or '')]
    # разделение: отдельные инциденты, ранее склеенные конвейером в обзор, переносятся в карточку своего инцидента
    byid = {e['id']: e for e in ev}
    for d in [e for e in ev if vis(e) in ('feed', 'ctx') and P3_DIGEST.search(e.get('title') or '') and e.get('domain') == 'technology']:
        for m in [x for x in ev if x.get('merged_into') == d['id'] and not P3_DIGEST.search(x.get('title') or '')]:
            cm = _companies((m.get('title') or '') + ' ' + (m.get('summary') or ''))
            tgt = next((c for c in cand if c.get('date') == m.get('date') and (_companies((c.get('title') or '') + ' ' + (c.get('summary') or '')) & cm)), None)
            if not tgt: continue
            d['merged_sources'] = [z for z in (d.get('merged_sources') or []) if z.get('id') != m['id']]
            d.setdefault('shadow_split', []).append({'id': m['id'], 'title': m.get('title'), 'moved_to': tgt['id']})
            if len(d['merged_sources']) == 1 and d['merged_sources'][0].get('id') == d['id']: d['merged_sources'] = []
            note(d, 'P3', 'отдельный инцидент перенесён из обзора в карточку своего инцидента')
            merge(tgt, m, 'P3', 'один инцидент одной компании (%s): перенесено из обзора нескольких инцидентов' % ', '.join(sorted(cm & _companies((tgt.get('title') or '') + ' ' + (tgt.get('summary') or '')))), role='дополнение')
            log.append(('P3', 'разделено: из обзора «%s» в «%s»' % ((d.get('title') or '')[:50], (tgt.get('title') or '')[:60]), m, 'обзор и отдельный инцидент - разные события'))
    used = set()
    for a in sorted(cand, key=lambda e: -(e.get('severity') or 0)):
        if a['id'] in used: continue
        ca = _companies((a.get('title') or '') + ' ' + (a.get('summary') or ''))
        for b in cand:
            if b is a or b['id'] in used or vis(b) == 'merged': continue
            if a.get('date') != b.get('date'): continue   # в пределах суток
            cb = _companies((b.get('title') or '') + ' ' + (b.get('summary') or ''))
            common = ca & cb
            if not common: continue
            merge(a, b, 'P3', 'одна компания (%s), одна дата, оба описывают остановку работы после кибератаки' % ', '.join(sorted(common)))
            used.add(b['id'])
            log.append(('P3', 'склеено в «%s»' % (a.get('title') or '')[:70], b, 'общая компания: %s; дата %s' % (', '.join(sorted(common)), b.get('date'))))
        used.add(a['id'])

# ── P4: география ─────────────────────────────────────────────────────────
FLAG = {'Анголы': 'AO', 'Палау': 'PW', 'Того': 'TG', 'Либерии': 'LR', 'Панамы': 'PA', 'Мальты': 'MT', 'Маршалловых': 'MH',
        'Сьерра-Леоне': 'SL', 'Камеруна': 'CM', 'Габона': 'GA', 'Коморских': 'KM', 'Сомали': 'SO', 'Гамбии': 'GM', 'Кирибати': 'KI'}
SEA = [(r'Оманск\w* залив\w*', 'Оманский залив', 24.5, 58.5), (r'Ормузск\w* пролив\w*', 'Ормузский пролив', 26.6, 56.3),
       (r'Персидск\w* залив\w*', 'Персидский залив', 27.0, 51.0), (r'Красн\w+ мор\w*', 'Красное море', 18.0, 39.5),
       (r'Чёрн\w+ мор\w*|Черн\w+ мор\w*', 'Чёрное море', 43.4, 34.0), (r'Балтийск\w+ мор\w*', 'Балтийское море', 57.0, 19.0)]
# страна по заголовку: только однозначные случаи (в заголовке ровно одна страна, текущая страна в заголовке не названа)
TCC = {'Катар': ('QA', 'Катар', 25.29, 51.53), 'Инди': ('IN', 'Индия', 28.61, 77.21), 'Папуа': ('PG', 'Папуа - Новая Гвинея', -9.44, 147.18),
       'Бугенвил': ('PG', 'Папуа - Новая Гвинея', -6.23, 155.57), 'Мьянм': ('MM', 'Мьянма', 19.76, 96.08), 'Индонези': ('ID', 'Индонезия', -6.21, 106.85),
       'Пакистан': ('PK', 'Пакистан', 33.69, 73.06), 'Турци': ('TR', 'Турция', 39.93, 32.86), 'Иран': ('IR', 'Иран', 35.69, 51.39),
       'Израил': ('IL', 'Израиль', 31.77, 35.21), 'Ливан': ('LB', 'Ливан', 33.89, 35.50), 'Сири': ('SY', 'Сирия', 33.51, 36.29),
       'Египт': ('EG', 'Египет', 30.04, 31.24), 'Нигери': ('NG', 'Нигерия', 9.08, 7.40), 'Китай': ('CN', 'Китай', 39.90, 116.40),
       'Япони': ('JP', 'Япония', 35.68, 139.69), 'Казахстан': ('KZ', 'Казахстан', 51.17, 71.43), 'Литв': ('LT', 'Литва', 54.69, 25.28),
       'Эстони': ('EE', 'Эстония', 59.44, 24.75), 'Латви': ('LV', 'Латвия', 56.95, 24.11), 'Польш': ('PL', 'Польша', 52.23, 21.01),
       'Германи': ('DE', 'Германия', 52.52, 13.40), 'Франци': ('FR', 'Франция', 48.86, 2.35), 'Венесуэл': ('VE', 'Венесуэла', 10.49, -66.88),
       'Аргентин': ('AR', 'Аргентина', -34.60, -58.38), 'Бразили': ('BR', 'Бразилия', -15.79, -47.88), 'Мексик': ('MX', 'Мексика', 19.43, -99.13),
       'Саудовск': ('SA', 'Саудовская Аравия', 24.71, 46.68), 'Ирак': ('IQ', 'Ирак', 33.31, 44.36), 'Сомали': ('SO', 'Сомали', 2.05, 45.32),
       'Судан': ('SD', 'Судан', 15.50, 32.56), 'Эфиопи': ('ET', 'Эфиопия', 9.03, 38.74), 'Афганистан': ('AF', 'Афганистан', 34.56, 69.21),
       # страны, которые не назначаются этим правилом, но делают заголовок неоднозначным (2 страны и больше - правило не срабатывает)
       'Росси': ('RU', None, None, None), 'Украин': ('UA', None, None, None), 'США': ('US', None, None, None), 'Великобритани': ('GB', None, None, None),
       'Беларус': ('BY', None, None, None),
       # места и сокращения: город или территория страны в заголовке тоже делают его неоднозначным
       'Газ[аеуы]\\b': ('PS', None, None, None), 'Дох[аеуы]': ('QA', None, None, None), 'ОАЭ': ('AE', None, None, None), 'Бейрут': ('LB', None, None, None),
       'Тегеран': ('IR', None, None, None), 'Киев': ('UA', None, None, None), 'Москв': ('RU', None, None, None), 'Вашингтон': ('US', None, None, None),
       'Лондон': ('GB', None, None, None), 'Иерусалим': ('IL', None, None, None), 'Тель-Авив': ('IL', None, None, None), 'Хартум': ('SD', None, None, None), 'Калининград': ('RU', None, None, None), 'Белорусси': ('BY', None, None, None), 'Канад': ('CA', None, None, None), 'Италии': ('IT', None, None, None), 'Испани': ('ES', None, None, None)}
GLOBAL_T = re.compile(r'^Мировые|^Мировой|мировые ЦБ|мировых центробанк')

def _setgeo(e, cc, reg, la, lo, why):
    old = (e.get('primary_country'), e.get('region'))
    e.setdefault('shadow_geo_from', {'primary_country': old[0], 'region': old[1], 'lat': e.get('lat'), 'lng': e.get('lng')})
    e['primary_country'] = cc; e['country_code'] = cc; e['event_country'] = cc; e['region'] = reg
    if la is not None: e['lat'], e['lng'] = la, lo
    e['is_global'] = (reg == 'Глобально')
    g = e.get('geo')   # как _a19_geo в конвейере: вложенная география тоже исправляется, иначе процесс берёт старое место
    if isinstance(g, dict):
        g.update({'region': reg, 'country': cc or None, 'country_ru': reg if cc else None, 'primary': cc or None,
                  'process_place_type': 'country' if cc else 'zone'})
        if cc: g.update({'zone_id': None, 'zone_type': None})
        if la is not None: g.update({'lat': la, 'lng': lo})
    note(e, 'P4', why)
    return old

ADJ_CC = {'Южнокорейск': 'KR', 'южнокорейск': 'KR', 'Японск': 'JP', 'японск': 'JP', 'Китайск': 'CN', 'китайск': 'CN', 'Тайваньск': 'TW', 'тайваньск': 'TW',
          'Индийск': 'IN', 'индийск': 'IN', 'Американск': 'US', 'американск': 'US', 'Немецк': 'DE', 'немецк': 'DE', 'Французск': 'FR', 'французск': 'FR'}
MACRO_T = [(re.compile(r'азиатск', re.I), 'Азия', 34.0, 100.0), (re.compile(r'европейск', re.I), 'Европа', 50.0, 10.0),
           (re.compile(r'африканск', re.I), 'Африка', 2.0, 21.0), (re.compile(r'латиноамериканск', re.I), 'Латинская Америка', -10.0, -60.0)]
# официальные лица Индии: страна события по участнику, когда разбор дал макрорегион
IN_OFF = re.compile(r'Мисри|Моди|Джайшанкар|Гоял|Лок Сабх|Раджья Сабх|Постоянный комитет парламента по иностранным делам')
MACRO_REG = {'Ближний Восток', 'Европа', 'Азия', 'Африка', 'Глобально', ''}

def _adj_countries(txt):
    return sorted({cc for k, cc in ADJ_CC.items() if re.search(k + r'[а-яё]* ', txt)})

def p4(ev, log):
    # страна компании - отдельное поле, не подмена географии инцидента
    for e in ev:
        if vis(e) not in ('feed', 'ctx') or e.get('domain') != 'technology' or e.get('company_country') or P3_DIGEST.search(e.get('title') or ''): continue
        txt = ' '.join([e.get('title') or '', e.get('summary') or ''] + [m.get('title') or '' for m in (e.get('merged_sources') or [])])
        m = re.search(r'(Южнокорейск|Японск|Китайск|Тайваньск|Американск)\w* (?:компани|гигант|производител)', txt)
        if m and P3_CYBER.search(txt):
            e['company_country'] = ADJ_CC[m.group(1)]; note(e, 'P4', 'страна компании (%s) - отдельное поле, география инцидента не меняется' % e['company_country'])
            log.append(('P4', 'страна компании = %s, география инцидента: %s' % (e['company_country'], e.get('region') or '-'), e, 'страна компании хранится отдельно'))
    for e in ev:
        if vis(e) not in ('feed', 'ctx') or e.get('shadow_geo_from'): continue
        t = e.get('title') or ''; s = e.get('summary') or ''
        m = re.search(r'под флагом ([А-ЯЁ][а-яё\-]+)', t)
        if m and FLAG.get(m.group(1)) and e.get('primary_country') == FLAG[m.group(1)]:
            for rx, name, la, lo in SEA:
                if re.search(rx, t):
                    e['vessel_flag'] = FLAG[m.group(1)]
                    old = _setgeo(e, '', name, la, lo, 'флаг судна (%s) - не страна события; место - %s, страна - по координатам' % (m.group(1), name))
                    log.append(('P4', '%s → %s (флаг %s сохранён отдельно)' % (old[0], name, FLAG[m.group(1)]), e, 'флаг судна не задаёт страну события')); break
            continue
        if re.search(r'Новая Гвинея|Новой Гвинеи|Бугенвил', t + ' ' + s) and e.get('primary_country') == 'GN':
            old = _setgeo(e, 'PG', 'Папуа - Новая Гвинея', -6.23, 155.57, '«Гвинея» внутри «Папуа - Новая Гвинея»: граница слова')
            log.append(('P4', 'GN → PG', e, 'ошибка подстроки «Гвинея»')); continue
        # прилагательные («Иранская делегация», «Российские удары») не считаются: страна-участник, а не место события
        # обзор по макрорегиону («азиатских компаний»), в тексте 2 страны и больше - регион, а не одна страна
        mac = next((x for x in MACRO_T if x[0].search(t)), None)
        if mac and e.get('primary_country'):
            ccs = _adj_countries(s)
            if len(ccs) >= 2:
                e['mentioned_countries'] = sorted(set((e.get('mentioned_countries') or []) + ccs))
                old = _setgeo(e, '', mac[1], mac[2], mac[3], 'обзор по макрорегиону, затронуты %s - страна не одна' % ', '.join(ccs))
                log.append(('P4', '%s → %s (затронуты: %s)' % (old[0], mac[1], ', '.join(ccs)), e, 'обзор нескольких стран региона')); continue
        if (e.get('region') or '') in MACRO_REG and not e.get('primary_country') and IN_OFF.search(t + ' ' + s):
            old = _setgeo(e, 'IN', 'Индия', 28.61, 77.21, 'участник - официальные лица Индии, разбор дал макрорегион')
            log.append(('P4', '%s → Индия' % (old[1] or '-'), e, 'в тексте официальные лица и парламент Индии')); continue
        found = {}
        for k, v in TCC.items():
            if re.search(r'\b' + k + r'(?![а-яё]*ск)', t):
                if v[0] not in found or (v[1] and not found[v[0]][1]): found[v[0]] = v
        if GLOBAL_T.search(t) and not found and (e.get('primary_country') or (e.get('region') or 'Глобально') != 'Глобально') and not e.get('is_global'):
            old = _setgeo(e, '', 'Глобально', None, None, 'заголовок о мировом уровне без страны')
            log.append(('P4', '%s → Глобально' % old[0], e, 'мировой заголовок без страны')); continue
        if len(found) == 1 and next(iter(found.values()))[1]:
            cc, v = next(iter(found.items()))
            cur = e.get('primary_country') or ''
            if cur and cur != cc:
                old = _setgeo(e, cc, v[1], v[2], v[3], 'страна, единственная названная в заголовке, приоритетнее страны из текста')
                log.append(('P4', '%s → %s' % (cur, cc), e, 'в заголовке названа только %s' % v[1]))

# ── P11: единое написание вооружений ──────────────────────────────────────
NORM = [(re.compile(r"['«\"]?\b(?:[Шш]торм\w*\s+[Шш]э?доу|[Шш]торм\w*\s+Shadow|Storm\s+Shadow)\b['»\"]?"), 'Storm Shadow'),
        (re.compile(r'\b[Хх]аймарс\w*'), 'HIMARS'), (re.compile(r'\b[Аа]такмс\w*'), 'ATACMS'),
        (re.compile(r'\b[Пп]э?триот\w*\b(?=.*(?:ПВО|ЗРК|комплекс|систем))'), 'Patriot')]

def p11(ev, log):
    for e in ev:
        if vis(e) not in ('feed', 'ctx', 'merged', 'hidden'): continue
        for f in ('title', 'summary'):
            v = e.get(f) or ''; nv = v
            for rx, rep in NORM: nv = rx.sub(rep, nv)
            if nv != v:
                e.setdefault('shadow_orig', {})[f] = e.get('shadow_orig', {}).get(f, v)
                e[f] = nv
                if f == 'title': log.append(('P11', '«%s» → «%s»' % (v[:60], nv[:60]), e, 'единое написание'))
                note(e, 'P11', 'единое написание названия вооружения; оригинал сохранён в shadow_orig')

def run(d):
    log = []
    ev = d['events']
    p11(ev, log); p1(ev, log); p2(ev, log); p3(ev, log)
    if FEED_S1_P4: p4(ev, log)
    return log

if __name__ == '__main__':
    src, out = sys.argv[1:3]
    d = json.load(open(src)); log = run(d)
    json.dump(d, open(out, 'w'), ensure_ascii=False, indent=1)
    for r, what, e, why in log: print(r, what, e.get('id'), (e.get('title') or '')[:90], '-', why)
