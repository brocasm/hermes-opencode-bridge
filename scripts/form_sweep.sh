#!/usr/bin/env bash
# form_sweep.sh — sweep the session TREE of ONE root session for a pending ask-user form.
#
# Status: STOPGAP for phase 10 requirement 10-D (WAKE-10). Phase 10 must make this unnecessary by
# watching the tree from inside the plugin; when 10-D ships, delete this script and its test.
#
# Why it exists: a form lives on the SUBAGENT session that asked it. A watch armed on the root
# session never fires for those, so a mid-wave question is invisible and the run looks idle.
#
# Why scoped to a root: several projects can run in parallel against the same OpenCode service.
# Sweeping every session wakes on another project's gate and risks answering someone else's
# question. Only the root's descendants are ours — the root itself is covered by the SSE watch.
#
# usage: scripts/form_sweep.sh <root_session_id> [interval_s] [max_hours]
# exit 0 = form found (JSON), exit 2 = deadline, exit 3 = unreachable / invalid args
set -uo pipefail

ROOT="${1:?usage: form_sweep.sh <root_session_id> [interval_s] [max_hours]}"
INTERVAL="${2:-45}"
MAXH="${3:-3}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SJ="${OPENCODE_SERVICE_JSON:-/root/.local/state/opencode/service.json}"

case "$ROOT" in ses_*) ;; *) echo '{"status":"error","detail":"root must be a ses_… id"}'; exit 3;; esac
command -v jq >/dev/null || { echo '{"status":"error","detail":"jq not found"}'; exit 3; }
[ -r "$SJ" ] || { echo '{"status":"error","detail":"service.json unreadable"}'; exit 3; }

URL=$(jq -r '.url // empty' "$SJ" | sed 's#0\.0\.0\.0#127.0.0.1#')
PW=$(jq -r '.password // empty' "$SJ")
[ -n "$URL" ] && [ -n "$PW" ] || { echo '{"status":"error","detail":"missing url/password"}'; exit 3; }

DEADLINE=$(( $(date +%s) + MAXH * 3600 ))
ERRORS=0
MAX_AGE_MS=$(( 24 * 3600 * 1000 ))

while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  NOW_MS=$(( $(date +%s) * 1000 ))
  SESSIONS=$(curl -s --max-time 10 -u "opencode:$PW" "$URL/api/session")
  TREE=$(printf '%s' "$SESSIONS" | jq -r -f "$DIR/session_tree.jq" \
    --arg root "$ROOT" --argjson now "$NOW_MS" --argjson max_age_ms "$MAX_AGE_MS" 2>/dev/null)

  if [ -z "$TREE" ]; then
    # Empty is legitimate (a run with no subagent yet) — only a broken fetch counts as an error.
    if [ -z "$SESSIONS" ] || [ "$(printf '%s' "$SESSIONS" | jq -r '.data? | type' 2>/dev/null)" != "array" ]; then
      ERRORS=$((ERRORS + 1))
      [ "$ERRORS" -ge 10 ] && { echo '{"status":"error","detail":"service unreachable 10x"}'; exit 3; }
    else
      ERRORS=0
    fi
  else
    ERRORS=0
    while IFS=$'\t' read -r sid age; do
      [ -n "$sid" ] || continue
      FORM=$(curl -s --max-time 10 -u "opencode:$PW" "$URL/api/session/$sid/form" | jq -c '.data // []' 2>/dev/null)
      if [ -n "$FORM" ] && [ "$FORM" != "[]" ] && [ "$FORM" != "null" ]; then
        printf '{"status":"form","root":"%s","session_id":"%s","session_age_min":%s,"form":%s,"next_action":"answer_form(session_id=<session_id>, form_id=<form[0].id>)"}\n' \
          "$ROOT" "$sid" "${age:-0}" "$FORM"
        exit 0
      fi
    done <<< "$TREE"
  fi
  sleep "$INTERVAL"
done

echo '{"status":"timeout","root":"'"$ROOT"'","next_action":"deadline reached; sweep again only if a run is expected to ask"}'
exit 2
