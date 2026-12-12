"""BRAND_NAME: _title_polish переводит словарь предупреждений GDACS (orange/red/green/yellow/alert/warning)
во всех заголовках. Shadow: перевод цвета только для источников предупреждений (GDACS, Copernicus, CAP) или когда
за цветом идёт alert/warning; «Цвет + латинское имя с заглавной» вне них не переводится («Orange Moldova»).
Пакет сравнивает заголовок с исходным текстом: если в тексте имя (Orange Moldova), а в заголовке перевод - ошибка."""
import re
COL = {'Orange': r'оранжев\w*', 'Red': r'красн\w*', 'Green': r'зел[её]н\w*', 'Yellow': r'ж[её]лт\w*'}
ALERT_SRC = re.compile(r'GDACS|Copernicus|CAP\b', re.I)

def run(events, fe):
    rows = []
    for e in events:
        t = e.get('title') or ''; sm = e.get('summary') or ''
        for c, rx in COL.items():
            for m in re.finditer(r'\b' + c + r'\s+([A-Z][\w-]+)', sm):
                name = m.group(0)
                if re.search(rx + r'\s+' + re.escape(m.group(1)), t, re.I) and name not in t:
                    alert_ctx = bool(ALERT_SRC.search(str(e.get('source'))) or re.search(r'alert|warning', m.group(1), re.I))
                    rows.append({'id': e.get('id'), 'title': t[:140], 'источник': e.get('source'), 'имя_в_тексте': name,
                                 'контекст_предупреждения': alert_ctx,
                                 'заголовок_shadow': t if alert_ctx else re.sub(rx + r'\s+' + re.escape(m.group(1)), name, t, count=1, flags=re.I)[:140]})
    return {'изменений': sum(1 for r in rows if not r['контекст_предупреждения']), 'карточки': rows}
