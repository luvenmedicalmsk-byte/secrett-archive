"""GLOBAL_SCOPE_GEO_SHADOW 1212: явный глобальный охват в заголовке -> страна null, признак is_global.
Конкретная страна остаётся, только если в заголовке есть место события (страна или город) - тогда не трогаем."""
import json,glob,re
GLOB=re.compile(r'по\s+всему\s+миру|во\s+всём\s+мире|во\s+всем\s+мире|в\s+мире\b|мировы\w+\s+(?:рынк|экономик)|глобальн\w+|в\s+\d+\s+стран|десятк\w+\s+стран|крупнейш\w+\s+экономик\w+\s+мира',re.I)
CTRY=re.compile(r'\b(?:Росси|США|Украин|Китa?|Китай|Герман|Франц|Британ|Япони|Инди|Иран|Израил|Турци|Казахстан|Греци|Польш|Серби|Молдов|Канад|Бразил)\w*',re.I)
ADJ=re.compile(r'(?:южно|северо)?(?:корейск|российск|американск|китайск|японск|германск|немецк|французск|британск|украинск|турецк|иранск|израильск|индийск|казахстанск|сербск|греческ|польск)\w*\s+(?:компани|оператор|банк|завод|правительств|арми|власт)',re.I)
seen={};rows=[]
for f in sorted(glob.glob('snap/*.json'))+['a1530.json']:
    for e in json.load(open(f))['events']:
        if not e.get('feed_visible') or e.get('alerts_only'): continue
        t=e.get('title','')
        if not GLOB.search(t) or not e.get('country_code'): continue
        k=t[:70]
        if k in seen: continue
        seen[k]=1
        keep=bool(CTRY.search(t) or ADJ.search(t))
        rows.append((keep,e))
print('видимых карточек с глобальным охватом и страной:',len(rows),'| страна снимается:',sum(1 for k,e in rows if not k),'| остаётся (место названо):',sum(1 for k,e in rows if k))
for keep,e in rows: print(('  остаётся ' if keep else '  -> null '), e.get('country_code'),'|',e.get('source','')[:16],'|',e['title'][:95])
