"""HAZARD_CASUALTY_INTERACTION_SHADOW (14.12.2026, Мия, решение по отчёту 14.12). Только shadow.
Ветка «массовая гибель ↑» не отключается, порядок production-правил, _hazard_scale, формулы и пороги не меняются.

Проблема: в гигиене ленты две ветки используют одно и то же число погибших в разные стороны.
«Масштаб ЧС» (_hazard_scale) учитывает погибших в оценке и может опустить индекс до оценки + 8;
следующая ветка «массовая гибель ↑» по тем же погибшим поднимает индекс до нижней границы (68 / 80 / 84).
Пример: «По меньшей мере 61 человек погиб после землетрясения в Китае» - 83 → 74 → 80.

Для каждой карточки, где работают обе ветки (природная ЧС в климате с погибшими), пакет показывает:
  - какие показатели используют обе ветки (погибшие: масштаб ЧС - заголовок и начало текста, нижняя граница - заголовок);
  - вклад каждой ветки: шаг масштаба ЧС и шаг нижней границы;
  - что будет при однократном учёте погибших - 3 варианта:
      O1 «погибшие только в масштабе ЧС» - нижняя граница не применяется, если масштаб ЧС уже учёл тех же погибших;
      O2 «погибшие только в нижней границе» - масштаб ЧС считается без вклада погибших, нижняя граница как сейчас;
      O3 «непрерывный масштаб ЧС, погибшие один раз» - непрерывный вклад погибших (направление HAZARD_SCALE_DEATHS v2),
         нижняя граница не применяется к тем же погибшим;
      O4 «непрерывный масштаб ЧС + нижняя граница как предохранитель» - обе оценки считаются независимо,
         итог - большая из них (не сумма): погибшие не складываются, но и обоснованная граница не теряется.
Важно: сейчас ветки тоже не складываются (итог = большее из «после масштаба ЧС» и нижней границы). Двойной учёт
здесь - это два противоположных вывода из одного числа: масштаб ЧС режет индекс вниз из-за низкого вклада
погибших, нижняя граница по тем же погибшим поднимает обратно.
  - не исчезает ли обоснованное повышение: если сейчас нижняя граница поднимает карточку с 50+ погибшими,
    а вариант опускает её ниже - это помечается.
Плюс контроль: карточки с погибшими вне климата (ветка масштаба ЧС к ним не применяется) - чтобы видеть,
что однократный учёт их не затрагивает."""
import contextlib
import copy
import importlib.util
import io
import os
import re

VERSION = 'HAZARD_CASUALTY_INTERACTION_SHADOW v2 (14.12.2026, три механизма)'
# v2 (решение Мии 14.12, вечер): третий механизм - sev_post_hyg_0511 (поздний пол после гигиены).
# Контроль: «Сильные землетрясения ударили по северо-западному Китаю» (61 погибший) 85 → 74 → 85 в каждом прогоне.
# Для каждой карточки: что делает sev_post_hyg_0511 после действующей гигиены и после O4, по какому основанию,
# не повторяет ли он повышение, уже обеспеченное другим механизмом. Фон и агрегаты - общий механизм S1.
# sev_post_hyg_0511 не включается в общую дедупликацию, порядок и ограничения production не меняются.
# Белгород - другая пара правил (strike_weight / sev_caps_0411), разбирается в SEV_RULE_CONFLICT_SHADOW.


def _deaths_mod():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'HAZARD_SCALE_DEATHS_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_hz_deaths_for_interaction', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _post(fe, e, sev):
    """sev_post_hyg_0511 на копии: (индекс после, основание или None)."""
    x = copy.deepcopy(e)
    x['severity'] = sev
    sd = x.setdefault('severity_decision', {})
    n0 = len(sd.get('applied') or [])
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        fe._sev_post_hyg_0511([x])
    new = (x.get('severity_decision') or {}).get('applied') or []
    rows = [a for a in new[n0:] if isinstance(a, dict) and a.get('rule') in ('sev_post_hyg_0511', 'sev_caps_0411')]
    return x.get('severity'), [(a.get('rule'), a.get('from'), a.get('to'), a.get('why')) for a in rows]


def run(events, fe):
    hd = _deaths_mod()
    rows, outside = [], 0
    for e in events:
        if e.get('alerts_only'):
            continue
        title = e.get('title') or ''
        t = title + ' ' + (e.get('summary') or '')[:600]
        tc, tt, agg = hd.clean(fe, title, t)
        in_scope = e.get('domain') == 'climate' and fe._HZ_KIND.search(title) and fe._hazard_scale(tc) is not None
        d_title = (fe._hyg_deaths(tt) or 0) if not agg else 0
        if not in_scope:
            if d_title and e.get('feed_visible'):
                outside += 1
            continue
        d_text = fe._hyg_deaths(tc) or 0
        if not (d_text or d_title):
            continue
        cur = e.get('severity_hygiene_first_from')
        src = 'severity_hygiene_first_from'
        if cur is None:
            tr = e.get('severity_hygiene_trace') or []
            cur = tr[0]['from'] if tr else e.get('severity_hygiene_from', e.get('severity'))
            src = 'trace' if tr else 'severity_hygiene_from (может быть результатом первой ветки)'
        hz, _ = hd.score(fe, tc, 'действующий')
        after_hz, _ = hd.clamp(cur, hz)
        now_final, floor = hd.death_floor(fe, title, after_hz)
        # O1: погибшие только в масштабе ЧС
        o1 = after_hz
        # O2: погибшие только в нижней границе
        hz0 = min(hd.base_without_deaths(fe, tc), 84)
        o2_hz, _ = hd.clamp(cur, hz0)
        o2, _ = hd.death_floor(fe, title, o2_hz)
        # O3: непрерывный масштаб ЧС, нижняя граница не к тем же погибшим
        hzc, _ = hd.score(fe, tc, 'непрерывный')
        o3, _ = hd.clamp(cur, hzc)
        o4, _o4w = hd.o4(fe, title, tc, tt, agg, cur)
        p_now, p_now_rows = _post(fe, e, now_final)
        p_o4, p_o4_rows = _post(fe, e, o4)
        vm = fe._U7_VIOLENT.search(title)
        post_why = ' | '.join(str(r[3]) for r in p_now_rows if r[0] == 'sev_post_hyg_0511')
        if not post_why and p_now > now_final:
            # повтор не записан в журнал копии (запись уже есть - дедупликация журнала); основание - тем же полом
            _uf, _uw = fe._u7_floor(e, title)
            _mf, _mw = fe._m5_floor(title)
            post_why = 'пол: ' + (_uw if _uf >= _mf else _mw) if max(_uf, _mf) >= p_now else 'пол sev_post_hyg_0511 (основание в журнале карточки)'
        just = bool(floor and floor >= 80 and now_final > after_hz)
        rows.append({'id': e.get('id'), 'title': title[:140], 'видима': bool(e.get('feed_visible')),
                     'общие_показатели': {'погибших_для_масштаба_ЧС': d_text, 'погибших_для_нижней_границы': d_title,
                                          'одно_и_то_же_число': d_text == d_title and d_text > 0},
                     'индекс_до_гигиены': cur, 'источник_исходного_индекса': src,
                     'вклад_масштаба_ЧС': {'оценка': hz, 'коридор': [hz - 4, hz + 8], 'шаг': [cur, after_hz]},
                     'вклад_нижней_границы': {'граница': floor, 'шаг': [after_hz, now_final] if now_final != after_hz else None},
                     'как_сейчас': now_final,
                     'O1_только_масштаб_ЧС': o1, 'O2_только_нижняя_граница': o2, 'O3_непрерывный_один_раз': o3,
                     'O4_непрерывный_и_граница_без_сложения': o4,
                     'третий_механизм_sev_post_hyg_0511': {
                         'после_действующей_гигиены': p_now, 'шаги': p_now_rows,
                         'после_O4': p_o4, 'шаги_после_O4': p_o4_rows,
                         'основание': post_why or None,
                         'слово_насилия_в_заголовке': vm.group(0) if vm else None,
                         'почему': ('природная ЧС распознана как насилие: слово «%s» в заголовке совпало с признаком удара/атаки (_U7_VIOLENT), '
                                    'и правило ставит пол «гибель людей» по полосам насильственной гибели' % vm.group(0)) if (vm and 'гибель людей' in post_why) else None,
                         'не_видит_гигиену': bool(post_why and p_now != now_final),
                         'повторное_повышение_уже_обеспечено': bool('гибель людей' in post_why and d_text and p_now > now_final)},
                     'агрегированная_статистика': agg,
                     'обоснованное_повышение_исчезает': {k: just and v < now_final for k, v in
                                                         (('O1', o1), ('O2', o2), ('O3', o3), ('O4', o4))},
                     'двойной_учёт_сейчас': bool(floor and now_final != after_hz and d_text)})
    return {'версия': VERSION, 'карточек_с_обеими_ветками': len(rows),
            'двойной_учёт_сейчас': sum(1 for r in rows if r['двойной_учёт_сейчас']),
            'видимых_вне_климата_с_погибшими_не_затронуты': outside,
            'третий_механизм_поднимает': sum(1 for r in rows if r['третий_механизм_sev_post_hyg_0511']['основание']),
            'третий_механизм_насилие_вместо_ЧС': sum(1 for r in rows if r['третий_механизм_sev_post_hyg_0511']['почему']),
            'исчезает_обоснованное_повышение': {k: sum(1 for r in rows if r['обоснованное_повышение_исчезает'][k]) for k in ('O1', 'O2', 'O3', 'O4')},
            'карточки': sorted(rows, key=lambda r: -(r['общие_показатели']['погибших_для_масштаба_ЧС'] or 0))}
