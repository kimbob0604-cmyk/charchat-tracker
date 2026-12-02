#!/bin/zsh
cd "$(dirname "$0")"
export PATH=/opt/homebrew/bin:/usr/bin:/bin
log() { echo "$(date +%Y-%m-%dT%H:%M:%S) $*" >> tracker.log; }
caffeinate -i -w $$ &
for i in {1..60}; do
  curl -sI -m 5 https://github.com >/dev/null 2>&1 && break
  [[ $i -eq 1 ]] && log "network not ready, waiting..."
  sleep 30
done
python3 collect.py >> tracker.log 2>&1
ok=$(( $(sqlite3 e.db "select count(*) from runs where ts=(select max(ts) from runs) and ok=1 and source!='topco_thumbs';") + $(sqlite3 k.db "select count(*) from runs where ts=(select max(ts) from runs) and ok=1;") ))
if [[ "$ok" -eq 0 ]]; then log "ABORT: all sources failed"; exit 1; fi
python3 thumbs.py >> tracker.log 2>&1
python3 bt.py >> tracker.log 2>&1
python3 build.py >> tracker.log 2>&1
git add docs benchmark data >> tracker.log 2>&1
git commit -qm "daily snapshot $(date +%Y-%m-%d)" >> tracker.log 2>&1
if git remote get-url origin >/dev/null 2>&1 && [[ -n "$(git log origin/main..main --oneline 2>/dev/null)" ]]; then
  for i in 1 2 3; do git push -q origin main >> tracker.log 2>&1 && break; log "push failed (try $i)"; sleep 60; done
fi
