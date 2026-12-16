"""SOURCE_REUTERS_REPLACE_SHADOW (16.12.2026, Мия, п.1 после проверки покрытия Redsys). Только shadow: состав источников
в production не меняется, карточки не создаются.

Reuters подключён в production адресами feeds.reuters.com (Reuters Business, Reuters Finance) - за всю историю срезов
с 15.11 от них 0 карточек: публичные RSS Reuters закрыты. Модуль проверяет кандидатов на замену:
- Google News RSS по материалам reuters.com (мир, бизнес, кибербезопасность) - заголовки Reuters через агрегатор;
- Reuters Agency (reutersagency.com) - официальная лента агентства;
- старые адреса feeds.reuters.com - контроль, что они действительно не отвечают.
Для каждого: отвечает ли, сколько записей, свежесть, примеры заголовков, есть ли среди них Redsys и платёжные инциденты."""
import importlib.util
import os
import re

VERSION = 'SOURCE_REUTERS_REPLACE_SHADOW v1 (16.12.2026)'
CANDIDATES = [
    ('контроль: старый адрес', 'https://feeds.reuters.com/reuters/businessNews'),
    ('контроль: старый адрес', 'https://feeds.reuters.com/reuters/financialsNews'),
    ('Google News: Reuters, мир', 'https://news.google.com/rss/search?q=site:reuters.com/world+when:1d&hl=en-US&gl=US&ceid=US:en'),
    ('Google News: Reuters, бизнес и финансы', 'https://news.google.com/rss/search?q=site:reuters.com/business+when:1d&hl=en-US&gl=US&ceid=US:en'),
    ('Google News: Reuters, кибербезопасность', 'https://news.google.com/rss/search?q=site:reuters.com+(cyberattack+OR+hackers+OR+breach)+when:3d&hl=en-US&gl=US&ceid=US:en'),
    ('Reuters Agency', 'https://www.reutersagency.com/feed/?taxonomy=best-sectors&post_type=best'),
]
WATCH = re.compile(r'Redsys|payment|card|bank|cyber|hack|breach', re.I)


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
    for name, url in CANDIDATES:
        res, items = pr.probe(fe, url)
        res['кандидат'] = name
        res['по_теме_платежей_и_кибератак'] = [i['title'][:110] for i in items if WATCH.search(i['title'])][:8]
        res['упоминание_Redsys'] = any('redsys' in (i['title'] + i['desc']).lower() for i in items)
        rows.append(res)
    return {'версия': VERSION, 'кандидаты': rows,
            'примечание': 'только проверка доступности и содержания; добавление источника в production - отдельным решением Мии'}
