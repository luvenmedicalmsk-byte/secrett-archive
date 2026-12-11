#!/usr/bin/env python3
"""INDEX_RULES_SHADOW_1012 (10.12.2026, решение Мии FEED_AUDIT_1012); production с 11.12.2026 (INDEX_RULES_APPLY_1112).
Shadow: предлагаемый индекс по 7 правилам классификации (завершение события, отчёт, военные пуски и удары,
дипломатия без последствий, личное состояние, локальный эпизод, ущерб без погибших).
Только журнал [INDEX-RULES-SHADOW] в логе прогона. events.json, формулы, история индексов не меняются.
Откат: удалить шаг «Индексы: правила 10.12 (Shadow)» в update-v2.yml."""
import re

def _txt(e):
    return ((e.get('title') or '') + ' ' + (e.get('summary') or '')).lower().replace('ё', 'е')

def _title(e):
    return (e.get('title') or '').lower().replace('ё', 'е')

TAG = 'INDEX-RULES-SHADOW'

# ───────────────────────── INDEX_RULES ─────────────────────────
# I1. Завершение события: вспышка или эпидемия объявлена завершённой.
_END_RE = re.compile(r'(завершил\w*|объявил\w* о (?:завершении|окончании)|объявлен\w* (?:завершенн|оконченн)|'
                     r'окончани\w* вспышк|конец вспышк|вспышк\w* (?:завершен|окончен|объявлен\w* завершенн)|declared over|'
                     r'end of (?:the )?outbreak)', re.I)
_OUTBREAK_RE = re.compile(r'вспышк|эпидеми|эбол|холер|оспа|outbreak|марбург|лихорадк', re.I)

# I2. Отчёт, исследование, обзор - не само событие.
_REPORT_T = re.compile(r'(?:^|[\s«"(])(отчет\w*|доклад\w*|исследовани\w*|обзор\w*|анализ ситуации|ключев\w* сообщени\w*|'
                       r'обновлени\w* ключевых|report|study|survey)', re.I)
_EVENT_HARD = re.compile(r'\b(погиб\w*|убит\w*|убива\w*|ранен\w*|удар\w*|атак\w*|обрушил\w*|взрыв\w*|затопил\w*|эвакуирова\w*)', re.I)

# I3. Военные пуски и удары: нижняя граница по типу события.
_BALLISTIC_LAUNCH = re.compile(r'(запуск\w*|запусти\w*|пуск\w*|выпусти\w*)\W+(?:\w+\W+){0,3}баллистическ\w* ракет', re.I)
_CITY_STRIKE = re.compile(r'(атаку\w*|атаковал\w*|удар\w*(?:\W+\w+){0,3}\W+по|обстрел\w*)\W+(?:\w+\W+){0,2}(киев\w*|харьков\w*|одесс\w*|днепр\w*|львов\w*|'
                          r'москв\w*|белгород\w*|тель-авив\w*|эр-рияд\w*|тегеран\w*|бейрут\w*)'
                          r'(?:\W+(?:\w+\W+){0,2}(баллистическ\w*|ракет\w*|дронами|бпла|крылат\w*))?', re.I)
_MIL_GUARD = re.compile(r'учени\w*|испытани\w* (?:прошл|запланир)|годовщин|памят|музе|историческ|1941|1944|фильм|игр[аы]', re.I)

# I4. Дипломатические заявления и резолюции без последствий.
_DIPLO = re.compile(r'(резолюци\w*|генассамбле\w*|генеральн\w* ассамбле\w*|призвал\w*|осудил\w*|выразил\w* обеспокоенн\w*|заявил\w* о необходимости)', re.I)
_CONSEQ = re.compile(r'(ввел\w* санкц|ввели санкц|эмбарго|вступ\w* в силу|выслал\w*|высылк|разорвал\w*|отозвал\w* посл|'
                     r'обязательн\w* к исполнению|совет безопасности (?:оон )?(?:принял|утвердил)|мандат|миротворц)', re.I)

# I4 исключение (решение Мии 10.12): заявления о предотвращении прямого военного столкновения, предупреждения
# о военной эскалации, угроза конфронтации между государствами или блоками - это риск-сигнал, потолок 48 не ставится.
_CONFRONT = re.compile(r'(прям\w*|непосредственн\w*) (?:военн\w* )?(столкновени|конфликт|противостояни|конфронтаци)|'
                       r'военн\w* (столкновени|конфронтаци|эскалаци)|эскалаци\w* (?:конфликт|войн|напряж)|'
                       r'угроз\w* (?:войн|военн|ядерн|конфронтаци|столкновени)|(?:нато|блок\w*) .{0,40}(столкновени|конфронтаци)|'
                       r'direct (?:military )?(?:clash|confrontation)|military escalation', re.I)

# I5. Личное состояние публичных лиц.
_WEALTH = re.compile(r'(состояни\w*|капитал\w*|богатств\w*)\W+(?:\w+\W+){0,8}(сократил\w*|вырос\w*|увеличил\w*|уменьшил\w*|потерял\w*|упал\w*)|'
                     r'(bloomberg billionaires|forbes|список миллиардеров|рейтинг\w* богатейш)', re.I)
_WEALTH_PERSON = re.compile(r'семь\w+ [а-яa-z]+|миллиардер|богатейш|маск\w*|безос\w*|трамп\w*|цукерберг\w*|дерипаск|потанин|forbes|billionaires', re.I)

# I6. Локальный эпизод: до 3 погибших, без военного удара и без массового бедствия.
_NUMWORD = {'один': 1, 'одна': 1, 'два': 2, 'две': 2, 'двое': 2, 'три': 3, 'трое': 3, 'четыре': 4, 'четверо': 4, 'пять': 5,
            'пятеро': 5, 'шесть': 6, 'шестеро': 6, 'семь': 7, 'семеро': 7, 'восемь': 8, 'девять': 9, 'десять': 10}
_DEATH_N = re.compile(r'(\d[\d\s]*|' + '|'.join(_NUMWORD) + r')\s+(?:человек\w*\s+)?(?:погиб\w*|убит\w*|жертв\w*|смерт\w*|умер\w*|тел)', re.I)
_DEATH_N2 = re.compile(r'(?:погиб\w*|убит\w*|жертв\w*|смерт\w*|умерл\w*)\s+(?:не менее |по меньшей мере |как минимум |более |свыше |около )?(\d[\d\s]*|'
                       + '|'.join(_NUMWORD) + r')', re.I)
_DEATH_ANY = re.compile(r'погиб\w*|убит\w*|жертв\w*|смерт\w*|умер\w*', re.I)
_MASS = re.compile(r'массов\w*|тысяч\w*|\bтыс\b|\bмлн\b|\d[\d\s]{2,}\s*(?:сем|дом|жител|человек|перемещ|пострадав|эвакуир)|сотни|сотен|миллион\w*|эпидеми|вспышк|голод|землетрясен|цунами|ураган|тайфун|циклон|наводнени\w* (?:в|на) |'
                   r'обстрел|удар\w* по|ракет|бпла|дрон|войн|теракт|взрыв', re.I)
_SINGLE = re.compile(r'(пожил\w*|женщин\w*|мужчин\w*|ребен\w*|подрост\w*|девочк\w*|мальчик\w*|человек) погиб\w*|погиб\w* (?:один|одна) ', re.I)

def _deaths(t):
    vals = []
    for rx in (_DEATH_N, _DEATH_N2):
        for m in rx.finditer(t):
            s = m.group(1).strip().replace(' ', '')
            v = _NUMWORD.get(s) if s in _NUMWORD else (int(s) if s.isdigit() else None)
            if v is not None:
                vals.append(v)
    return max(vals) if vals else None

# I7. Масштаб ущерба без погибших: пол disaster_scale не поднимает выше 82.
_DMG = re.compile(r'(повреж\w*|разруш\w*|затоплен\w*|затопил\w*)', re.I)

def index_rules(e):
    """Возвращает список (правило, новое значение, причина) - по приоритету первое применимое."""
    s = int(e.get('severity') or 0)
    t, ti = _txt(e), _title(e)
    out = []
    sd = e.get('severity_decision') or {}
    applied = [a.get('rule') for a in (sd.get('applied') or [])]
    canon = e.get('canon_type') or ''
    # I5 - личное состояние: шум
    if _WEALTH.search(ti) and _WEALTH_PERSON.search(ti):
        if s > 30:
            out.append(('I5_WEALTH', 30, 'личное состояние публичного лица без системного последствия: шум'))
        return out
    # I1 - завершение
    if _END_RE.search(ti) and _OUTBREAK_RE.search(ti):
        if s > 40:
            out.append(('I1_END', 40, 'событие объявлено завершённым: остаточный риск'))
        return out
    # I3 - военные пуски и удары (нижняя граница)
    if not _MIL_GUARD.search(ti):
        if _BALLISTIC_LAUNCH.search(ti) or re.search(r'баллистическ\w* ракет\w*\W+(?:\w+\W+){0,2}(запуск|пуск)', ti):
            if s < 62:
                out.append(('I3_LAUNCH', 62, 'пуск баллистических ракет: нижняя граница 62, штраф «мнение источника» не применяется'))
            return out
        if _CITY_STRIKE.search(ti) and re.search(r'баллистическ|ракет|бпла|дрон|крылат', ti):
            if s < 72:
                out.append(('I3_CITY_STRIKE', 72, 'ракетный или беспилотный удар по крупному городу: нижняя граница 72'))
            return out
    # I2 - отчёт
    # document_form=REPORT ненадёжен («...: отчет» - ссылка СМИ на чужую публикацию), поэтому нужен маркер в заголовке,
    # и не в роли ссылки на источник. Число погибших в отчёте за период («с момента», «с начала», «за год») - итог отчёта.
    _attr = re.search(r'[:—-]\s*(?:отчет|доклад|report)\s*$|согласно (?:отчет|доклад)|по данным (?:отчет|доклад)|сообщает (?:отчет|доклад)', ti)
    _cum = re.search(r'с момента|с начала|за (?:\d+ )?(?:год|месяц|недел)|в \d{4} году|за период', ti)
    if _REPORT_T.search(ti) and not _attr and (not _EVENT_HARD.search(ti) or _cum):
        if s > 64:
            out.append(('I2_REPORT', 64, 'отчёт, исследование или обзор: коридор 60-64, событие оценивается отдельно'))
        return out
    # I4 - дипломатия без последствий
    if _DIPLO.search(ti) and not _CONSEQ.search(t) and canon != 'Военные удары' \
            and not re.search(r'призвал\w* (?:\d+ )?(?:резервист|на служб|в арми|на сбор|на военн|призывник)', ti) \
            and not _CONFRONT.search(t):
        if s > 48:
            out.append(('I4_DIPLO', 48, 'заявление или резолюция без юридических последствий'))
        return out
    # I6 - локальный эпизод
    d = _deaths(ti)
    if d is None and _SINGLE.search(ti):
        d = 1
    if d is not None and 1 <= d <= 3 and not _MASS.search(ti) and canon != 'Военные удары':
        if s > 65:
            out.append(('I6_LOCAL', 65, 'локальный эпизод: погибших %d' % d))
        return out
    # I7 - масштаб ущерба без погибших (или до 3 погибших при массовом ущербе)
    if 'disaster_scale' in applied and (_DMG.search(ti) or re.search(r'пострадал', ti)) and (not _DEATH_ANY.search(ti) or (d is not None and d <= 3)):
        if s > 82:
            out.append(('I7_DAMAGE_NO_DEATHS', 82, 'пол по масштабу ущерба без погибших: не выше 82'))
        return out
    return out


# ───────────────────────── I8 RETRO (shadow) ─────────────────────────
# I8_RETRO_SHADOW_1112 (11.12.2026, Мия «Да делай»): считается отдельно от index_rules и только пишется в журнал,
# production-правила I1-I7 не затрагивает. Включение - I8_APPLY = True отдельным коммитом по решению Мии.
# I8 RETRO (11.12.2026): ретроспективное официальное обновление старого события - не новое бедствие.
from datetime import date

_MON = {'января': 1, 'февраля': 2, 'марта': 3, 'апреля': 4, 'мая': 5, 'июня': 6, 'июля': 7, 'августа': 8,
        'сентября': 9, 'октября': 10, 'ноября': 11, 'декабря': 12}
_DATE_RE = re.compile(r'\b(\d{1,2})\s+(' + '|'.join(_MON) + r')\b(?:\s+(\d{4}))?', re.I)
_STATUS_RE = re.compile(r'(признал\w*|объявил\w*|объявлен\w*)\W+(?:\S+\W+){0,10}?погибш\w*|'
                        r'пропавш\w* без вести\W+(?:\S+\W+){0,10}?погибш\w*|'
                        r'(пересмотр\w*|уточнил\w*|уточнен\w*)\W+(?:\S+\W+){0,4}?(числ\w* )?(жертв|погибш)', re.I)
_ORIGIN_RE = re.compile(r'(наводнени|землетрясени|оползн|циклон|тайфун|урага|цунами|пожар|катастроф|крушени|обрушени|взрыв)\w*', re.I)

def _ev_date(e):
    try:
        y, m, d = (e.get('date') or '')[:10].split('-'); return date(int(y), int(m), int(d))
    except Exception:
        return None

def retro_rule(e):
    """Потолок 65: в заголовке - ссылка на исходное событие старше 30 дней и официальное изменение статуса жертв,
    или явное признание пропавших погибшими. Индекс 65 и ниже не трогается."""
    s = int(e.get('severity') or 0)
    if s <= 65:
        return None
    ti = (e.get('title') or '').lower().replace('ё', 'е')
    ed = _ev_date(e)
    old_ref = False
    if ed:
        for m in _DATE_RE.finditer(ti):
            try:
                y = int(m.group(3)) if m.group(3) else ed.year
                rd = date(y, _MON[m.group(2).lower()], int(m.group(1)))
                if rd > ed and not m.group(3):
                    rd = date(ed.year - 1, rd.month, rd.day)
                if (ed - rd).days > 30:
                    old_ref = True
            except Exception:
                pass
    status = bool(_STATUS_RE.search(ti))
    declared = bool(re.search(r'(признал\w*|объявил\w*)\W+(?:\S+\W+){0,6}?погибшими', ti))
    if declared or (status and (old_ref or 'пропавш' in ti) and _ORIGIN_RE.search(ti)):
        return ('I8_RETRO', 65, 'ретроспективное официальное обновление по событию старше 30 дней: не новое бедствие')
    return None

I8_APPLY = False

# ── запуск ──
# INDEX_RULES_APPLY_1112 (11.12.2026, Мия: «Подтверждаю вывод INDEX_RULES в production»).
# APPLY=True - индекс записывается в docs/events.json после всех шагов конвейера (снимок стран, GRI и процессы
# уже посчитаны и не меняются). Запись в severity_decision.applied сохраняет прежнее значение.
# Предохранитель: если срабатываний больше MAX_CHANGES - ничего не пишется, только журнал.
# ОТКАТ: APPLY = False (1 строка).
APPLY = True
MAX_CHANGES = 30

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
            r = index_rules(e)
        except Exception as ex:
            print('[%s] ошибка правила: %s' % (TAG, ex)); continue
        if r:
            hits.append((e, r[0]))
    mode = 'APPLY' if APPLY else 'SHADOW'
    for e in ev:
        if e.get('alerts_only') is True or _SRC.search(str(e.get('source', ''))):
            continue
        try:
            rr = retro_rule(e)
        except Exception as ex:
            print('[%s] ошибка I8: %s' % (TAG, ex)); continue
        if rr:
            print('[%s] SHADOW %s %s -> %s | %s | %s | %s' % (TAG, rr[0], e.get('severity'), rr[1], e.get('domain'), 'лента' if e.get('feed_visible') is not False else 'скрыто', (e.get('title') or '')[:120]))
    if APPLY and len(hits) > MAX_CHANGES:
        print('[%s] ПРЕДОХРАНИТЕЛЬ: %d срабатываний больше %d - запись отменена, только журнал' % (TAG, len(hits), MAX_CHANGES))
        mode = 'SHADOW'
    for e, (rule, new, why) in hits:
        old = e.get('severity')
        print('[%s] %s %s %s -> %s | %s | %s | %s' % (TAG, mode, rule, old, new, e.get('domain'), 'лента' if e.get('feed_visible') is not False else 'скрыто', (e.get('title') or '')[:120]))
        if mode == 'APPLY':
            e['severity'] = new
            sd = e.get('severity_decision')
            if isinstance(sd, dict):
                sd.setdefault('applied', []).append({'rule': 'INDEX_RULES_1112:' + rule, 'type': 'cap' if new < (old or 0) else 'floor',
                                                     'from': old, 'to': new, 'delta': new - (old or 0), 'why': why})
                sd['final'] = new
    if mode == 'APPLY' and hits:
        tmp = P + '.idx1112.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        json.load(open(tmp, encoding='utf-8'))
        os.replace(tmp, P)
    print('[%s] итого: %d из %d записей (без предупреждений служб), режим %s' % (TAG, len(hits), len(ev), mode))
