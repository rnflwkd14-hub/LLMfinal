# 데이터 · 모델 출처와 라이선스

## 사례 데이터 (`data/feedback_lab/`)

| 출처 | 규모 | 목록 | 저장소에 둔 것 |
| --- | --- | --- | --- |
| 공개 영상 자막 (탈퇴자 증언 · 언론 보도 · 예방 교육) | 1차 34편 → 122건, 보강 15편 → 170건 | `data/feedback_lab/video_candidates.csv`, [FEEDBACK_LAB_videos_ko.md](FEEDBACK_LAB_videos_ko.md) | 영상 메타(제목 · 채널 · URL)와 의역 사례만 |
| 웹 기사 · 경험담 | 17편(14개 매체) → 41건 | `prevention/loop/survey_counselor/sources.csv` (매체 · 제목 · 날짜 · URL · 사례 수) | 출처 메타와 의역 사례만 |

- 합계 사례 333건(`cases_v1.json`). 모두 의역이며 실존 단체 · 인물 이름은 넣지 않았습니다.
- 원문 자막과 기사 본문은 저작권 때문에 저장소에 넣지 않았습니다. 자막은 `scripts/feedback_lab/collect_subs.py`로 다시 받을 수 있습니다.
- 성적 착취 · 협박으로 인한 생명 위협 사례는 게임 어디에도 쓰지 않았습니다.

## 분류 틀 (코드북 18개 코드의 근거)

Lifton 사상 개조 8기준 · Singer 6조건 · Hassan BITE 모델 · Cialdini 설득 원리

## 모델

| 모델 | 용도 | 라이선스 |
| --- | --- | --- |
| Qwen3.5-4B (Ollama `qwen3.5:4b`) | 게임 안 자유 입력 판정 · 포교자 대사 · 기록 노트, 1차 사례 추출 | Apache-2.0 |
| Claude Sonnet (Anthropic) | 사례 추출(한국어 영상 34편) | API 이용 약관 |
| FLUX.2 klein 4B | 배경 · 사건 컷 · 사물 · 인물 표정 생성 | Apache-2.0 |

## 그림

- 생성 그림 294종(동아리 편 139 · 설문 편 155)은 모두 로컬에서 생성한 뒤 64색 도트로 바꿨습니다(`prevention/art/STYLE.md`).
- 실존 로고 · 종교 상징은 그리지 않았습니다. 외부 이미지를 학습 · img2img 입력으로 쓰지 않았습니다.
