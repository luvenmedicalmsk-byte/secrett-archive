#!/usr/bin/env python3
"""P0 этап E · SECURITY GUARD (проект 30.11.2026).

Платный список один на весь контур: DIRS + FILES из scripts/private_write.sh
(тот же, по которому пишет приватный и восстанавливает restore_private.py).
Исключение одно: docs/alerts/latest.json - бесплатный срез предупреждений
(решение 21.11), нужен Pages.

Режимы:
  staged            - до коммита: печатает платные пути из индекса (по строке).
                      Удаления не проверяются (этап G удаляет замороженные файлы).
                      Переименование или копия ИЗ платного пути в любой другой -
                      тоже утечка содержимого: печатается новый путь.
                      Код 0 всегда; снятие из индекса делает workflow.
  commit BASE HEAD  - после публикации: проверяет опубликованный коммит теми же
                      правилами. Код 1, если платный путь в нём есть.

Ограничение: платное содержимое, переписанное в новый файл с изменениями
(не копия), git не распознаёт. От этого защищает allowlist _add - первый рубеж.
"""
import re
import subprocess
import sys

EXEMPT = {'docs/alerts/latest.json'}


def premium_paths():
    src = open('scripts/private_write.sh', encoding='utf-8').read()
    dirs = re.search(r'^DIRS="([^"]+)"', src, re.M).group(1).split()
    files = re.search(r'^FILES="([^"]+)"', src, re.M).group(1).split()
    return dirs + files


def is_premium(path, prem):
    if path in EXEMPT:
        return False
    return any(path == p or path.startswith(p + '/') for p in prem)


def git(*args):
    r = subprocess.run(['git', '-c', 'core.quotepath=off'] + list(args),
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('git %s: %s' % (' '.join(args[:2]), r.stderr.strip()[:200]))
    return r.stdout


def leaks(rng):
    prem = premium_paths()
    out = set()
    for p in git('diff', *rng, '--name-only', '--diff-filter=d').splitlines():
        if p and is_premium(p, prem):
            out.add(p)
    for line in git('diff', *rng, '--name-status', '-M', '-C', '--find-copies-harder',
                    '--diff-filter=RC').splitlines():
        parts = line.split('\t')
        if len(parts) == 3 and is_premium(parts[1], prem):
            out.add(parts[2])
    return sorted(out)


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == 'staged':
        for p in leaks(['--cached']):
            print(p)
        return 0
    if len(sys.argv) == 4 and sys.argv[1] == 'commit':
        found = leaks([sys.argv[2], sys.argv[3]])
        for p in found:
            print(p)
        return 1 if found else 0
    print('usage: premium_guard.py staged | commit BASE HEAD', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
