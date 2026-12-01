"""PUBLOG_0112 (P0.5-A1/A2, 01.12.2026). Запись в приватный secrett-archive-data через
GitHub Contents API, без клона. Токен - из TOKEN (DATA_REPO_TOKEN), не печатается.
Публично печатается только статус: коды HTTP, счётчики, размер, SHA-256. Ни содержимое файлов,
ни тела ответов API, ни имена удаляемых файлов не печатаются.

  private_put.py put <файл> <путь в приватном> [--manifest]
      PUT + проверка: git blob sha загруженного файла сверяется с локальным. Идемпотентно:
      файл уже есть с тем же содержимым (422) - OK; с другим - FAIL, без перезаписи.
      --manifest: рядом кладётся <путь>.json (имя, размер, SHA-256, run, дата, статус).
      Код 0 - сохранён и подтверждён; 1 - не сохранён.
  private_put.py prune <каталог> <дней>
      Удаляет подкаталоги YYYY-MM-DD старше N дней. Статус DONE / PARTIAL / FAILED.
      Код 0 - DONE (в т.ч. нечего удалять); 1 - PARTIAL или FAILED. Следующий запуск повторит.

Обработка ошибок API: 401/403 (кроме лимита) - без повтора (права, токен); 429 и 403 с исчерпанным
первичным или вторичным лимитом (Retry-After, «secondary rate limit»), 5xx, сеть - повтор с паузой 10/20/40 с; 409 - повтор (конфликт коммита); 422 и прочие 4xx -
без повтора."""
import base64, hashlib, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

REPO = 'luvenmedicalmsk-byte/secrett-archive-data'
API = 'https://api.github.com/repos/%s/contents/' % REPO


class ApiErr(Exception):
    def __init__(self, code, retry):
        self.code, self.retry = code, retry


def _call(method, path, body=None):
    tok = os.environ.get('TOKEN', '')
    if not tok:
        raise ApiErr('no_token', False)
    req = urllib.request.Request(API + urllib.request.quote(path), method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json',
                                          'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28',
                                          'User-Agent': 'atlas-publog'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e:
        c = e.code
        body = ''
        try:
            body = e.read(2000).decode('utf-8', 'replace').lower()   # только для классификации, не печатается
        except Exception:
            pass
        # первичный лимит (Remaining=0), вторичный лимит (Retry-After или «secondary rate limit»)
        limited = c == 429 or (c == 403 and (e.headers.get('X-RateLimit-Remaining') == '0' or e.headers.get('Retry-After')
                                             or 'secondary rate limit' in body or 'rate limit' in body))
        raise ApiErr(c, limited or c >= 500 or c == 409)
    except Exception as e:
        raise ApiErr(type(e).__name__, True)


def call(method, path, body=None, tries=3):
    for i in range(tries):
        try:
            return _call(method, path, body)
        except ApiErr as e:
            if not e.retry or i == tries - 1:
                raise
            time.sleep(10 * (2 ** i))


def blob_sha(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def put_verified(remote, data):
    """PUT + проверка git blob sha. Идемпотентно: если файл уже есть (422 - например, повтор
    после таймаута, когда первая запись прошла), сверяется sha существующего файла.
    Существующий файл с другим содержимым не перезаписывается - FAIL."""
    want = blob_sha(data)
    try:
        r = call('PUT', remote, {'message': 'ci: ' + remote, 'content': base64.b64encode(data).decode()})
        got = ((r or {}).get('content') or {}).get('sha')
    except ApiErr as e:
        if e.code != 422:
            return 'FAIL HTTP %s' % e.code
        try:
            got = (call('GET', remote) or {}).get('sha')
        except ApiErr as e2:
            return 'FAIL HTTP %s' % e2.code
        if got != want:
            return 'EXISTS_DIFFERENT'
    return 'OK' if got == want else 'VERIFY_FAIL'


def put(local, remote, manifest=False):
    data = open(local, 'rb').read()
    sha256 = hashlib.sha256(data).hexdigest()
    st = put_verified(remote, data)
    print('[PUBLOG] private_put: %s %d байт sha256=%s' % (st, len(data), sha256))
    if manifest and st == 'OK':
        m = {'name': os.path.basename(remote), 'path': remote, 'bytes': len(data), 'sha256': sha256,
             'run_id': os.environ.get('GITHUB_RUN_ID', ''), 'run_attempt': os.environ.get('GITHUB_RUN_ATTEMPT', ''),
             'date': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'put_status': st}
        mb = json.dumps(m, indent=1).encode()
        mst = put_verified(remote + '.json', mb)   # manifest проверяется так же, как архив
        print('[PUBLOG] private_put: manifest %s sha256=%s' % (mst, hashlib.sha256(mb).hexdigest()))
        if mst != 'OK':
            st = 'FAIL'
    return 0 if st == 'OK' else 1


def prune(base, days):
    cut = (datetime.now(timezone.utc) - timedelta(days=int(days))).strftime('%Y-%m-%d')
    ok = fail = 0
    try:
        dirs = call('GET', base) or []
    except ApiErr as e:
        if e.code == 404:
            print('[PUBLOG] prune %s: DONE (каталога нет)' % base); return 0
        print('[PUBLOG] prune %s: FAILED (список, HTTP %s)' % (base, e.code)); return 1
    for d in dirs:
        if d.get('type') != 'dir' or not d.get('name', '9') < cut:
            continue
        try:
            files = call('GET', d['path']) or []
        except ApiErr:
            fail += 1; continue
        for f in files:
            try:
                call('DELETE', f['path'], {'message': 'ci: prune', 'sha': f['sha']}); ok += 1
            except ApiErr:
                fail += 1
    st = 'DONE' if fail == 0 else ('PARTIAL' if ok else 'FAILED')
    print('[PUBLOG] prune %s: %s удалено=%d ошибок=%d порог=%s' % (base, st, ok, fail, cut))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    a = sys.argv[1:]
    try:
        if len(a) >= 3 and a[0] == 'put':
            sys.exit(put(a[1], a[2], '--manifest' in a[3:]))
        if len(a) == 3 and a[0] == 'prune' and a[2].isdigit():
            sys.exit(prune(a[1], a[2]))
    except Exception as e:   # непредвиденное - честный отказ, без текста
        print('[PUBLOG] private_put: FAIL %s' % type(e).__name__); sys.exit(1)
    print('usage: put <файл> <путь> [--manifest] | prune <каталог> <дней>'); sys.exit(2)
