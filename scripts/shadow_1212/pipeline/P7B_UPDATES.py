"""P7B_UPDATES: вариант B. Ведущая карточка группы и её индекс не меняются. Более свежие карточки группы
с бóльшими числами показываются отдельной строкой «Обновление: источник, время, числа» с происхождением.
Группа = видимая ведущая + скрытые с incident_of на неё + скрытые гигиеной «лимит темы» с тем же story_key.
Ограничения: числа разных публикаций не объединяются; индекс ведущей не заменяется; одинаковые числа
в разной записи (цифры/слова) - не рост; карточки с другим местом в заголовке - не обновление,
а признак ошибки группировки (отдельный список, не исправляется здесь)."""
import re
WN = {'один': 1, 'одного': 1, 'двое': 2, 'двоих': 2, 'два': 2, 'трое': 3, 'троих': 3, 'три': 3, 'четверо': 4, 'четверых': 4,
      'четырех': 4, 'четыре': 4, 'пятеро': 5, 'пятерых': 5, 'пять': 5, 'шесть': 6, 'семь': 7, 'восемь': 8, 'восьми': 8,
      'девять': 9, 'десять': 10}
K = re.compile(r'(\d[\d\s]*)\s*(?:\w+\s+){0,6}?(?:погиб|убит|жертв)|убива\w*\s+(\d[\d\s]*)', re.I)
KU = re.compile(r'(?:погибш\w*|жертв\w*)\s+(?:\w+\s+){0,8}?(?:возросл\w*|выросл\w*|увеличил\w*|достигл\w*|превысил\w*)\s+(?:до\s+)?(\d[\d\s]*)', re.I)
H = re.compile(r'(\d[\d\s]*)\s*(?:человек\w*\s+)?(?:[—-]\s*)?(?:пострадал|ранен|получили|обратились|госпитализ)|раня\w*\s+(\d[\d\s]*)', re.I)
HU = re.compile(r'(?:[Дд]о\s+(\d[\d\s]*)\s+выросл\w*\s+число\s+пострадавш)', re.I)
PLACE = re.compile(r'Киев|Харьков|Запорож|Таганрог|Искр|Барич|Одесс|Днепр|Белгород|Курск|Брянск|Сум[ыа]|Краснодар|Динск|Саров|Колумби|Тайз|Газ[аеуы]', re.I)

def wn(t):
    for w, v in WN.items():
        t = re.sub(r'\b' + w + r'\b', str(v), t, flags=re.I)
    return t
def nums(t):
    t = wn(t); i = lambda s: int(re.sub(r'\s', '', s))
    g = lambda m: i(next(x for x in m.groups() if x))
    k = [g(m) for m in K.finditer(t)] + [g(m) for m in KU.finditer(t)]
    h = [g(m) for m in H.finditer(t)] + [g(m) for m in HU.finditer(t)]
    return (max(k) if k else 0, max(h) if h else 0)
EVT = re.compile(r'удар|атак|погиб|убит|ранен|пострада|взрыв|обстрел|пожар', re.I)
def places(t):
    return {m.group(0).lower()[:5] for m in PLACE.finditer(t)}
def fs(e):
    return str(e.get('first_seen') or e.get('date') or '')

def run(events, fe):
    byid = {e.get('id'): e for e in events}
    G = {}
    for e in events:
        h = byid.get(e.get('incident_of'))
        if h and h.get('feed_visible'):
            G.setdefault(h['id'], [h]).append((e, 'склейка: ' + str(e.get('hide_reason'))))
    for e in events:
        if e.get('hide_reason') == 'hygiene' and any(x.get('detail') == 'лимит темы' for x in (e.get('hide_reasons') or [])):
            for hid, mem in G.items():
                if e.get('story_key') and e.get('story_key') == mem[0].get('story_key') and all(e is not m for m, _ in mem[1:]):
                    mem.append((e, 'лимит темы, тот же сюжет'))
    upd, grp_err = [], []
    for hid, mem in G.items():
        lead = mem[0]; kl, hl = nums(lead.get('title') or ''); pl = places(lead.get('title') or '')
        for e, why in mem[1:]:
            pe = places(e.get('title') or '')
            if pl and pe and not (pl & pe):
                grp_err.append({'ведущая': {'id': lead['id'], 'title': lead['title'][:110]}, 'член': {'id': e['id'], 'title': e['title'][:110]}, 'причина_связи': why})
                continue
            ke, he = nums(e.get('title') or '')
            if fs(e) >= fs(lead) and ke >= kl and he >= hl and (ke, he) != (kl, hl):
                upd.append({'группа': hid, 'ведущая': {'id': lead['id'], 'индекс': lead.get('severity'), 'источник': lead.get('source'), 'время': fs(lead)[:16], 'числа': [kl, hl], 'title': lead['title'][:110]},
                            'обновление': {'id': e['id'], 'источник': e.get('source'), 'время': fs(e)[:16], 'числа': [ke, he], 'title': e['title'][:110], 'скрыта': why},
                            'строка_B': 'Обновление: %s, %s - %s' % (e.get('source'), fs(e)[:16].replace('T', ' '), e['title'][:100]),
                            'состав_группы': [m['id'] for m, _ in mem[1:]]})
    return {'обновлений': len(upd), 'обновления': upd, 'ошибки_группировки': grp_err}
