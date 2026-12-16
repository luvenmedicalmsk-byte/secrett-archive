"""SOURCE_SPAIN_SHADOW (16.12.2026, Мия, п.3). Только shadow: источники в production не добавляются, карточки не создаются.

Испания не покрыта: инцидент Redsys освещали в основном испанские СМИ. Кандидаты (не входят в список исключённых
источников, проверено по _BLOCKED_SOURCES и правилам Мии):
- Xataka (технологии и кибербезопасность);
- elDiario.es (общая лента);
- Europa Press (экономика и общая лента).
Для каждого: отвечает ли, сколько записей, и сколько из них прошли бы тематический отбор по признакам системного риска
(кибератаки, сбои, финансы и банки, катастрофы, энергетика, протесты и забастовки) - с примерами, чтобы оценить шум."""
import importlib.util
import os
import re

VERSION = 'SOURCE_SPAIN_SHADOW v1 (16.12.2026)'
FEEDS = [('Xataka', 'https://www.xataka.com/feedburner.xml'), ('Xataka', 'https://www.xataka.com/index.xml'),
         ('elDiario.es', 'https://www.eldiario.es/rss/'),
         ('Europa Press, экономика', 'https://www.europapress.es/rss/rss.aspx?ch=00136'),
         ('Europa Press, главное', 'https://www.europapress.es/rss/rss.aspx')]
RISK = re.compile(r'ciberataque|hacke\w*|brecha|filtraci[oó]n|ransomware|ca[ií]da|apag[oó]n|corte de luz|Redsys|Bizum|banc\w+|tarjeta\w*|'
                  r'inflaci[oó]n|IPC|recesi[oó]n|quiebra|deuda|aranceles|sanci[oó]n\w*|DANA|inundaci[oó]n\w*|incendio\w*|terremoto|'
                  r'sequ[ií]a|ola de calor|huelga|protesta\w*|manifestaci[oó]n\w*|explosi[oó]n|muert[oe]s|fallecid\w*', re.I)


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
        res, items = pr.probe(fe, url, limit=40)
        hits = [i for i in items if RISK.search(i['title'] + ' ' + i['desc'])]
        res['источник'] = name
        res['прошли_бы_тематический_отбор'] = len(hits)
        res['примеры_отбора'] = [h['title'][:110] for h in hits[:8]]
        res['не_прошли_примеры'] = [i['title'][:90] for i in items if i not in hits][:4]
        res['упоминание_Redsys'] = any('redsys' in (i['title'] + i['desc']).lower() for i in items)
        rows.append(res)
    return {'версия': VERSION, 'ленты': rows,
            'примечание': 'отбор - только оценка шума; добавление источника в production - отдельным решением Мии'}
