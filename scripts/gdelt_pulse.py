#!/usr/bin/env python3
"""GDELT_PULSE_0612 (06.12.2026, решение Мии «Да давай попробуем») - медиафон процессов, shadow.

ЗАЧЕМ. GDELT как фоновый индикатор для процессов, а не источник событий: всплеск числа
событий конфликта / протеста по стране относительно её 30-дневной нормы и сдвиг тона.
DOC API GDELT недоступен ни с GitHub, ни из Cloudflare (429, проверка GDELT_PROBE_0612),
поэтому читаются 15-минутные файлы Events 2.0 (data.gdeltproject.org, без лимита API).

ЧТО ДЕЛАЕТ. Скачивает новые файлы export (вперёд) и понемногу историю (назад, для нормы),
агрегирует по стране места события (FIPS -> ISO2) и часу добавления: всего, материальный
конфликт (QuadClass 4), корневые коды CAMEO 14 протест, 17 принуждение, 18 нападение,
19 бои, 20 массовое насилие, сумма тона, сумма Гольдштейна. Пишет только в приватный
каталог docs/signals/_gdelt/ (входит в DIRS private_write.sh - в публичный не попадает):
  state.json - часовые корзины (48 ч) и дневные (35 дн.), список обработанных файлов;
  pulse.json - по странам: последние 24 ч против нормы (z), сдвиг тона; привязка к процессам.

НЕ ДЕЛАЕТ. Не меняет ленту, события, signals.json, уровни процессов, индексы.
Сбой шага не останавливает прогон (continue-on-error). Бюджет времени - 75 с.
ОТКАТ: GDELT_PULSE = False или убрать шаг из update-v2.yml.
"""
import csv, io, json, math, os, sys, time, zipfile, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

GDELT_PULSE = True
HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, '..', 'docs')
OUT_DIR = os.path.join(DOCS, 'signals', '_gdelt')
STATE = os.path.join(OUT_DIR, 'state.json')
PULSE = os.path.join(OUT_DIR, 'pulse.json')
SIGNALS = os.path.join(DOCS, 'signals.json')
BASE = 'http://data.gdeltproject.org/gdeltv2/'
UA = {'User-Agent': 'AtlasSignals-gdelt-pulse/1.0 (+https://a-atlas.com)'}
BUDGET_S = 75
FWD_MAX = 12          # новых файлов за прогон (3 ч догона)
BACK_MAX = 40         # исторических файлов за прогон (10 ч истории; 30 дней - примерно за 2 суток)
BASE_DAYS = 30        # окно нормы
KEEP_DAYS = 35
KEEP_HOURS = 26
MIN_BASE_DAYS = 7     # меньше - pulse помечается warmup
# Индексы метрик в корзине
M = ['all', 'conflict', 'r14', 'r17', 'r18', 'r19', 'r20', 'tone_sum', 'gold_sum']
ROOT_IDX = {'14': 2, '17': 3, '18': 4, '19': 5, '20': 6}

# FIPS 10-4 (ActionGeo_CountryCode в GDELT) -> ISO 3166-1 alpha-2. Неизвестные коды
# считаются в unmapped и выводятся в отчёт для сверки.
FIPS = {
 'AF':'AF','AL':'AL','AG':'DZ','AQ':'AS','AN':'AD','AO':'AO','AV':'AI','AY':'AQ','AC':'AG','AR':'AR','AM':'AM','AA':'AW',
 'AS':'AU','AU':'AT','AJ':'AZ','BF':'BS','BA':'BH','BG':'BD','BB':'BB','BO':'BY','BE':'BE','BH':'BZ','BN':'BJ','BD':'BM',
 'BT':'BT','BL':'BO','BK':'BA','BC':'BW','BR':'BR','VI':'VG','BX':'BN','BU':'BG','UV':'BF','BM':'MM','BY':'BI','CB':'KH',
 'CM':'CM','CA':'CA','CV':'CV','CJ':'KY','CT':'CF','CD':'TD','CI':'CL','CH':'CN','CO':'CO','CN':'KM','CF':'CG','CG':'CD',
 'CW':'CK','CS':'CR','IV':'CI','HR':'HR','CU':'CU','UC':'CW','CY':'CY','EZ':'CZ','DA':'DK','DJ':'DJ','DO':'DM','DR':'DO',
 'EC':'EC','EG':'EG','ES':'SV','EK':'GQ','ER':'ER','EN':'EE','WZ':'SZ','ET':'ET','FK':'FK','FO':'FO','FJ':'FJ','FI':'FI',
 'FR':'FR','FG':'GF','FP':'PF','GB':'GA','GA':'GM','GZ':'PS','GG':'GE','GM':'DE','GH':'GH','GI':'GI','GR':'GR','GL':'GL',
 'GJ':'GD','GP':'GP','GQ':'GU','GT':'GT','GK':'GG','GV':'GN','PU':'GW','GY':'GY','HA':'HT','HO':'HN','HK':'HK','HU':'HU',
 'IC':'IS','IN':'IN','ID':'ID','IR':'IR','IZ':'IQ','EI':'IE','IM':'IM','IS':'IL','IT':'IT','JM':'JM','JA':'JP','JE':'JE',
 'JO':'JO','KZ':'KZ','KE':'KE','KR':'KI','KN':'KP','KS':'KR','KV':'XK','KU':'KW','KG':'KG','LA':'LA','LG':'LV','LE':'LB',
 'LT':'LS','LI':'LR','LY':'LY','LS':'LI','LH':'LT','LU':'LU','MC':'MO','MA':'MG','MI':'MW','MY':'MY','MV':'MV','ML':'ML',
 'MT':'MT','RM':'MH','MB':'MQ','MR':'MR','MP':'MU','MF':'YT','MX':'MX','FM':'FM','MD':'MD','MN':'MC','MG':'MN','MJ':'ME',
 'MH':'MS','MO':'MA','MZ':'MZ','WA':'NA','NR':'NR','NP':'NP','NL':'NL','NC':'NC','NZ':'NZ','NU':'NI','NG':'NE','NI':'NG',
 'NE':'NU','MK':'MK','NO':'NO','MU':'OM','PK':'PK','PS':'PW','PM':'PA','PP':'PG','PA':'PY','PE':'PE','RP':'PH','PL':'PL',
 'PO':'PT','RQ':'PR','QA':'QA','RE':'RE','RO':'RO','RS':'RU','RW':'RW','SC':'KN','ST':'LC','VC':'VC','WS':'WS','SM':'SM',
 'TP':'ST','SA':'SA','SG':'SN','RI':'RS','RB':'RS','YI':'RS','SE':'SC','SL':'SL','SN':'SG','LO':'SK','SI':'SI','BP':'SB',
 'SO':'SO','SF':'ZA','OD':'SS','SP':'ES','CE':'LK','SU':'SD','NS':'SR','SW':'SE','SZ':'CH','SY':'SY','TW':'TW','TI':'TJ',
 'TZ':'TZ','TH':'TH','TT':'TL','TO':'TG','TN':'TO','TD':'TT','TS':'TN','TU':'TR','TX':'TM','TV':'TV','UG':'UG','UP':'UA',
 'AE':'AE','UK':'GB','US':'US','UY':'UY','UZ':'UZ','NH':'VU','VT':'VA','VE':'VE','VM':'VN','VQ':'VI','WE':'PS','WI':'EH',
 'YM':'YE','ZA':'ZM','ZI':'ZW',
}
# Какие ряды смотреть для типа процесса. Остальные типы (климат, рынки и т.п.) - вне охвата GDELT.
PTYPE = {
    'Военные удары': ['r18', 'r19', 'r20'],
    'Геополитический процесс': ['conflict', 'r14', 'r17'],
    'Социальный процесс': ['r14'],
    'Протесты': ['r14'],
    'Протестная активность': ['r14'],
    'Санкционное давление': ['r17'],
    'Террористическая угроза': ['r18', 'r20'],
}


def _get(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _stamp_files(stamp):
    return BASE + stamp + '.export.CSV.zip'


def _stamps_between(a, b):
    """15-минутные отметки (YYYYMMDDHHMMSS) от a (не включая) до b (включая)."""
    out, t = [], a + timedelta(minutes=15)
    while t <= b:
        out.append(t.strftime('%Y%m%d%H%M%S')); t += timedelta(minutes=15)
    return out


def _parse(stamp):
    return datetime.strptime(stamp, '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)


def _ingest(raw, st, stat):
    z = zipfile.ZipFile(io.BytesIO(raw))
    name = z.namelist()[0]
    rows = 0
    for row in csv.reader(io.TextIOWrapper(z.open(name), encoding='utf-8', errors='replace'), delimiter='\t'):
        if len(row) < 61:
            continue
        fips = row[53]
        if not fips:
            continue
        cc = FIPS.get(fips)
        if not cc:
            stat['unmapped'][fips] = stat['unmapped'].get(fips, 0) + 1
            continue
        added = row[59]   # DATEADDED YYYYMMDDHHMMSS
        if len(added) < 10:
            continue
        hk, dk = added[:10], added[:8]
        try:
            tone = float(row[34] or 0); gold = float(row[30] or 0)
        except ValueError:
            tone = gold = 0.0
        vec = [1, 1 if row[29] == '4' else 0, 0, 0, 0, 0, 0, tone, gold]
        ri = ROOT_IDX.get(row[28])
        if ri:
            vec[ri] = 1
        for bucket, key in ((st['hours'], hk), (st['days'], dk)):
            b = bucket.setdefault(key, {})
            cur = b.get(cc)
            if cur is None:
                b[cc] = [round(v, 3) if isinstance(v, float) else v for v in vec]
            else:
                for i, v in enumerate(vec):
                    cur[i] = round(cur[i] + v, 3) if isinstance(v, float) else cur[i] + v
        rows += 1
    return rows


def _prune(st, now):
    hcut = (now - timedelta(hours=KEEP_HOURS)).strftime('%Y%m%d%H')
    dcut = (now - timedelta(days=KEEP_DAYS)).strftime('%Y%m%d')
    st['hours'] = {k: v for k, v in st['hours'].items() if k >= hcut}
    st['days'] = {k: v for k, v in st['days'].items() if k >= dcut}
    fcut = (now - timedelta(days=KEEP_DAYS)).strftime('%Y%m%d%H%M%S')
    st['done'] = sorted(x for x in set(st['done']) if x >= fcut)


def _pulse(st, now):
    last24 = {}
    hcut = (now - timedelta(hours=24)).strftime('%Y%m%d%H')
    for hk, b in st['hours'].items():
        if hk < hcut:
            continue
        for cc, v in b.items():
            cur = last24.setdefault(cc, [0] * len(M))
            for i, x in enumerate(v):
                cur[i] += x
    today = now.strftime('%Y%m%d')
    bdays = sorted(k for k in st['days'] if k < (now - timedelta(days=1)).strftime('%Y%m%d'))[-BASE_DAYS:]
    # Полнота дня: сколько 15-минутных файлов обработано (из 96); неполные дни нормой не считаются.
    cover = {}
    for s in st['done']:
        cover[s[:8]] = cover.get(s[:8], 0) + 1
    bdays = [d for d in bdays if cover.get(d, 0) >= 88]
    out = {}
    for cc, v in last24.items():
        rec = {'last24': {M[i]: (round(v[i], 1) if i >= 7 else v[i]) for i in range(7)}}
        rec['tone24'] = round(v[7] / v[0], 2) if v[0] else None
        base = [st['days'][d].get(cc, [0] * len(M)) for d in bdays]
        rec['base_days'] = len(base)
        if len(base) >= MIN_BASE_DAYS:
            z = {}
            for i in range(7):
                xs = [b[i] for b in base]
                mu = sum(xs) / len(xs)
                sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs))
                z[M[i]] = round((v[i] - mu) / max(sd, math.sqrt(mu) if mu > 0 else 1.0, 1.0), 2)
                rec.setdefault('base_mean', {})[M[i]] = round(mu, 1)
            rec['z'] = z
            tn = sum(b[7] for b in base); tc = sum(b[0] for b in base)
            rec['tone_base'] = round(tn / tc, 2) if tc else None
            if rec['tone24'] is not None and rec['tone_base'] is not None:
                rec['tone_shift'] = round(rec['tone24'] - rec['tone_base'], 2)
        else:
            rec['warmup'] = True
        out[cc] = rec
    return out, bdays, today


def _join_processes(countries):
    try:
        sig = json.load(open(SIGNALS, encoding='utf-8')).get('signals', [])
    except Exception:
        return [], 'signals.json не прочитан'
    rows = []
    for s in sig:
        if s.get('status') in ('resolved', 'archived', 'closed', 'dormant'):
            continue
        keys = PTYPE.get(s.get('process_type') or '')
        if not keys:
            continue
        ccs = [c for c in (s.get('countries') or []) if isinstance(c, str)][:4]
        best = None
        for cc in ccs:
            p = countries.get(cc)
            if not p or 'z' not in p:
                continue
            for k in keys:
                zz = p['z'].get(k)
                if zz is None:
                    continue
                if best is None or zz > best['z']:
                    best = {'country': cc, 'series': k, 'z': zz, 'last24': p['last24'].get(k), 'base_mean': p['base_mean'].get(k),
                            'tone_shift': p.get('tone_shift')}
        rows.append({'signal_id': s.get('signal_id'), 'title': s.get('title'), 'process_type': s.get('process_type'),
                     'severity': s.get('severity'), 'phase': s.get('phase'), 'trend': s.get('trend'),
                     'media_pulse': best, 'media_pulse_level': (None if best is None else
                         ('всплеск' if best['z'] >= 3 else 'выше нормы' if best['z'] >= 1.5 else 'ниже нормы' if best['z'] <= -1.5 else 'норма'))})
    return rows, None


def main():
    if not GDELT_PULSE:
        print('GDELT_PULSE выключен'); return 0
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    try:
        st = json.load(open(STATE, encoding='utf-8'))
    except Exception:
        st = {}
    st.setdefault('hours', {}); st.setdefault('days', {}); st.setdefault('done', [])
    stat = {'fwd': 0, 'back': 0, 'rows': 0, 'missing': 0, 'errors': 0, 'unmapped': {}}
    try:
        lu = _get(BASE + 'lastupdate.txt', 15).decode('utf-8', 'replace').split()
        latest = [x for x in lu if x.endswith('.export.CSV.zip')][0].rsplit('/', 1)[1][:14]
    except Exception as e:
        print('GDELT pulse: lastupdate недоступен:', str(e)[:120]); return 0
    now = _parse(latest)
    done = set(st['done'])
    # вперёд: от последнего обработанного (или 3 ч назад) до latest
    start = max([_parse(x) for x in done] or [now - timedelta(hours=3)])
    start = max(start, now - timedelta(hours=3, minutes=15))
    fwd = [s for s in _stamps_between(start, now) if s not in done][-FWD_MAX:]
    # назад: недостающие файлы окна нормы, от новых к старым
    back = []
    t = now - timedelta(minutes=15)
    floor = now - timedelta(days=BASE_DAYS + 1)
    while t > floor and len(back) < BACK_MAX:
        s = t.strftime('%Y%m%d%H%M%S')
        if s not in done and s not in fwd:
            back.append(s)
        t -= timedelta(minutes=15)
    for kind, lst in (('fwd', fwd), ('back', back)):
        for s in lst:
            if time.time() - t0 > BUDGET_S:
                break
            try:
                raw = _get(_stamp_files(s))
                stat['rows'] += _ingest(raw, st, stat); stat[kind] += 1
                st['done'].append(s)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    stat['missing'] += 1; st['done'].append(s)   # GDELT иногда пропускает интервал
                else:
                    stat['errors'] += 1
            except Exception:
                stat['errors'] += 1
    _prune(st, now)
    countries, bdays, today = _pulse(st, now)
    procs, perr = _join_processes(countries)
    cover = {}
    for s in st['done']:
        cover[s[:8]] = cover.get(s[:8], 0) + 1
    json.dump(st, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    top = sorted(((cc, p['z']['conflict'], p['last24']['conflict']) for cc, p in countries.items() if 'z' in p and p['last24']['conflict'] >= 20),
                 key=lambda x: -x[1])[:15]
    pulse = {
        'rule': 'GDELT_PULSE_0612', 'mode': 'shadow', 'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'gdelt_latest': latest, 'base_days_complete': len(bdays), 'warmup': len(bdays) < MIN_BASE_DAYS,
        'days_coverage_files': dict(sorted(cover.items())[-KEEP_DAYS:]),
        'run': {k: v for k, v in stat.items() if k != 'unmapped'}, 'unmapped_fips': dict(sorted(stat['unmapped'].items(), key=lambda x: -x[1])[:20]),
        'note': 'Медиафон: число событий GDELT по стране места события за 24 ч против нормы за 30 дней (z). Только наблюдение, на ленту и уровни процессов не влияет.',
        'top_conflict_z': [{'country': c, 'z': z, 'last24': n} for c, z, n in top],
        'processes': procs, 'processes_error': perr, 'countries': countries,
    }
    json.dump(pulse, open(PULSE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('GDELT pulse: latest=%s fwd=%d back=%d rows=%d missing=%d errors=%d base_days=%d countries=%d processes=%d %.0fs unmapped=%s' % (
        latest, stat['fwd'], stat['back'], stat['rows'], stat['missing'], stat['errors'], len(bdays), len(countries), len(procs), time.time() - t0,
        list(pulse['unmapped_fips'].items())[:8]))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:
        print('GDELT pulse: сбой', type(e).__name__, str(e)[:160]); sys.exit(0)
