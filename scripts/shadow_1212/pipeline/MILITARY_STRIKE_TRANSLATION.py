"""MILITARY_STRIKE_TRANSLATION_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, п.3).

Только отчёт: заголовок, домен, страна и индекс в ленте не меняются.
Английское strike переводится машинно как «забастовка». Оригинал в карточке не хранится, поэтому проверка
идёт по русскому тексту:
- военный контекст (ракеты, авиация, армия, хуситы, коалиция, удар по объекту, погибшие от удара) и нет
  трудового -> «забастовка» -> «удар» (в тени);
- трудовой контекст (профсоюз, рабочие, зарплата, бастующие, сотрудники, водители, врачи, учителя) -> не трогать;
- оба контекста или ни одного -> неоднозначно, не исправлять.
Последствия исправления считаются тем же кодом конвейера на исправленном тексте: тип по реестру
(_canon_type_of), домен (detect_domain), класс (_sic_class), лексическая оценка (estimate_severity).
Страна: исправление слова на страну не влияет; показывается текущая страна и упомянутые страны."""
import re

STRIKE = re.compile(r'забастовк(\w*)', re.I)
MIL = re.compile(r'ракет\w*|авиа\w*|авиаудар\w*|ВВС|армия|армии|армией|военн\w*|хусит\w*|коалици\w*|бомб\w*|дрон\w*|беспилот\w*|'
                 r'обстрел\w*|артиллер\w*|истребител\w*|ПВО|боевик\w*|ХАМАС|Хезболл\w*|ЦАХАЛ|убит\w*|погиб\w*|ранен\w*|'
                 r'взрыв\w*|танкер\w*', re.I)
LABOR = re.compile(r'профсоюз\w*|рабоч\w*|работник\w*|сотрудник\w*|зарплат\w*|заработн\w*|бастующ\w*|бастовал\w*|бастуют|'
                   r'трудов\w*|водител\w*|учител\w*|врач\w*|медик\w*|медсест\w*|шахтёр\w*|шахтер\w*|докер\w*|пилот\w* авиакомпани\w*|'
                   r'требовани\w* повышени|остановили работу|прекратили работу|пикет\w*|голодовк\w*', re.I)
# «голодовка в тюрьме» - не удар: тюремные протесты остаются трудовым/протестным контекстом
_FORMS = {'': 'удар', 'а': 'удар', 'и': 'удара', 'у': 'удар', 'ой': 'ударом', 'е': 'ударе', 'ам': 'ударам', 'ах': 'ударах', 'ами': 'ударами'}


def _fix(t):
    t = re.sub(r'забастовк\w*\s+в\s+тюрьм\w*', 'удар по тюрьме', t, flags=re.I)
    return STRIKE.sub(lambda m: _FORMS.get(m.group(1).lower(), 'удар'), t)


def _consequences(fe, t, s):
    out = {}
    try:
        out['тип'] = fe._canon_type_of(t, s)
        if isinstance(out['тип'], tuple):
            out['тип'] = out['тип'][0]
    except Exception as ex:
        out['тип'] = 'ошибка: %s' % str(ex)[:60]
    try:
        out['домен'] = fe.detect_domain(t, s)
    except Exception as ex:
        out['домен'] = 'ошибка: %s' % str(ex)[:60]
    try:
        out['класс'] = fe._sic_class(t, s)
        if isinstance(out['класс'], tuple):
            out['класс'] = out['класс'][0]
    except Exception as ex:
        out['класс'] = 'ошибка: %s' % str(ex)[:60]
    try:
        out['оценка'] = fe.estimate_severity(t, s)
    except Exception as ex:
        out['оценка'] = 'ошибка: %s' % str(ex)[:60]
    return out


def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        if not STRIKE.search(t + ' ' + s):
            continue
        ctx = t + ' ' + s[:600]
        mil, lab = bool(MIL.search(ctx)), bool(LABOR.search(ctx))
        if mil and not lab:
            verdict = 'удар'
        elif lab and not mil:
            verdict = 'забастовка'
        else:
            verdict = 'неоднозначно'
        row = {'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'решение': verdict,
               'военные_признаки': sorted(set(m.group(0).lower() for m in MIL.finditer(ctx)))[:8],
               'трудовые_признаки': sorted(set(m.group(0).lower() for m in LABOR.finditer(ctx)))[:8],
               'сейчас': {'домен': e.get('domain'), 'тип': (e.get('domain_decision') or {}).get('canon_type') or e.get('canon_type'),
                          'класс': e.get('sic_class'), 'страна': e.get('country_code'),
                          'упомянуты': e.get('mentioned_countries'), 'индекс': e.get('severity')}}
        if verdict == 'удар':
            t2, s2 = _fix(t), _fix(s)
            row['заголовок_shadow'] = t2[:140]
            row['до_исправления'] = _consequences(fe, t, s)
            row['после_исправления'] = _consequences(fe, t2, s2)
            row['страна'] = 'исправление слова страну не меняет'
        rows.append(row)
    return {'карточек': len(rows), 'исправлено_бы': sum(1 for r in rows if r['решение'] == 'удар'),
            'забастовка_оставлена': sum(1 for r in rows if r['решение'] == 'забастовка'),
            'неоднозначно': sum(1 for r in rows if r['решение'] == 'неоднозначно'),
            'карточки': rows}
