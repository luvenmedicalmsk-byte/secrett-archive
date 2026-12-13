"""Офлайн-регрессия решений FEED_AUDIT_1312_MORNING: python3 scripts/shadow_1212/regression/run_regression_1312.py"""
import sys, os, json, importlib.util
H = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(H, '..', '..')
sys.path.insert(0, S); sys.argv = [sys.argv[0]]
def L(p, n):
    sp = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
fe = L(os.path.join(S, 'fetch_events.py'), 'fe')
a22 = L(os.path.join(H, '..', 'pipeline', 'A22_CRYPTO_CYBER_SHADOW.py'), 'a22')
sf = L(os.path.join(H, '..', 'pipeline', 'SOCIAL_FIRE_DEFAULT_SHADOW.py'), 'sf')
C = json.load(open(os.path.join(H, 'cases_1312.json'), encoding='utf-8'))
bad = 0
for c in C['A22_CRYPTO_CYBER']:
    t = c['title']
    a22_moves = bool(fe._A22_CRYPTO.search(t)) and not fe._A22_CRYPTO_CYBER.search(t)
    protected = bool(fe._A22_CRYPTO_CYBER.search(t)) or bool(a22.new_guard(t))
    got = 'technology' if protected else 'economy'
    ok = got == c['ожидание']; bad += not ok
    print('OK ' if ok else 'BAD', 'A22', got, '| A22 перевёл бы сейчас:', a22_moves, '|', t[:80])
for c in C['SOCIAL_FIRE_DEFAULT']:
    e = {'id': 'x', 'title': c['title'], 'summary': c.get('summary', ''), 'domain': 'climate', 'canon_reason': 'fire-guard',
         'feed_visible': True, 'domain_decision': {'trace': [{'stage': 'CLASSIFIER', 'to': 'climate'}]}}
    r = sf.run([e], fe)
    got = 'social' if r['карточки'] else 'climate'
    ok = got == c['ожидание']; bad += not ok
    why = '' if r['карточки'] else '; '.join(r['не_подходят'][0]['почему_нет'])
    print('OK ' if ok else 'BAD', 'FIRE', got, '|', c['title'][:70], '|', why)
print('ошибок:', bad)
sys.exit(1 if bad else 0)
