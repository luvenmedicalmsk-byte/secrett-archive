"""P7 LEAD_SHADOW 1212: представитель группы, групповой индекс, последнее фактическое обновление - три разных поля.
Группа = видимая ведущая + скрытые карточки с incident_of на неё + скрытые гигиеной «лимит темы» с тем же story_key.
Вариант A: представитель - самая свежая совместимая карточка (числа не меньше), индекс - её собственный.
Вариант B: представитель - карточка с максимальным индексом; отдельной строкой «обновление: источник, время, числа».
Числа разных карточек не складываются и не смешиваются."""
import json,re,glob,sys
K=re.compile(r'(\d[\d\s]*)\s*(?:человек\w*\s+)?(?:погиб|убит|жертв)',re.I)
UP=re.compile(r'(?:возросл\w*|выросл\w*|увеличил\w*|достигл\w*)\s+до\s+(\d[\d\s]*)',re.I)
H=re.compile(r'(\d[\d\s]*)\s*(?:человек\w*\s+)?(?:пострадал|ранен|получили)',re.I)
WN={'один':1,'одного':1,'двое':2,'двоих':2,'два':2,'трое':3,'троих':3,'три':3,'четверо':4,'четверых':4,'четыре':4,'пять':5,'пятеро':5,'шесть':6,'семь':7,'восемь':8,'девять':9,'десять':10,'десятерых':10}
def wn(t):
    for w,v in WN.items(): t=re.sub(r'\b'+w+r'\b',str(v),t,flags=re.I)
    return t
PLACE=re.compile(r'Киев|Харьков|Запорож|Таганрог|Искр|Барич|Одесс|Днепр|Белгород|Курск|Брянск|Сум[ыа]',re.I)
def places(t): return {m.group(0).lower()[:5] for m in PLACE.finditer(t)}
def nums(t):
    t=wn(t)
    t=re.sub(r'[Дд]о\s+(\d[\d\s]*)\s+выросл\w*\s+число\s+пострадавш', r'\1 пострадавших', t)
    k=[int(re.sub(r'\s','',m.group(1))) for m in K.finditer(t)]+[int(re.sub(r'\s','',m.group(1))) for m in UP.finditer(t)]
    h=[int(re.sub(r'\s','',m.group(1))) for m in H.finditer(t)]
    return (max(k) if k else 0, max(h) if h else 0)
def groups(ev):
    byid={e.get('id'):e for e in ev}; G={}
    for e in ev:
        h=byid.get(e.get('incident_of'))
        if h and h.get('feed_visible'): G.setdefault(h['id'],[h]).append(e)
    for e in ev:
        if (e.get('hide_reason')=='hygiene' and any(x.get('detail')=='лимит темы' for x in (e.get('hide_reasons') or []))):
            for hid,mem in G.items():
                if e.get('story_key') and e.get('story_key')==mem[0].get('story_key') and e not in mem: mem.append(e)
    return G
def fs(e): return str(e.get('first_seen') or e.get('date'))
def analyse(mem):
    lead=mem[0]; kl,hl=nums(lead['title'])
    pl=places(lead['title'])
    newer=[e for e in mem[1:] if fs(e)>=fs(lead) and (not pl or places(e['title'])&pl or not places(e['title']))
           and not (places(e['title']) and pl and not (places(e['title'])&pl))
           and nums(e['title'])[0]>=kl and nums(e['title'])[1]>=hl and nums(e['title'])!=(kl,hl)]
    if not newer: return None
    latest=max(newer,key=fs)
    return lead,latest
if __name__=='__main__':
    seen=set(); out=[]
    for f in sorted(glob.glob('snap/*.json'))+['a1530.json']:
        ev=json.load(open(f))['events']
        for hid,mem in groups(ev).items():
            r=analyse(mem)
            if not r: continue
            lead,latest=r; k=lead['title'][:50]+'|'+latest['title'][:50]
            if k in seen: continue
            seen.add(k); out.append((lead,latest,len(mem)))
    print('групп, где есть более свежее обновление чисел: %d'%len(out))
    for lead,latest,n in out:
        print('\n* группа из %d карточек'%n)
        print('  сейчас ведущая  : %s | %s | %s | %s'%(lead['severity'],lead['source'],fs(lead)[:16],lead['title'][:85]))
        print('  вариант A       : %s | %s | %s | %s'%(latest['severity'],latest['source'],fs(latest)[:16],latest['title'][:85]))
        print('  вариант B       : ведущая та же (%s), строка «Обновление: %s, %s - %s»'%(lead['severity'],latest['source'],fs(latest)[:16],latest['title'][:70]))
        print('  скрыта как      : %s'%(latest.get('hide_reason')))
