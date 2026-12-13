"""SHADOW_1212_PIPELINE (12.12.2026, Мия FEED_AUDIT_1212_DAY): shadow-проверки в конвейере.

Шаг workflow после «Домены - правила 10.12». Читает готовый docs/events.json, ничего в нём не меняет,
пишет только docs/_shadow_1212.json. Каждый пакет - отдельный модуль scripts/shadow_1212/pipeline/<ID>.py
с функцией run(events, fe) -> dict и своим коммитом. Ошибка одного пакета не мешает остальным.
fe - модуль fetch_events (тот же код конвейера, без запуска сбора).
Production, INDEX_RULES, агрегаторы, формулы и исторические данные не меняются."""
import sys, os, json, glob, importlib.util, traceback
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, '..', 'docs')
sys.path.insert(0, HERE)
sys.argv = [sys.argv[0]]

def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def main():
    out = {'дата': datetime.now(timezone.utc).isoformat(),
           'о чём': 'SHADOW_1212: shadow-пакеты FEED_AUDIT_1212_DAY. Лента не меняется.',
           'пакеты': {}}
    try:
        ev = json.load(open(os.path.join(DOCS, 'events.json'), encoding='utf-8'))
        events = ev['events'] if isinstance(ev, dict) else ev
        out['срез'] = (ev.get('updated') if isinstance(ev, dict) else None)
    except Exception as e:
        out['ошибка'] = 'events.json: %s' % e
        events = []
    try:
        fe = _load(os.path.join(HERE, 'fetch_events.py'), 'fe_shadow')
    except Exception as e:
        fe = None
        out['ошибка_fe'] = str(e)[:200]
    if fe is not None:
        fe._SHADOW_NOW = out.get('срез')   # время среза events.json (UTC) - общее «сейчас» для пакетов учёта наблюдений
    for p in sorted(glob.glob(os.path.join(HERE, 'shadow_1212', 'pipeline', '*.py'))):
        pid = os.path.splitext(os.path.basename(p))[0]
        try:
            mod = _load(p, 'sh_' + pid)
            out['пакеты'][pid] = mod.run(events, fe)
        except Exception as e:
            out['пакеты'][pid] = {'ошибка': str(e)[:300], 'trace': traceback.format_exc()[-800:]}
    # SHADOW_1212_HISTORY: динамика к прошлому прогону и к базе 13:00 UTC (scripts/shadow_1212/history.py)
    try:
        hm = _load(os.path.join(HERE, 'shadow_1212', 'history.py'), 'sh_history')
        out['история'] = hm.build(out, os.path.join(DOCS, '_shadow_1212.json'))
    except Exception as e:
        out['история'] = {'ошибка': str(e)[:300]}
    # Состояние наблюдений - отдельный файл (решение Мии 13.12): сначала атомарно состояние, потом отчёт.
    # Срез у обоих один и тот же (время среза events.json); при расхождении следующий прогон состоянию не поверит.
    st = (out['пакеты'].get('REAPPEARANCE_TRACKING_SHADOW') or {}).pop('_state', None)
    if st is not None:
        try:
            ob = _load(os.path.join(HERE, 'shadow_1212', 'observe.py'), 'sh_observe_save')
            out['состояние_учёта'] = ob.save_state(DOCS, st)
        except Exception as e:
            out['состояние_учёта'] = {'ошибка': str(e)[:200]}
    path = os.path.join(DOCS, '_shadow_1212.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=str)
        f.flush(); os.fsync(f.fileno())
    os.replace(path + '.tmp', path)
    print('  [SHADOW_1212] пакетов: %d' % len(out['пакеты']), file=sys.stderr)

if __name__ == '__main__':
    main()
