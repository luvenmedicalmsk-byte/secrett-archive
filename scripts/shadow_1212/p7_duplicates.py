"""DUPLICATE_SHADOW 1212 (офлайн, events.json не меняется).

Две ветки, как требует решение FEED_AUDIT_1212_MORNING:
  A. Физические события (удары, взрывы): одно место, один интервал, один тип,
     совместимые числа. P7: числа в пределах ±10% ИЛИ монотонное обновление
     (более поздняя карточка не меньше ранней). Совпадение чисел - не достаточно.
     Запрет: одна карточка про несколько атак, другая про одну -> только флаг.
  B. Киберинциденты: одна жертва (организация или система), интервал ±2 дня,
     тип «взлом/утечка/атака». Отдельно от A.
  C. Обзорные карточки (дайджест нескольких мест) не склеиваются, а помечаются.
"""
import json, re, sys, glob, os
from datetime import date

KIN = re.compile(r'удар|атак|обстрел|взрыв|ракет|беспилот|бпла|дрон|теракт|авиаудар', re.I)
CYB = re.compile(r'взлом|вскрыл|утекл|атаковал\w*\s+систем|хакер|утечк|кибератак|вымогател|похитил\w* данн|выкуп|общедоступн', re.I)
VENDOR = {'cvss', 'cve', 'microsoft', 'exchange', 'windows', 'chrome', 'iis', 'asp', 'net', 'teamviewer', 'cisco',
          'fortinet', 'fortimanager', 'sharepoint', 'netscaler', 'vite', 'havoc', 'apple', 'google', 'android', 'linux'}
MULTI = re.compile(r'\bдвух\b|\bдвумя\b|\bтрёх\b|\bтрех\b|двух\s+(?:российских\s+)?(?:атак|удар)|в\s+результате\s+двух', re.I)
DIGEST = re.compile(r'^мониторинг\s|обзор|дайджест|главное за|итоги дня|хроника', re.I)
NUM_KILL = re.compile(r'(\d[\d\s]*)\s*(?:человек\w*\s+)?(?:погиб|убит|жертв)', re.I)
NUM_HURT = re.compile(r'(\d[\d\s]*)\s*(?:человек\w*\s+)?(?:пострадал|ранен|госпитализ|получили медицин)', re.I)
WORDNUM = {'один': 1, 'два': 2, 'две': 2, 'три': 3, 'четыре': 4, 'пять': 5, 'шесть': 6, 'семь': 7,
           'восемь': 8, 'девять': 9, 'десять': 10}

# Места и объекты: нормализованные корни (транслитерация «Прва/Первая искра»).
PLACES = [('запорож', 'Запорожье'), ('таганрог', 'Таганрог'), ('барич', 'Барич'),
          ('искр', 'Прва искра'), ('белград', 'Белград'), ('киев', 'Киев'), ('газ', None)]
# Жертвы киберинцидентов: латинские имена организаций + устойчивые описания систем.
CYB_VICTIM_PHR = [(r'пособи\w*\s+по\s+безработиц|систем\w*\s+безработиц', 'системы пособий США'),
                  (r'паспортн\w+\s+данн\w+.*(?:альтман|гейтс)|миграционн\w+\s+систем', 'паспорта публичных лиц')]


def nums(t, rx):
    out = []
    for m in rx.finditer(t or ''):
        try:
            out.append(int(re.sub(r'\s', '', m.group(1))))
        except Exception:
            pass
    return out


BOUND = re.compile(r'(более|свыше|больше|не менее|как минимум|по меньшей мере|около|до|почти)\s+(\d[\d\s]*)\s*(?:человек\w*\s+)?(погиб|убит|жертв|пострадал|ранен|госпитализ|получили медицин)', re.I)


def ranges(t):
    """Интервалы чисел по видам: 'более 200' -> [200, inf), 'около 300' -> [270, 330], 'до 700' -> (0, 700]."""
    r = {'k': [], 'h': []}
    used = set()
    for m in BOUND.finditer(t or ''):
        n = int(re.sub(r'\s', '', m.group(2))); w = m.group(1).lower(); kind = 'k' if re.match(r'погиб|убит|жертв', m.group(3), re.I) else 'h'
        lo, hi = ((n, 10**9) if w in ('более', 'свыше', 'больше', 'не менее', 'как минимум', 'по меньшей мере')
                  else (n * 0.9, n * 1.1) if w in ('около', 'почти') else (0, n))
        r[kind].append((lo, hi)); used.add(m.start(2))
    for m in re.finditer(r'ранил\w*\s+(?:около\s+|более\s+)?(\d[\d\s]*)\s*человек', t or '', re.I):   # DAY_1212: действительный залог
        nn = int(re.sub(r'\s', '', m.group(1))); r['h'].append((nn * 0.9, nn * 1.1))
    if re.search(r'убил\w*\s+(?:как минимум\s+)?(?:одного\s+)?пожарн|унесл\w*\s+жизнь', t or '', re.I):
        r['k'].append((1, 1))
    for rx, kind in ((NUM_KILL, 'k'), (NUM_HURT, 'h')):
        for m in rx.finditer(t or ''):
            if m.start(1) in used:
                continue
            try:
                n = int(re.sub(r'\s', '', m.group(1)))
            except Exception:
                continue
            r[kind].append((n * 0.9, n * 1.1))
    return r


def place_keys(t):
    tl = (t or '').lower()
    ks = set()
    if re.search(r'сербск\w*\s+завод\w*\s+(?:по\s+производству\s+)?взрывчат', tl):
        ks.add('Прва искра')   # DAY_1212: третий вариант названия объекта
    for root, name in PLACES:
        if name and root in tl:
            obl = re.search(root + r'\w*\s+област', tl)
            ks.add(('Прва искра' if name in ('Барич', 'Прва искра') else name) + (' (область)' if obl else ''))
    return ks


def cyber_victims(t):
    vs = set()
    for m in re.finditer(r'\b([A-Z][A-Za-zé\-]{3,}(?:\s+[A-Z][A-Za-z]+)?)\b', t or ''):
        w = m.group(1)
        if w.lower() not in ('reuters', 'the', 'washington', 'post', 'srbija', 'danas') and w.lower().split()[0] not in VENDOR:
            vs.add(w.replace('é', 'e').lower())
    tl = (t or '').lower()
    for rx, name in CYB_VICTIM_PHR:
        if re.search(rx, tl, re.S):
            vs.add(name)
    return vs


def dd(e):
    try:
        return date.fromisoformat(str(e.get('date') or e.get('first_seen'))[:10])
    except Exception:
        return None


def compatible(a, b):
    """P7: числа ±10% (с учётом «более/около/до») или монотонное обновление по дате/first_seen.
    Обязательно: хотя бы у одной из карточек есть числа и у другой они не противоречат."""
    ra, rb = ranges(a['_t']), ranges(b['_t'])
    if not (ra['k'] or ra['h']) or not (rb['k'] or rb['h']):
        return False, 'нет чисел у одной из карточек - идентичность не подтверждена'
    def inter(x, y):
        if not x or not y:
            return True
        return any(max(p[0], q[0]) <= min(p[1], q[1]) for p in x for q in y)
    if inter(ra['k'], rb['k']) and inter(ra['h'], rb['h']):
        return True, 'числа совместимы (±10% и границы «более/около/до»)'
    # DAY_1212: порог ±10% не ослабляется. Рост чисел у поздней карточки - только флаг связи.
    mx = lambda r: max([x[1] for x in r['k'] + r['h']] or [0])
    early, late = sorted([a, b], key=lambda e: str(e.get('first_seen') or e.get('date')))
    re_, rl = ranges(early['_t']), ranges(late['_t'])
    if mx(rl) >= mx(re_):
        return False, 'числа несовместимы, у поздней карточки больше - возможное обновление статистики: флаг связи'
    return False, 'числа несовместимы: флаг связи'


def _compat_old(a, b):
    ka, kb = max(nums(a['_t'], NUM_KILL) or [0]), max(nums(b['_t'], NUM_KILL) or [0])
    ha, hb = max(nums(a['_t'], NUM_HURT) or [0]), max(nums(b['_t'], NUM_HURT) or [0])
    def ok(x, y):
        if not x or not y:
            return True
        if abs(x - y) <= 0.1 * max(x, y):
            return True
        return None   # не в допуске: решает монотонность
    r = [ok(ka, kb), ok(ha, hb)]
    if all(v is True for v in r):
        return True, 'числа в допуске ±10%'
    # монотонность: у более поздней карточки числа не меньше
    early, late = sorted([a, b], key=lambda e: (str(e.get('first_seen') or e.get('date'))))
    ke, kl = max(nums(early['_t'], NUM_KILL) or [0]), max(nums(late['_t'], NUM_KILL) or [0])
    he, hl = max(nums(early['_t'], NUM_HURT) or [0]), max(nums(late['_t'], NUM_HURT) or [0])
    if kl >= ke and hl >= he:
        return True, 'обновление статистики: поздняя карточка не меньше ранней'
    return False, 'числа несовместимы'


def run(events):
    vis = [e for e in events if e.get('feed_visible') and not e.get('alerts_only')]
    for e in vis:
        e['_t'] = (e.get('title') or '') + ' ' + (e.get('summary') or '')
    res = {'kinetic': [], 'kinetic_flag': [], 'cyber': [], 'digest': []}
    for e in vis:
        if DIGEST.search(e.get('title') or '') and len(place_keys(e['_t']) | set(re.findall(r'Черниг\w+|Харьк\w+|Одесс\w+', e['_t']))) >= 1:
            if KIN.search(e['_t']) and len(re.findall(r'[А-Я][а-я]+(?:ов|ог|ск|ев|ин)\w*', e['_t'])) >= 2:
                res['digest'].append(e)
    dig = {id(e) for e in res['digest']}
    for i, a in enumerate(vis):
        for b in vis[i + 1:]:
            da, db = dd(a), dd(b)
            if not da or not db:
                continue
            # A. физические
            if KIN.search(a['title']) and KIN.search(b['title']) and id(a) not in dig and id(b) not in dig:
                pa, pb = place_keys(a['title']), place_keys(b['title'])
                if pa and pa & pb and abs((da - db).days) <= 1:
                    ca, cb = a.get('country_code') or '', b.get('country_code') or ''
                    if ca and cb and ca != cb and not (pa & {'Запорожье', 'Таганрог'}):
                        continue   # разные страны при известных обеих - не склеиваем
                    ma, mb = bool(MULTI.search(a['_t'])), bool(MULTI.search(b['_t']))
                    if ma != mb:
                        res['kinetic_flag'].append((a, b, 'одна карточка о нескольких атаках, другая об одной - только флаг'))
                        continue
                    okc, why = compatible(a, b)
                    (res['kinetic'] if okc else res['kinetic_flag']).append((a, b, why))
                continue
            # B. кибер
            if CYB.search(a['title']) and CYB.search(b['title']) and abs((da - db).days) <= 2:
                va, vb = cyber_victims(a['title']), cyber_victims(b['title'])
                common = va & vb
                if common:
                    res['cyber'].append((a, b, 'одна жертва: ' + ', '.join(sorted(common))))
    # DAY_1212: склейка транзитивна. Если внутри группы есть несовместимая пара, вся группа - только флаг связи
    # («более 200» совместимо и с «около 300», и с «около 1000», но 300 и 1000 несовместимы).
    bad = {(id(a), id(b)) for a, b, w in res['kinetic_flag'] if 'несовместимы' in w}
    bad |= {(y, x) for x, y in bad}
    comp = {}
    def root(x):
        while comp.get(x, x) != x: x = comp[x]
        return x
    for a, b, w in res['kinetic']:
        comp[root(id(a))] = root(id(b))
    badroots = {root(x) for x, y in bad if root(x) == root(y)}
    keep = []
    for a, b, w in res['kinetic']:
        if root(id(a)) in badroots:
            res['kinetic_flag'].append((a, b, 'в группе есть несовместимые числа: флаг связи, без склейки'))
        else:
            keep.append((a, b, w))
    res['kinetic'] = keep
    return res


def fmt(e):
    return '%s %s %s | %s | %s' % (e.get('severity'), (e.get('domain') or '')[:4], e.get('country_code') or '-',
                                   e.get('source'), (e.get('title') or '')[:90])


if __name__ == '__main__':
    cur = json.load(open(sys.argv[1]))['events']
    r = run(cur)
    for k in ('kinetic', 'kinetic_flag', 'cyber'):
        print('==', k, len(r[k]))
        for a, b, why in r[k]:
            print('  A', fmt(a)); print('  B', fmt(b)); print('    ->', why)
    print('== digest', len(r['digest']))
    for e in r['digest']:
        print('  ', fmt(e))
    if len(sys.argv) > 2:
        tot = {'kinetic': 0, 'kinetic_flag': 0, 'cyber': 0, 'digest': 0}
        samples = []
        files = sorted(glob.glob(sys.argv[2] + '/*.json'))
        seen = set()
        for f in files:
            try:
                ev = json.load(open(f))['events']
            except Exception:
                continue
            rr = run(ev)
            for k in tot:
                for x in rr[k]:
                    key = (k, tuple(sorted([(y.get('title') or '')[:60] for y in (x[:2] if isinstance(x, tuple) else [x])])))
                    if key in seen:
                        continue
                    seen.add(key)
                    tot[k] += 1
                    samples.append((k, x))
        print('\n### РЕГРЕССИЯ: %d срезов с 05.12, уникальных пар/карточек:' % len(files), tot)
        for k, x in samples:
            if isinstance(x, tuple):
                print(' [%s] %s\n        %s\n        -> %s' % (k, fmt(x[0]), fmt(x[1]), x[2]))
            else:
                print(' [%s] %s' % (k, fmt(x)))
