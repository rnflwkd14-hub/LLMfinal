#!/usr/bin/env bash
# 포교 방지 게임 설문 상담자 편 그림 생성 (현황판 P01). 서버 tmux에서:
#   tmux new -d -s pv_art "bash <체크아웃>/prevention/art/server_gen.sh <체크아웃> [draft|club|base|expr|fix|fix3|all]  (all = 시안 → 동아리 기본 → 설문 기본)"
# 체크아웃 = 브랜치 claude/prev-art-ea22ac 를 받은 폴더 (/data 아래)
# 규칙: 학습(lora_mem·lora_train)이 돌고 있으면 끝날 때까지 기다린다. 12/15부터 VRAM 상한은 없다(사용자 지시:
#       빈 VRAM을 다 쓴다). 다른 사용자의 프로세스는 건드리지 않고, 경로는 /data만.
# 끝 표시: PV_ART_DONE (기록 <B>/pv_art.log)
set -u
REPO=${1:?체크아웃 경로}; WHAT=${2:-all}
B=${GYODAN_BASE:-/data/$USER/projects/LLM}  # 서버 작업 폴더
export GYODAN_BASE=$B HF_HOME=${HF_HOME:-/data/$USER/.cache/huggingface} GYODAN_VRAM_CAP_GB=${GYODAN_VRAM_CAP_GB:-999}  # 12/15 사용자 지시로 상한 없음(빈 VRAM 전부 사용)
PY=${PY:-$B/gyodan-img/.venv/bin/python}
LOG=$B/pv_art.log
A=$REPO/prevention/art
OUT=$B/assets/pv_out            # 도트화 결과 (서버에만)
SEND=$A/out/survey_counselor    # 노트북에 보낼 작은 파일 (원 해상도 PNG·비교 시트)
say() { echo "[$(date '+%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

wait_gpu() {
  while :; do
    busy=""
    tmux has-session -t lora_mem 2>/dev/null && busy="tmux lora_mem"
    pgrep -u "$USER" -f lora_train.py >/dev/null && busy="$busy lora_train"
    free=$(nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits | awk -F', ' '{print $1-$2}')
    if [ -z "$busy" ] && [ "${free:-0}" -ge 3500 ]; then say "GPU 여유 ${free}MiB → 시작"; return; fi
    say "대기: ${busy:-없음} / 남은 VRAM ${free}MiB"; sleep 300
  done
}

gen() { say "생성 $1"; (cd "$REPO" && $PY scripts/server/gen_lowvram.py "$A/$1") >> "$LOG" 2>&1 || say "생성 실패 $1"; }
natives() {  # $1 = 도트화 폴더, $2 = 보낼 폴더
  mkdir -p "$2"; for f in "$1"/*/s*_native.png; do d=$(basename "$(dirname "$f")"); mkdir -p "$2/$d"; cp "$f" "$2/$d/"; done
}

nvidia-smi --query-gpu=memory.used,memory.total --format=csv | tee -a "$LOG"
wait_gpu
mkdir -p "$SEND"
if [ "$WHAT" = draft ] || [ "$WHAT" = all ]; then
  gen spec_survey_counselor_draft_pixel.json
  gen spec_survey_counselor_draft_cel.json
  R=$B/assets/prevention_survey_counselor_draft_pixel
  $PY $A/pixelize_pv.py A $A/spec_survey_counselor_draft_pixel.json $R $OUT/draft_A >> "$LOG" 2>&1
  $PY $A/pixelize_pv.py B $A/spec_survey_counselor_draft_pixel.json $R $OUT/draft_B >> "$LOG" 2>&1
  $PY $A/sheets.py compare $OUT/draft_A $OUT/draft_B $B/assets/prevention_survey_counselor_draft_cel $SEND/compare_draft.png >> "$LOG" 2>&1
  say "시안 끝 → $SEND/compare_draft.png"
fi
if [ "$WHAT" = club ] || [ "$WHAT" = all ]; then   # 동아리 섭외자 편 (게임 첫 편이라 설문 상담자 기본보다 먼저)
  gen spec_club_recruiter_base_art.json
  R=$B/assets/prevention_club_recruiter
  $PY $A/pixelize_pv.py B $A/spec_club_recruiter_base_art.json $R $OUT/club_base_B >> "$LOG" 2>&1
  natives $OUT/club_base_B $A/out/club_recruiter/base_B
  say "동아리 기본 끝 → $A/out/club_recruiter/base_B"
fi
if [ "$WHAT" = base ] || [ "$WHAT" = all ]; then
  gen spec_survey_counselor_base.json
  R=$B/assets/prevention_survey_counselor
  $PY $A/pixelize_pv.py B $A/spec_survey_counselor_base.json $R $OUT/base_B >> "$LOG" 2>&1
  natives $OUT/base_B $SEND/base_B
  say "기본 끝 → $SEND/base_B (원 해상도 PNG, 원본은 $R)"
fi
if [ "$WHAT" = expr ]; then   # picks.json 을 받은 뒤 따로: build_spec.py ... expr picks.json 으로 명세를 먼저 만든다
  gen spec_survey_counselor_expr.json
  R=$B/assets/prevention_survey_counselor
  $PY $A/pixelize_pv.py B $A/spec_survey_counselor_expr.json $R $OUT/expr_B >> "$LOG" 2>&1
  natives $OUT/expr_B $SEND/expr_B
  say "표정 끝 → $SEND/expr_B"
fi
if [ "$WHAT" = fix ]; then   # 12/15 2차: 배경·장 카드 다시(빈 흰 대화창 결함) + 두 편 표정 (기준 초상 = picks_*.json)
  for P in club_recruiter survey_counselor; do
    SFX=$([ $P = club_recruiter ] && echo _art); D=$A/out/$P
    gen spec_${P}_bgfix$SFX.json
    $PY $A/pixelize_pv.py B $A/spec_${P}_bgfix$SFX.json $B/assets/prevention_${P}_bgfix $OUT/${P}_bgfix_B >> "$LOG" 2>&1
    natives $OUT/${P}_bgfix_B $D/bgfix_B
    say "배경 다시 끝 $P → $D/bgfix_B"
  done
  for P in club_recruiter survey_counselor; do
    SFX=$([ $P = club_recruiter ] && echo _art); D=$A/out/$P
    gen spec_${P}_expr$SFX.json
    $PY $A/pixelize_pv.py B $A/spec_${P}_expr$SFX.json $B/assets/prevention_$P $OUT/${P}_expr_B >> "$LOG" 2>&1
    natives $OUT/${P}_expr_B $D/expr_B
    say "표정 끝 $P → $D/expr_B"
  done
fi
if [ "$WHAT" = fix3 ]; then   # 12/15 3차: 동아리 사물 5종 글씨 없이 다시 + 도윤 표정 13종 (기준 = 2차 bgfix s97)
  D=$A/out/club_recruiter
  gen spec_club_recruiter_redo_art.json
  $PY $A/pixelize_pv.py B $A/spec_club_recruiter_redo_art.json $B/assets/prevention_club_recruiter_redo $OUT/club_redo_B >> "$LOG" 2>&1
  natives $OUT/club_redo_B $D/redo_B
  gen spec_club_recruiter_expr2_art.json
  $PY $A/pixelize_pv.py B $A/spec_club_recruiter_expr2_art.json $B/assets/prevention_club_recruiter $OUT/club_expr2_B >> "$LOG" 2>&1
  natives $OUT/club_expr2_B $D/expr_B
  say "3차 끝 → $D/redo_B, $D/expr_B(도윤)"
fi
nvidia-smi --query-gpu=memory.used,memory.total --format=csv | tee -a "$LOG"
say "PV_ART_DONE"
