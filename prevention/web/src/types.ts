// 대본 형식 (prevention/story/SCHEMA.md 와 같음)
export type Fx = { suspicion?: number; reliance?: number; ties?: number; flag?: string };
export type Option = { t: string; fx?: Fx; note?: string; next?: string };
export type Beat = {
  if?: string; // 조건이 맞을 때만 보임 (예: "flag:no_number", "suspicion>=4")
  n?: string;
  who?: string;
  expr?: string;
  t?: string;
  think?: string;
  phone?: { from: string; t: string };
  item?: string;
  cg?: string;
  signal?: string;
  hint?: string;
};
export type Judge = { fx?: Fx; next?: string; note?: string };
export type Scene = {
  id: string;
  bg?: string;
  cg?: string;
  cases?: string[];
  beats: Beat[];
  choice?: { prompt: string; options: Option[] };
  input?: {
    prompt: string;
    fallback_options: Option[];
    judge: Partial<Record<"경계" | "망설임" | "동조", Judge>>;
    npc?: string;
    medium?: "face" | "phone";
    goal?: string;
    max_turns?: number;
  };
  next?: string;
  branch?: { if: string; next: string }[];
};
export type Chapter = { id: string; stage: string; title: string; date?: string; scenes: Scene[] };
export type Tactic = { code: string; scene?: string; what: string; signal: string; cases?: string[]; say: string };
export type Ending = {
  id: string;
  kind: string;
  title: string;
  scenes: Scene[];
  debrief: { summary: string; tactics: Tactic[]; real_cases?: string[]; help?: string };
};
export type CastMember = { name: string; role: string; look?: string; expressions: string[] };
export type Story = {
  id: string;
  title: string;
  logline: string;
  protagonist: { name: string; situation?: string; why_vulnerable?: string };
  cast: Record<string, CastMember>;
  assets: { bg: Record<string, string>; cg: Record<string, string>; item: Record<string, string> };
  vars_init: { suspicion: number; reliance: number; ties: number };
  chapters: Chapter[];
  endings: Ending[];
};
export type Vars = { suspicion: number; reliance: number; ties: number };
export type LogEntry = { scene: string; kind: "choice" | "input"; prompt: string; picked: string; note?: string; fx?: Fx };
// 포교자의 '기록 노트' = 긴 요약 기억 (서버가 차례마다 갱신)
export type Memory = { facts: string[]; promises: string[]; refusals: string[]; feeling: string; open: string[]; turns: number };
export type Label = "경계" | "망설임" | "동조";
export type ChatTurn = { me: string; npc: string };
export type ChatReply = { reply: string; npc: string; npc_name: string; expr: string; label: Label; done: boolean; memory: Memory; fallback: string[]; why: string; events_used?: boolean };
export type Save = { story: string; scene: string; beat: number; vars: Vars; flags: string[]; log: LogEntry[]; signals: string[]; visited?: string[]; memory?: Memory; events?: string[]; said?: Record<string, string[]> };
