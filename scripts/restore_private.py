#!/usr/bin/env python3
"""P0.6b RESTORE FROM PRIVATE (23.11.2026, решение Мии). Режим fail-closed.

Источник истины - приватный secrett-archive-data, склонированный в PRIV_DIR.
До парсеров и сборки платные пути (DIRS + FILES из scripts/private_write.sh -
один источник с записью в приватный) копируются из приватного в рабочую копию:
rsync -a БЕЗ --delete. Приватное ничем из публичного не перезаписывается:
направление копирования только private -> рабочая копия.

Публикация запрещена (код выхода не 0, шаг workflow падает, следующие шаги
с публикацией не выполняются), если:
  - приватный манифест несвежий (fresh=false);
  - путь из списка отсутствует в приватном;
  - копирование завершилось ошибкой;
  - после копирования хотя бы один файл рабочей копии не совпадает с приватным по sha.
Автоматического отката на публичные данные нет.

Лог: одна строка [RESTORE] {json}: status, fresh, files, copied, verified,
mismatch, extra_in_public (файлы, которые есть только в публичном - не удаляются,
только считаются), error, seconds. Таблица - в step summary.
"""
import hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

t0 = time.time()
PRIV = Path(sys.argv[1])
ROOT = Path('.')
res = {'status': 'error', 'fresh': None, 'files': 0, 'copied': 0, 'verified': 0, 'mismatch': 0,
       'extra_in_public': 0, 'error': None}


def done(code):
    res['seconds'] = round(time.time() - t0, 1)
    print('[RESTORE] ' + json.dumps(res, ensure_ascii=False, separators=(',', ':')))
    summ = os.environ.get('GITHUB_STEP_SUMMARY')
    if summ:
        with open(summ, 'a', encoding='utf-8') as f:
            f.write('### P0.6b restore from private: ' + res['status'].upper() + '\n\n')
            f.write(f"fresh {res['fresh']} · files {res['files']} · verified {res['verified']} · mismatch {res['mismatch']} · "
                    f"extra_in_public {res['extra_in_public']} · error {res['error']}\n")
    # P0 этап D1 (30.11.2026, GO ревью): режим прогона вместо падения шага.
    #   ok        - приватный свежий, восстановлен и проверен: премиум считается и пишется;
    #   free_only - любая проблема приватного: премиум в приватный НЕ пишется, бесплатное
    #               публикуется, статус PREMIUM: CRITICAL. Допуска отставания (D2, lagged) нет.
    # D2 (02.12.2026, решение Мии «вариант 1 с ограничениями»): lagged - приватный отстаёт
    #               не более чем на D2_MAX_LAG публикаций, его версия - предок текущей, данные
    #               восстановлены и проверены по sha. Режим явный: PREMIUM ALERT, запись в приватный
    #               выполняется, потерянные публикации пишутся в журнал восстановления.
    mode = ('lagged' if res.get('lagged') else 'ok') if code == 0 else 'free_only'
    res['mode'] = mode
    print('[RESTORE] mode=%s' % mode)
    if os.environ.get('GITHUB_ENV'):
        with open(os.environ['GITHUB_ENV'], 'a') as f:
            f.write('PRIVATE_RESTORE=%s\n' % mode)
            if mode == 'lagged':
                f.write('RESTORE_LAG=%s\n' % res.get('lag'))
                f.write('RESTORE_LOST=%s\n' % ','.join(res.get('lost_publications') or []))
                f.write('RESTORE_FROM=%s\n' % (res.get('manifest_public_sha') or ''))
    sys.exit(code)


def blob(p):
    d = p.read_bytes()
    return hashlib.sha1(b'blob %d\0' % len(d) + d).hexdigest()


def listing(base, rel):
    p = base / rel
    if p.is_file():
        return {rel: blob(p)}
    if not p.is_dir():
        return None
    return {f.relative_to(base).as_posix(): blob(f) for f in p.rglob('*') if f.is_file()}


try:
    src = Path('scripts/private_write.sh').read_text(encoding='utf-8')
    DIRS = re.search(r'^DIRS="([^"]+)"', src, re.M).group(1).split()
    FILES = re.search(r'^FILES="([^"]+)"', src, re.M).group(1).split()
except Exception as e:
    res['error'] = 'paths: ' + str(e)[:80]; done(3)

# 1. Свежесть: манифест приватного записан последним опубликованным прогоном конвейера
man = {}
try:
    man = json.loads((PRIV / 'docs/_private_write.json').read_text(encoding='utf-8'))
except Exception as e:
    res['error'] = 'manifest: ' + str(e)[:80]; res['fresh'] = False; done(2)
last_pub = None
out = []
repo = os.environ.get('GITHUB_REPOSITORY', 'luvenmedicalmsk-byte/secrett-archive')
try:
    if os.environ.get('RESTORE_TEST_PUBS') is not None:   # только для локальной проверки, в workflow не задаётся
        out = [x for x in os.environ['RESTORE_TEST_PUBS'].split(',') if x]
    else:
        out = subprocess.run(['gh', 'api', f'repos/{repo}/commits?per_page=60', '-q',
                              '.[] | select(.commit.message | startswith("Карта сигналов")) | .sha'],
                             capture_output=True, text=True, timeout=30).stdout.split()
    last_pub = out[0] if out else None
except Exception as e:
    res['error'] = 'last_publish: ' + str(e)[:80]
res['manifest_public_sha'] = man.get('public_sha')
res['manifest_written_at'] = man.get('written_at')
res['last_pipeline_publish_sha'] = last_pub
res['fresh'] = bool(last_pub) and man.get('public_sha') == last_pub
if os.environ.get('RESTORE_TEST_SKIP_FRESH') == '1':   # только для локальной проверки, в workflow не задаётся
    res['fresh'] = True
# D2: ограниченное восстановление при отставании (не больше D2_MAX_LAG публикаций).
# Условия: манифест цел (public_sha - 40 hex, written_at - время не старше D2_MAX_AGE_MIN),
# его public_sha есть в списке последних публикаций конвейера (отставание = число более
# новых публикаций), и он предок текущей вершины (GitHub compare: ahead/identical).
# Иначе - прежний D1: free_only, PREMIUM CRITICAL. Число автоматических попыток ограничено
# самим отставанием: каждая неудача добавляет публикацию, после D2_MAX_LAG - остановка.
D2_MAX_LAG = int(os.environ.get('D2_MAX_LAG', '0') or 0)   # 0 - D2 выключен (откат)
D2_MAX_AGE_MIN = int(os.environ.get('D2_MAX_AGE_MIN', '120') or 120)
if not res['fresh'] and D2_MAX_LAG > 0 and last_pub:
    ms = str(man.get('public_sha') or '')
    why = None
    if not re.fullmatch(r'[0-9a-f]{40}', ms):
        why = 'manifest public_sha invalid'
    else:
        try:
            from datetime import datetime, timezone
            wa = datetime.fromisoformat(str(man.get('written_at')).replace('Z', '+00:00'))
            age = (datetime.now(timezone.utc) - wa).total_seconds() / 60
            if os.environ.get('RESTORE_TEST_NOW_AGE') is not None: age = float(os.environ['RESTORE_TEST_NOW_AGE'])
            res['manifest_age_min'] = round(age)
            if age > D2_MAX_AGE_MIN or age < -5: why = 'manifest too old'
        except Exception:
            why = 'manifest written_at invalid'
    if not why:
        if ms not in out:
            why = 'manifest sha not among recent publications'
        else:
            lag = out.index(ms)
            res['lag'] = lag
            if lag > D2_MAX_LAG:
                why = 'lag %d > %d' % (lag, D2_MAX_LAG)
            else:
                st = None
                try:
                    if os.environ.get('RESTORE_TEST_ANCESTOR') is not None:
                        st = 'ahead' if os.environ['RESTORE_TEST_ANCESTOR'] == '1' else 'diverged'
                    else:
                        st = subprocess.run(['gh', 'api', f'repos/{repo}/compare/{ms}...{last_pub}', '-q', '.status'],
                                            capture_output=True, text=True, timeout=30).stdout.strip()
                except Exception:
                    st = None
                res['ancestry'] = st
                if st not in ('ahead', 'identical'):
                    why = 'ancestry check failed (%s)' % st
                else:
                    res['lagged'] = True; res['fresh'] = False
                    res['lost_publications'] = [x[:7] for x in out[:lag]]
    if why:
        res['d2_refused'] = why
if not res['fresh'] and not res.get('lagged'):
    res['status'] = 'stale'; res['error'] = res['error'] or ('private manifest is not fresh' + ('; D2: ' + res['d2_refused'] if res.get('d2_refused') else '')); done(2)

# 2. Все пути должны быть в приватном
priv_lists = {}
for rel in DIRS + FILES:
    lst = listing(PRIV, rel)
    if lst is None:
        res['error'] = 'missing in private: ' + rel; done(3)
    priv_lists[rel] = lst
    res['files'] += len(lst)

# 3. Копирование private -> рабочая копия, без --delete
for rel in DIRS + FILES:
    s, d = PRIV / rel, ROOT / rel
    if s.is_dir():
        d.mkdir(parents=True, exist_ok=True)
        cmd = ['rsync', '-a', '--checksum', str(s) + '/', str(d) + '/']
    else:
        d.parent.mkdir(parents=True, exist_ok=True)
        cmd = ['rsync', '-a', '--checksum', str(s), str(d)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except Exception as e:
        res['error'] = f'rsync {rel}: ' + str(e)[:100]; done(4)
    if r.returncode != 0:
        res['error'] = f'rsync {rel}: ' + (r.stderr or '')[-120:]; done(4)
    res['copied'] += len(priv_lists[rel])

# 4. Проверка результата: каждый приватный файл в рабочей копии с тем же sha
mism = []
for rel in DIRS + FILES:
    work = listing(ROOT, rel) or {}
    for k, v in priv_lists[rel].items():
        if work.get(k) == v:
            res['verified'] += 1
        else:
            mism.append(k)
    res['extra_in_public'] += sum(1 for k in work if k not in priv_lists[rel])
res['mismatch'] = len(mism)
if mism:
    res['error'] = 'mismatch after copy: ' + ', '.join(mism[:3]); done(5)

res['status'] = 'lagged' if res.get('lagged') else 'ok'
done(0)
