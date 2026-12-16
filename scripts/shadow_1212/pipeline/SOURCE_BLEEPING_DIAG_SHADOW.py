"""SOURCE_BLEEPING_DIAG_SHADOW (16.12.2026, Мия, п.2). Только shadow.

BleepingComputer давал 1-2 карточки до 10.12, с 10.12 - 0. Модуль отвечает, где обрыв:
1) отвечает ли адрес https://www.bleepingcomputer.com/feed/ и с каким заголовком браузера (те же 3, что в fetch_tech_rss,
   плюс обычный браузер для сравнения);
2) сколько записей и насколько они свежие;
3) сколько карточек с источником BleepingComputer есть в наборе в любом состоянии (лента, контекст, скрытые, отброшенные
   шумом) - если лента отвечает, а карточек нет, записи теряются на фильтрах конвейера.
Для сравнения тем же способом проверяются The Record, CyberScoop и Dark Reading."""
import importlib.util
import os

VERSION = 'SOURCE_BLEEPING_DIAG_SHADOW v1 (16.12.2026)'
FEEDS = [('BleepingComputer', 'https://www.bleepingcomputer.com/feed/'), ('The Record', 'https://therecord.media/feed'),
         ('CyberScoop', 'https://cyberscoop.com/feed/'), ('Dark Reading', 'https://www.darkreading.com/rss.xml')]


def _probe():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'source_probe_1612.py')
    spec = importlib.util.spec_from_file_location('_source_probe_1612', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    if fe is None:
        return {'версия': VERSION, 'ошибка': 'нет модуля конвейера'}
    pr = _probe()
    if not pr.hourly(fe):
        return {'версия': VERSION, 'пропуск': 'сетевая проверка - 1 раз в час, в прогоне первых 20 минут часа'}
    rows = []
    for name, url in FEEDS:
        res, items = pr.probe(fe, url, uas=pr.UAS)
        cards = [e for e in events if (e.get('source') or '') == name]
        res['источник'] = name
        res['карточек_в_наборе'] = len(cards)
        res['из_них_в_ленте'] = sum(1 for e in cards if e.get('feed_visible') is not False)
        res['из_них_в_контексте'] = sum(1 for e in cards if e.get('context_only'))
        if res['получено'] and res['записей'] and not cards:
            res['вывод'] = 'лента отвечает, но карточек нет - записи теряются на фильтрах конвейера'
        elif not res['получено']:
            res['вывод'] = 'адрес не отвечает с заголовками конвейера - обрыв на загрузке'
        else:
            res['вывод'] = 'лента отвечает, карточки есть'
        rows.append(res)
    return {'версия': VERSION, 'ленты': rows}
