"""Регрессия ZAPORIZHZHIA_GEO_SHADOW перед решением о production (Мия FEED_AUDIT_1312_DAY п.7).
Офлайн, лента не трогается. Ожидания задала Мия: Запорожье - UA, Таганрог - RU, Тиграй - ET, Ормуз - IR;
страна упомянута, но не место события; координаты противоречат текстовой географии.
Запуск: python3 scripts/shadow_1212/regression/geo_zap_1312.py"""
import os, sys, json, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
SCR = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, SCR)
CASES = [
    ('Запорожье', 'Украина сообщает о 25 погибших в двух российских атаках на общественный транспорт — Запорожье', 'RU', 'UA'),
    ('Таганрог', 'Число погибших после атаки беспилотников увеличилось до 16 — Таганрог', 'RU', 'RU'),
    ('Тиграй', 'Голод и вооружённые столкновения усиливаются — Тиграй', '', 'ET'),
    ('Ормуз', 'Три танкера подорвались на минах — Ормузский пролив', 'US', 'IR'),
    ('упоминание не место', 'Россия обвинила Украину в срыве переговоров — Женева', 'RU', 'CH'),
    ('Газа', 'Израильский удар убил четверых — Газа', 'PS', 'PS'),
]
COORD = ('координаты против текста', 'Удар по автобусу, 20 погибших — Запорожье', 'UA', 47.21, 38.92)   # точка Таганрога


def main():
    spec = importlib.util.spec_from_file_location('zap', os.path.join(SCR, 'shadow_1212', 'pipeline', 'ZAPORIZHZHIA_GEO_SHADOW.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    res, ok = [], 0
    for name, t, cur, exp in CASES:
        r = m.run([{'id': name, 'title': t, 'summary': '', 'domain': 'geopolitics', 'country_code': cur, 'feed_visible': True}], None)
        row = (r.get('карточки') or [{}])[0] if r.get('карточки') else {}
        shadow_cc = (row.get('тень_по_словарю') or {}).get('страна') if row.get('решение') == 'исправить в тени' else cur
        conflict = row.get('решение') == 'конфликт мест, не исправлять'
        good = (shadow_cc == exp) or (exp == cur and not row)
        ok += good
        res.append({'случай': name, 'страна_в_ленте': cur, 'ожидание': exp, 'тень': shadow_cc,
                    'решение_тени': row.get('решение') or 'без изменения', 'конфликт': conflict, 'совпало': good})
    name, t, cur, lat, lng = COORD
    g = m._gaz('Запорожье')
    res.append({'случай': name, 'страна_в_ленте': cur, 'координаты_карточки': [lat, lng],
                'координаты_словаря': g.get('координаты'),
                'расхождение_км_грубо': round(((lat - g['координаты'][0]) ** 2 + (lng - g['координаты'][1]) ** 2) ** 0.5 * 111) if g.get('координаты') else None,
                'примечание': 'тень меняет только страну; точку карты не трогает - расхождение координат нужно проверять отдельно'})
    print(json.dumps({'совпало': ok, 'из': len(CASES), 'случаи': res}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
