#!/usr/bin/env bash
# opencode serve 데몬의 기동·상태·종료를 한곳에서 관리한다.
# bash 3.2 호환: flock이 없는 macOS에서는 mkdir 락을 사용한다.

set -uo pipefail

usage() {
  echo "사용법: bash scripts/opencode-serve-ctl.sh {ensure|status|start|stop|sessions|session|create|abort|reload|freshness|recycle}" >&2
  exit 64
}

[ "$#" -eq 1 ] || usage
ACTION="$1"
case "$ACTION" in ensure|status|start|stop|sessions|session|create|abort|reload|freshness|recycle) ;; *) usage ;; esac

# 테스트 및 격리 실행에는 아래 환경 변수로 실제 사용자 경로를 대체할 수 있다.
ENV_FILE="${OPENCODE_SERVE_ENV_FILE:-$HOME/.config/opencode/serve.env}"
SECRETS_FILE="${OPENCODE_SECRETS_ENV_FILE:-$HOME/.config/opencode/secrets.env}"
STATE_DIR="${OPENCODE_SERVE_STATE_DIR:-$HOME/.local/state/orchestrate}"
START_TIMEOUT="${OPENCODE_SERVE_START_TIMEOUT:-30}"
POLL_INTERVAL="${OPENCODE_SERVE_POLL_INTERVAL:-1}"
LOG_FILE="$STATE_DIR/serve.log"
PID_FILE="$STATE_DIR/serve.pid"

case "$START_TIMEOUT:$POLL_INTERVAL" in
  *[!0-9:]*|:*|*:)
    echo "기동 대기 시간은 0 이상의 정수여야 합니다." >&2
    exit 64
    ;;
esac
WAIT_INCREMENT="$POLL_INTERVAL"
[ "$WAIT_INCREMENT" -gt 0 ] || WAIT_INCREMENT=1
LOCK_WAIT_MAX=$((START_TIMEOUT + 10))

# 권한 검사는 두 파일에 같은 규칙으로 적용한다. bash 3.2 호환을 위해 함수로만 묶는다.
check_env_perm() {
  CHECK_FILE="$1"
  CHECK_MODE=$(ls -ld "$CHECK_FILE") || { echo "serve 환경 파일 검사 실패: $CHECK_FILE" >&2; exit 64; }
  # 공백 분할(set --) 대신 첫 공백 뒤를 제거해 ls의 첫 토큰만 안전하게 취한다.
  CHECK_MODE=${CHECK_MODE%% *}
  case "$CHECK_MODE" in
    [-dlbcps][r-][w-][xsS-][r-][w-][xsS-][r-][w-][xsStT-]|[-dlbcps][r-][w-][xsS-][r-][w-][xsS-][r-][w-][xsStT-][@+.])
      ;;
    *)
      echo "serve 환경 파일 권한 형식 인식 실패: $CHECK_FILE" >&2
      exit 64
      ;;
  esac
  case "$CHECK_MODE" in
    ????[rw]*|?????[rw]*|???????[rw]*|????????[rw]*)
      echo "serve 환경 파일 권한이 너무 열려 있습니다(그룹/기타 읽기·쓰기 금지): $CHECK_FILE" >&2
      exit 64
      ;;
  esac
}

[ -f "$ENV_FILE" ] || {
  echo "serve 환경 파일 없음: $ENV_FILE" >&2
  exit 64
}
check_env_perm "$ENV_FILE"
# 프로바이더 키는 serve 프로세스가 직접 읽는다. v3 serve+attach 부터 모델 호출이
# run-delegation.sh 의 자식이 아니라 상주 데몬 안에서 일어나므로, 위임 직전 주입만으로는
# opencode.json 의 {env:...} 참조가 데몬에서 빈 값이 된다 (2026-09-03·09-04 실측:
# antigravity `Unauthorized` · qwencloud `No API-key provided.` — 후자는 KF-18).
# 권한 검사는 `set -a` 밖에서 끝낸다 — 함수 지역변수까지 export 되면 안 된다.
LOAD_SECRETS=0
if [ -f "$SECRETS_FILE" ]; then
  check_env_perm "$SECRETS_FILE"
  LOAD_SECRETS=1
fi
unset CHECK_FILE CHECK_MODE

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
if [ "$LOAD_SECRETS" -eq 1 ]; then
  # shellcheck disable=SC1090
  . "$SECRETS_FILE"
fi
set +a
unset LOAD_SECRETS

PORT="${OPENCODE_SERVE_PORT:-}"
PW="${OPENCODE_SERVER_PASSWORD:-}"
[ -n "$PORT" ] && case "$PORT" in *[!0-9]*) false ;; *) true ;; esac || {
  echo "OPENCODE_SERVE_PORT가 없거나 올바르지 않습니다: $ENV_FILE" >&2
  exit 64
}
case "$PW" in *'"'*|*\\*|*"
"*)
  echo "OPENCODE_SERVER_PASSWORD에 따옴표, 역슬래시 또는 개행을 사용할 수 없습니다: $ENV_FILE" >&2
  exit 64
  ;;
esac

server_request() {
  # 비밀번호는 stdin으로 전달한 curl 설정에만 넣어 프로세스 목록에 노출하지 않는다.
  REQUEST_PATH="$1"
  REQUEST_METHOD="${2:-GET}"
  REQUEST_OUTPUT="${3:-body}"
  REQUEST_MAX_TIME="${4:-5}"
  case "$REQUEST_OUTPUT" in body|code|bodycode) ;; *) return 64 ;; esac
  case "$REQUEST_MAX_TIME" in ''|*[!0-9]*) return 64 ;; esac
  case "$REQUEST_MAX_TIME" in *[1-9]*) ;; *) return 64 ;; esac
  if [ "$REQUEST_OUTPUT" = "code" ]; then
    curl --config - --silent --show-error --output /dev/null --write-out '%{http_code}' \
      --request "$REQUEST_METHOD" --max-time "$REQUEST_MAX_TIME" <<EOF
user = "opencode:$PW"
url = "http://127.0.0.1:$PORT$REQUEST_PATH"
EOF
  elif [ "$REQUEST_OUTPUT" = "body" ]; then
    curl --config - --silent --show-error --request "$REQUEST_METHOD" --max-time "$REQUEST_MAX_TIME" <<EOF
user = "opencode:$PW"
url = "http://127.0.0.1:$PORT$REQUEST_PATH"
EOF
  else
    curl --config - --silent --show-error --request "$REQUEST_METHOD" --max-time "$REQUEST_MAX_TIME" --write-out '\n%{http_code}' <<EOF
user = "opencode:$PW"
url = "http://127.0.0.1:$PORT$REQUEST_PATH"
EOF
  fi
}

health_check() {
  HTTP_CODE=$(server_request "/global/health" GET code)
  HEALTH_CURL_STATUS=$?
  if [ "$HEALTH_CURL_STATUS" -ne 0 ]; then
    echo "opencode 헬스체크 curl 실패(종료 코드: $HEALTH_CURL_STATUS)" >&2
    return 1
  fi
  [ "$HTTP_CODE" = "200" ] || { echo "opencode 헬스체크 HTTP 응답: ${HTTP_CODE:-없음}" >&2; return 1; }
}

require_session_id() {
  SESSION_ID="${OPENCODE_SERVE_ACTION_ID:-}"
  case "$SESSION_ID" in ''|*[!A-Za-z0-9_-]*)
    echo "OPENCODE_SERVE_ACTION_ID가 없거나 올바르지 않습니다." >&2
    exit 64
    ;;
  esac
}

require_action_dir() {
  ACTION_DIR="${OPENCODE_SERVE_ACTION_DIR:-}"
  case "$ACTION_DIR" in
    /*) ;;
    *)
      echo "OPENCODE_SERVE_ACTION_DIR가 없거나 절대 경로가 아닙니다." >&2
      exit 64
      ;;
  esac
  check_action_dir_chars
}

check_action_dir_chars() {
  # URL 쿼리와 curl 설정을 깨뜨리는 문자는 원본과 정규화된 경로 모두에서 거부한다.
  case "$ACTION_DIR" in
    *[!A-Za-z0-9._/-]*)
      echo "OPENCODE_SERVE_ACTION_DIR에는 영숫자와 . _ / - 만 허용됩니다: $ACTION_DIR" >&2
      exit 64
      ;;
  esac
}

show_start_failure() {
  echo "opencode serve 기동 또는 헬스체크 실패. 로그: $LOG_FILE" >&2
  if [ -f "$LOG_FILE" ]; then
    tail -n 20 "$LOG_FILE" >&2 || true
  fi
}

start_server() {
  [ -n "$PW" ] || {
    echo "OPENCODE_SERVER_PASSWORD가 없어 opencode serve 기동을 거부합니다." >&2
    return 64
  }
  mkdir -p "$STATE_DIR" || { echo "상태 디렉터리 생성 실패: $STATE_DIR" >&2; return 1; }
  # flock 파일 기술자가 데몬으로 상속되면 stop이 자신의 락을 영구 대기한다.
  setsid nohup opencode serve --port "$PORT" 9>&- >> "$LOG_FILE" 2>&1 < /dev/null &
  SERVER_PID=$!
  printf '%s\n' "$SERVER_PID" > "$PID_FILE" || { echo "PID 파일 기록 실패: $PID_FILE. 고아 PID $SERVER_PID 를 종료합니다." >&2; kill "$SERVER_PID" 2>/dev/null || true; return 1; }
}

wait_for_health() {
  WAITED=0
  while [ "$WAITED" -lt "$START_TIMEOUT" ]; do health_check && return 0; sleep "$POLL_INTERVAL"; WAITED=$((WAITED + WAIT_INCREMENT)); done
  health_check
}

acquire_serve_lock() {
  mkdir -p "$STATE_DIR" || { echo "상태 디렉터리 생성 실패: $STATE_DIR" >&2; return 1; }
  if command -v flock >/dev/null 2>&1; then
    exec 9>"$STATE_DIR/opencode-serve.lock"
    if ! flock -n 9; then
      echo "LOCK_WAIT: 다른 serve 제어 작업이 실행 중 — 최대 ${LOCK_WAIT_MAX}초 대기 (락: $STATE_DIR/opencode-serve.lock)"
      flock -w "$LOCK_WAIT_MAX" 9 || { echo "serve 락 획득 실패: $STATE_DIR/opencode-serve.lock" >&2; return 1; }
    fi
  else
    MLOCK="$STATE_DIR/opencode-serve.lock.d"
    WAITED=0
    while ! mkdir "$MLOCK" 2>/dev/null; do
      HOLDER=$(cat "$MLOCK/pid" 2>/dev/null || true)
      if [ -n "$HOLDER" ] && ! kill -0 "$HOLDER" 2>/dev/null; then
        rm -rf "$MLOCK" || { echo "스테일 serve 락 삭제 실패: $MLOCK" >&2; return 1; }
        continue
      fi
      [ "$WAITED" -eq 0 ] && echo "LOCK_WAIT: 다른 serve 제어 작업이 실행 중 — 최대 ${LOCK_WAIT_MAX}초 대기 (락: $MLOCK)"
      sleep 1
      WAITED=$((WAITED + 1))
      [ "$WAITED" -lt "$LOCK_WAIT_MAX" ] || { echo "serve 락 획득 실패: $MLOCK" >&2; return 1; }
    done
    printf '%s\n' "$$" > "$MLOCK/pid" || { echo "serve 락 PID 기록 실패: $MLOCK" >&2; rm -rf "$MLOCK"; return 1; }
    trap 'rm -rf "$MLOCK"' EXIT
  fi
}

stop_server() {
  local expected_pid="${1:-}"
  acquire_serve_lock || return 1
  if [ -n "$expected_pid" ]; then
    SERVER_PID=$(cat "$PID_FILE" 2>/dev/null) || return 4
    [ "$SERVER_PID" = "$expected_pid" ] || return 4
  fi
  if [ ! -f "$PID_FILE" ]; then
    echo "stopped"
    return 0
  fi
  [ -n "$expected_pid" ] || SERVER_PID=$(cat "$PID_FILE")
  case "$SERVER_PID" in ''|*[!0-9]*) rm -f "$PID_FILE"; echo "stopped"; return 0 ;; esac
  # PID 재사용은 pidfile만으로 완전히 방지할 수 없다. 전용 상태 디렉터리의 관리 PID라는 전제다.
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "stopped"
    return 0
  fi
  echo "경고: 활성 세션이 있으면 종료됩니다. opencode serve PID $SERVER_PID 를 종료합니다." >&2
  kill "$SERVER_PID" || { echo "opencode serve 종료 실패: PID $SERVER_PID" >&2; return 1; }
  WAITED=0
  while kill -0 "$SERVER_PID" 2>/dev/null && [ "$WAITED" -lt 5 ]; do sleep 1; WAITED=$((WAITED + 1)); done
  if kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "opencode serve PID $SERVER_PID 가 SIGTERM 후에도 남아 SIGKILL을 보냅니다." >&2
    kill -KILL "$SERVER_PID" || { echo "opencode serve 강제 종료 실패: PID $SERVER_PID" >&2; return 1; }
    sleep 1
  fi
  kill -0 "$SERVER_PID" 2>/dev/null && { echo "opencode serve 종료 검증 실패: PID $SERVER_PID" >&2; return 1; }
  rm -f "$PID_FILE"
  echo "stopped"
}

file_epoch() {
  local epoch
  epoch=$(stat -L -c %Y "$1" 2>/dev/null) || epoch=$(stat -L -f %m "$1" 2>/dev/null) || return 1
  case "$epoch" in ''|*[!0-9]*) return 1 ;; esac
  printf '%s\n' "$epoch"
}

check_freshness() {
  local proc_root config_dir config_files started lstart exe binary mt name
  local btime ticks clk_tck
  proc_root="${OPENCODE_SERVE_PROC_ROOT:-/proc}"
  config_dir="${OPENCODE_SERVE_CONFIG_DIR:-$HOME/.config/opencode}"
  config_files="${OPENCODE_SERVE_CONFIG_FILES-opencode.json model-policy.json provider-models.json}"
  FRESH_PID=""
  FRESH_REASONS=""
  FRESH_REPORT="NOT_RUNNING"
  [ -f "$PID_FILE" ] || return 0
  FRESH_PID=$(cat "$PID_FILE" 2>/dev/null) || { FRESH_REPORT="UNKNOWN PID 파일 읽기 실패"; return 3; }
  case "$FRESH_PID" in ''|*[!0-9]*) return 0 ;; esac
  if [ "$FRESH_PID" -le 1 ]; then
    FRESH_REPORT="UNKNOWN $FRESH_PID — 안전하지 않은 PID"
    return 3
  fi
  if ! kill -0 "$FRESH_PID" 2>/dev/null; then
    if [ -d "$proc_root/$FRESH_PID" ]; then
      FRESH_REPORT="UNKNOWN $FRESH_PID — 프로세스 존재 여부와 신호 권한 확인 불가"
      return 3
    fi
    return 0
  fi

  started=""
  if [ -d "$proc_root/$FRESH_PID" ]; then
    # comm에는 공백과 ')'가 가능하므로 마지막 ') ' 뒤에서 필드 22를 찾는다.
    if btime=$(awk '$1 == "btime" && NF == 2 {print $2; found=1; exit} END {if (!found) exit 1}' "$proc_root/stat" 2>/dev/null) &&
       ticks=$(awk '/\) / {sub(/^.*\) /, ""); if (NF >= 20) {print $20; found=1; exit}} END {if (!found) exit 1}' "$proc_root/$FRESH_PID/stat" 2>/dev/null) &&
       clk_tck=$(getconf CLK_TCK 2>/dev/null); then
      case "$btime:$ticks:$clk_tck" in
        *[!0-9:]*|:*|*::*|*:) ;;
        *)
          if [ "$clk_tck" -gt 0 ]; then
            started=$((10#$btime + 10#$ticks / 10#$clk_tck))
          fi
          ;;
      esac
    fi
  fi
  if [ -z "$started" ]; then
    case "${OPENCODE_SERVE_START_EPOCH:-}" in
      ''|*[!0-9]*) ;;
      *) started="$OPENCODE_SERVE_START_EPOCH" ;;
    esac
  fi
  if [ -z "$started" ]; then
    lstart=$(LC_ALL=C ps -o lstart= -p "$FRESH_PID" 2>/dev/null | tr -s ' ' | sed 's/^ //; s/ $//') || { FRESH_REPORT="UNKNOWN $FRESH_PID — 시작 시각 조회 실패"; return 3; }
    [ -n "$lstart" ] || { FRESH_REPORT="UNKNOWN $FRESH_PID — 시작 시각 응답 없음"; return 3; }
    started=$(LC_ALL=C date -d "$lstart" +%s 2>/dev/null) ||
      started=$(LC_ALL=C date -j -f '%a %b %d %T %Y' "$lstart" +%s 2>/dev/null) || {
        FRESH_REPORT="UNKNOWN $FRESH_PID — 시작 시각 해석 실패"; return 3;
      }
  fi
  case "$started" in ''|*[!0-9]*) FRESH_REPORT="UNKNOWN $FRESH_PID — 시작 시각이 정수가 아님"; return 3 ;; esac

  # 상주 데몬은 교체된 바이너리·설정을 자동으로 다시 읽지 않는다.
  if [ -d "$proc_root/$FRESH_PID" ]; then
    exe=$(readlink "$proc_root/$FRESH_PID/exe" 2>/dev/null) || { FRESH_REPORT="UNKNOWN $FRESH_PID — 바이너리 링크 읽기 실패"; return 3; }
    case "$exe" in *' (deleted)') FRESH_REASONS="바이너리 교체됨(exe deleted)" ;; esac
  else
    binary=$(command -v opencode) && mt=$(file_epoch "$binary") || {
      FRESH_REPORT="UNKNOWN $FRESH_PID — 바이너리 수정 시각 확인 실패"; return 3;
    }
    [ "$mt" -le "$started" ] || FRESH_REASONS="바이너리가 serve보다 새로움"
  fi
  # 파일 목록은 공백으로만 분할하고 와일드카드는 확장하지 않는다.
  local names=()
  IFS=' ' read -r -a names <<< "$config_files"
  for name in ${names[@]+"${names[@]}"}; do
    [ -f "$config_dir/$name" ] || continue
    mt=$(file_epoch "$config_dir/$name") || { FRESH_REPORT="UNKNOWN $FRESH_PID — $name 수정 시각 확인 실패"; return 3; }
    if [ "$mt" -gt "$started" ]; then
      FRESH_REASONS="${FRESH_REASONS:+$FRESH_REASONS; }$name 가 serve보다 새로움"
    fi
  done
  if [ -n "$FRESH_REASONS" ]; then
    FRESH_REPORT="STALE $FRESH_PID — $FRESH_REASONS"
    return 1
  fi
  FRESH_REPORT="FRESH $FRESH_PID — 바이너리·설정 변경 없음"
  return 0
}

check_delegation_locks() {
  local lock probe_status lock_dir holder
  local lock_dirs=("$STATE_DIR")
  if [ -n "${ORCHESTRATE_STATE_DIR:-}" ] && [ "$ORCHESTRATE_STATE_DIR" != "$STATE_DIR" ]; then
    lock_dirs[${#lock_dirs[@]}]="$ORCHESTRATE_STATE_DIR"
  fi
  LOCK_REASON=""
  # 락 이름은 core/scripts/run-delegation.sh 174–201행과 동기화해야 한다.
  for lock_dir in "${lock_dirs[@]}"; do
    if [ ! -r "$lock_dir" ] || [ ! -x "$lock_dir" ] || ! ls -A "$lock_dir" >/dev/null 2>&1; then
      LOCK_REASON="위임 상태 디렉터리를 나열할 수 없음"
      return 3
    fi
    for lock in "$lock_dir"/opencode*.lock.d; do
      [ -d "$lock" ] || continue
      [ "${lock##*/}" != opencode-serve.lock.d ] || continue
      holder=$(cat "$lock/pid" 2>/dev/null) || holder=""
      # mkdir와 PID 기록 사이에는 빈 락이 보일 수 있으므로 보수적으로 막는다.
      case "$holder" in
        ''|*[!0-9]*) ;;
        *) kill -0 "$holder" 2>/dev/null || continue ;;
      esac
      LOCK_REASON="위임 진행 중 (${lock##*/})"
      return 1
    done
    for lock in "$lock_dir"/opencode*.lock; do
      [ -f "$lock" ] || continue
      [ "${lock##*/}" != opencode-serve.lock ] || continue
      command -v flock >/dev/null 2>&1 || { LOCK_REASON="위임 락 검사에 필요한 flock 없음"; return 3; }
      # 별도 서브셸의 읽기 전용 fd로 검사하므로 락 파일을 변경하지 않는다.
      (exec 8<"$lock" || exit 3; flock -n 8) 2>/dev/null
      probe_status=$?
      case "$probe_status" in
        0) ;;
        1) LOCK_REASON="위임 진행 중 (${lock##*/})"; return 1 ;;
        *) LOCK_REASON="위임 락 검사 실패 (${lock##*/})"; return 3 ;;
      esac
    done
  done
  return 0
}

case "$ACTION" in
  status)
    if health_check; then
      echo "up"
      exit 0
    fi
    echo "down"
    exit 1
    ;;
  start)
    acquire_serve_lock || exit 1
    start_server || exit $?
    wait_for_health || { show_start_failure; exit 1; }
    echo "started"
    ;;
  ensure)
    health_check && exit 0
    acquire_serve_lock || exit 1
    health_check && exit 0
    start_server || exit $?
    wait_for_health || { show_start_failure; exit 1; }
    ;;
  stop)
    stop_server
    exit $?
    ;;
  freshness|recycle)
    check_freshness
    FRESH_STATUS=$?
    if [ "$ACTION" = freshness ] || [ "$FRESH_STATUS" -ne 1 ]; then
      printf '%s\n' "$FRESH_REPORT"
      exit "$FRESH_STATUS"
    fi
    check_delegation_locks
    LOCK_STATUS=$?
    case "$LOCK_STATUS" in
      1) printf 'STALE_BUSY %s — %s; %s\n' "$FRESH_PID" "$FRESH_REASONS" "$LOCK_REASON"; exit 1 ;;
      3) printf 'UNKNOWN %s — %s\n' "$FRESH_PID" "$LOCK_REASON"; exit 3 ;;
    esac
    stop_server "$FRESH_PID" >&2
    STOP_STATUS=$?
    if [ "$STOP_STATUS" -eq 0 ]; then
      printf 'RECYCLED %s — %s\n' "$FRESH_PID" "$FRESH_REASONS"
    elif [ "$STOP_STATUS" -eq 4 ]; then
      printf 'STALE %s — %s; pid changed, not stopped\n' "$FRESH_PID" "$FRESH_REASONS"
      exit 1
    else
      printf 'STALE %s — %s; stop failed\n' "$FRESH_PID" "$FRESH_REASONS"
      exit 1
    fi
    ;;
  sessions)
    SESSIONS_RESPONSE=$(server_request "/session" GET bodycode) || exit 1
    case "$SESSIONS_RESPONSE" in
      *$'\n'*)
        SESSIONS_HTTP_CODE=${SESSIONS_RESPONSE##*$'\n'}
        SESSIONS_BODY=${SESSIONS_RESPONSE%$'\n'*}
        case "$SESSIONS_HTTP_CODE" in 2??) printf '%s' "$SESSIONS_BODY" ;; *) exit 1 ;; esac
        ;;
      *) exit 1 ;;
    esac
    ;;
  session)
    require_session_id
    SESSION_RESPONSE=$(server_request "/session/$SESSION_ID" GET bodycode) || exit 1
    SESSION_HTTP_CODE=${SESSION_RESPONSE##*$'\n'}
    SESSION_BODY=${SESSION_RESPONSE%$'\n'*}
    case "$SESSION_HTTP_CODE" in 2??) printf '%s' "$SESSION_BODY" ;; *) exit 1 ;; esac
    ;;
  create)
    require_action_dir
    # The first session in a directory opencode has not seen yet (every new phase worktree) takes longer than the
    # 5 s read timeout: measured 2026-10-15 (bot part 156-1, curl 28 after 5002 ms, retry 18 s later instant).
    # Longer budget + one retry; OPENCODE_SERVE_CREATE_TIMEOUT overrides the per-attempt seconds.
    # Known: when the first attempt timed out AFTER the server created the session, the retry creates a second one
    # and the first stays an idle orphan on the serve (no tokens spent; visible in `sessions`). Accepted (PR #204 review).
    CREATE_MAX_TIME="${OPENCODE_SERVE_CREATE_TIMEOUT:-30}"
    case "$CREATE_MAX_TIME" in ''|*[!0-9]*) echo "OPENCODE_SERVE_CREATE_TIMEOUT 는 정수 초여야 한다: '$CREATE_MAX_TIME'" >&2; exit 64 ;; esac
    case "$CREATE_MAX_TIME" in *[1-9]*) ;; *) echo "OPENCODE_SERVE_CREATE_TIMEOUT 는 양의 정수 초여야 한다: '$CREATE_MAX_TIME'" >&2; exit 64 ;; esac
    CREATE_RESPONSE=""
    for CREATE_ATTEMPT in 1 2; do
      CREATE_RESPONSE=$(server_request "/session?directory=$ACTION_DIR" POST bodycode "$CREATE_MAX_TIME") && break
      CREATE_RESPONSE=""
      [ "$CREATE_ATTEMPT" -eq 1 ] && { echo "opencode 세션 create 1차 실패(curl) — 2초 뒤 한 번 더" >&2; sleep 2; }
    done
    [ -n "$CREATE_RESPONSE" ] || exit 1
    case "$CREATE_RESPONSE" in
      *$'\n'*)
        CREATE_HTTP_CODE=${CREATE_RESPONSE##*$'\n'}
        CREATE_BODY=${CREATE_RESPONSE%$'\n'*}
        ;;
      *) exit 1 ;;
    esac
    case "$CREATE_HTTP_CODE" in 2??) ;; *) exit 1 ;; esac
    CREATE_ID=$(printf '%s' "$CREATE_BODY" | jq -er '.id | strings | select(length > 0)') || exit 1
    case "$CREATE_ID" in ''|*[!A-Za-z0-9_-]*) exit 1 ;; esac
    printf '%s\n' "$CREATE_ID"
    ;;
  abort)
    require_session_id
    ABORT_HTTP_CODE=$(server_request "/session/$SESSION_ID/abort" POST code)
    ABORT_CURL_STATUS=$?
    ABORT_HTTP_CODE=${ABORT_HTTP_CODE##*$'\n'}
    if [ "$ABORT_CURL_STATUS" -ne 0 ]; then
      echo "opencode 세션 abort 실패 (curl=$ABORT_CURL_STATUS http=${ABORT_HTTP_CODE:-없음})" >&2
      exit 1
    fi
    case "$ABORT_HTTP_CODE" in
      2??) ;;
      *)
        echo "opencode 세션 abort 실패 (curl=$ABORT_CURL_STATUS http=${ABORT_HTTP_CODE:-없음})" >&2
        exit 1
        ;;
    esac
    echo "aborted"
    ;;
  reload)
    # Drop the serve's cached instance (config + .opencode/agent/*) for ONE directory, so the next session created
    # there reads the files again. The serve caches per directory on first use (measured 2026-10-17: an edited
    # part-orchestrator.md stayed invisible until POST /instance/dispose); stop/ensure would also kill every other
    # project's live parts. Refuses while a part of that directory is in flight (a `.started` marker with no result
    # JSON, or newer than it): disposing would kill that session.
    require_action_dir
    [ -d "$ACTION_DIR" ] || { echo "OPENCODE_SERVE_ACTION_DIR 디렉터리가 없습니다: $ACTION_DIR" >&2; exit 64; }
    # Both writers key their sessions on `pwd -P` of the worktree; a trailing slash, `..` or a symlink would dispose a
    # key nobody uses and then "verify" a fresh instance under it (fake green). Canonicalize first.
    ACTION_DIR=$(cd "$ACTION_DIR" && pwd -P) || { echo "OPENCODE_SERVE_ACTION_DIR를 해석할 수 없습니다: $ACTION_DIR" >&2; exit 64; }
    check_action_dir_chars
    # In-flight detection covers both executors: the supervisor empties `.orchestrate/part<id>.json` right before any
    # spawn (`: > …`), and the file stays empty until the part ends — an empty result JSON = a part is running there.
    # Opencode parts additionally leave a `.opencode.started` marker that must be older than a non-empty result.
    # Not covered: a bare `scripts/run-delegation.sh` run from a shell with no part file (its only trace is the
    # per-project flock, which is shared by every worktree of the project, so it cannot be used to gate one directory).
    for RELOAD_RESULT in "$ACTION_DIR"/.orchestrate/part*.json; do
      [ -f "$RELOAD_RESULT" ] || continue
      case "$RELOAD_RESULT" in *.opencode-usage.json|*.review-*) continue ;; esac
      if [ ! -s "$RELOAD_RESULT" ]; then
        echo "reload 거부: 파트가 진행 중입니다 ($RELOAD_RESULT 이 비어 있음 = 결과 미도착)" >&2
        exit 65
      fi
    done
    for RELOAD_STARTED in "$ACTION_DIR"/.orchestrate/part*.opencode.started; do
      [ -f "$RELOAD_STARTED" ] || continue
      RELOAD_RESULT="${RELOAD_STARTED%.opencode.started}.json"
      if [ ! -s "$RELOAD_RESULT" ] || [ "$RELOAD_STARTED" -nt "$RELOAD_RESULT" ]; then
        echo "reload 거부: 파트가 진행 중입니다 ($RELOAD_STARTED 에 결과 JSON 이 없거나 더 오래됨)" >&2
        exit 65
      fi
    done
    RELOAD_HTTP_CODE=$(server_request "/instance/dispose?directory=$ACTION_DIR" POST code)
    RELOAD_CURL_STATUS=$?
    RELOAD_HTTP_CODE=${RELOAD_HTTP_CODE##*$'\n'}
    if [ "$RELOAD_CURL_STATUS" -ne 0 ]; then
      echo "opencode instance dispose 실패 (curl=$RELOAD_CURL_STATUS http=${RELOAD_HTTP_CODE:-없음})" >&2
      exit 1
    fi
    case "$RELOAD_HTTP_CODE" in
      2??) ;;
      *) echo "opencode instance dispose 실패 (curl=$RELOAD_CURL_STATUS http=${RELOAD_HTTP_CODE:-없음})" >&2; exit 1 ;;
    esac
    # Verify the reload by reading the agent list for that directory (this also warms the new instance).
    RELOAD_AGENTS=$(server_request "/agent?directory=$ACTION_DIR" GET bodycode 30) || { echo "reload 뒤 /agent 조회 실패" >&2; exit 1; }
    RELOAD_AGENTS_CODE=${RELOAD_AGENTS##*$'\n'}
    RELOAD_AGENTS_BODY=${RELOAD_AGENTS%$'\n'*}
    case "$RELOAD_AGENTS_CODE" in 2??) ;; *) echo "reload 뒤 /agent HTTP ${RELOAD_AGENTS_CODE}" >&2; exit 1 ;; esac
    RELOAD_AGENT_NAMES=$(printf '%s' "$RELOAD_AGENTS_BODY" | jq -er '[.[] | .name | strings] | select(length > 0) | sort | join(" ")') \
      || { echo "reload 뒤 /agent 응답에 에이전트가 없습니다: ${RELOAD_AGENTS_BODY:0:200}" >&2; exit 1; }
    if [ -f "$ACTION_DIR/.opencode/agent/part-orchestrator.md" ]; then
      case " $RELOAD_AGENT_NAMES " in
        *" part-orchestrator "*) ;;
        *) echo "reload 뒤 part-orchestrator 가 로드되지 않았습니다 (agents: $RELOAD_AGENT_NAMES)" >&2; exit 1 ;;
      esac
    fi
    echo "reloaded $ACTION_DIR agents: $RELOAD_AGENT_NAMES"
    ;;
esac
