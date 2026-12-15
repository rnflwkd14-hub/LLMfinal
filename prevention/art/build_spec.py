"""대본 assets + 덧붙임(overrides) → 그림 생성 명세 (gen_lowvram.py · pixelize 형식). 규칙: prevention/art/STYLE.md

    python prevention/art/build_spec.py survey_counselor draft            # 화풍 비교 시안 (도트·셀 두 문체, 4장씩)
    python prevention/art/build_spec.py survey_counselor base             # 배경·사건 컷·사물·장 카드·해설·제목·기준 초상
    python prevention/art/build_spec.py survey_counselor expr picks.json  # 나머지 표정 (기준 초상 참조 편집)
    python prevention/art/build_spec.py survey_counselor base --style cel # 셀 문체로 (시안 C를 고르면)

picks.json = {"<charId>_<expr0>": "<서버 원본 경로>/s23.png", ...}  기준 초상으로 고른 원본(도트화 전) 경로
출력: prevention/art/spec_<persona>_<stage>[_cel].json + LIST_<persona>.md (그림 목록, base 때)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

STYLE = {
    "pixel": (
        "16-bit pixel art game asset, chunky clean pixel clusters, limited muted palette, hue-shifted shading with warm "
        "highlights and cool blue-violet shadows, flat cel shading with three or four tones per material, no gradients, "
        "no blur, no dithering noise, no anti-aliasing, strong readable silhouettes, contemporary South Korea, "
        "no text, no letters, no words, no logos, no religious symbols, no watermark, no frame"
    ),
    "cel": (
        "clean modern visual novel illustration, thin clean dark lineart, soft two-tone cel shading, muted warm palette "
        "with cool blue-gray shadows, simple readable shapes, gentle slice-of-life mood, contemporary South Korea, "
        "no text, no letters, no words, no logos, no religious symbols, no watermark, no frame"
    ),
}
ROLE = {
    "background": "full-bleed visual novel background, eye-level view, the place fills the entire image edge to edge, "
                  "no people, empty scene, believable everyday details, the key details and focal point in the central vertical third, "
                  "the floor or ground continues naturally across the lower part of the frame, "
                  "no overlays, no user interface, no panels, no blank boards, no empty signs",
    "cutscene": "full-bleed visual novel event illustration, cinematic composition, figures at readable size, "
                "single clear focal moment placed in the central vertical third and upper three quarters, ordinary unglamorous people, "
                "bottom quarter kept simple, no text",
    "card": "full-bleed quiet symbolic still life for a chapter title card, simple composition with one focal object, "
            "generous plain negative space of wall, sky or table surface around the object, "
            "no panels, no blank boards, no frames, no people, no text",
    "item": "close-up of a single object on a plain dark table surface, top-down view, centered, the object fills most "
            "of the frame, any writing shown only as blurred unreadable gray lines",
    "portrait": "visual novel character portrait, waist-up, facing slightly left, plain ordinary likable face (not "
                "idealized), clear simple facial features readable at low resolution, thin dark outline around the "
                "whole figure, flat plain single-color background",
}
EXPR = {
    "neutral": "calm neutral expression", "smile": "warm gentle smile", "concern": "worried caring expression, brows "
    "slightly raised", "earnest": "earnest serious expression, leaning in slightly", "cold": "cold flat expression, "
    "the smile gone, eyes unreadable", "laugh": "bright open laugh", "sad": "sad downcast eyes", "surprised":
    "surprised wide eyes, mouth slightly open", "tired": "tired expression, slight dark circles", "angry":
    "irritated frowning expression", "awkward": "awkward uneasy smile", "thinking": "thoughtful look, hand near chin",
    "happy": "happy relaxed smile", "firm": "firm resolute expression", "pleading": "pleading eyes, hands slightly "
    "raised", "whisper": "leaning close, voice lowered, secretive look", "proud": "proud satisfied expression", "hurt":
    "hurt disappointed look", "teary": "eyes glistening with held-back tears, soft sympathetic face", "stern":
    "stern composed expression, lips pressed, steady gaze", "worried": "worried frown, eyes looking aside", "relieved":
    "relieved exhale, shoulders loosened, small smile", "nervous": "nervous tense face, eyes darting, shoulders raised",
    "flustered": "flustered for a moment, smile frozen, eyes briefly looking away",
}
# 공용 GPU에서 학습과 나눠 쓰는 저VRAM 생성(gen_lowvram.py)로 정한 크기. 12/15부터 상한은 없앴지만 도트화하면 원 해상도로 줄어들므로 크기는 유지. 원 해상도의 2~3배
SIZE = {"background": [1024, 576], "cutscene": [1024, 576], "card": [1024, 576], "item": [768, 528],
        "portrait": [576, 768]}
# 도트 원 해상도: A = 320×180(×3 → 960×540) · B = 480×270(×2 → 960×540). STYLE.md 2절
PIXEL = {
    "A": {"palette_colors": 56, "background": {"native": [320, 180]}, "cutscene": {"native": [320, 180]},
          "card": {"native": [320, 180]}, "item": {"native": [160, 110], "cutout": False},
          "portrait": {"native": [105, 140]}},
    "B": {"palette_colors": 64, "background": {"native": [480, 270]}, "cutscene": {"native": [480, 270]},
          "card": {"native": [480, 270]}, "item": {"native": [240, 165], "cutout": False},
          "portrait": {"native": [180, 240]}},
}
DRAFT_IDS = ["cafe_night", "center_classroom", "item_survey"]  # + 하람 기준 초상


def expr_text(e: str) -> str:
    return EXPR.get(e, e.replace("_", " ") + " expression")


def load(persona: str, story: str | None = None) -> tuple[dict, dict]:
    s = json.loads(Path(story or ROOT / "story" / f"{persona}.json").read_text(encoding="utf-8"))
    p = ROOT / "art" / f"overrides_{persona}.json"
    o = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    for cid, look in o.get("look", {}).items():  # 대본 외형 대신 (예: 신발이 들어가 전신이 된 초상)
        s["cast"][cid]["look"] = look
    return s, o


def base_jobs(s: dict, o: dict) -> list[dict]:
    """배경·사건 컷·사물·장 카드·해설·제목·기준 초상. 프롬프트 = (덧붙임 prompt 또는 대본) + 조명 + 주인공 외형."""
    jobs = []
    light, over, prot = o.get("light", {}), o.get("prompt", {}), o.get("protagonist_look", "")

    def add(i: str, role: str, text: str, kind: str):
        t = over.get(i, text)
        if light.get(i):
            t += ", lighting: " + light[i]
        if prot and i in o.get("protagonist_ids", []):
            t += ", " + o.get("protagonist_look_by_id", {}).get(i, prot)  # 계절별 옷 (12/15 prev-content)
        jobs.append({"id": i, "role": role, "kind": kind, "size": SIZE[role], "prompt": t})

    for k, v in s["assets"]["bg"].items():
        add(k, "background", v, "배경")
    for k, v in s["assets"]["cg"].items():
        add(k, "cutscene", v, "사건 컷")
    for k, v in s["assets"]["item"].items():
        add(k, "item", v, "사물 확대")
    ex = o.get("extra", {})
    for k, v in ex.get("bg", {}).items():
        add(k, "background", v, "배경(추가·변주)")
    for k, v in ex.get("cg", {}).items():
        add(k, "cutscene", v, "사건 컷(추가)")
    for k, v in ex.get("item_extra", {}).items():
        add(k, "item", v, "사물 확대(추가)")
    for k, v in ex.get("card", {}).items():
        add(k, "card", v, "장 카드")
    for k, v in ex.get("explain", {}).items():
        add(k, "background", v, "해설 화면")
    for k, v in ex.get("title", {}).items():
        add(k, "cutscene", v, "제목 화면")
    for cid, c in s["cast"].items():
        e0 = c["expressions"][0]
        jobs.append({"id": f"{cid}_{e0}", "role": "portrait", "kind": f"초상 기준({c['name']})",
                     "size": SIZE["portrait"], "prompt": f"{c['look']}, {expr_text(e0)}"})
    return jobs


def expr_list(s: dict, o: dict) -> dict[str, list[str]]:
    out = {}
    for cid, c in s["cast"].items():
        es = list(c["expressions"][1:])
        es += [e for e in o.get("extra_expressions", {}).get(cid, []) if e not in c["expressions"]]
        out[cid] = list(dict.fromkeys(es))
    return out


def write_list(persona: str, s: dict, o: dict, jobs: list[dict]) -> Path:
    use: dict[str, set] = {}

    def walk(x, ch):
        if isinstance(x, dict):
            for k in ("bg", "cg", "item"):
                if isinstance(x.get(k), str):
                    use.setdefault(x[k], set()).add(ch)
            for v in x.values():
                walk(v, ch)
        elif isinstance(x, list):
            for v in x:
                walk(v, ch)
    for c in s["chapters"]:
        walk(c, c["id"])
    for e in s.get("endings", []):
        walk(e, e["id"])
    L = [f"# 그림 목록 — {persona} (자동 생성: build_spec.py base, 손으로 고치지 않음)", "",
         f"대본 `story/{persona}.json` + 덧붙임 `art/overrides_{persona}.json`. 파일 이름은 `web/public/art/{persona}/<id>.png`.", "",
         "| id | 종류 | 쓰는 곳 | 그릴 것 (요약) |", "|---|---|---|---|"]
    for j in jobs:
        where = ", ".join(sorted(use.get(j["id"], []))) or ("초상" if j["role"] == "portrait" else "화면 전용")
        L.append(f"| `{j['id']}` | {j['kind']} | {where} | {j['prompt'][:90]}… |")
    L += ["", "## 초상 표정 (기준 초상을 참조해 편집 생성)", "", "| 인물 | 기준 | 나머지 표정 |", "|---|---|---|"]
    for cid, es in expr_list(s, o).items():
        c = s["cast"][cid]
        L.append(f"| {c['name']} `{cid}` | {c['expressions'][0]} | {', '.join(es)} |")
    n_expr = sum(len(v) for v in expr_list(s, o).values())
    L += ["", f"합계: 기본 {len(jobs)}장 + 표정 {n_expr}장 = {len(jobs) + n_expr}장"]
    p = ROOT / "art" / f"LIST_{persona}.md"
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p


def main() -> None:
    persona, stage = sys.argv[1], sys.argv[2]
    rest = sys.argv[3:]
    style = "cel" if "--style" in rest and rest[rest.index("--style") + 1] == "cel" else "pixel"
    story = rest[rest.index("--story") + 1] if "--story" in rest else None  # 다른 브랜치 대본 (명세 이름에 _art)
    s, o = load(persona, story)
    suffix = ("" if style == "pixel" else "_cel") + ("_art" if story else "")
    spec = {"version": 2, "note": f"다정한 덫 {persona} {stage} {style} (prevention/art/STYLE.md v1)",
            "out_dir": f"prevention_{persona}{suffix}", "style": STYLE[style], "role_style": ROLE,
            "pixel": PIXEL["B"], "seeds": [11, 23, 37, 41], "candidates": []}
    cands = spec["candidates"]
    spec["out_dir"] = f"prevention_{persona}" + ("_cel" if style == "cel" else "")
    if stage == "draft":
        # 도트(시안 A·B는 같은 원본, 도트화만 다름)와 셀(시안 C) 두 명세를 한 번에 쓴다
        jobs = [j for j in base_jobs(s, o) if j["id"] in DRAFT_IDS]
        cid = "haram"
        c = s["cast"][cid]
        jobs.append({"id": f"{cid}_{c['expressions'][0]}", "role": "portrait", "size": SIZE["portrait"],
                     "prompt": f"{c['look']}, {expr_text(c['expressions'][0])}"})
        outs = []
        for st in ("pixel", "cel"):
            sp = dict(spec, style=STYLE[st], out_dir=f"prevention_{persona}_draft_{st}", seeds=[11, 23],
                      note=f"다정한 덫 {persona} 화풍 시안 {st}",
                      candidates=[{k: v for k, v in j.items() if k != "kind"} for j in jobs])
            out = ROOT / "art" / f"spec_{persona}_draft_{st}.json"
            out.write_text(json.dumps(sp, ensure_ascii=False, indent=1), encoding="utf-8")
            outs.append(out.name)
        print(outs, len(jobs), "장 × 2 seed × 2 문체")
        return
    if stage in ("base", "bgfix", "redo"):
        spec["seeds"] = o.get("seeds_base", spec["seeds"])
        jobs = base_jobs(s, o)
        if stage == "bgfix":  # 12/15: 배경·장 카드에 빈 흰 대화창이 그려진 결함 → 고친 문구로 그 역할만 다시
            jobs = [j for j in jobs if j["role"] in ("background", "card") or j["id"] in o.get("redo_ids", [])]
            spec["out_dir"] += "_bgfix"
        if stage == "redo":  # 12/15 검수 뒤 다시 그릴 것 (redo_ids2: 예 글씨가 깨진 사물)
            jobs = [j for j in jobs if j["id"] in o.get("redo_ids2", [])]
            spec["out_dir"] += "_redo"
        cands += [{k: v for k, v in j.items() if k != "kind"} for j in jobs]
        if stage == "base":
            print(write_list(persona, s, o, jobs).name)
    elif stage == "expr":
        picks = json.loads(Path(rest[0]).read_text(encoding="utf-8"))
        spec["seeds"] = o.get("seeds_expr", [11, 23])
        for cid, es in expr_list(s, o).items():
            c = s["cast"][cid]
            base = picks.get(f"{cid}_{c['expressions'][0]}")
            if not base:
                print("기준 초상 없음:", cid, file=sys.stderr)
                continue
            for e in es:
                cands.append({"id": f"{cid}_{e}", "role": "portrait", "size": SIZE["portrait"], "ref": base,
                              "full_prompt": f"{STYLE[style]}, {ROLE['portrait']}, same person, same face, same "
                                             f"hairstyle and same clothes as the reference image, {c['look']}, now "
                                             f"with a {expr_text(e)}"})
    else:
        sys.exit("stage = draft | base | bgfix | redo | expr")
    out = ROOT / "art" / f"spec_{persona}_{stage}{suffix}.json"
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    roles: dict[str, int] = {}
    for c in cands:
        roles[c["role"]] = roles.get(c["role"], 0) + 1
    print(out.name, len(cands), "장 ×", len(spec["seeds"]), "seed", roles)


if __name__ == "__main__":
    main()
