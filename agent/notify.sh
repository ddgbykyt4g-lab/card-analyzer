#!/usr/bin/env bash
# Phone alert through ntfy.sh. Usage: agent/notify.sh "Title" "message"   (message may also come from stdin)
# NOTIFY_AT (optional, epoch seconds): ntfy holds the alert until then, so a run at 3am doesn't wake anyone.
# Sends to the private topic in $NTFY_TOPIC and never prints it. Retries because ntfy's free quota is
# per sending address and the cloud address is shared. Always exits 0: a failed alert must not fail the run.
set -u
title="${1:-Card analyzer}"
body="${2:-$(cat)}"
if [ -z "${NTFY_TOPIC:-}" ]; then echo "NTFY_TOPIC not set; alert skipped"; exit 0; fi
hold=()
if [ -n "${NOTIFY_AT:-}" ] && [ "$NOTIFY_AT" -gt "$(($(date +%s) + 60))" ]; then hold=(-H "At: $NOTIFY_AT"); fi

send() {  # title, body: one alert
  local attempt code
  for attempt in 1 2 3 4; do
    code=$(curl -sS -m 30 -o /dev/null -w "%{http_code}" -H "Title: $1" ${hold[@]+"${hold[@]}"} --data-raw "$2" "https://ntfy.sh/$NTFY_TOPIC" 2>/dev/null)
    if [ "$code" = "200" ]; then echo "alert sent"; return; fi
    echo "alert attempt $attempt failed (HTTP $code)"
    sleep $((30 * attempt))
  done
  echo "alert failed after retries; the report is on GitHub"
}

# ntfy takes 4,096 bytes: a longer message is split between lines, into three alerts at most
parts=("")
while IFS= read -r line || [ -n "$line" ]; do
  last=$((${#parts[@]} - 1))
  joined="${parts[$last]:+${parts[$last]}$'\n'}${line:0:3500}"
  if [ "$(printf %s "$joined" | wc -c)" -le 3800 ]; then parts[$last]="$joined"
  elif [ ${#parts[@]} -lt 3 ]; then parts+=("${line:0:3500}")
  else break; fi
done <<< "$body"
n=${#parts[@]}
for i in "${!parts[@]}"; do
  if [ "$n" -gt 1 ]; then send "$title ($((i + 1))/$n)" "${parts[$i]}"; else send "$title" "${parts[$i]}"; fi
done
exit 0
