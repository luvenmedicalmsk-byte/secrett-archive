#!/usr/bin/env bash
# PUBLOG_0112 (P0.5-A1, 01.12.2026). Оболочка по умолчанию для шагов run.
# Публичный лог Actions виден любому. В него выводится только строка, которую строит сам
# фильтр из разрешённого формата (allowlist): сводка шага, статусы P0 одним словом,
# режим восстановления, sha коммита. Исходная строка не печатается никогда, кроме
# ::add-mask:: (её runner не показывает). Аннотации ::error/::warning/::notice
# сохраняют тип, текст строится фильтром. Всё остальное скрыто (fail-closed).
# Весь вывод шага (stdout и stderr) пишется в $RUNNER_TEMP/publog_full.log - полный лог шагов run,
# обёрнутых PUBLOG (не всего runner: шаги uses: и с явным shell: bash сюда не входят). Последний шаг
# job кладёт его в приватный secrett-archive-data.
# Сбой фильтра = красный шаг, перехода на открытый вывод нет.
# R2 (02.12.2026): скрипт шага запускается как bash -e, без pipefail - так же, как оболочка
# по умолчанию у шагов без shell: (bash -e {0}). С pipefail поменялась бы семантика
# конвейеров в существующих шагах update-v2 и collect-signals.
# Отключение фильтра - ТОЛЬКО правкой этого файла (PUBLOG_DISABLED=1 ниже) отдельным коммитом по решению
# Мии. Переменной workflow фильтр не отключается. Отключение = режим аварийного раскрытия: stdout и
# stderr шагов идут в публичный лог, прогон считается раскрывающим данные (аннотация error в каждом шаге).
PUBLOG_DISABLED=0
SCRIPT="$1"
DIR="${RUNNER_TEMP:-/tmp}"
FULL="$DIR/publog_full.log"
NF="$DIR/publog_n"
N=$(( $(cat "$NF" 2>/dev/null || echo 0) + 1 )); echo "$N" > "$NF"
if [ "$PUBLOG_DISABLED" = "1" ]; then
  echo "::error::[PUBLOG] шаг $N: ФИЛЬТР ОТКЛЮЧЁН КОДОМ - режим аварийного раскрытия, вывод шага публичный"
  bash --noprofile --norc -e "$SCRIPT" 2>&1 | tee -a "$FULL"
  exit "${PIPESTATUS[0]}"
fi
START=1; [ -f "$FULL" ] && START=$(( $(wc -l < "$FULL") + 1 ))
{ echo; echo "===== step=$N $(date -u +%FT%TZ) ====="; } >> "$FULL" || { echo "[PUBLOG] step=$N full_log=unwritable"; exit 97; }
T0=$(date +%s)
set +e
bash --noprofile --norc -e "$SCRIPT" 2>&1 | tee -a "$FULL" | LC_ALL=C awk -v N="$N" '
  { gsub(/\r/, ""); gsub(/\033\[[0-9;?]*[A-Za-z]/, "") }
  /^::add-mask::/ { print; fflush(); next }
  /^::(error|warning|notice)( [^:]*)?::/ {
    k = substr($0, 3); sub(/[ :].*/, "", k); ann[k]++
    print "::" k "::[PUBLOG] шаг " N ": текст скрыт, полный лог - в приватном репозитории"; fflush(); next }
  match($0, /^\[P0\] (SECURITY|PREMIUM|FREE): +(OK|FAIL|CRITICAL|ALERT|DEGRADED|SKIPPED|NOT ACTIVE)/) {
    s = substr($0, 1, RLENGTH); gsub(/ +/, " ", s); print s; fflush(); next }
  match($0, /^events\.json updated: (YES|NO)/) { print substr($0, 1, RLENGTH); fflush(); next }
  match($0, /^\[RESTORE\] mode=(ok|free_only|lagged)$/) { print substr($0, 1, RLENGTH); fflush(); next }
  match($0, /^Commit: [0-9a-f]{40}$/) { print substr($0, 1, RLENGTH); fflush(); next }
  { hidden++ }
  END { printf "[PUBLOG] step=%s hidden_lines=%d\n", N, hidden + 0 }'
ST=("${PIPESTATUS[@]}")
RC=${ST[0]}
T1=$(date +%s)
echo "[PUBLOG] step=$N exit=$RC dur=$((T1 - T0))s"
if [ "${ST[1]}" != "0" ] || [ "${ST[2]}" != "0" ]; then
  echo "::error::[PUBLOG] шаг $N: сбой фильтра или записи полного лога (tee=${ST[1]}, filter=${ST[2]})"
  [ "$RC" = "0" ] && RC=98
fi
if [ "$RC" != "0" ]; then
  ERR=$(tail -n +"$START" "$FULL" 2>/dev/null | grep -oE '^[A-Za-z_][A-Za-z0-9_.]{0,60}(Error|Exception)\b' | tail -1)
  echo "[PUBLOG] step=$N error_class=${ERR:-none}"
fi
exit "$RC"
