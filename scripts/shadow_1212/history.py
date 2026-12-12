"""SHADOW_1212_HISTORY (12.12.2026, Мия FEED_AUDIT_1212_DAY): динамика shadow-пакетов между прогонами.

Только отчёт, лента не меняется. Для каждого пакета карточки делятся на состояния:
- «новое» - карточки не было в прошлом прогоне (новое срабатывание);
- «повтор» - та же карточка с тем же результатом (повторное срабатывание уже найденного);
- «изменилось» - та же карточка, другой результат (изменились входящие данные);
- «ушло» - была в прошлом прогоне, сейчас нет.
То же сравнение - с базой прогона 13:00 UTC 12.12 (scripts/shadow_1212/baseline_1300.json).
История счётчиков - последние 72 прогона (сутки)."""
import json, hashlib, os

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP = 72

def _key(c):
    if not isinstance(c, dict):
        return None
    if c.get('id'):
        return c['id']
    u = c.get('обновление')
    if isinstance(u, dict) and u.get('id'):
        return 'upd:' + u['id']
    return None

def _cards(v):
    if not isinstance(v, dict):
        return []
    for k in ('карточки', 'обновления'):
        if isinstance(v.get(k), list):
            return v[k]
    return []

def signatures(packages):
    out = {}
    for pid, v in (packages or {}).items():
        s = {}
        for c in _cards(v):
            k = _key(c)
            if not k:
                continue
            body = {kk: vv for kk, vv in c.items() if kk not in ('видима', 'title')}
            s[k] = hashlib.md5(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]
        out[pid] = s
    return out

def _compare(cur, prev):
    res = {}
    for pid in sorted(set(cur) | set(prev)):
        c, p = cur.get(pid, {}), prev.get(pid)
        if p is None:
            res[pid] = {'новый пакет': True, 'новое': len(c)}
            continue
        res[pid] = {'новое': sorted(k for k in c if k not in p),
                    'повтор': sum(1 for k in c if k in p and p[k] == c[k]),
                    'изменилось': sorted(k for k in c if k in p and p[k] != c[k]),
                    'ушло': sorted(k for k in p if k not in c)}
    return res

def _counts(packages):
    out = {}
    for pid, v in (packages or {}).items():
        if isinstance(v, dict):
            out[pid] = 'ошибка' if 'ошибка' in v else {k: x for k, x in v.items() if isinstance(x, (int, float)) and not isinstance(x, bool)}
    return out

def build(out, prev_path):
    cur = signatures(out.get('пакеты'))
    prev, hist = {}, []
    try:
        old = json.load(open(prev_path, encoding='utf-8'))
        prev = (old.get('история') or {}).get('подписи') or signatures(old.get('пакеты'))
        hist = (old.get('история') or {}).get('прогоны') or []
        prev_at = old.get('срез')
    except Exception:
        prev_at = None
    try:
        base = json.load(open(os.path.join(HERE, 'baseline_1300.json'), encoding='utf-8'))
    except Exception:
        base = None
    hist = (hist + [{'дата': out.get('дата'), 'срез': out.get('срез'), 'счётчики': _counts(out.get('пакеты'))}])[-KEEP:]
    h = {'о чём': 'Динамика: новое / повтор / изменилось (новые входящие данные) / ушло.',
         'прошлый_срез': prev_at, 'к_прошлому_прогону': _compare(cur, prev) if prev else None,
         'к_базе_13_00': _compare(cur, base['подписи']) if base else None,
         'база_срез': base.get('срез') if base else None,
         'подписи': cur, 'прогоны': hist}
    return h
