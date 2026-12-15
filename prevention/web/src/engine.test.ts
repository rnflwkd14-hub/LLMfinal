// 대본 재생 논리 시험: npm test
import { describe, expect, it } from "vitest";
import { Run } from "./engine";
import type { Option, Story } from "./types";
import raw from "../../story/survey_counselor.json";

const story = raw as unknown as Story;

/** 장면 하나를 끝까지 넘기고 선택 자리에서 pickOpt로 고름. 결말 마지막 장면에 이르면 그 결말 id */
function playthrough(pickOpt: (opts: Option[], r: Run) => Option, maxScenes = 300): { ending: string; run: Run } {
  const r = new Run(story);
  for (let i = 0; i < maxScenes; i++) {
    const sc = r.scene;
    while (r.visibleBeat() < sc.beats.length) r.beat++;
    if (sc.choice) r.choose(pickOpt(sc.choice.options, r), "choice", sc.choice.prompt);
    else if (sc.input) r.choose(pickOpt(sc.input.fallback_options, r), "input", sc.input.prompt);
    else {
      const n = r.after();
      if (!n) return { ending: r.ending!.id, run: r };
      r.go(n);
    }
  }
  throw new Error("결말에 이르지 못함 (순환?)");
}

const by = (k: "suspicion" | "reliance" | "ties", sign = 1) => (opts: Option[]) =>
  [...opts].sort((a, b) => sign * ((b.fx?.[k] ?? 0) - (a.fx?.[k] ?? 0)))[0];

describe("대본 구조", () => {
  const r = new Run(story);
  it("모든 next·branch·judge 가 있는 장면이나 결말을 가리킨다", () => {
    const ok = (id?: string) => !id || r.scenes.has(id) || r.endingIds.has(id);
    for (const sc of r.scenes.values()) {
      expect(ok(sc.next), `${sc.id}.next`).toBe(true);
      for (const b of sc.branch ?? []) expect(ok(b.next), `${sc.id} branch`).toBe(true);
      for (const o of [...(sc.choice?.options ?? []), ...(sc.input?.fallback_options ?? [])]) expect(ok(o.next), `${sc.id} option`).toBe(true);
      for (const j of Object.values(sc.input?.judge ?? {})) expect(ok(j?.next), `${sc.id} judge`).toBe(true);
    }
  });
  it("모든 조건식을 읽을 수 있다 (읽지 못하면 test가 언제나 false)", () => {
    const conds = [...r.scenes.values()].flatMap((sc) => [...(sc.branch ?? []).map((b) => b.if), ...sc.beats.flatMap((b) => (b.if ? [b.if] : []))]);
    const re = /^\s*(?:flag:[\w가-힣]+|(suspicion|reliance|ties)\s*(>=|<=|==|>|<)\s*-?\d+)\s*$/;
    for (const c of conds) for (const part of c.split("&&")) expect(re.test(part), c).toBe(true);
  });
  it("인물·표정·그림 키가 대본 목록 안에 있다", () => {
    for (const sc of r.scenes.values()) {
      if (sc.bg) expect(story.assets.bg[sc.bg], sc.bg).toBeDefined();
      for (const b of sc.beats) {
        if (b.who && b.who !== "me") {
          expect(story.cast[b.who], b.who).toBeDefined();
          if (b.expr) expect(story.cast[b.who].expressions).toContain(b.expr);
        }
        if (b.item) expect(story.assets.item[b.item], b.item).toBeDefined();
        if (b.cg) expect(story.assets.cg[b.cg], b.cg).toBeDefined();
      }
    }
  });
});

describe("숨은 값과 조건", () => {
  it("fx 는 0~10 안에서 더해지고 flag 를 남긴다", () => {
    const r = new Run(story);
    r.apply({ suspicion: 15, ties: -20, flag: "no_number" });
    expect(r.vars).toMatchObject({ suspicion: 10, ties: 0 });
    expect(r.test("flag:no_number")).toBe(true);
    expect(r.test("suspicion>=10 && ties<=0")).toBe(true);
    expect(r.test("suspicion<10")).toBe(false);
    expect(r.test("엉터리")).toBe(false);
  });
  it("조건이 맞지 않는 박자는 건너뛴다", () => {
    const r = new Run(story);
    r.scene = { id: "t", beats: [{ if: "flag:x", n: "숨김" }, { n: "보임" }] };
    r.beat = 0;
    expect(r.visibleBeat()).toBe(1);
    r.flags.add("x");
    r.beat = 0;
    expect(r.visibleBeat()).toBe(0);
  });
  it("branch 는 위에서부터 첫 일치, 없으면 next", () => {
    const r = new Run(story);
    const sc = { id: "t", beats: [], next: "c", branch: [{ if: "suspicion>=5", next: "a" }, { if: "suspicion>=3", next: "b" }] };
    expect(r.after(sc)).toBe("c");
    r.vars.suspicion = 4;
    expect(r.after(sc)).toBe("b");
    r.vars.suspicion = 7;
    expect(r.after(sc)).toBe("a");
  });
  it("선택은 기록되고 fx 가 적용된 뒤 갈 곳을 정한다", () => {
    const r = new Run(story);
    const first = r.scene.id;
    const moved = r.choose({ t: "의심한다", fx: { suspicion: 2 }, next: first }, "choice", "질문");
    expect(moved).toBe(true);
    expect(r.vars.suspicion).toBe(2);
    expect(r.log.at(-1)).toMatchObject({ scene: first, picked: "의심한다" });
    expect(r.events.at(-1)).toContain("의심한다");
  });
});

describe("끝까지 진행", () => {
  it("의심하는 길은 빠른 탈출 쪽, 기대는 길은 깊은 곳 쪽 결말에 이른다", () => {
    const wary = playthrough(by("suspicion"));
    const trusting = playthrough(by("reliance"));
    expect(story.endings.map((e) => e.id)).toContain(wary.ending);
    expect(trusting.ending).not.toBe(wary.ending);
    expect(story.endings.find((e) => e.id === trusting.ending)!.kind).toBe("깊은 곳");
  });
  it("무작위 진행 1000번이 모두 결말에 이르고, 모든 결말이 한 번 이상 나온다", () => {
    let seed = 42;
    const rand = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
    const seen = new Set<string>();
    for (let i = 0; i < 1000; i++) seen.add(playthrough((opts) => opts[Math.floor(rand() * opts.length)]).ending);
    seen.add(playthrough(by("suspicion")).ending).add(playthrough(by("reliance")).ending).add(playthrough(by("ties")).ending);
    expect([...seen].sort()).toEqual(story.endings.map((e) => e.id).sort());
  });
  it("중간 저장을 불러오면 같은 자리·값·기록에서 이어진다", () => {
    const r = new Run(story);
    for (let k = 0; k < 5; k++) {
      const sc = r.scene;
      while (r.visibleBeat() < sc.beats.length) r.beat++;
      const opts = sc.choice?.options ?? sc.input?.fallback_options;
      if (opts) r.choose(opts[0], sc.choice ? "choice" : "input", "q");
      else r.go(r.after()!);
    }
    r.beat = 1;
    const saved = JSON.parse(JSON.stringify(r.save()));
    const r2 = new Run(story, saved);
    expect(r2.scene.id).toBe(r.scene.id);
    expect(r2.beat).toBe(1);
    expect(r2.vars).toEqual(r.vars);
    expect([...r2.flags]).toEqual([...r.flags]);
    expect(r2.log).toEqual(r.log);
    expect([...r2.visited]).toEqual([...r.visited]);
  });
  it("다른 편의 저장은 무시한다", () => {
    const r = new Run(story, { ...new Run(story).save(), story: "other", scene: "ch2_s1" });
    expect(r.scene.id).toBe(story.chapters[0].scenes[0].id);
  });
});

describe("해설", () => {
  it("의심을 올린 장면의 수법은 알아챔, 지나온 장면은 지나침, 안 간 장면은 이번 길 밖", () => {
    const { run, ending } = playthrough(by("reliance"));
    const e = story.endings.find((x) => x.id === ending)!;
    const rv = run.review(e);
    expect(rv.onPath.length + rv.offPath.length).toBe(e.debrief.tactics.length);
    for (const x of rv.onPath) if (x.tactic.scene) expect(run.visited.has(x.tactic.scene)).toBe(true);
    for (const t of rv.offPath) expect(run.visited.has(t.scene!)).toBe(false);
    for (const x of rv.got) expect(run.log.some((l) => l.scene === x.tactic.scene && (l.fx?.suspicion ?? 0) > 0)).toBe(true);

    const wary = playthrough(by("suspicion"));
    const we = story.endings.find((x) => x.id === wary.ending)!;
    expect(wary.run.review(we).got.length).toBeGreaterThan(0);
  });
});
