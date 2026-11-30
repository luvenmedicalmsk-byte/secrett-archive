#!/usr/bin/env python3
"""P0 этап 0 (проект 29.11.2026): бесплатный срез снимка стран docs/snapshot_free.json.
Платный docs/snapshots/ больше не коммитится в публичный репозиторий, а сайт
secrett-archive.com (Pages) показывает бесплатные поля снимка. Функция та же,
что при сборке Pages (scripts/free_snapshot.py), - состав бесплатного не меняется.

Источник - docs/snapshots/index.json, который Snapshot Engine пересчитывает в этом
же прогоне по свежей ленте. Срез получает метки свежести:
  source_generated_at - время расчёта снимка;
  premium_restore     - режим восстановления (ok / free_only);
  degraded            - true, если снимок старше SNAP_MAX_AGE_MIN (по умолчанию 90 мин)
                        или приватный не восстановлен (дельты 7д считаются без истории).
Отсутствующий, пустой, повреждённый вход или вход без стран - срез НЕ перезаписывается
(остаётся прошлый, Pages показывает его), код 0, причина в логе. Публикацию ленты
этот скрипт не останавливает ни при каком входе."""
import json, os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from free_snapshot import free_snapshot

SRC, OUT = 'docs/snapshots/index.json', 'docs/snapshot_free.json'
try:
    MAX_AGE = int(os.environ.get('SNAP_MAX_AGE_MIN', '90'))
except ValueError:
    MAX_AGE = 90
mode = os.environ.get('PRIVATE_RESTORE', '') or 'unknown'


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def skip(reason):
    # F-14: прошлый срез остаётся, но НИКОГДА не со старым статусом свежести.
    print('::warning::[free_snapshot] срез не обновлён: %s - прошлый помечен degraded' % reason)
    try:
        old = json.load(open(OUT, encoding='utf-8'))
        old['degraded'] = True
        old['stale_reason'] = reason
        old['last_success_at'] = old.get('last_success_at') or old.get('source_generated_at')
        old['checked_at'] = _now()
        old['premium_restore'] = mode
        tmp = OUT + '.tmp'
        json.dump(old, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, OUT)
    except FileNotFoundError:
        print('::warning::[free_snapshot] прошлого среза нет - публиковать нечего')
    except Exception as e:
        # прошлый срез нечитаем - удаляем, чтобы не опубликовать его с неверным статусом
        print('::warning::[free_snapshot] прошлый срез нечитаем (%s) - удалён из рабочей копии' % str(e)[:60])
        try: os.remove(OUT)
        except Exception: pass
    with open(os.environ.get('GITHUB_ENV', os.devnull), 'a') as f:
        f.write('FREE_SNAPSHOT=stale\n')
    sys.exit(0)


def _main():
    try:
        snap = json.load(open(SRC, encoding='utf-8'))
    except FileNotFoundError:
        skip('нет %s' % SRC)
    except Exception as e:
        skip('повреждён %s (%s)' % (SRC, str(e)[:80]))
    if not isinstance(snap, dict) or not isinstance(snap.get('countries'), list) or not snap['countries']:
        skip('в снимке нет стран')
    try:
        out = free_snapshot(snap)
    except Exception as e:
        skip('ошибка среза (%s)' % str(e)[:80])

    age = None
    try:
        g = dt.datetime.fromisoformat(str(snap.get('generated_at')).replace('Z', '+00:00'))
        age = int((dt.datetime.now(dt.timezone.utc) - g).total_seconds() // 60)
    except Exception:
        pass
    out['source_generated_at'] = snap.get('generated_at')
    # P0 v10 (ревью 30.11): привязка к циклу публикации. feed_updated - версия ленты
    # (docs/events.json -> updated), по которой собран срез; Pages требует точного совпадения
    # с опубликованной лентой. run_id - номер прогона GitHub Actions, для разбора.
    try:
        out['feed_updated'] = json.load(open('docs/events.json', encoding='utf-8')).get('updated')
    except Exception:
        out['feed_updated'] = None
    out['run_id'] = os.environ.get('GITHUB_RUN_ID') or None
    out['premium_restore'] = mode
    # F-18: нет времени, нечитаемое время, время из будущего (больше 5 мин) или старше лимита - degraded
    reason = None
    if mode != 'ok':
        reason = 'режим восстановления %s' % mode
    elif age is None:
        reason = 'нет или нечитаемо время расчёта снимка'
    elif age < -5:
        reason = 'время расчёта снимка в будущем (%d мин)' % age
    elif age > MAX_AGE:
        reason = 'снимок старше %d мин' % MAX_AGE
    out['degraded'] = reason is not None
    out['stale_reason'] = reason
    out['last_success_at'] = snap.get('generated_at')
    out['checked_at'] = _now()
    tmp = OUT + '.tmp'
    json.dump(out, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, OUT)
    print('[free_snapshot] стран: %d, возраст снимка: %s мин, режим: %s, degraded: %s'
          % (len(out['countries']), age, mode, out['degraded']))
    with open(os.environ.get('GITHUB_ENV', os.devnull), 'a') as f:
        f.write('FREE_SNAPSHOT=%s\n' % ('degraded' if out['degraded'] else 'fresh'))
    if out['degraded']:
        print('::warning::[free_snapshot] срез помечен degraded - свежесть не подтверждена')


if __name__ == '__main__':
    # P0 v8 (ревью 30.11, P1): любая непредвиденная ошибка сборщика - тот же путь, что и пропуск:
    # прошлый срез помечается degraded, FREE_SNAPSHOT=stale. Режим --mark-stale вызывает
    # аварийный шаг конвейера, если этот шаг упал или превысил время.
    if len(sys.argv) >= 3 and sys.argv[1] == '--mark-stale':
        skip(sys.argv[2])
    try:
        _main()
    except SystemExit:
        raise
    except BaseException as e:
        skip('непредвиденная ошибка сборщика (%s: %s)' % (type(e).__name__, str(e)[:60]))
