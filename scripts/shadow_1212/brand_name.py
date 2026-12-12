"""BRAND_NAME_PROTECTION_SHADOW 1212: поиск переведённых имён собственных.
Признак ошибки: русское слово-перевод бренда стоит вплотную к латинскому слову того же названия
(«оранжевое Moldova»), или известный бренд переведён («Яблоко» вместо Apple). Сверка с исходным summary:
если в summary стоит латинское название, а в заголовке - русский перевод, это ошибка перевода."""
import json,glob,re
BRANDS={'Orange':r'оранжев\w*','Apple':r'яблок\w*','Shell':r'ракушк\w*|оболочк\w*','Visa':r'виз[аыу]\b','Amazon':r'амазонк\w*','Meta':r'мета\b','Signal':r'сигнал\b','Bolt':r'болт\b','Zoom':r'зум\b','Square':r'квадрат\w*','Block':r'блок\b','Target':r'цель\b','Uber':r'убер\b','Mango':r'манго\b','Ford':r'брод\b','Delta':r'дельт\w*'}
seen=set();rows=[]
for f in sorted(glob.glob('snap/*.json'))+['a1530.json']:
    for e in json.load(open(f))['events']:
        t=e.get('title',''); sm=e.get('summary') or ''
        for b,rx in BRANDS.items():
            if re.search(r'\b'+b+r'\b',sm) and re.search(rx,t,re.I) and not re.search(r'\b'+b+r'\b',t):
                k=t[:70]
                if k in seen: continue
                seen.add(k); rows.append((b,e))
        m=re.search(r'\b([а-яё]+(?:ое|ая|ый|ий))\s+([A-Z][a-z]+)\b',t)
        if m and t[:70] not in seen and re.search(r'\b[A-Z][a-z]+\s+'+m.group(2),sm):
            seen.add(t[:70]); rows.append(('?',e))
print('найдено:',len(rows))
for b,e in rows: print(' ',b,'|',e.get('feed_visible'),'|',e['title'][:95],'\n     summary:',(e.get('summary') or '')[:110].replace('\n',' '))
