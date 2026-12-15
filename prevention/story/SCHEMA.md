# 대본 형식 (story/<persona>.json)

```jsonc
{
  "id": "survey_counselor",
  "title": "편 제목",
  "logline": "한두 문장 요약",
  "protagonist": {"name": "지우", "situation": "주인공 처지", "why_vulnerable": "넘어갈 이유"},
  "cast": {
    "<charId>": {"name": "윤하람", "role": "포교자|친구|가족|조력자|기타",
                  "look": "그림용 외형 영어 묘사 (나이대·머리·옷·특징)",
                  "expressions": ["neutral", "smile", "concern", "earnest", "cold", "..."]}  // 그림으로 만들 표정 목록
  },
  "assets": {
    "bg":   {"<bgId>": "장소·시간대 영어 묘사"},          // 배경 (편당 8~14)
    "cg":   {"<cgId>": "사건 장면 영어 묘사 (인물 포함)"},  // 큰 사건 컷 (편당 3~6)
    "item": {"<itemId>": "사물 확대 영어 묘사"}             // 설문지·전단 등 (편당 2~5)
  },
  "vars_init": {"suspicion": 0, "reliance": 0, "ties": 6},
  "chapters": [
    {"id": "ch1", "stage": "접근", "title": "장 제목", "date": "3월 둘째 주 화요일 밤", "scenes": [
      {"id": "ch1_s1", "bg": "<bgId>", "cases": ["c004", "c115"],
       "beats": [
         {"n": "서술 (주인공 시점 1인칭 아님, 담백한 현재형)"},
         {"who": "<charId>", "expr": "smile", "t": "대사"},
         {"who": "me", "t": "주인공 대사 (선택 없이 정해진 말)"},
         {"think": "주인공 속마음"},
         {"phone": {"from": "<charId>|앱 이름", "t": "메시지 내용"}},
         {"item": "<itemId>", "t": "사물 설명"},
         {"cg": "<cgId>", "t": "사건 설명"},
         {"signal": "c004", "hint": "작은 어긋남 (화면에는 '…?' 낌새, 해설에서 풀이)"}
       ],
       "choice": {"prompt": "질문",
                  "options": [{"t": "선택지", "fx": {"suspicion": 1}, "note": "해설에 남길 한 줄", "next": "ch1_s2"}]},
       "input": {"npc": "<charId> 대화 상대", "medium": "face|phone", "topic": "이 자리의 요구를 짧게 (기록 노트 항목 머리말)","goal": "이 자리에서 상대가 얻으려는 것",
                "max_turns": 3,   // LLM 대화 차례 수 (서버가 있을 때)
                "prompt": "자유 입력 상황", "fallback_options": [...같은 형식...],
                 "judge": {"경계": {"fx": {...}, "next": "..."}, "망설임": {...}, "동조": {...}}},
       "next": "ch1_s2",                         // choice/input이 없을 때
       "branch": [{"if": "suspicion>=6", "next": "end_early"}]   // 조건 분기 (위에서부터 첫 일치)
      }
    ]}
  ],
  "endings": [
    {"id": "end_early", "kind": "빠른 탈출|늦은 탈출|구하는 사람|깊은 곳", "title": "결말 제목",
     "scenes": [ ...장면 형식 같음, 마지막 장면은 next 없음... ],
     "debrief": {
       "summary": "이 편에서 쓰인 수법 흐름 요약",
       "tactics": [{"code": "설문미끼", "scene": "ch1_s1", "what": "무슨 일이 있었나", "signal": "알아챌 수 있었던 신호",
                    "cases": ["c004"], "say": "이렇게 말하면 된다 (거절 문장)"}],
       "real_cases": ["실제 사례 의역 2~3개 (claude_summary.json에서)"],
       "help": "도움받을 곳 일반 안내"}}
  ]
}
```

## 규칙
- `who`는 cast 키 또는 `me`. `expr`은 그 인물의 expressions 안에서만
- `bg`·`cg`·`item`은 assets 안의 키만
- 조건식: `suspicion|reliance|ties` + `>= <= > < ==` + 정수, `&&`로 묶기. 선택 기록은 `flag:<name>` (`fx`에 `"flag": "<name>"`)
- 모든 `next`는 존재하는 장면 또는 결말 id
- beat에 `"if": "flag:no_number"` 처럼 조건을 달면 그 조건일 때만 보인다 → 앞 선택에 따라 대사·반응을 바꿀 때 사용 (같은 장면 안에서 갈래 문장을 나란히 두고 if로 고름)
- 한 장면 beats 6~25개, 대사 한 줄 80자 이내
- 장면마다 `cases`로 근거 사례 표시, 수법이 드러나는 순간에는 `signal` beat
