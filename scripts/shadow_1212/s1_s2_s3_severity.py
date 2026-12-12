"""S1/S2/S3 shadow 1212 (офлайн, тот же код конвейера, подмена текста на входе функций).
S1 BACKGROUND_TOTAL: фразы накопленного итога не участвуют в количественных полах.
S2 AREA_UNITS: число с единицей м² / кв. м / квадратных метров не считается метрикой (зданий, людей).
S3 ACTIVE_VOICE: «ранили N человек», «убил(а/и) N человек», «убили (одного) пожарного/человека»,
   «унёс(ла) жизнь/жизни N человек» распознаются как погибшие/пострадавшие текущего события.
   Накопленные итоги (S1) не превращаются в жертвы; одно число не считается дважды (замена, а не дописывание).
   Доменная область casualty_floor не меняется: проверяется только парсер чисел _cf_counts."""
import sys,importlib.util,json,re,glob
sys.path.insert(0,'/home/claude/alltime/sa/scripts'); sys.argv=['x']
spec=importlib.util.spec_from_file_location('fe','/home/claude/alltime/sa/scripts/fetch_events.py')
fe=importlib.util.module_from_spec(spec)
try: spec.loader.exec_module(fe)
except SystemExit: pass
BG=re.compile(r'[^.]*(?:унесл\w* жизни (?:как минимум |более |свыше )?\d[\d\s]{3,}|с начала (?:войны|конфликта|вторжения|года)|с 7 октября|за вс[её] время|в результате которых погибл|спустя \w+ (?:месяц|лет|год)\w* после|всего с начала|общее число погибших|общее число жертв|с октября 2023)[^.]*\.?',re.I)
AREA=re.compile(r'(\d[\d\s,.]*)\s*(тыс\.?\s*|млн\.?\s*)?(?:кв\.?\s*м\b|м²|м2\b|квадратн\w*\s+метр\w*)',re.I)
def s1(t): return BG.sub(' ',t)
def s2(t): return AREA.sub(' [площадь] ',t)
def s3(t):
    # исторический контекст: «где он убил 13 человек», «который убил…» - не жертвы текущего события
    t=re.sub(r'(?:где|когда|котор\w+)\s+(?:\w+\s+){0,2}убил\w*\s+\d[\d\s]*\s*человек', ' [прошлое] ', t, flags=re.I)
    t=re.sub(r'ранил[аио]?\s+(около\s+|более\s+|свыше\s+)?(\d[\d\s]*)\s*человек', lambda m: (m.group(1) or '')+m.group(2)+' человек ранены', t, flags=re.I)
    t=re.sub(r'(?<!\w)убил[аио]?\s+(около\s+|более\s+)?(\d[\d\s]*)\s*человек', lambda m: (m.group(1) or '')+m.group(2)+' человек погибли', t, flags=re.I)
    t=re.sub(r'(?<!\w)убил[аио]?\s+(?:как минимум\s+)?(?:одного\s+)?(пожарн\w*|человек\w*|спасател\w*|полицейск\w*)', r'1 человек погиб (\1)', t, flags=re.I)
    t=re.sub(r'унес(?:ла|ли|ло)?\s+жизн[ьи]\s+(?:как минимум\s+)?(?:одного\s+)?(пожарн\w*|человек\w*)', r'1 человек погиб (\1)', t, flags=re.I)
    t=re.sub(r'унес(?:ла|ли|ло)?\s+жизни\s+(\d{1,3})\s+человек', r'\1 человек погибли', t, flags=re.I)   # только малые числа: крупные - накопленный итог (S1)
    return t
def mf(t):
    x=fe._metric_floors(t.lower()); return max(x) if x else 0
def row(e):
    t=e.get('title',''); full=t+' '+(e.get('summary') or '')
    return dict(t=t, sev=e.get('severity'),
        mf0=mf(full), mf1=mf(s1(full)), mf2=mf(s2(full)),
        cf0=fe._cf_counts(t), cf3=fe._cf_counts(s3(t)),
        mf3=mf(s3(full)),
        est0=fe.estimate_severity(t,e.get('summary') or '',e.get('source_bias') or 0),
        est1=fe.estimate_severity(t,s1(e.get('summary') or ''),e.get('source_bias') or 0))
if __name__=='__main__':
    ctl=['убивают четверых','Тремор возрождает','Zastava Tervo','ранили 1000','Около 300 человек пострадали','Более 200 человек пострадали при взрывах','Израильские атаки убили восемь','Палестинец убит']
    cur=json.load(open('/home/claude/work/fa1212/a1530.json'))['events']
    print('== КОНТРОЛЬНЫЕ КАРТОЧКИ')
    for p in ctl:
        for e in cur:
            if p in e.get('title',''):
                r=row(e); print(' %s | индекс %s | пол: было %s, S1 %s, S2 %s, S3 %s | жертвы заголовка: было %s, S3 %s | база est: было %s, S1 %s'%(r['t'][:60],r['sev'],r['mf0'],r['mf1'],r['mf2'],r['mf3'],r['cf0'],r['cf3'],r['est0'],r['est1'])); break
    seen=set(); ch={'S1':[],'S2':[],'S3pol':[],'S3cf':[]}
    for f in sorted(glob.glob('/home/claude/work/fa1212/snap/*.json'))+['/home/claude/work/fa1212/a1530.json']:
        for e in json.load(open(f))['events']:
            if not e.get('feed_visible') or e.get('alerts_only'): continue
            k=e.get('title','')[:70]
            if k in seen: continue
            seen.add(k); r=row(e)
            if r['mf1']!=r['mf0']: ch['S1'].append(r)
            if r['mf2']!=r['mf0']: ch['S2'].append(r)
            if r['mf3']!=r['mf0']: ch['S3pol'].append(r)
            if r['cf3']!=r['cf0']: ch['S3cf'].append(r)
    print('\n== РЕГРЕССИЯ: уникальных видимых карточек %d'%len(seen))
    for k,v in ch.items():
        print('--',k,len(v))
        for r in v: print('   %s | индекс %s | пол %s -> S1 %s S2 %s S3 %s | жертвы %s -> %s'%(r['t'][:80],r['sev'],r['mf0'],r['mf1'],r['mf2'],r['mf3'],r['cf0'],r['cf3']))
