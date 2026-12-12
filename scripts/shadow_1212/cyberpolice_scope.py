"""CYBERPOLICE_SCOPE_SHADOW 1212: канал МВД (cyberpolice_rus) только для фейков и мошенничества.
Слова «взлом», «хакеры», «кибер» сами по себе не основание. Страна RU по умолчанию - только прошедшим фильтр."""
import json,glob,re
STRICT=re.compile(r'фейк|мошенн|дипфейк|поддельн|фальшив|ложн\w*\s+(?:информац|сообщен|рассылк|указ|постановлен)|не\s+соответству\w*\s+действительност|опроверг|дезинформац|фишинг|код\w*\s+(?:из\s+)?(?:смс|sms|подтвержден)|кибермошенн|инсценировк|под\s+предлогом|под\s+видом|от\s+имени',re.I)
VICTIM=re.compile(r'(?:злоумышленник|преступник)\w*[^.]{0,120}(?:пользовател|граждан|жертв|владельц|абонент|клиент)',re.I)
def ok(e):
    t=e['title']+' '+(e.get('summary') or '')[:500]
    return bool(STRICT.search(t) or VICTIM.search(t))
seen={}
for f in sorted(glob.glob('snap/*.json'))+['a0928.json','a1530.json']:
    for e in json.load(open(f))['events']:
        if e.get('source')=='МВД России': seen.setdefault(e['title'][:70],e)
print('уникальных постов киберполиции в обработке:',len(seen))
for k,e in seen.items():
    print(('пропуск ' if ok(e) else 'отсев   '),'было в ленте' if e.get('feed_visible') else 'скрыто', e.get('country_code'),'->',('RU' if ok(e) else 'по месту/без страны'),'|',k)
