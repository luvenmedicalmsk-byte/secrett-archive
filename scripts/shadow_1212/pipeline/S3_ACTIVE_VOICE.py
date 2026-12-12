"""S3_ACTIVE_VOICE: счётчик жертв заголовка (_cf_counts) понимает действительный залог:
«ранили N человек», «убил(а/и) N человек», «убили (одного) пожарного/человека» (единственное число
объекта без числительного = 1, отдельный признак), «унёс(ла) жизнь/жизни N» (только N < 1000).
«где/когда/который … убил N человек» - прошлое, не считается. «убили или ранили N» - N пострадавших,
погибшим не присваивается. Числительные словами - НЕ в этом пакете. Доменная область casualty_floor не меняется:
пакет показывает только разбор чисел и пол, который получился бы при тех же условиях применения."""
import re

def s3(t):
    t = re.sub(r'(?:где|когда|котор\w+)\s+(?:\w+\s+){0,2}убил\w*\s+\d[\d\s]*\s*человек', ' [прошлое] ', t, flags=re.I)
    t = re.sub(r'убил[аио]?\s+или\s+ранил[аио]?\s+(\d[\d\s]*)', r'\1 человек пострадали', t, flags=re.I)
    t = re.sub(r'ранил[аио]?\s+(около\s+|более\s+|свыше\s+)?(\d[\d\s]*)\s*человек', lambda m: (m.group(1) or '') + m.group(2) + ' человек ранены', t, flags=re.I)
    t = re.sub(r'(?<!\w)убил[аио]?\s+(около\s+|более\s+)?(\d[\d\s]*)\s*человек', lambda m: (m.group(1) or '') + m.group(2) + ' человек погибли', t, flags=re.I)
    t = re.sub(r'(?<!\w)убил[аио]?\s+(?:как минимум\s+)?(?:одного\s+)?(пожарного|человека|спасателя|полицейского|военного|журналиста)\b', r'1 погибший', t, flags=re.I)
    t = re.sub(r'унес(?:ла|ли|ло)?\s+жизнь\s+(?:как минимум\s+)?(?:одного\s+)?(пожарного|человека)', r'1 погибший', t, flags=re.I)
    t = re.sub(r'унес(?:ла|ли|ло)?\s+жизни\s+(\d{1,3})\s+человек', r'\1 человек погибли', t, flags=re.I)
    return t

def run(events, fe):
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        t3 = s3(t)
        if t3 == t:
            continue
        c0, c3 = fe._cf_counts(t), fe._cf_counts(t3)
        if c0 == c3:
            continue
        fl = 0
        for edge, v in fe._CF_DEATH_BANDS:
            if c3[0] >= edge: fl = v; break
        for edge, v in fe._CF_HURT_BANDS:
            if c3[1] >= edge: fl = max(fl, v); break
        sd = e.get('severity_decision') or {}
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'домен': e.get('domain'),
                     'индекс': e.get('severity'), 'жертвы_было': c0, 'жертвы_shadow': c3, 'пол_по_жертвам_shadow': fl,
                     'casualty_floor_применим_по_домену': e.get('domain') == 'geopolitics',
                     'единственное_без_числительного': bool(re.search(r'убил\w*\s+(?:как минимум\s+)?(?:одного\s+)?(?:пожарного|человека|спасателя|полицейского|военного|журналиста)\b|унес\w*\s+жизнь', t, re.I)),
                     'lineage': {'база': sd.get('base'), 'правила': [(a.get('rule'), a.get('from'), a.get('to')) for a in (sd.get('applied') or [])], 'итог': sd.get('final')}})
    return {'изменений': len(rows), 'карточки': rows}
