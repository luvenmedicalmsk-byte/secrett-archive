#!/usr/bin/env python3
"""PAGES_ALLOWLIST_2311 (Мия, P0): сборка сайта secrett-archive.com только из разрешённого списка.
Платные папки docs/*, scripts/, workers/, v5/, vps-auth/ и прочее НЕ публикуются - прямые ссылки дают 404.
snapshots/index.json публикуется в бесплатном виде: те же поля, что Worker отдаёт бесплатному тарифу
(_filterSnapshotTier + getTierCapabilities('free')). Конвейер и данные не меняются."""
import json, os, shutil, sys

SRC = '.'
OUT = sys.argv[1] if len(sys.argv) > 1 else '_site'

PAGES = ['index.html', 'atlas-intelligence.html', 'country-intel.html', 'escalation.html',
         'risk-matrix.html', 'offer.html', 'privacy.html', 'refund.html',
         'cascade-simulator.js', 'detector-registry.js', 'intelligence-briefings.js',
         'intelligence-engine.js', 'signal-fusion.js',
         'og-cover.png', 'og-ews.png', 'favicon.svg', 'apple-touch-icon.png', 'CNAME', '.nojekyll']
DIRS = ['vendor', 'img', 'reviews']   # 13.12: портрет и скриншоты отзывов лендинга Архива
FREE_DATA = ['docs/events.json', 'docs/signals_free.json', 'docs/coverage_totals.json',
             'docs/quake_history.json', 'docs/airspace.json', 'docs/climate/state.json',
             'docs/wsd_aggregates.json', 'docs/alerts/latest.json']

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from free_snapshot import BASE, free_snapshot   # P0 этап 0: общая функция


def cp(rel):
    s = os.path.join(SRC, rel)
    if not os.path.exists(s):
        print('нет файла, пропуск:', rel); return
    t = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(t) or OUT, exist_ok=True)
    shutil.copy2(s, t)


if os.path.exists(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)
for f in PAGES + FREE_DATA:
    cp(f)
for dname in DIRS:
    if os.path.isdir(dname):
        shutil.copytree(dname, os.path.join(OUT, dname))
# P0 этап 0 (проект 29.11.2026): платный docs/snapshots/ больше не коммитится в публичный.
# Конвейер пишет готовый бесплатный срез docs/snapshot_free.json - единственный источник.
# Запасного чтения docs/snapshots/index.json нет: при отсутствии среза сборка падает,
# GitHub Pages оставляет в эфире прошлую версию сайта, причина видна в логе.
if not os.path.exists('docs/snapshot_free.json'):
    print('::error::[pages] нет docs/snapshot_free.json - сборка остановлена, платный снимок не читается')
    sys.exit(1)
snap = json.load(open('docs/snapshot_free.json', encoding='utf-8'))
# F-16: если шаг среза не отработал вовсе, в репозитории остаётся прошлый файл с прошлым
# статусом. Pages собирается на каждой публикации и сам проверяет давность проверки среза:
# нет checked_at, время из будущего или старше 90 мин - публикуется с degraded=true.
import datetime as _dt
try:
    _chk = _dt.datetime.fromisoformat(str(snap.get('checked_at')).replace('Z', '+00:00'))
    _age = (_dt.datetime.now(_dt.timezone.utc) - _chk).total_seconds() / 60
except Exception:
    _age = None
_lim = int(os.environ.get('SNAP_MAX_AGE_MIN', '90'))
if _age is None or _age < -5 or _age > _lim:
    snap['degraded'] = True
    snap['stale_reason'] = ('срез не обновлялся %d мин' % _age) if _age is not None and _age > 0 else 'нет или неверно время проверки среза'
    print('::warning::[pages] срез снимка помечен degraded: %s' % snap['stale_reason'])
# P0 v10 (ревью 30.11, остаточный P1): срез принадлежит циклу опубликованной ленты, только если
# версия ленты, по которой он собран (feed_updated), ТОЧНО совпадает с опубликованной лентой
# (docs/events.json -> updated). Не окно по времени, а идентификатор цикла. Нет поля, не совпадает,
# лента нечитаема - degraded (fail-closed). Ничего не нужно записывать в упавшем прогоне.
_run_ok = False
try:
    _feed = json.load(open('docs/events.json', encoding='utf-8')).get('updated')
    _run_ok = bool(_feed) and snap.get('feed_updated') == _feed
except Exception:
    _run_ok = False
if not _run_ok and not snap.get('degraded'):
    snap['degraded'] = True
    snap['stale_reason'] = 'срез не собран по опубликованной версии ленты'
    print('::warning::[pages] срез снимка помечен degraded: %s' % snap['stale_reason'])
os.makedirs(os.path.join(OUT, 'docs/snapshots'), exist_ok=True)
_fs = free_snapshot(snap)
for _k in ('source_generated_at', 'premium_restore', 'degraded', 'stale_reason', 'last_success_at', 'checked_at', 'feed_updated', 'run_id'):
    if _k in snap: _fs[_k] = snap[_k]
json.dump(_fs, open(os.path.join(OUT, 'docs/snapshots/index.json'), 'w', encoding='utf-8'),
          ensure_ascii=False)
n = sum(len(fs) for _, _, fs in os.walk(OUT))
print('файлов в публикации:', n)
