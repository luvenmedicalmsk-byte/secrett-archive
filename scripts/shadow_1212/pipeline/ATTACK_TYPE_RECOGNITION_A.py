"""ATTACK_TYPE_RECOGNITION_SHADOW_A (13.12.2026, Мия FEED_AUDIT_1312_MORNING, п.6). Уровень A - распознавание.
Только отчёт: формулы, casualty_floor и его область (геополитика + событие) не меняются.

Признак удара в конвейере (_SW_STRIKE) не видит атаку, названную через тип оружия: «ракетная и беспилотная
атака на Таганрог», «ракетная атака на Харьков», «удар ракетами и беспилотниками по Одессе», «ракетно-дроновая
атака», «комбинированная атака». Тень распознаёт тип атаки без опоры на слово «удар»:
- прилагательное типа (ракетн, беспилотн, дронов, ракетно-дронов, комбинированн, массированн) + «атака/удар»
  + цель («на»/«по»);
- «атака/удар» + орудие (ракетами, дронами, беспилотниками, БПЛА) + цель.
Упоминание ракеты или БПЛА без атаки на цель признаком не считается; угроза/риск/возможность атаки без
совершённого действия - тоже. Число запущенных/сбитых аппаратов
(«более 600 БПЛА летели», «сбиты 40 дронов») отделяется от последствий и в жертвы не идёт.
По каждой карточке: тип атаки, условия casualty_floor (как в конвейере), жертвы текущим и расширенным
счётчиком (из CASUALTY_DOMAIN_SHADOW), и разложение разницы индекса по компонентам:
только распознавание / только счётчик / оба вместе."""
import os, re, importlib.util

ATTACK = re.compile(
    r'(?P<kind>ракетно-(?:дронов|беспилотн)\w*|(?:ракетн|беспилотн|дронов|комбинированн|массированн)\w*'
    r'(?:\s+и\s+(?:ракетн|беспилотн|дронов)\w*)?)\s+(?:атак|удар|налёт|налет)\w*\s+(?:на|по)\s+\S'
    r'|(?:атак|удар)\w*\s+(?P<tool>ракетами|дронами|беспилотниками|БПЛА|баллистическ\w+ ракетами)'
    r'(?:\s+и\s+(?:ракетами|дронами|беспилотниками|БПЛА))?\s+(?:на|по)\s+\S', re.I)
LAUNCH = re.compile(r'(\d[\d\s]{0,6})\s*(?:БПЛА|дрон\w*|беспилотник\w*|ракет\w*)\s+(?:летел\w*|запущ\w*|выпущ\w*|сбит\w*|перехвач\w*|уничтож\w*|подавл\w*)'
                    r'|(?:сбит\w*|перехвач\w*|уничтож\w*)\s+(\d[\d\s]{0,6})\s*(?:БПЛА|дрон\w*|беспилотник\w*|ракет\w*)', re.I)


def _cd():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'CASUALTY_DOMAIN_SHADOW.py')
    spec = importlib.util.spec_from_file_location('sh_cd_for_atk', p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


THREAT = re.compile(r'угроз\w*|риск\w*|возможн\w*|может|могут|планир\w*|готов\w*|опасени\w*|предупрежда\w*|сценари\w*', re.I)


def _kind(m):
    k = (m.group('kind') or m.group('tool') or '').lower()
    full = m.group(0).lower()
    if re.search(r'ракет', full) and re.search(r'дрон|беспилот|бпла', full):
        return 'комбинированная'
    if 'комбинир' in k or ' и ' in k or 'ракетно-' in k:
        return 'комбинированная'
    if 'ракет' in k or 'баллист' in k:
        return 'ракетная'
    if 'беспилот' in k or 'дрон' in k or 'бпла' in k:
        return 'беспилотная'
    if 'массир' in k:
        return 'массированная'
    return k


def run(events, fe):
    cd = _cd()
    s3 = cd._load_s3()
    rows = []
    for e in events:
        if e.get('alerts_only'):
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        m = ATTACK.search(t) or ATTACK.search(s[:400])
        if not m:
            continue
        if THREAT.search(t) and not fe._SW_ACTED.search(t):
            continue     # «угроза ракетной атаки», «может последовать удар» - не событие
        sw_now = bool(fe._SW_STRIKE.search(t + ' ' + s))
        acted = bool(fe._SW_ACTED.search(t))
        talk = bool(fe._SW_TALK.search(t) and not fe._SW_CLAIM.search(t))
        fc = bool(fe._HS_FCAST.search(t))
        geo_ok = e.get('domain') == 'geopolitics' and e.get('sic_class') in (None, '', 'EVENT')
        c_now = fe._cf_counts(t)
        c_wide = cd._wide(fe, t, fe._cf_counts(s3(t)))
        f_now, f_wide = cd._floor(fe, c_now), cd._floor(fe, c_wide)
        cur = e.get('severity') or 0
        ap = (e.get('severity_decision') or {}).get('applied') or []
        has_cf = any(isinstance(a, dict) and a.get('rule') == 'casualty_floor' for a in ap)
        base_ok = geo_ok and acted and not talk and not fc and not has_cf
        # разложение: условия пола как в конвейере; распознавание добавляет признак удара
        only_recog = max(cur, f_now) if (base_ok and not sw_now) else cur
        only_count = max(cur, f_wide) if (base_ok and sw_now) else cur
        both = max(cur, f_wide) if base_ok else cur
        launched = [int(re.sub(r'\D', '', g)) for x in LAUNCH.finditer(t + ' ' + s[:400]) for g in x.groups() if g and re.sub(r'\D', '', g)]
        rows.append({'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'домен': e.get('domain'),
                     'тип_атаки': _kind(m), 'фраза': m.group(0)[:80], 'признак_удара_в_конвейере': sw_now,
                     'распознано_только_тенью': not sw_now,
                     'условия_пола': {'геополитика_и_событие': geo_ok, 'совершённое_действие': acted,
                                      'не_заявление': not talk, 'не_прогноз': not fc, 'пол_уже_применён': has_cf},
                     'жертвы_счётчик': c_now, 'жертвы_расширенный': c_wide,
                     'запущено_или_сбито_не_последствия': launched[:5],
                     'индекс': cur,
                     'разложение': {'только_распознавание': only_recog - cur, 'только_счётчик': only_count - cur,
                                    'оба': both - cur},
                     'индекс_shadow': both})
    new = [r for r in rows if r['распознано_только_тенью']]
    return {'карточек_с_атакой': len(rows), 'распознано_только_тенью': len(new),
            'индекс_поднялся_бы': sum(1 for r in rows if r['индекс_shadow'] > r['индекс']),
            'контроль_Таганрог': next(({'индекс': r['индекс'], 'shadow': r['индекс_shadow'], 'разложение': r['разложение'],
                                        'жертвы_счётчик': r['жертвы_счётчик'], 'жертвы_расширенный': r['жертвы_расширенный']}
                                       for r in rows if 'Таганрог' in r['title'] and 'увеличилось до 16' in r['title']), 'нет в ленте'),
            'карточки': sorted(rows, key=lambda r: (not r['распознано_только_тенью'], -(r['индекс_shadow'] - r['индекс'])))}
