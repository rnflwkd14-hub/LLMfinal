#!/usr/bin/env bash
# 다정한 덫 — 한 번에 실행 (macOS · Linux · 서버)
#   ./run.sh [--no-llm] [--lan]
#   --no-llm : LLM 대화 서버 없이 게임 화면만 (자유 입력은 선택지로 진행)
#   --lan    : 다른 기기에서도 접속 (화면 없는 서버에서 실행할 때; 브라우저는 열지 않고 주소만 알려 줌)
# 하는 일: 준비물 확인 → 처음이면 화면 설치(npm ci)·모델 받기(ollama pull) → 대화 서버·게임 화면 켜기 → 브라우저 열기
# 끄기: Ctrl+C (이 스크립트가 켠 것만 끈다)
set -u
cd "$(dirname "$0")"

WEB_PORT=5180
API_PORT=8010
MODEL="${PREV_LLM_MODEL:-qwen3.5:4b}"
LLM_URL="${PREV_LLM_URL:-http://localhost:11434}"
LLM_URL="${LLM_URL%/}"
LOG=.run
mkdir -p "$LOG"
USE_LLM=1
LAN=0
for a in "$@"; do
  case "$a" in
    --no-llm) USE_LLM=0 ;;
    --lan) LAN=1 ;;
    *) echo "알 수 없는 옵션: $a (쓸 수 있는 것: --no-llm --lan)"; exit 1 ;;
  esac
done

say() { printf '\033[33m[다정한 덫] %s\033[0m\n' "$*"; }
warn() { printf '\033[31m[다정한 덫] %s\033[0m\n' "$*"; }
has() { command -v "$1" >/dev/null 2>&1; }
url_ok() { curl -s -o /dev/null -m "${2:-3}" "$1"; }

# ── 1. 준비물 ────────────────────────────────────────────────
has curl || { warn 'curl 이 필요합니다 (예: sudo apt install curl).'; exit 1; }
if ! has node; then
  warn 'Node.js가 없습니다. https://nodejs.org 에서 LTS(20 이상)를 설치하세요.'
  warn '  (macOS: brew install node · Ubuntu: https://github.com/nodesource/distributions)'
  exit 1
fi
NODE_MAJOR=$(node -v | sed 's/^v//; s/\..*//')
[ "$NODE_MAJOR" -ge 20 ] || { warn "Node.js $(node -v) 는 너무 낮습니다. 20 이상으로 올려 주세요."; exit 1; }
for p in $WEB_PORT $API_PORT; do
  if url_ok "http://127.0.0.1:$p" 2; then warn "포트 $p 를 이미 다른 프로그램이 쓰고 있습니다. 끄고 다시 실행하세요."; exit 1; fi
done

if [ $USE_LLM = 1 ] && ! has uv; then
  warn 'uv(파이썬 실행기)가 없어 LLM 대화 서버를 건너뜁니다. 설치: curl -LsSf https://astral.sh/uv/install.sh | sh'
  USE_LLM=0
fi
OLLAMA_PID=""
if [ $USE_LLM = 1 ] && ! url_ok "$LLM_URL/api/version"; then
  if has ollama; then
    say 'Ollama를 켭니다...'
    ollama serve > "$LOG/ollama.log" 2>&1 &
    OLLAMA_PID=$!
    for _ in $(seq 30); do url_ok "$LLM_URL/api/version" && break; sleep 1; done
  fi
  if ! url_ok "$LLM_URL/api/version"; then
    warn "Ollama($LLM_URL)에 연결할 수 없어 LLM 대화 서버를 건너뜁니다. 설치: https://ollama.com/download"
    USE_LLM=0
  fi
fi
if [ $USE_LLM = 1 ]; then
  if ! curl -s "$LLM_URL/api/tags" | grep -q "\"name\":\"$MODEL\""; then
    if has ollama; then
      say "모델 $MODEL 을 받습니다 (처음 한 번, 약 3GB)..."
      ollama pull "$MODEL" || { warn '모델 받기 실패 — Ollama를 최신으로 올려 보세요. LLM 없이 진행합니다.'; USE_LLM=0; }
    else
      warn "Ollama 서버에 $MODEL 이 없어 LLM 없이 진행합니다."; USE_LLM=0
    fi
  fi
fi

# ── 2. 게임 화면 설치 (처음 한 번) ───────────────────────────
if [ ! -d prevention/web/node_modules/vite ]; then
  say '게임 화면을 설치합니다 (처음 한 번, 1분 안팎)...'
  npm --prefix prevention/web ci --no-audit --no-fund || { warn 'npm ci 실패 — 위 오류를 확인하세요.'; exit 1; }
fi

# ── 3. 켜기 ─────────────────────────────────────────────────
PIDS=()
cleanup() {
  trap - INT TERM EXIT
  say '끄는 중...'
  for p in ${PIDS[@]+"${PIDS[@]}"} $OLLAMA_PID; do
    pkill -P "$p" 2>/dev/null; kill "$p" 2>/dev/null
  done
  wait 2>/dev/null
  say '모두 껐습니다.'
}
trap 'cleanup; exit 130' INT TERM
trap cleanup EXIT

if [ $USE_LLM = 1 ]; then
  say "LLM 대화 서버를 켭니다 (포트 $API_PORT, 모델 $MODEL)..."
  PREV_LLM_URL="$LLM_URL" PREV_LLM_MODEL="$MODEL" \
    uv run --directory prevention/server uvicorn app:app --port $API_PORT > "$LOG/server.log" 2>&1 &
  PIDS+=($!)
fi
HOST_ARGS=()
[ $LAN = 1 ] && HOST_ARGS=(--host 0.0.0.0)
say "게임 화면을 켭니다 (포트 $WEB_PORT)..."
(cd prevention/web && exec node node_modules/vite/bin/vite.js --port $WEB_PORT --strictPort ${HOST_ARGS[@]+"${HOST_ARGS[@]}"}) > "$LOG/web.log" 2>&1 &
PIDS+=($!)

URL="http://localhost:$WEB_PORT"
for _ in $(seq 60); do url_ok "$URL" && break; sleep 1; done
url_ok "$URL" || { warn "게임 화면이 켜지지 않았습니다. 기록: $LOG/web.log"; exit 1; }
echo
say "게임 주소: $URL"
if [ $LAN = 1 ]; then
  IP=$( (hostname -I 2>/dev/null || ipconfig getifaddr en0 2>/dev/null) | awk '{print $1}')
  [ -n "$IP" ] && say "다른 기기에서: http://$IP:$WEB_PORT  (원격 서버라면: ssh -L $WEB_PORT:localhost:$WEB_PORT <서버> 후 $URL)"
fi
if [ $USE_LLM = 1 ]; then say 'LLM 대화: 켜짐 — 모델을 GPU(또는 CPU)에 올리는 중입니다. 준비되면 알려 드립니다.'
else say 'LLM 대화: 꺼짐 — 자유 입력 자리는 선택지로 진행됩니다.'; fi
say '끄려면 Ctrl+C 를 누르세요.'
if [ $LAN = 0 ]; then
  if [ "$(uname)" = Darwin ]; then open "$URL"; elif has xdg-open && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then xdg-open "$URL" >/dev/null 2>&1; fi
fi

WARM=$((1 - USE_LLM))
while true; do
  for p in "${PIDS[@]}"; do
    kill -0 "$p" 2>/dev/null || { warn "프로그램 하나가 멈췄습니다. 기록 폴더: $LOG"; exit 1; }
  done
  if [ $WARM = 0 ] && curl -s -m 3 "http://localhost:$API_PORT/api/health" | grep -q '"warm":true'; then
    say "LLM 준비 완료 ($MODEL) — 자유 입력에 직접 말을 써 보세요."; WARM=1
  fi
  sleep 2
done
