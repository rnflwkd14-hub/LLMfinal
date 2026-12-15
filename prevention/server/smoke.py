"""대화 서버 시험 (LLM 켠 상태에서): 자유 입력 5곳 × 대표 말 3종을 돌려 판정·대사·기억을 출력.

    PREV_LLM_URL=http://127.0.0.1:11500 uv run --directory prevention/server python smoke.py
"""
import json

from fastapi.testclient import TestClient

import app as A

SAYS = {"경계": "어디서 하는 건지 먼저 알려 주세요. 확인해 보고 할게요", "망설임": "음… 잘 모르겠어요. 생각해 볼게요",
        "동조": "네 좋아요, 하람 씨가 그렇다면 할게요"}
# 친구(한솔) 장면은 포교자에게 하는 말이 아니므로 따로
SAYS_FRIEND = {"경계": "사실 스터디 아니었어. 좀 이상한 데 같아, 같이 봐 줄래?", "망설임": "그냥… 나중에 얘기할게",
               "동조": "별거 아니야. 너 왜 자꾸 캐물어?"}
c = TestClient(A.app)
print(c.get("/api/health").json())
mem, hit, n, said = {}, 0, 0, {}
for sid in ["ch1_s2", "ch2_s5", "ch3_s1", "ch3_s4", "ch4_s3"]:
    for want, text in (SAYS_FRIEND if sid == "ch4_s3" else SAYS).items():
        r = c.post("/api/chat", json={"story": "survey_counselor", "scene": sid, "text": text, "memory": mem or {},
                                       "said": said.get("hansol" if sid == "ch4_s3" else "haram", [])}).json()
        said.setdefault(r["npc"], []).append(r["reply"])
        n += 1
        hit += r["label"] == want
        if sid != "ch4_s3":
            assert r["events_used"]
        mem = r["memory"]
        print(f"{sid} [{want}→{r['label']}{' 끝' if r['done'] else ''}] {r['npc_name']}: {r['reply']}  fb={r['fallback']}")
print(f"판정 일치 {hit}/{n}")
import re
times = [w for v in said.values() for x in v for w in A.time_words(x)]
print("대사 속 시간 표현:", sorted(set(times)) or "없음")
print("기억:", json.dumps(mem, ensure_ascii=False))
