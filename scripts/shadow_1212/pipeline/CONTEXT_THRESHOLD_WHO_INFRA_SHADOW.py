"""CONTEXT_THRESHOLD_WHO_INFRA_SHADOW (16.12.2026, Мия, пакет 3). Только shadow: общий порог не снижается, правила
маршрутизации в production не меняются.

2 класса карточек в контексте проверяются отдельно:
1) вспышки заболеваний (официальные сигналы ВОЗ, минздравов, ReliefWeb по вспышке);
2) сбои государственных цифровых услуг и инфраструктуры.
Для каждой карточки: почему она в контексте (код и причина), признаки значимости (характер события, масштаб - числа случаев
или погибших, национальный охват, актуальность - дни с последнего обновления, подтверждённость - официальный источник).
Вариант правила (кандидат): в ленту, только если выполнены ВСЕ признаки своего класса; исключения по одному слову («ВОЗ»,
«госуслуги») не делается.
- вспышка: официальный источник + новый или опасный возбудитель (Эбола, Марбург, чума, холера, птичий грипп, оспа обезьян,
  новый штамм) или погибшие + последнее обновление не старше 7 суток;
- госуслуги: национальный уровень (государственные сервисы страны, портал правительства) + характер сбоя (паралич,
  недоступность, массовый сбой) + последнее обновление не старше 2 суток.
Актуальность считается по дате появления карточки (first_seen): last_update обновляется каждым прогоном.
Отчёт: кто вошёл бы в ленту, кто остаётся в контексте и почему, и список возможных ложных включений для ручной проверки."""
import re
from datetime import datetime

VERSION = 'CONTEXT_THRESHOLD_WHO_INFRA_SHADOW v1 (16.12.2026)'
OUT = re.compile(r'вспышк\w*|эпидеми\w*|outbreak', re.I)
OFFICIAL = re.compile(r'WHO|ВОЗ|ReliefWeb|Минздрав|CDC|ECDC|Роспотребнадзор', re.I)
DANGER = re.compile(r'Эбол\w*|Марбург\w*|чум\w*|холер\w*|птич\w+ грипп\w*|H5N\d|оспа обезьян|mpox|новый штамм|Нипах|лихорадк\w+ Ласса', re.I)
GOV = re.compile(r'государственн\w+ (?:сервис|услуг|портал|систем)\w*|госуслуг\w*|портал\w* правительств\w*|электронн\w+ правительств\w*', re.I)
OUTAGE = re.compile(r'парализ\w*|недоступн\w*|массов\w+ сбо\w*|сбо[йя]\w*|отключ\w*|не работа\w*|остановлен\w*', re.I)
DEATHS = re.compile(r'(\d[\d\s]*)\s*(?:погиб|умер|смерт|жертв)', re.I)


def _d(s):
    try:
        return datetime.strptime(str(s)[:10], '%Y-%m-%d')
    except Exception:
        return None


def run(events, fe):
    newest = max((_d(e.get('first_seen') or e.get('date')) for e in events if _d(e.get('first_seen') or e.get('date'))), default=None)
    rows = []
    for e in events:
        if not (e.get('context_only') and e.get('feed_visible') is False):
            continue
        t = e.get('title') or ''
        s = (e.get('summary') or '')[:500]
        src = e.get('source') or ''
        cls = 'вспышка' if OUT.search(t) or (OFFICIAL.search(src) and DANGER.search(t)) else ('госуслуги' if GOV.search(t) and OUTAGE.search(t + ' ' + s) else None)
        if not cls:
            continue
        lu = _d(e.get('first_seen') or e.get('date'))  # last_update обновляется каждым прогоном и не означает развития события
        age = (newest - lu).days if newest and lu else None
        why = [h.get('why') or h.get('src') for h in (e.get('hide_reasons') or []) if h.get('code') == e.get('hide_reason')]
        sig = {'актуальность_дней': age}
        if cls == 'вспышка':
            sig.update({'официальный_источник': bool(OFFICIAL.search(src)), 'опасный_возбудитель': bool(DANGER.search(t)),
                        'погибшие_в_тексте': bool(DEATHS.search(t + ' ' + s))})
            ok = sig['официальный_источник'] and (sig['опасный_возбудитель'] or sig['погибшие_в_тексте']) and age is not None and age <= 7
        else:
            nat = bool(re.search(r'государственн\w+ (?:сервис|услуг)\w* \w+|портал\w* правительств|по всей стране|национальн', t, re.I))
            sig.update({'национальный_уровень': nat, 'характер_сбоя': OUTAGE.search(t + ' ' + s).group(0)})
            ok = nat and age is not None and age <= 2
        rows.append({'id': e.get('id'), 'title': t[:120], 'класс': cls, 'индекс': e.get('severity'), 'источник': src,
                     'почему_в_контексте': {'код': e.get('hide_reason'), 'причина': why},
                     'признаки': sig, 'в_ленту_по_варианту': ok})
    inc = [r for r in rows if r['в_ленту_по_варианту']]
    return {'версия': VERSION, 'в_классах': len(rows), 'в_ленту_по_варианту': len(inc), 'остаются_в_контексте': len(rows) - len(inc),
            'карточки': rows,
            'ложные_включения_для_ручной_проверки': [{'id': r['id'], 'title': r['title'], 'класс': r['класс']} for r in inc],
            'примечание': 'общий порог не снижается; исключение не по слову, а по совокупности признаков класса'}
