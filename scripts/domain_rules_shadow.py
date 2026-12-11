#!/usr/bin/env python3
"""DOMAIN_RULES_SHADOW_1012 (10.12.2026, решение Мии FEED_AUDIT_1012); production с 11.12.2026 (DOMAIN_RULES_APPLY_1112).
Shadow: предлагаемый домен по 5 правилам (подстрока «сель» в Брюссель/карусель, денежно-кредитная политика,
кризис компании, радиационный инцидент с военным контуром, частная жизнь).
Только журнал [DOMAIN-RULES-SHADOW] в логе прогона. events.json и домены не меняются.
Откат: удалить шаг «Домены: правила 10.12 (Shadow)» в update-v2.yml."""
import re

def _txt(e):
    return ((e.get('title') or '') + ' ' + (e.get('summary') or '')).lower().replace('ё', 'е')

def _title(e):
    return (e.get('title') or '').lower().replace('ё', 'е')

TAG = 'DOMAIN-RULES-SHADOW'

# ───────────────────────── DOMAIN_RULES ─────────────────────────
# D1. Ложное природное бедствие из-за подстроки: «Брюс-СЕЛЬ», «Марсель» в _NAT_RE (сел[ьи]\b без левой границы).
_NAT_OLD = re.compile(r'землетрясени|афтершок|цунами|наводнени|паводок|ураган|тайфун|\bшторм|циклон|изверже|вулкан|оползен|сел[ьи]\b|лавин|засух|сейсм', re.I)
_NAT_NEW = re.compile(r'землетрясени|афтершок|цунами|наводнени|паводок|ураган|тайфун|\bшторм|циклон|изверже|вулкан|оползен|(?<![а-яa-z])сел[ьи]\b|лавин|засух|сейсм', re.I)

# D2. Денежно-кредитная политика и центробанки -> экономика.
_MONETARY = re.compile(r'федеральн\w* резервн\w*|\bфрс\b|центробанк\w*|центральн\w* банк\w*|\bецб\b|банк\w* англии|ключев\w* ставк\w*|'
                       r'учетн\w* ставк\w*|процентн\w* ставк\w*|денежно-кредитн\w*', re.I)
_GEO_HARD = re.compile(r'санкц|войн|удар|ракет|армия|войск|нато|переговор\w* о мире|заморозк\w* актив|резерв\w* росси', re.I)

# D3. Кризис компании или отрасли -> экономика.
_AIRLINES = re.compile(r'spicejet|indigo|air india|аэрофлот|победа|s7|ютэйр|lufthansa|ryanair|easyjet|boeing|airbus|авиакомпани\w*|авиаперевозчик\w*', re.I)
_BIZ_CRISIS = re.compile(r'кризис|банкрот|долг\w*|убыт\w*|увольнен|сокращ\w* рейс|отмен\w* рейс|задолженност|регулятор|dgca', re.I)

# D4. Радиационный инцидент + военный объект или разведка -> геополитика.
_RAD = re.compile(r'радиацион\w*|радиоактив\w*|ядерн\w* (?:авари|инцидент|взрыв)|авари\w* в сарове|сарове', re.I)
_MILOBJ = re.compile(r'разведк\w*|ввс|военн\w*|самолет\w* (?:радиационной )?разведки|constant phoenix|wc-135|министерств\w* оборон|пентагон', re.I)

# D5. Частная жизнь, соседи, бытовое право -> социум.
_PRIVACY = re.compile(r'неприкосновенност\w* частной жизни|частн\w* жизн\w*|видеонаблюдени\w*|соседн\w* участ\w*|персональн\w* данн\w* (?:соседей|граждан)', re.I)
_ECON_HARD = re.compile(r'штраф\w* (?:для )?(?:компани|бизнес)|налог|пошлин|рынок|продаж|выручк|инвест', re.I)

def domain_rules(e):
    dom = e.get('domain')
    t, ti = _txt(e), _title(e)
    trace = ((e.get('domain_decision') or {}).get('trace') or [])
    # D1
    if dom == 'climate':
        w3 = [x for x in trace if x.get('stage') == 'W3_domain_fix' and x.get('to') == 'climate']
        if w3 and _NAT_OLD.search(t) and not _NAT_NEW.search(t):
            return ('D1_NAT_SUBSTRING', w3[-1].get('from') or 'geopolitics',
                    'природное бедствие найдено только как подстрока («Брюссель», «Марсель»): возврат домена до W3')
    # D2
    if dom in ('geopolitics', 'social') and _MONETARY.search(ti) and not _GEO_HARD.search(t):
        return ('D2_MONETARY', 'economy', 'денежно-кредитная политика и центробанки')
    # D3
    if dom in ('geopolitics', 'climate', 'social') and _AIRLINES.search(t) and _BIZ_CRISIS.search(t) and not _GEO_HARD.search(t) \
            and not re.search(r'погиб|катастроф|разбил|крушени|аварийн\w* посад', t):
        return ('D3_BIZ_CRISIS', 'economy', 'кризис компании или отрасли (авиаперевозчик)')
    # D4
    if dom in ('social', 'climate', 'economy') and _RAD.search(t) and _MILOBJ.search(t):
        return ('D4_RAD_MIL', 'geopolitics', 'радиационный инцидент с военным или разведывательным контуром')
    # D5
    if dom in ('economy', 'technology', 'geopolitics') and _PRIVACY.search(t) and not _ECON_HARD.search(ti):
        return ('D5_PRIVACY', 'social', 'частная жизнь и бытовое право')
    return None

# ── запуск ──
# DOMAIN_RULES_APPLY_1112 (11.12.2026, Мия: «Подтверждаю вывод ... DOMAIN_RULES ... отдельным коммитом»).
# APPLY=True - домен записывается в docs/events.json после всех шагов конвейера; прежний домен сохраняется
# в domain_decision.trace (stage DOMAIN_RULES_1112). Предохранитель: больше MAX_CHANGES - только журнал.
# ОТКАТ: APPLY = False (1 строка).
APPLY = True
MAX_CHANGES = 20
# F4 TRACE_INTEGRITY_1112 (11.12.2026, решение Мии: «F4 - разрешаю production»): только журнал domain_decision,
# домены не меняются (replay: 0 изменений). ОТКАТ: TRACE_INTEGRITY_APPLY = False (1 строка).
TRACE_INTEGRITY_APPLY = True

if __name__ == '__main__':
    import json, sys, os
    _SRC = re.compile(r'\bCAP\b|^GDACS(?:/|\s|$)|^Copernicus\s+EMS$|^MGM\b', re.I)
    P = 'docs/events.json'
    try:
        d = json.load(open(P, encoding='utf-8'))
    except Exception as ex:
        print('[%s] нет docs/events.json: %s' % (TAG, ex)); sys.exit(0)
    ev = d.get('events', d) if isinstance(d, dict) else d
    hits = []
    for e in ev:
        if e.get('alerts_only') is True or _SRC.search(str(e.get('source', ''))):
            continue
        try:
            r = domain_rules(e)
        except Exception as ex:
            print('[%s] ошибка правила: %s' % (TAG, ex)); continue
        if r and r[1] != e.get('domain'):
            hits.append((e, r))
    mode = 'APPLY' if APPLY else 'SHADOW'
    if APPLY and len(hits) > MAX_CHANGES:
        print('[%s] ПРЕДОХРАНИТЕЛЬ: %d срабатываний больше %d - запись отменена, только журнал' % (TAG, len(hits), MAX_CHANGES))
        mode = 'SHADOW'
    for e, (rule, new, why) in hits:
        old = e.get('domain')
        print('[%s] %s %s %s -> %s | %s | %s' % (TAG, mode, rule, old, new, 'лента' if e.get('feed_visible') is not False else 'скрыто', (e.get('title') or '')[:120]))
        if mode == 'APPLY':
            e['domain'] = new
            if '_dom_at' in e:
                e['_dom_at'] = new
            dd = e.get('domain_decision')
            if isinstance(dd, dict):
                dd.setdefault('trace', []).append({'stage': 'DOMAIN_RULES_1112', 'rule': rule, 'from': old, 'to': new, 'why': why})
                if TRACE_INTEGRITY_APPLY:
                    # F4 TRACE_INTEGRITY_1112: final - итог основного конвейера, не переписывается;
                    # published / last_writer / stale описывают фактически опубликованный домен.
                    dd['published'] = new
                    dd['published_at'] = 'domain_rules'
                    dd['last_writer'] = dd['writer'] = 'DOMAIN_RULES_1112'
                    if new != dd.get('final'):
                        dd['stale'] = True
                    else:
                        dd.pop('stale', None)
                else:
                    dd['final'] = new
                    if 'published' in dd:
                        dd['published'] = new
    if mode == 'APPLY' and hits:
        tmp = P + '.dom1112.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        json.load(open(tmp, encoding='utf-8'))
        os.replace(tmp, P)
    print('[%s] итого: %d из %d записей (без предупреждений служб), режим %s' % (TAG, len(hits), len(ev), mode))
