"""STATEMENT_TITLE_INDEX_SHADOW (15.12.2026, Мия, п.2 после разбора «Зеленский 92»). Только shadow: индекс, формулы,
INDEX_RULES в production не меняются.

Правило-кандидат: у заявления (классы S1-S4 из STATEMENT_BASE_INDEX_SHADOW - сводка за период, пересказ прошлого,
заявление о ходе войны, оценка стороны) база считается по заголовку. Сводки чисел за период и упоминания прошлых
событий из текста базу не поднимают. Применяется, только если в заголовке нет слов высокой тяжести, а текст поднял
оценку на 10 пунктов и больше. Предложение: индекс минус вклад текста, не ниже оценки по заголовку."""
import importlib.util
import os

VERSION = 'STATEMENT_TITLE_INDEX_SHADOW v1 (15.12.2026)'


def _sb():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'STATEMENT_BASE_INDEX_SHADOW.py')
    spec = importlib.util.spec_from_file_location('_sb_for_title_idx', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(events, fe):
    if fe is None:
        return {'версия': VERSION, 'ошибка': 'нет модуля конвейера'}
    sb = _sb()
    rows = []
    for e in events:
        if not (e.get('feed_visible') is True or e.get('context_only')):
            continue
        if e.get('alerts_only') or e.get('_sev_route') not in (None, 'news'):
            continue
        cls = sb.classify(e)
        if not cls:
            continue
        t, s = e.get('title') or '', e.get('summary') or ''
        try:
            est_t = fe.estimate_severity(t, '', e.get('source_bias') or 0, e.get('source_weight') or 1.0)
            est_f = fe.estimate_severity(t, s, e.get('source_bias') or 0, e.get('source_weight') or 1.0)
        except Exception:
            continue
        if not isinstance(est_t, (int, float)) or not isinstance(est_f, (int, float)) or est_f - est_t < 10:
            continue
        if sb._hits(fe, t):
            continue
        cur = e.get('severity')
        try:
            cur = int(cur)
        except Exception:
            continue
        prop = max(int(est_t), cur - int(est_f - est_t))
        if prop >= cur:
            continue
        rows.append({'id': e.get('id'), 'title': t[:130], 'лента': e.get('feed_visible') is True, 'класс': cls,
                     'индекс': cur, 'предложение': prop, 'по_заголовку': est_t, 'по_тексту': est_f,
                     'вклад_текста': int(est_f - est_t), 'слова_тяжести_в_тексте': sb._hits(fe, s)})
    rows.sort(key=lambda r: -r['индекс'])
    return {'версия': VERSION, 'предложено': len(rows), 'в_ленте': sum(1 for r in rows if r['лента']), 'карточки': rows}
