"""DOMAIN_SHADOW 1212 (офлайн). Применяется к опубликованному домену (после ARBITER, W17_canary,
DOMAIN_RULES), то есть к тому, что видит читатель. Production не меняется.

K1 Киберинцидент в заголовке -> технологии, сильнее canon_type «Рынок труда» и W17_canary
   (кроме бизнеса компаний кибербезопасности: сделки, акции, выручка).
K2 Предохранитель D5_PRIVACY: при кибератаке/взломе D5 не переводит в социум.
K3 canon_type «Киберугроза» -> технологии (согласованность канона и домена).
K4 Промышленная авария: военный контекст (удар, атака, диверсия, беспилотник, ракета) -> геополитика;
   массовый вред людям (50+ пострадавших или эвакуация) -> социум; иначе технологии.
   Назначение предприятия («оборонный завод») само по себе геополитику не даёт.
K5 Коммунальная инфраструктура (канализация, водоканал, водо- и теплоснабжение, без воды/тепла)
   -> социум, если нет погодной причины (паводок, ливень, мороз, снегопад, шторм) - тогда климат остаётся.
"""
import json, re, sys, glob

CYB_T = re.compile(r'взлом|вскрыл|хакер|кибератак|кибершпион|утечк\w* (?:данн|персональн)|утекл|вымогател|ransomware|шпионск\w+ ПО|ddos|программ\w*-вымогател', re.I)
CYB_BIZ = re.compile(r'акци[ия]\b|акций|выручк|сделк|покупк|приобрет|поглощ|\bipo\b|инвестиц|рын\w* кибербезопасност|привлек\w* \$', re.I)
MIL = re.compile(r'удар\w*|атак\w*|диверси\w*|беспилот\w*|\bбпла\b|дрон\w*|ракет\w*|обстрел\w*|теракт\w*', re.I)
MASS = re.compile(r'(\d[\d\s]{1,})\s*(?:человек\w*\s+)?(?:пострадал|ранен|погиб|госпитализ|получили медицин)|эвакуир\w*|эвакуац\w*', re.I)
UTIL = re.compile(r'канализац|водоканал|водоснабжен|теплоснабжен|без воды|без тепла|без горячей воды|прорыв\w* (?:труб|теплотрасс|водовод)|коммунальн\w+ авари|теплотрасс', re.I)
# Государство как субъект (санкции, разведка, правительство купило ПО слежки) - политическое событие, K1 не трогает.
STATE = re.compile(r'санкци|правительств|разведк|спецслужб|министерств|парламент|расследован', re.I)
WEATHER = re.compile(r'паводк|наводнен|ливн|ливен|мороз|снегопад|шторм|ураган|циклон|оттепел|ледян\w+ дожд', re.I)


def mass(tx):
    for m in MASS.finditer(tx):
        if m.group(1):
            try:
                if int(re.sub(r'\s', '', m.group(1))) >= 50:
                    return True
            except Exception:
                pass
        else:
            return True
    return False


def want(e):
    t = e.get('title') or ''; tx = t + ' ' + (e.get('summary') or '')[:400]
    d = e.get('domain'); ct = e.get('canon_type') or ''
    trace = (e.get('domain_decision') or {}).get('trace') or []
    d5 = any(x.get('rule') == 'D5_PRIVACY' for x in trace)
    if ct == 'Промышленная авария' and not re.search(r'ядерн|радиац|АЭС', tx):
        if MIL.search(t):
            w = ('geopolitics', 'K4: промышленная авария с военным контекстом')
        elif mass(tx):
            w = ('social', 'K4: промышленная авария с массовым вредом людям')
        else:
            w = ('technology', 'K4: промышленная авария без военного контекста и массового вреда')
        return w if w[0] != d else None
    if CYB_T.search(t) and not CYB_BIZ.search(t) and not STATE.search(t):
        if d != 'technology':
            return ('technology', 'K2: D5_PRIVACY не применяется к кибератаке' if d5 else 'K1: киберинцидент в заголовке')
        return None
    if ct == 'Киберугроза' and d != 'technology' and not CYB_BIZ.search(t):
        return ('technology', 'K3: canon_type «Киберугроза»')
    if d == 'climate' and UTIL.search(t) and not WEATHER.search(tx):
        return ('social', 'K5: коммунальная авария без погодной причины')
    return None


def run(evs):
    return [(e, w) for e in evs if e.get('feed_visible') and not e.get('alerts_only') for w in [want(e)] if w]


def fmt(e):
    return '%s %s->? | %s | %s' % (e.get('severity'), e.get('domain'), e.get('source'), (e.get('title') or '')[:90])


if __name__ == '__main__':
    r = run(json.load(open(sys.argv[1]))['events'])
    print('== срез аудита: %d' % len(r))
    for e, (d2, why) in r:
        print('  %s -> %s | %s\n      %s' % (e.get('domain'), d2, fmt(e), why))
    if len(sys.argv) > 2:
        seen, rows = set(), []
        files = sorted(glob.glob(sys.argv[2] + '/*.json'))
        for f in files:
            for e, w in run(json.load(open(f))['events']):
                k = (e.get('title') or '')[:70]
                if k not in seen:
                    seen.add(k); rows.append((e, w))
        import collections
        print('\n### РЕГРЕССИЯ: %d срезов, уникальных замен: %d, по правилам: %s' % (
            len(files), len(rows), dict(collections.Counter(w[1][:2] for _, w in rows))))
        for e, (d2, why) in rows:
            print('  %s -> %s | %s\n      %s' % (e.get('domain'), d2, fmt(e), why))
