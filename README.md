# 다정한 덫 — 실제 포교 수법 데이터로 만든 포교 방지 이야기 게임

과목: LLM/VLM 활용 서비스 개발 (2026-2학기) · 20221293 강동균
**보고서: [docs/report/보고서_포교방지게임_20221293_강동균.pdf](docs/report/보고서_포교방지게임_20221293_강동균.pdf)** (원본 [docs/report/deck.html](docs/report/deck.html))

대학 신입생·휴학생·자취를 시작한 20대가 **포교당하는 쪽의 몇 주를 직접 지나가 보는** 비주얼 노벨입니다.
포교자는 악당이 아니라 다정하고 유능한 선배·연구원이고, 수상함은 말이 아니라 **순서와 요구**에서 드러납니다.
플레이어는 그 작은 어긋남을 알아챌 기회를 장면마다 받고, 끝나면 **지나친 신호 · 알아챈 신호 · 근거 사례 번호 · 거절 한 문장 · 확인할 곳**을 받아 갑니다.

| 편 | 상태 | 줄거리 |
|---|---|---|
| 「결과는 만나서 알려 드릴게요」 설문 상담자 편 | 완성 (54장면, 결말 4) | 길거리 설문 → 무료 심리검사 → 상담 → 이름 없는 공부 모임 |
| 「봉사 시간도 다 인정돼요」 동아리 섭외자 편 | 완성 (39장면, 결말 4) | 새터를 놓친 신입생 → 등록 번호 없는 동아리 → 멘토 → 비밀 약속 |
| 우연 인연 연출가 · 온라인 모임장 편 | 줄거리·수법 배분까지 | [prevention/docs/CONTENT_PLAN.md](prevention/docs/CONTENT_PLAN.md) |

![화면](prevention/web/docs/screens/integrate/pc_2_portrait_survey.jpg)

## 한 번에 실행

모든 계산(게임 화면, LLM 판정·대사·기록 노트)은 **실행하는 컴퓨터나 서버 안에서** 돌아갑니다. 외부 API는 쓰지 않습니다.

**준비물**
- [Node.js](https://nodejs.org) 20 이상: 필수
- [uv](https://docs.astral.sh/uv/getting-started/installation/)와 [Ollama](https://ollama.com/download): LLM 대화를 쓸 때. 없으면 자유 입력 자리가 선택지로 바뀌어 게임은 끝까지 진행됩니다.

**실행**

| 환경 | 명령 |
|---|---|
| Windows | `run.cmd` 더블클릭 (또는 `powershell -ExecutionPolicy Bypass -File run.ps1`) |
| macOS · Linux | `./run.sh` |
| 화면 없는 서버 | `./run.sh --lan` → 출력된 주소로 다른 기기에서 접속 (또는 `ssh -L 5180:localhost:5180 <서버>` 후 http://localhost:5180) |

스크립트가 하는 일:
1. 준비물을 확인합니다. 빠진 것은 설치 방법을 알려 줍니다.
2. 처음 실행이면 화면을 설치하고(`npm ci`), 모델을 받습니다(`ollama pull qwen3.5:4b`, 약 3GB).
3. LLM 대화 서버(8010)와 게임 화면(5180)을 켭니다.
4. 브라우저에서 http://localhost:5180 을 엽니다.
5. 모델 예열이 끝나면 "LLM 준비 완료"를 알려 줍니다.

끄려면 실행한 창에서 Ctrl+C를 누릅니다. 스크립트가 켠 것만 끕니다. LLM 없이 화면만 켜려면 `--no-llm`(Windows는 `-NoLLM`)을 붙입니다. 실행 기록은 `.run/` 폴더에 남습니다.

아래 "실행"은 같은 일을 명령으로 하나씩 하는 방법입니다.

## LLM이 맡는 곳

| 단계 | LLM | 하는 일 |
|---|---|---|
| 데이터 추출 | Qwen3.5-4B (Ollama) · Claude Sonnet | 포교 경험 영상 자막·공개 웹 글에서 수법 사례를 JSON으로 추출 → 코드북 18개 코드 · 사례 **333건**(의역) |
| 대본 작성·검수 | Claude Opus (작성) · 별도 검수 에이전트 | 사례 번호를 근거로 단 대본, 고정 평가표로 회차마다 다시 채점 ([prevention/docs/LOOP.md](prevention/docs/LOOP.md)) |
| 자유 입력 대화 | Qwen3.5-4B (Ollama) | 플레이어가 직접 쓴 답을 `경계 / 망설임 / 동조`로 판정 → 포교자의 다음 한 줄 → 포교자의 '기록 노트'(기억) 갱신. LLM이 없거나 실패하면 낱말 규칙과 기본 대사로 대신함 ([prevention/server/app.py](prevention/server/app.py)) |
| 그림 | FLUX.2 klein 4B (로컬 GPU) | 배경·사건 컷·사물·인물 표정 294종을 생성하고 도트로 바꿈 ([prevention/art/STYLE.md](prevention/art/STYLE.md)) |

대본이 뼈대(장면 이동·결말)를 쥐고, LLM은 자유 입력 장면 안의 대화만 만듭니다.

## 폴더

| 폴더 | 내용 |
|---|---|
| [prevention/web/](prevention/web/) | 게임 화면 (Vite + TypeScript). 대본 재생, 숨은 값(의심·의존·관계), 결말 분기, 해설 |
| [prevention/server/](prevention/server/) | 자유 입력 대화 서버 (FastAPI + Ollama) |
| [prevention/story/](prevention/story/) | 편별 대본 JSON, 형식([SCHEMA.md](prevention/story/SCHEMA.md)), 검사기 `validate.py` |
| [prevention/docs/](prevention/docs/) | 설계([DESIGN.md](prevention/docs/DESIGN.md)), 내용 확정안([CONTENT_PLAN.md](prevention/docs/CONTENT_PLAN.md)), 말투, 검수 순환 |
| [prevention/loop/](prevention/loop/) | 대본 검수 회차 기록(점수·지적·고친 것)과 경로 펼침 스크립트 |
| [prevention/art/](prevention/art/) | 그림 명세·생성 스크립트·도트 점검(`finalize.py`) |
| [data/feedback_lab/](data/feedback_lab/) | 코드북, 사례 333건(의역), 페르소나, 영상 목록(메타만) |
| [scripts/feedback_lab/](scripts/feedback_lab/) | 자막 수집 · LLM 수법 추출 · 통계 |
| [docs/FEEDBACK_LAB.md](docs/FEEDBACK_LAB.md) | 데이터 수집 출처, 코드북, 추출 파이프라인과 수치 |
| [scripts/](scripts/) | 그림 생성(`server/gen_lowvram.py`) · 도트화(`art/pixelize.py`) — `prevention/art/`가 부름 |
| [docs/report/](docs/report/) | 보고서 PDF와 원본 HTML, 그림 생성 스크립트 |

## 실행 (명령으로 하나씩)

사전 준비: Node 20+, [uv](https://docs.astral.sh/uv/), (자유 입력 대화를 쓰려면) [Ollama](https://ollama.com)

```powershell
# 1) 게임 화면 → http://localhost:5180
npm --prefix prevention/web ci
npm --prefix prevention/web run dev -- --port 5180

# 2) (선택) 자유 입력 대화 서버 → http://localhost:8010
ollama pull qwen3.5:4b
uv run --directory prevention/server uvicorn app:app --port 8010
```

- 대화 서버가 꺼져 있으면 자유 입력 자리는 같은 자리의 선택지로 바뀌어, 게임은 끝까지 진행됩니다.
- 대화 서버는 켜지자마자 모델을 GPU에 미리 올립니다(예열, 처음 한 번 수십 초). 예열이 끝나기 전에 입력해도 최대 240초까지 기다려 LLM 대답을 받습니다. `/api/health`의 `warm`이 `true`면 준비된 것입니다.
- LLM 없이 서버만 시험하려면 `PREV_MOCK=1`을 켭니다.
- 다른 Ollama를 쓰려면 `PREV_LLM_URL`, `PREV_LLM_MODEL`을 지정합니다.
- 조작과 화면 설명은 [prevention/web/README.md](prevention/web/README.md)에 있습니다.

검사:

```powershell
npm --prefix prevention/web test                                   # 진행 논리 시험
python prevention/story/validate.py prevention/story/survey_counselor.json prevention/story/club_recruiter.json
uv run --directory prevention/server python smoke.py               # LLM 켠 상태에서 판정·대사·기억 확인
```

## 재현: 데이터에서 게임까지

1. **영상 목록 → 자막 수집**: `python scripts/feedback_lab/collect_subs.py probe`, 그다음 `fetch`. 목록은 `data/feedback_lab/video_candidates.csv`에 있습니다. 원문 자막은 저작권 때문에 저장소에 넣지 않았으니, 이 스크립트로 다시 받습니다.
2. **LLM 수법 추출**: `scripts/feedback_lab/extract_tactics.py`는 서버의 Ollama(qwen3.5:4b)로 추출합니다. `claude_summary.py`는 Claude 추출 결과를 검증하고 통계를 냅니다. 사례 모음 `cases_v1.json`은 `prevention/loop/merge_cases.py`로 만듭니다.
3. **페르소나·대본**: `data/feedback_lab/personas_v0.json`을 바탕으로 대본(`prevention/story/*.json`)을 씁니다. 장면마다 근거 사례 번호(cNNN·vNNN·wNNN)가 붙고, `validate.py`와 검수 순환([LOOP.md](prevention/docs/LOOP.md))을 거칩니다.
4. **그림**: `python prevention/art/build_spec.py <편> base`로 그림 명세를 만들고, 서버에서 `prevention/art/server_gen.sh`로 생성한 뒤 `prevention/art/finalize.py`로 도트 변환과 점검을 합니다.

## 데이터와 저작권

- **사례 333건은 모두 의역입니다.** 원문 자막과 기사 본문은 넣지 않았고, 출처 URL과 메타만 담았습니다. 실존 단체 이름은 쓰지 않습니다. 대화 서버에는 금지어 목록이 있습니다.
- 대본·게임 텍스트는 이 과제에서 직접 만든 것입니다. 작성은 Claude가 했고, 각 문서에 기록돼 있습니다. 그림은 로컬 생성 모델로 만들었습니다. 사용한 외부 자료와 라이선스는 [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)와 보고서 '출처' 쪽에 있습니다.
- 코드: MIT ([LICENSE](LICENSE)).
