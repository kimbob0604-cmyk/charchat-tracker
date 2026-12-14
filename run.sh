#!/bin/zsh
# 하루치 스냅샷 1회. 몇 번 불러도 되게 만들었다(놓친 실행 따라잡기용).
#  - 09:05 전, 오늘 게시까지 끝난 뒤에는 아무것도 하지 않는다
#  - 오늘 이미 받은 쪽(e.db, k.db)은 다시 받지 않는다(엔드포인트당 하루 1회)
#  - 실패는 tracker.log, 화면(build.py), 맥 알림, 종료 코드에 남는다
# 시험용 환경 변수: CHARCHAT_NO_PUSH=1, CHARCHAT_NO_NOTIFY=1, CHARCHAT_NOW="YYYY-MM-DD HHMM"
cd "$(dirname "$0")"
export PATH=/opt/homebrew/bin:/usr/bin:/bin
MAX_TRIES=4
log() { echo "$(date +%Y-%m-%dT%H:%M:%S) $*" >> tracker.log; }
notify() {
  [[ -n $CHARCHAT_NO_NOTIFY ]] && return 0
  /usr/bin/osascript -e "display notification \"$1\" with title \"캐릭터챗 트래커\"" >/dev/null 2>&1
}
now=${CHARCHAT_NOW:-$(date '+%Y-%m-%d %H%M')}
today=${now% *}; hm=${now#* }

[[ $hm < 0905 ]] && exit 0
[[ "$(cat .last_ok 2>/dev/null)" == "$today" ]] && exit 0

# 겹쳐 돌지 않게 잠금. 주인 프로세스가 죽었으면 넘겨받는다
if ! mkdir .lock 2>/dev/null; then
  pid=$(cat .lock/pid 2>/dev/null)
  # 전원이 끊겨 남은 잠금은 재부팅 뒤 pid 가 재사용될 수 있어, 2시간 넘은 것은 주인이 있어도 넘겨받는다
  [[ -z "$(find .lock -maxdepth 0 -mmin +120)" && -n $pid ]] && kill -0 $pid 2>/dev/null && exit 0
  log "stale lock (pid ${pid:-?}), taking over"
fi
echo $$ > .lock/pid
touch .lock   # 넘겨받은 경우에도 2시간을 다시 셈
trap '[[ "$(cat .lock/pid 2>/dev/null)" == $$ ]] && rm -rf .lock' EXIT
trap 'exit 130' INT TERM HUP

tries=0
[[ -f .attempts ]] && read -r tday tn < .attempts && [[ $tday == $today ]] && tries=$tn
(( tries >= MAX_TRIES )) && exit 1
echo "$today $((tries+1))" > .attempts
log "START $today (try $((tries+1))/$MAX_TRIES)"

# 전원이 꺼져 있던 날은 기록만 한다(누적 지표라 지난 날은 다시 받을 수 없음)
if (( tries == 0 )); then
  d=$(sqlite3 k.db "select max(substr(ts,1,10)) from runs where ok=1 and substr(ts,1,10)<'$today';" 2>/dev/null)
  n=0
  while [[ -n $d ]] && (( n++ < 60 )); do
    d=$(date -j -v+1d -f %Y-%m-%d "$d" +%Y-%m-%d)
    [[ $d < $today ]] || break
    log "MISSED $d (스냅샷 없음)"
  done
fi

caffeinate -i -w $$ &
for i in {1..60}; do
  curl -sI -m 5 https://github.com >/dev/null 2>&1 && break
  [[ $i -eq 1 ]] && log "network not ready, waiting..."
  sleep 30
done

failed=()
step() { # 이름, 명령...
  local name=$1; shift
  "$@" >> tracker.log 2>&1 && return 0
  log "FAIL $name (exit $?)"; failed+=$name; return 1
}
got() { # 오늘 성공한 수집 건수
  local n=$(sqlite3 $1 "select count(*) from runs where substr(ts,1,10)='$today' and ok=1 and source!='topco_thumbs';" 2>/dev/null)
  echo ${n:-0}
}

for s in e k; do
  (( $(got $s.db) )) || step collect_$s python3 collect_$s.py
  if ! (( $(got $s.db) )); then
    (( ${failed[(I)collect_$s]} )) || failed+=collect_$s
  fi
done
if ! (( $(got e.db) + $(got k.db) )); then
  log "ABORT: all sources failed"; notify "$today 수집 전부 실패"; exit 1
fi
# 한쪽에서 일부 소스만 실패한 경우: 게시는 하되 기록과 알림에 남긴다
partial=""
for s in e k; do
  p=$(sqlite3 $s.db "select group_concat(distinct source) from runs r where substr(ts,1,10)='$today' and ok=0 and source!='topco_thumbs' and not exists (select 1 from runs o where o.source=r.source and substr(o.ts,1,10)='$today' and o.ok=1);" 2>/dev/null)
  [[ -n $p ]] && partial="$partial $p"
done
[[ -n $partial ]] && log "WARN 일부 소스 실패:$partial"
step thumbs python3 thumbs.py
step bt python3 bt.py
CHARCHAT_FAILED="${(j:,:)failed}" step build python3 build.py

branch=$(git symbolic-ref --short HEAD 2>/dev/null)
if [[ $branch != main ]]; then
  log "FAIL commit (현재 브랜치 ${branch:-없음}, main 아님)"; failed+=branch
else
  step add git add docs benchmark data
  git diff --cached --quiet || step commit git commit -qm "daily snapshot $today"
  if [[ -n $CHARCHAT_NO_PUSH ]]; then
    log "push skipped (CHARCHAT_NO_PUSH)"
  elif git remote get-url origin >/dev/null 2>&1 && [[ -n "$(git log origin/main..main --oneline 2>/dev/null)" ]]; then
    pushed=0
    for i in 1 2 3; do
      git push -q origin main >> tracker.log 2>&1 && { pushed=1; break; }
      log "push failed (try $i)"; [[ $i -lt 3 ]] && sleep 60
    done
    (( pushed )) || failed+=push
  fi
fi

if (( ${#failed} )); then
  log "END $today 실패: ${(j:, :)failed}"; notify "$today 실패: ${(j:, :)failed}"; exit 1
fi
echo $today > .last_ok
if [[ -n $partial ]]; then
  log "END $today OK (일부 소스 실패:$partial)"; notify "$today 일부 소스 실패:$partial"; exit 0
fi
log "END $today OK"
