"""GEO_SHADOW 1212 (офлайн). Место события отдельно от места источника и объекта исследования.

G1. Цель удара: «российских атаках» тоже признак удара ВС РФ; Таганрог и приграничные города РФ
    добавлены к российским местам. Если в заголовке места обеих стран (обзор) - не трогаем.
G2. Словарь мест события: Тиграй -> ET, Ормузский пролив + Иран в заголовке -> IR.
G3. Прилагательное страны при субъекте события («лидера тайской оппозиции») при неустановленном
    месте (precision none) важнее страны организации-источника (университет Торонто -> CA).
G4. Субъект заголовка: «Иран отверг…» - страна-подлежащее в начале заголовка важнее страны
    в родительном падеже («предложение США»), если место действия не установлено или взято по локативу.
Только видимые карточки, не предупреждения (у Росгидромета своя география).
"""
import json, re, sys, glob

ATK = re.compile(r'(?:атак\w*|удар\w*|обстрел\w*|налёт\w*|налет\w*|сбит\w*|поражен\w*|попал\w* под)', re.I)
BY_RU = re.compile(r'ВС РФ|российск\w+ (?:дрон|беспилотник|БПЛА|ракет|войск|арм|авиац|удар|атак|шахед)|арми\w+ России|Росси\w+ (?:атаковал|нанесл|ударил)', re.I)
BY_UA = re.compile(r'ВСУ|украинск\w+ (?:дрон|беспилотник|БПЛА|ракет|войск|арм|удар|атак)|Украин\w+ (?:атаковал|нанесл|ударил)', re.I)
UA_PLACE = re.compile(r'Киев(?!ск\w+\s+(?:Русь|патриархат))|Київ|Днепр|Днипр|Одесс|Харьков|Запорож|Херсон|Николаев|Сумск|Сумы|Чернигов|Полтав|Кривой Рог|Кривом Роге|Житомир|Львов|Ровно|Луцк|Винниц|Черкас|Кременчуг|Измаил|Тернопол|Изюм', re.I)
RU_PLACE = re.compile(r'Москв|Подмосков|Самар|Сызран|Ростов|Таганрог|Новошахтинск|Шахт[ыа]\b|Азов\b|Новочеркасск|Краснодар|Кубан|Перм|Татарстан|Башкир|Брянск|Курск|Белгород|Воронеж|Саратов|Волгоград|Рязан|Смоленск|Ленинград|Петербург|Новороссийск|Туапсе|Севастопол|Удмурт|Ярослав|Великом? Новгород|Усть-Луг|Калининград', re.I)
PLACE = [(re.compile(r'Тигра[йея]|Тигре\b', re.I), 'ET'), (re.compile(r'Ормузск', re.I), None)]
ADJ = [(r'тайск', 'TH'), (r'эфиопск', 'ET'), (r'иранск', 'IR'), (r'израильск', 'IL'), (r'турецк', 'TR'),
       (r'грузинск', 'GE'), (r'армянск', 'AM'), (r'азербайджанск', 'AZ'), (r'казахстанск', 'KZ'), (r'сербск', 'RS'),
       (r'польск', 'PL'), (r'греческ', 'GR'), (r'венесуэльск', 'VE'), (r'колумбийск', 'CO'), (r'пакистанск', 'PK'),
       (r'индийск', 'IN'), (r'китайск', 'CN'), (r'японск', 'JP'), (r'корейск', 'KR'), (r'филиппинск', 'PH')]
SUBJ_ADJ = re.compile(r'(лидер\w*|президент\w*|премьер\w*|оппозици\w*|правительств\w*|арми[ия]\w*|парламент\w*|министр\w*|журналист\w*|активист\w*)\s+(\w+ск\w+)', re.I)
SUBJ_N = [(r'Иран', 'IR'), (r'Израиль', 'IL'), (r'Турция', 'TR'), (r'Китай', 'CN'), (r'Индия', 'IN'), (r'Пакистан', 'PK'),
          (r'Венесуэла', 'VE'), (r'КНДР', 'KP'), (r'Сирия', 'SY'), (r'Йемен', 'YE'), (r'Ливан', 'LB')]
SUBJ_START = re.compile(r'^(' + '|'.join(x for x, _ in SUBJ_N) + r')\s+(?:отверг|заявил|объявил|ввел|ввёл|начал|нанес|атаковал|потребовал|пригрозил|отказал|согласил|предупредил|запустил)', re.I)


def want(e):
    t = e.get('title') or ''; sm = (e.get('summary') or '')[:300]; tx = t + ' ' + sm
    cc = e.get('country_code') or ''
    gd = e.get('geo_decision') or {}
    weak = (gd.get('precision') in (None, 'none') or (e.get('geo') or {}).get('source') in ('локатив', 'упомянута в заголовке')
            or 'FEED_FIX_2511_A' in str((e.get('geo') or {}).get('source')))
    # G1
    if ATK.search(tx):
        ua, ru = bool(UA_PLACE.search(t)), bool(RU_PLACE.search(t))
        if ua and ru:
            if 'FEED_FIX_2511_A' in str((e.get('geo') or {}).get('source')) and gd.get('primary') and gd.get('primary') != cc:
                return gd['primary'], 'G1: в заголовке места обеих стран - вернуть решение resolve_geo (%s)' % gd['primary']
            return None
        if BY_RU.search(tx) and BY_UA.search(tx):
            return None   # оба актора упомянуты - не решаем автоматически
        if BY_RU.search(tx) and ua and cc != 'UA':
            return 'UA', 'G1: удар ВС РФ, место в Украине'
        if BY_UA.search(tx) and ru and cc != 'RU':
            return 'RU', 'G1: удар ВСУ, место в России'
    # G2
    for rx, c2 in PLACE:
        if rx.search(t):
            if c2 is None:
                if re.match(r'Иран', t) and cc != 'IR':
                    return 'IR', 'G2: Ормузский пролив, Иран в заголовке'
                continue
            if cc != c2:
                return c2, 'G2: место события в заголовке'
    if not weak:
        return None
    # G4
    m = SUBJ_START.search(t)
    if m:
        c2 = dict((k.lower(), v) for k, v in SUBJ_N)[m.group(1).lower()]
        if c2 != cc:
            return c2, 'G4: страна-подлежащее в начале заголовка'
    # G3
    for m in SUBJ_ADJ.finditer(t):
        for rx, c2 in ADJ:
            if re.match(rx, m.group(2), re.I) and c2 != cc:
                return c2, 'G3: «%s %s» - субъект события' % (m.group(1), m.group(2))
    return None


def run(evs):
    out = []
    for e in evs:
        if not e.get('feed_visible') or e.get('alerts_only'):
            continue
        w = want(e)
        if w:
            out.append((e, w))
    return out


def fmt(e):
    return '%s %s | %s | %s' % (e.get('severity'), e.get('country_code') or '-', e.get('source'), (e.get('title') or '')[:95])


if __name__ == '__main__':
    r = run(json.load(open(sys.argv[1]))['events'])
    print('== срез аудита: %d исправлений' % len(r))
    for e, (c2, why) in r:
        print('  %s -> %s | %s\n      %s' % (e.get('country_code') or '-', c2, fmt(e), why))
    if len(sys.argv) > 2:
        seen, rows = set(), []
        files = sorted(glob.glob(sys.argv[2] + '/*.json'))
        for f in files:
            try:
                ev = json.load(open(f))['events']
            except Exception:
                continue
            for e, (c2, why) in run(ev):
                k = (e.get('title') or '')[:70]
                if k in seen:
                    continue
                seen.add(k); rows.append((e, c2, why))
        print('\n### РЕГРЕССИЯ: %d срезов с 05.12, уникальных исправлений: %d' % (len(files), len(rows)))
        for e, c2, why in rows:
            print('  %s -> %s | %s\n      %s' % (e.get('country_code') or '-', c2, fmt(e), why))
