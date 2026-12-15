"""NUM_SEPARATOR_SHADOW (15.12.2026, Мия, аудит ленты 15.12 вечер п.5). Только shadow: заголовок в production
не меняется.

Дробное число с запятой перед «млн/млрд/трлн» («1,303 млн») при форматировании разрядов превращается в «1 303 млн» -
в 1 000 раз больше. Сверка заголовка с описанием и исходным текстом: если там «1,303 млн» / «1.303 million», а в
заголовке «1 303 млн» - предложение вернуть «1,303»."""
import re

VERSION = 'NUM_SEPARATOR_SHADOW v1 (15.12.2026)'
BAD = re.compile(r'\b(\d{1,3}) (\d{3}) (млн|млрд|трлн)\b')


def run(events, fe):
    rows = []
    for e in events:
        if not (e.get('feed_visible') is True or e.get('context_only')):
            continue
        t = e.get('title') or ''
        other = ' '.join(str(e.get(k) or '') for k in ('summary', 'title_orig', 'title_en', 'original_title', 'description'))
        for m in BAD.finditer(t):
            a, b, u = m.groups()
            if re.search(r'\b%s[,.]%s\s*(?:%s|million|billion|trillion|mln|bn)' % (a, b, u), other, re.I):
                rows.append({'id': e.get('id'), 'title': t[:130], 'индекс': e.get('severity'), 'сейчас': m.group(0),
                             'предложение': '%s,%s %s' % (a, b, u), 'основание': 'в описании или исходном тексте - дробное число'})
    return {'версия': VERSION, 'предложено': len(rows), 'карточки': rows}
