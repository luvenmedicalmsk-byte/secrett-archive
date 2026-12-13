"""SOCIAL_FIRE_DEFAULT_SHADOW (13.12.2026, Мия FEED_AUDIT_1312_MORNING, решение 3, п.1). Только отчёт.

Дополняет FIRE_GUARD_DOMAIN_SHADOW: там домен берётся из полного текста, а здесь - бытовые пожары, где других
доменных слов нет и detect_domain снова даёт climate (Кировский район, Павелецкий вокзал). Для них - social
по умолчанию, только при всех условиях:
1) подтверждён реальный пожар (пожар/горел/возгорание как свершившееся) в здании, помещении, транспорте или на объекте;
2) нет природного контекста (лес, растительность, природные территории, гектары, тундра, торф, степь);
3) нет признаков промышленной аварии или технологического инцидента (завод, цех, НПЗ, нефтебаза, склад
   ГСМ, химическ…, ТЭЦ, подстанция, АЭС, ядерн…, газопровод, резервуар, шахта) - такие остаются вне правила;
4) тип отклонён fire-guard именно по природному контексту (canon_reason = fire-guard), а не из-за нехватки
   данных: в тексте должно быть место пожара; новость о награде за спасение на пожаре событием пожара
   не считается (Токаев наградил полицейских, «спас двоих детей из огня … наградили»);
5) домен ставили только правила по ключевым словам (CLASSIFIER, S44_reclass), решения аудитов не перебиваются.
Слово «пожар» само по себе ничего не решает."""
import re

FIRE_FACT = re.compile(r'пожар\w*|возгоран\w*|загорел\w*|горел\w*|горит|сгорел\w*|охвачен\w* огн\w*', re.I)
PLACE = re.compile(r'здани\w*|дом[еау]?\b|домов\w*|жил\w+ дом\w*|квартир\w*|подъезд\w*|общежити\w*|ТЦ\b|торгов\w+ центр\w*|'
                   r'рын\w*|магазин\w*|кафе|ресторан\w*|гостиниц\w*|отел\w*|школ\w*|больниц\w*|детск\w+ сад\w*|офис\w*|'
                   r'вокзал\w*|метро|автобус\w*|троллейбус\w*|поезд\w*|вагон\w*|электрич\w*|автомобил\w*|машин\w*|'
                   r'тоннел\w*|туннел\w*|ангар\w*|мастерск\w*|гараж\w*|бан[ияе]\b|дач\w*|частн\w+ дом\w*|сарай\w*|'
                   r'самол[её]т\w*|судн\w*|паром\w*', re.I)   # район и улица - не место пожара (строго)
NATURE = re.compile(r'лес\w*|растительност\w*|трав\w*|камыш\w*|тундр\w*|степ[ьи]\w*|природн\w*|гектар\w*|торф\w*|'
                    r'заповедник\w*|нацпарк\w*|национальн\w+ парк\w*|саванн\w*|Амазон\w*|сухост\w*', re.I)
INDUSTRY = re.compile(r'завод\w*|цех\w*|НПЗ|нефтебаз\w*|нефтеперераб\w*|склад\w* ГСМ|химическ\w*|ТЭЦ|ГРЭС|подстанц\w*|АЭС|'
                      r'ядерн\w*|газопровод\w*|нефтепровод\w*|резервуар\w*|шахт\w*|комбинат\w*|предприяти\w*|промзон\w*|'
                      r'промышленн\w*|электростанц\w*|энергоблок\w*|рудник\w*', re.I)
AWARD = re.compile(r'наградил\w*|наградил[иа]|награжд\w*|медал\w*|орден\w*|благодарност\w*|грамот\w*|за смелость|за мужество', re.I)
KEYWORD_WRITERS = ('CLASSIFIER', 'S44_reclass')


def run(events, fe):
    rows, skipped = [], []
    for e in events:
        if e.get('alerts_only') or e.get('canon_reason') != 'fire-guard' or e.get('domain') != 'climate':
            continue
        t = e.get('title') or ''
        s = e.get('summary') or ''
        txt = t + ' ' + s[:400]
        dd = e.get('domain_decision') or {}
        writers = [x.get('stage') for x in (dd.get('trace') or [])]
        try:
            d_full = fe.detect_domain(t, s)
        except Exception:
            d_full = None
        why_not = []
        if not FIRE_FACT.search(t):
            why_not.append('в заголовке нет факта пожара')
        if not PLACE.search(txt):
            why_not.append('нет места пожара (здание, транспорт, объект)')
        if NATURE.search(txt):
            why_not.append('природный контекст')
        if INDUSTRY.search(txt):
            why_not.append('промышленный или технологический объект')
        if AWARD.search(t):
            why_not.append('новость о награде, не событие пожара')
        if not all(w in KEYWORD_WRITERS for w in writers):
            why_not.append('домен ставил аудит: %s' % ', '.join(w for w in writers if w not in KEYWORD_WRITERS))
        if d_full in ('social', 'technology', 'economy'):
            why_not.append('домен из текста есть (%s) - это случай FIRE_GUARD_DOMAIN_SHADOW' % d_full)
        item = {'id': e.get('id'), 'title': t[:140], 'видима': bool(e.get('feed_visible')), 'домен': 'climate',
                'detect_domain_полный_текст': d_full, 'трасса': writers, 'индекс': e.get('severity'),
                'место': [m.group(0) for m in PLACE.finditer(txt)][:3]}
        if why_not:
            item['почему_нет'] = why_not
            skipped.append(item)
        else:
            item['домен_тень'] = 'social'
            item['lineage'] = writers + ['canon: Пожарная активность отклонён fire-guard', 'тень: бытовой пожар -> social по умолчанию']
            rows.append(item)
    return {'изменилось_бы': len(rows), 'видимых_изменилось_бы': sum(1 for r in rows if r['видима']),
            'оставлено_климат': len(skipped), 'карточки': rows, 'не_подходят': skipped}
