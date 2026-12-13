"""A22_CRYPTO_CYBER_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 2, п.2). Только отчёт.

Правило A22_DOM_CRYPTO (_feed_audit22_0412) переводит технологию в экономику, если в заголовке есть криптовалюта
(_A22_CRYPTO), а защиты от кибер-случаев (_A22_CRYPTO_CYBER) нет. Защита знает глаголы и причастия
(«взломал», «похищ…», «украл»), но не существительные: «взлом серверов», «кража криптовалюты» проходят,
киберинцидент уезжает в экономику (Megaport).
Тень: дополнительная защита по существительным инцидента в контексте объекта атаки:
взлом/кража/хищение/компрометация/утечка + (сервер, биржа, кошелёк, ключи, инфраструктура, данные, аккаунт)
или + криптовалюта/токены. Ценовые и рыночные заголовки («биткоин обвалился») защиту не получают.
Трассировка: A22 записывает domain и canon_domain, но не точку трассы доменов. Поэтому в domain_decision
изменение видно у следующей точки (W17_canary). Здесь автор записи восстанавливается отдельно: метка
domain_audit3_from + повторная проверка условия A22 на заголовке."""
import re

NOUN = re.compile(r'(?:взлом\w*|краж\w*|хищени\w*|похищени\w*|компрометац\w*|скомпрометир\w*|утечк\w*|вывод\w* средств|'
                  r'злоумышленник\w*|хакер\w*|эксплойт\w*|атак\w*)', re.I)
OBJ = re.compile(r'сервер\w*|бирж\w*|кошел[её]к\w*|кошельк\w*|ключ\w*|инфраструктур\w*|данн\w*|аккаунт\w*|учётн\w*|учетн\w*|'
                 r'платформ\w*|протокол\w*|мост\w*|смарт-контракт\w*|криптовалют\w*|токен\w*|средств\w*|дочерн\w* компани\w*', re.I)
MARKET = re.compile(r'обвал\w*|подешев\w*|подорож\w*|вырос\w*|упал\w*|курс\w*|котировк\w*|капитализац\w*|ETF|ставк\w*|цен\w*', re.I)


def new_guard(t):
    """Существительное инцидента рядом (до 60 знаков) с объектом атаки."""
    for m in NOUN.finditer(t):
        win = t[max(0, m.start() - 60): m.end() + 60]
        if OBJ.search(win):
            return m.group(0)
    return None


def run(events, fe):
    rows, reg = [], []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        if not fe._A22_CRYPTO.search(t):
            continue
        old_guard = bool(fe._A22_CRYPTO_CYBER.search(t))
        ng = new_guard(t)
        a22_author = e.get('domain_audit3_from') == 'technology' and e.get('domain') == 'economy' and not old_guard
        dd = e.get('domain_decision') or {}
        item = {'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'домен': e.get('domain'),
                'canon_type': e.get('canon_type'), 'canon_domain': e.get('canon_domain'),
                'защита_сейчас': old_guard, 'защита_тень': ng, 'рыночный_заголовок': bool(MARKET.search(t)),
                'автор_по_трассе': dd.get('last_writer'),
                'автор_по_метке': 'A22_DOM_CRYPTO' if a22_author else None,
                'трасса': [(x.get('stage'), x.get('from'), x.get('to')) for x in (dd.get('trace') or [])]}
        if a22_author and ng:
            item['домен_тень'] = 'technology'
            item['lineage'] = ['CLASSIFIER -> technology', 'A22_DOM_CRYPTO -> economy (без точки трассы)',
                               'W17_canary: canon_domain = economy -> домен economy', 'тень: защита «%s» -> technology' % ng]
            rows.append(item)
        else:
            item['домен_тень'] = e.get('domain')
            reg.append(item)
    fp = [r for r in reg if r['защита_тень'] and r['домен'] == 'economy' and r['рыночный_заголовок']]
    return {'исправлено_бы': len(rows), 'видимых_исправлено_бы': sum(1 for r in rows if r['видима']),
            'крипто_заголовков_без_изменений': len(reg),
            'экономических_рыночных_с_защитой_тени': len(fp),
            'контроль_Megaport': next(({'было': r['домен'], 'тень': r['домен_тень'], 'автор': r['автор_по_метке'],
                                        'трасса': r['автор_по_трассе']} for r in rows if 'Megaport' in r['title']), 'нет в ленте'),
            'карточки': rows, 'регрессия_экономика': reg}
