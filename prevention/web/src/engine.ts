// 화면과 떨어진 진행 논리: 장면 찾기 · 숨은 값 · 조건 분기 · 기록 · 저장
import type { Chapter, ChatReply, ChatTurn, Ending, Fx, LogEntry, Memory, Option, Save, Scene, Story, Tactic, Vars } from "./types";

export type ReviewItem = { tactic: Tactic; status: "got" | "miss" | "none" };
export type Review = { onPath: ReviewItem[]; offPath: Tactic[]; got: ReviewItem[]; missed: ReviewItem[] };

const COND = /^\s*(?:flag:([\w가-힣]+)|(suspicion|reliance|ties)\s*(>=|<=|==|>|<)\s*(-?\d+))\s*$/;
const clamp = (v: number) => Math.max(0, Math.min(10, v));

export class Run {
  story: Story;
  scenes = new Map<string, Scene>();
  chapterOf = new Map<string, Chapter>();
  endingOf = new Map<string, Ending>();
  endingIds = new Set<string>();
  vars: Vars;
  flags = new Set<string>();
  log: LogEntry[] = [];
  signals = new Set<string>(); // 화면에 드러난 신호(사례 번호)
  memory: Memory = { facts: [], promises: [], refusals: [], feeling: "", open: [], turns: 0 };
  said: Record<string, string[]> = {}; // 인물별로 자유 대화에서 이미 한 말 (서버가 되풀이를 막는 데 씀)
  events: string[] = []; // 마지막 대화 뒤에 고른 선택 (다음 대화 때 기억에 접어 넣음)
  visited = new Set<string>(); // 지나온 장면 (해설에서 이번 길의 수법만 보이려고)
  scene: Scene;
  beat = 0;

  constructor(story: Story, save?: Save) {
    this.story = story;
    for (const ch of story.chapters)
      for (const sc of ch.scenes) {
        this.scenes.set(sc.id, sc);
        this.chapterOf.set(sc.id, ch);
      }
    for (const e of story.endings) {
      this.endingIds.add(e.id);
      for (const sc of e.scenes) {
        this.scenes.set(sc.id, sc);
        this.endingOf.set(sc.id, e);
      }
    }
    this.vars = { ...story.vars_init };
    this.scene = story.chapters[0].scenes[0];
    this.visited.add(this.scene.id);
    if (save && save.story === story.id && this.scenes.has(save.scene)) {
      this.scene = this.scenes.get(save.scene)!;
      this.beat = save.beat;
      this.vars = { ...save.vars };
      this.flags = new Set(save.flags);
      this.log = save.log;
      this.signals = new Set(save.signals);
      this.visited = new Set(save.visited ?? []);
      if (save.memory) this.memory = save.memory;
      this.events = save.events ?? [];
      this.said = save.said ?? {};
    }
  }

  get ending(): Ending | undefined {
    return this.endingOf.get(this.scene.id);
  }
  get chapter(): Chapter | undefined {
    return this.chapterOf.get(this.scene.id);
  }

  apply(fx?: Fx) {
    if (!fx) return;
    for (const k of ["suspicion", "reliance", "ties"] as const) if (fx[k]) this.vars[k] = clamp(this.vars[k] + fx[k]!);
    if (fx.flag) this.flags.add(fx.flag);
  }

  test(expr: string): boolean {
    return expr.split("&&").every((part) => {
      const m = COND.exec(part);
      if (!m) return false;
      if (m[1]) return this.flags.has(m[1]);
      const v = this.vars[m[2] as keyof Vars], n = Number(m[4]);
      return m[3] === ">=" ? v >= n : m[3] === "<=" ? v <= n : m[3] === ">" ? v > n : m[3] === "<" ? v < n : v === n;
    });
  }

  /** 장면 끝에서 갈 곳: branch(첫 일치) → next. 없으면 undefined (결말 마지막 장면) */
  after(sc: Scene = this.scene): string | undefined {
    for (const b of sc.branch ?? []) if (this.test(b.if)) return b.next;
    return sc.next;
  }

  /** id로 이동 (결말 id면 그 결말의 첫 장면) */
  go(id: string) {
    if (this.endingIds.has(id)) {
      const e = this.story.endings.find((e) => e.id === id)!;
      this.scene = e.scenes[0];
    } else {
      const sc = this.scenes.get(id);
      if (!sc) throw new Error(`장면 없음: ${id}`);
      this.scene = sc;
    }
    this.visited.add(this.scene.id);
    this.beat = 0;
  }

  record(e: LogEntry) {
    this.log.push(e);
    this.apply(e.fx);
    if (e.kind === "choice") this.events.push(`${e.prompt} → ${e.picked}`.slice(0, 80));
  }

  /** 지금 보일 박자 번호: 조건(if)이 맞지 않는 박자는 건너뜀. 장면 끝이면 beats.length */
  visibleBeat(): number {
    const beats = this.scene.beats;
    while (this.beat < beats.length && beats[this.beat].if && !this.test(beats[this.beat].if!)) this.beat++;
    return this.beat;
  }

  /** 선택(또는 자유 입력의 대체 선택)을 기록하고 다음 장면으로. 갈 곳이 없으면 false */
  choose(o: Option, kind: LogEntry["kind"], prompt: string): boolean {
    this.record({ scene: this.scene.id, kind, prompt, picked: o.t, note: o.note, fx: o.fx });
    const n = o.next ?? this.after();
    if (!n) return false;
    this.go(n);
    return true;
  }

  /** 결말 해설용: 이번 길에서 만난 수법마다 알아챔/지나침 판정 */
  review(e: Ending): Review {
    const noticed = (scene?: string) => this.log.some((l) => l.scene === scene && (l.fx?.suspicion ?? 0) > 0);
    const passed = (scene?: string) => !!scene && this.visited.has(scene);
    const onPath: ReviewItem[] = [];
    const offPath: Tactic[] = [];
    for (const t of e.debrief.tactics) {
      if (t.scene && !this.visited.has(t.scene)) {
        offPath.push(t);
        continue;
      }
      const status = noticed(t.scene) ? "got" : passed(t.scene) ? "miss" : "none";
      onPath.push({ tactic: t, status });
    }
    return {
      onPath,
      offPath,
      got: onPath.filter((x) => x.status === "got"),
      missed: onPath.filter((x) => x.status === "miss"),
    };
  }

  save(): Save {
    return {
      story: this.story.id,
      scene: this.scene.id,
      beat: this.beat,
      vars: { ...this.vars },
      flags: [...this.flags],
      log: this.log,
      signals: [...this.signals],
      visited: [...this.visited],
      memory: this.memory,
      events: this.events,
      said: this.said,
    };
  }
}

const KEY = (id: string) => `dajeong:${id}`;
export const loadSave = (id: string): Save | undefined => {
  try {
    const s = localStorage.getItem(KEY(id));
    return s ? (JSON.parse(s) as Save) : undefined;
  } catch {
    return undefined;
  }
};
export const writeSave = (r: Run) => localStorage.setItem(KEY(r.story.id), JSON.stringify(r.save()));
export const clearSave = (id: string) => localStorage.removeItem(KEY(id));

const DONE = "dajeong:endings";
export const seenEndings = (): Record<string, string[]> => JSON.parse(localStorage.getItem(DONE) ?? "{}");
export const markEnding = (story: string, ending: string) => {
  const d = seenEndings();
  d[story] = [...new Set([...(d[story] ?? []), ending])];
  localStorage.setItem(DONE, JSON.stringify(d));
};

/** 대화 서버가 살아 있는지 (개발 서버는 서버가 꺼져 있으면 {offline:true}를 돌려줌) */
let chatOk: Promise<boolean> | null = null;
export function chatAvailable(): Promise<boolean> {
  chatOk ??= fetch("api/health", { signal: AbortSignal.timeout(4000) })
    .then(async (r) => r.ok && !(await r.json()).offline)
    .catch(() => false);
  return chatOk;
}

/** 자유 입력 대화 한 차례: 서버(prevention/server)가 판정·대사·기억 갱신. 서버가 없으면 null (→ 선택지로 대체) */
export async function chat(r: Run, text: string, history: ChatTurn[]): Promise<ChatReply | null> {
  try {
    const res = await fetch("api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        story: r.story.id, scene: r.scene.id, text, history, vars: r.vars, flags: [...r.flags],
        memory: r.memory, events: r.events, said: r.said[r.scene.input?.npc ?? ""] ?? [],
      }),
      signal: AbortSignal.timeout(300000), // 서버가 모델을 처음 적재하는 중이면 오래 걸릴 수 있음
    });
    if (!res.ok) return null;
    const j = (await res.json()) as ChatReply;
    r.memory = j.memory;
    r.said[j.npc] = [...(r.said[j.npc] ?? []), j.reply].slice(-12);
    if (j.events_used !== false) r.events = [];
    return j;
  } catch {
    return null;
  }
}
