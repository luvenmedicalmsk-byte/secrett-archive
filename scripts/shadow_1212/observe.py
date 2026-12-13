"""Общий учёт наблюдений Atlas за записями между прогонами (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2,
пп.5-6). Используется пакетами REAPPEARANCE_TRACKING_SHADOW и FRESHNESS_STALE_LABEL_SHADOW. Только отчёт.

Состояние хранится в отдельном файле docs/_feed_audit_observations_state.json (решение Мии 13.12, п.3):
версия схемы, срез, контрольная сумма записей; запись атомарная. Срез состояния обязан совпадать со срезом
отчёта _shadow_1212.json; при отсутствии, повреждении или расхождении состояние не используется, и пакеты
показывают «наблюдения недостаточно». Возраст события по-прежнему считается по дате события. По каждой записи (кроме предупреждений):
  fp - fingerprint карточки; d - дата события (поле date); sig - подпись содержания (заголовок + начало текста);
  fs - first_seen: первый прогон, в котором Atlas увидел запись (при первом запуске учёта - момент запуска,
       с пометкой boot: до него наблюдений нет); ls - last_seen; la - last_absent (последний прогон без записи);
  ch - когда Atlas последний раз увидел изменение содержания; rp - число возвращений после отсутствия.
Время - поле updated среза events.json (UTC), хранится числом ГГММДДЧЧММ, а не время источника: время обновления у источника в карточке
не хранится, поэтому утверждать «источник не обновлял» нельзя - только «Atlas не видел изменения»."""
import hashlib, json, os
from datetime import datetime, timezone, timedelta

KEEP_DAYS = 3      # запись без появления дольше 3 суток выходит из учёта (размер отчёта)


def _ts(x):
    """Время: ISO-строка или компактное число ГГММДДЧЧММ (так хранится в состоянии, UTC)."""
    try:
        if isinstance(x, int):
            return datetime.strptime(str(x), '%y%m%d%H%M').replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(str(x).replace('Z', '+00:00'))
    except Exception:
        return None


def _c(x):
    d = _ts(x)
    return int(d.strftime('%y%m%d%H%M')) if d else None


def iso(x):
    d = _ts(x)
    return d.strftime('%Y-%m-%d %H:%M') if d else None


def _sig(e):
    return hashlib.md5(((e.get('title') or '') + '|' + (e.get('summary') or '')[:300]).encode('utf-8')).hexdigest()[:10]


STATE_FILE = '_feed_audit_observations_state.json'
SCHEMA_V = 1


def _checksum(recs):
    return hashlib.sha256(json.dumps(recs, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:16]


def load_prev(docs):
    """Состояние наблюдений из отдельного файла (решение Мии 13.12, п.3). Возвращает (состояние, статус).
    Статус 'ok' или 'перенесено из отчёта' - состоянию можно доверять. Иначе возвращается пустое состояние,
    а статус объясняет почему: пакеты показывают «наблюдения недостаточно», а не ложные выводы."""
    path = os.path.join(docs, STATE_FILE)
    rep_srez = None
    try:
        rep = json.load(open(os.path.join(docs, '_shadow_1212.json'), encoding='utf-8'))
        rep_srez = _c(rep.get('срез'))
        legacy = ((rep.get('пакеты') or {}).get('REAPPEARANCE_TRACKING_SHADOW') or {}).get('состояние')
    except Exception:
        legacy = None
    if not os.path.exists(path):
        if legacy and legacy.get('записи'):
            return legacy, 'перенесено из отчёта'
        return {}, 'нет файла состояния'
    try:
        st = json.load(open(path, encoding='utf-8'))
    except Exception:
        return {}, 'файл состояния повреждён'
    if st.get('v') != SCHEMA_V:
        return {}, 'другая версия схемы: %s' % st.get('v')
    recs = st.get('записи')
    if not isinstance(recs, dict) or st.get('sha256') != _checksum(recs):
        return {}, 'контрольная сумма не сходится'
    if rep_srez is not None and _c(st.get('срез')) != rep_srez:
        return {}, 'срез состояния не совпадает со срезом отчёта'
    return {'срез': st.get('срез'), 'записи': recs}, 'ok'


def save_state(docs, state):
    """Атомарная запись: временный файл в той же папке + os.replace."""
    recs = state.get('записи') or {}
    body = {'v': SCHEMA_V, 'о чём': 'Состояние наблюдений Atlas (first_seen, last_seen, last_absent, fingerprint, подпись '
                                    'содержания, возвраты). Пишется только shadow-шагом, лента не меняется.',
            'срез': state.get('срез'), 'записей': len(recs), 'sha256': _checksum(recs), 'записи': recs}
    path = os.path.join(docs, STATE_FILE)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(body, f, ensure_ascii=False, separators=(',', ':'))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return {'файл': STATE_FILE, 'v': SCHEMA_V, 'срез': iso(body['срез']), 'записей': len(recs), 'sha256': body['sha256']}


def compute(events, prev, now):
    """prev: {'срез': ts, 'записи': {...}}. Возвращает (новое состояние, события этого прогона)."""
    recs = {k: dict(v) for k, v in ((prev or {}).get('записи') or {}).items()}
    prev_ts = _c((prev or {}).get('срез'))
    now = _c(now)
    boot = not recs
    nowd = _ts(now) or datetime.now(timezone.utc)
    if now is None:
        now = _c(nowd.isoformat())
    by_fp = {}
    for k, r in recs.items():
        if r.get('fp'):
            by_fp.setdefault(r['fp'], k)
    present = set()
    evs = []
    for e in events:
        if e.get('alerts_only') or not e.get('id'):
            continue
        k = e['id']
        present.add(k)
        sg = _sig(e)
        r = recs.get(k)
        if r is None:
            twin = by_fp.get(e.get('fingerprint')) if e.get('fingerprint') else None
            recs[k] = {'fp': e.get('fingerprint') or None, 'd': str(e.get('date') or '')[:10], 'sig': sg,
                       'fs': now, 'ls': now, 'la': None, 'ch': now, 'rp': 0}
            if boot:
                recs[k]['boot'] = 1
            if twin and twin != k:
                recs[k]['twin'] = twin
                evs.append({'id': k, 'вид': 'новый id, тот же fingerprint', 'прежний_id': twin})
            continue
        was_absent = prev_ts is not None and r.get('ls') != prev_ts
        if was_absent:
            r['rp'] = r.get('rp', 0) + 1
            same = r.get('sig') == sg and r.get('d') == str(e.get('date') or '')[:10]
            evs.append({'id': k, 'вид': 'повторное поступление старой записи' if same else 'возврат с изменённым содержанием',
                        'не_было_с': iso(r.get('ls')), 'по': iso(r.get('la')), 'дата_события': r.get('d')})
        if r.get('sig') != sg:
            r['sig'] = sg
            r['ch'] = now
        r['ls'] = now
    for k, r in list(recs.items()):
        if k in present:
            continue
        r['la'] = now
        lsd = _ts(r.get('ls'))
        if lsd and nowd - lsd > timedelta(days=KEEP_DAYS):
            del recs[k]
    return {'срез': now, 'записи': recs}, evs
