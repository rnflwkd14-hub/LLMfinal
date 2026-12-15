import "galmuri/dist/galmuri.css";
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "@fontsource/noto-serif-kr/400.css";
import "@fontsource/noto-serif-kr/700.css";
import "./style.css";
import "./themes.css";
import "./messenger.css";
import "./night.css";
import { PixLayer, type Kind } from "./pix";
import artList from "virtual:art-list";
import type { Beat, ChatTurn, Ending, Option, Story } from "./types";
import { Run, chat, chatAvailable, clearSave, loadSave, markEnding, seenEndings, writeSave } from "./engine";
import { SIZES, SPEEDS, THEMES, charMs, loadSettings, saveSettings } from "./settings";

// 대본: prevention/story/*.json (편 순서는 아래 목록)
const files = import.meta.glob<{ default: Story }>("../../story/*.json");
const EPISODES = [
  { id: "survey_counselor", label: "설문 상담자", tag: "심리 설문을 부탁받은 밤" },
  { id: "club_recruiter", label: "동아리 섭외자", tag: "새 학기, 친절한 선배" },
  { id: "fate_director", label: "우연 인연 연출가", tag: "자꾸 마주치는 사람" },
  { id: "online_friend", label: "온라인 모임장", tag: "새벽 단톡방의 위로" },
];
const loadStory = async (id: string) => {
  const f = files[`../../story/${id}.json`];
  return f ? (await f()).default : undefined;
};

const ART = new Set(artList);
// 그림 미리 받기: 그림은 장면마다 서버에서 받아 오므로, 실행 창을 닫아 서버가 꺼지면 이미 연 화면에서
// 아직 안 받은 그림(특히 인물)이 빈 판으로 바뀐다. 제목 화면이 뜨면 모든 그림을 메모리(blob)로 받아 둔다.
// (두 편 합쳐 약 7MB · 로컬이라 1~2초) 받기 전이면 평소처럼 파일 주소를 쓴다.
const BLOB = new Map<string, string>();
let preloading: Promise<void> | null = null;
const preloadArt = () =>
  (preloading ??= (async () => {
    const q = [...ART];
    let i = 0;
    const worker = async () => {
      while (i < q.length) {
        const k = q[i++];
        try {
          const r = await fetch(`art/${k}.png`);
          if (r.ok) BLOB.set(k, URL.createObjectURL(await r.blob()));
        } catch {
          checkServer();
        }
      }
    };
    await Promise.all(Array.from({ length: 6 }, worker));
  })());
const artSrc = (story: string, id: string) => BLOB.get(`${story}/${id}`) ?? `art/${story}/${id}.png`;

// 게임 서버(화면을 보내 주는 run.cmd·run.sh 창)가 꺼졌으면 화면 위에 알린다
let downShown = false;
function checkServer() {
  if (downShown) return;
  fetch(`./?alive=${Date.now()}`, { method: "HEAD", cache: "no-store" }).catch(() => {
    if (downShown) return;
    downShown = true;
    const n = h("div", "server-down", "게임 서버가 꺼졌습니다. 실행 창(run.cmd · run.sh)을 다시 켠 뒤 이 페이지를 새로 고치세요.");
    n.setAttribute("role", "alert");
    document.body.append(n);
  });
}
let settings = loadSettings();

const $ = <T extends HTMLElement = HTMLElement>(sel: string, root: ParentNode = document) => root.querySelector(sel) as T;
const h = <K extends keyof HTMLElementTagNameMap>(tag: K, cls = "", text = "") => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
};
const button = (text: string, cls = "", onClick?: (e: MouseEvent) => void) => {
  const b = h("button", cls, text);
  b.type = "button";
  if (onClick)
    b.onclick = (e) => {
      e.stopPropagation();
      onClick(e);
    };
  return b;
};

// 메뉴 아이콘 (선 아이콘, 글자 대신 · 이름은 aria-label과 마우스 올림 풍선)
const ICON = {
  skip: '<path d="M5 6l7 6-7 6M12 6l7 6-7 6"/>',
  log: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
  title: '<path d="M4 11l8-7 8 7"/><path d="M6 10v10h12V10"/>',
};
const icon = (k: keyof typeof ICON) =>
  `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICON[k]}</svg>`;

document.querySelector("#app")!.innerHTML = `
<div id="pix" aria-hidden="true"></div>
<div id="stage" role="application" aria-label="다정한 덫">
  <div id="bg" class="layer"></div>
  <div id="por"></div>
  <div id="cg" class="layer hidden"></div>
  <div id="item" class="hidden"></div>
  <div id="phone" class="hidden" aria-label="휴대폰 화면"><div class="ph-top"><span class="ph-time"></span><span aria-hidden="true">▮▮▮</span></div><div class="ph-list" aria-live="polite"></div></div>
  <div id="sig" class="hidden" aria-hidden="true">…?</div>
  <div id="box" class="hidden"><div id="name"></div><div id="text"></div><div id="more" aria-hidden="true">▼</div></div>
  <div id="choices" class="hidden"></div>
  <div id="menu" class="hidden" role="toolbar" aria-label="메뉴">
    <button type="button" data-m="skip" aria-pressed="false" aria-label="넘기기">${icon("skip")}</button><button type="button" data-m="log" aria-label="지난 대사">${icon("log")}</button><button type="button" data-m="settings" aria-label="설정">${icon("settings")}</button><button type="button" data-m="title" aria-label="처음으로">${icon("title")}</button>
  </div>
  <div id="card" class="hidden"></div>
  <div id="screen" class="hidden"></div>
  <div id="modal" class="hidden" role="dialog" aria-modal="true"></div>
  <div id="sr" class="sr-only" aria-live="polite"></div>
</div>`;

// ── 화면 맞추기: 가로 화면은 960×540, 세로(휴대폰)는 540×960 판을 늘리거나 줄여 씀 ──
const stage = $("#stage");
// 도트 그림은 판 밖의 고정 층에 정수 배율로 (pix.ts)
const pix = new PixLayer($("#pix"));
pix.onError = checkServer;
pix.anchors = { por: $("#por"), item: $("#item") };
function fit() {
  // 휴대폰은 내용이 넘치면 innerWidth가 커질 수 있어 고정 틀(#app)의 실제 크기로 잰다
  const app = document.querySelector("#app")!;
  const w = app.clientWidth || window.innerWidth, hgt = app.clientHeight || window.innerHeight;
  const portrait = w / hgt < 0.8;
  // 판의 짧은 변은 540으로 두고, 긴 변은 화면 비율에 맞춰 늘려 위아래·좌우 빈 띠를 줄임
  const clampN = (v: number, lo: number, hi: number) => Math.round(Math.max(lo, Math.min(hi, v)));
  const [dw, dh] = portrait ? [540, clampN((540 * hgt) / w, 820, 1200)] : [clampN((540 * w) / hgt, 900, 1100), 540];
  stage.classList.toggle("portrait", portrait);
  stage.style.width = `${dw}px`;
  stage.style.height = `${dh}px`;
  stage.style.transform = `translate(-50%,-50%) scale(${Math.min(w / dw, hgt / dh)})`;
  pix?.layout();
}
window.addEventListener("resize", fit);
window.visualViewport?.addEventListener("resize", fit);
fit();
// ?theme=messenger 처럼 주소로 시안을 바로 볼 수 있음 (설정보다 우선, 저장하지 않음)
const themeParam = new URLSearchParams(location.search).get("theme");
function applySettings() {
  stage.classList.toggle("big", settings.size === "large");
  const t = THEMES.find((x) => x.id === themeParam)?.id ?? settings.theme;
  stage.dataset.theme = t;
  document.body.dataset.theme = t;
}
applySettings();

// ── 그림: public/art/<편>/<id>.png 가 있으면 그 그림, 없으면 같은 자리에 색 판 + 라벨 ──
const KIND = { bg: "배경", cg: "사건 컷", item: "사물 확대", por: "초상" } as const;
const EXPR: Record<string, string> = {
  neutral: "보통", smile: "미소", concern: "걱정", earnest: "진지", teary: "눈물", thinking: "생각", tired: "지침",
  cold: "차가움", laugh: "웃음", worried: "근심", relieved: "안도", stern: "엄함", nervous: "긴장",
};
const exprKo = (e: string) => EXPR[e] ?? e;
const hue = (s: string) => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 360, 7);
const DEV = new URLSearchParams(location.search).has("dev");
function art(kind: Kind, story: string, id: string | undefined, label = "", key = id) {
  const placeholder = () => {
    const ph = h("div", `ph ph-${kind}`);
    if (kind === "por") ph.style.setProperty("--h", String(hue(key ?? id ?? "")));
    // 배경·사건 컷 임시 판에는 글자를 쓰지 않음 (?dev 때만)
    if (DEV || kind === "por" || kind === "item") ph.append(h("b", "", label || KIND[kind]));
    // 그림 파일 이름은 ?dev 일 때만 (화면의 작은 안내 문구 줄이기)
    if (DEV) ph.append(h("span", "ph-id", `${KIND[kind]} 그림 자리 · ${id}`));
    return ph;
  };
  pix.set(kind, id, id && ART.has(`${story}/${id}`) ? artSrc(story, id) : undefined, placeholder);
}

// 말하는 사람마다 글자색 (흰 바탕 대비 4.5:1 이상인 짙은 색)
const WHO_COLORS = ["#3346c9", "#0b7a6c", "#c0263f", "#9a5800", "#7032c9", "#1f6fb8", "#a3337a"];
const whoColor = (id: string) => {
  const ids = Object.keys(run?.story.cast ?? {});
  const i = ids.indexOf(id);
  return WHO_COLORS[(i < 0 ? hue(id) : i) % WHO_COLORS.length];
};

let run: Run | null = null;
let typing: { full: string; timer: number } | null = null;
let waiting: "beat" | "choice" | "card" | "none" = "none";
let skipping = false;
// 지난 대사 (이번 판 전체, 메뉴의 '지난 대사'에서 스크롤해 봄)
type Back = { who: string; line: string; cls: string; color?: string };
let backlog: Back[] = [];
let lastSpeaker = "";
let choiceButtons: HTMLButtonElement[] = [];

const hideAll = (...ids: string[]) => ids.forEach((id) => $(id).classList.add("hidden"));

// ── 처음 화면 ──
async function title() {
  run = null;
  waiting = "none";
  setSkip(false);
  closeModal();
  hideAll("#box", "#choices", "#menu", "#card", "#phone", "#item", "#cg", "#sig");
  pix.clear();
  void preloadArt();
  art("bg", EPISODES[0].id, "title_key"); // 제목 그림 (STYLE.md: 위쪽 하늘을 제목 자리로 비움)
  const scr = $("#screen");
  scr.className = "title";
  scr.innerHTML = `<div class="kicker">친절하게 다가오는 사람과 보내는 몇 주</div><h1>다정한 덫</h1><p class="sub"><span class="kick-alt">친절하게 다가오는 사람과 보내는 몇 주.<br></span>어디서 어긋났는지 알아챌 수 있을까.</p><div class="eps"></div>
  <div class="title-btns"></div>`;
  $(".title-btns", scr).append(button("설정", "", () => openSettings()));
  const seen = seenEndings();
  let first: HTMLButtonElement | null = null;
  for (const ep of EPISODES) {
    const st = await loadStory(ep.id);
    const card = h("div", "ep" + (st ? "" : " off"));
    card.style.setProperty("--i", String(EPISODES.indexOf(ep)));
    card.style.setProperty("--acc", WHO_COLORS[EPISODES.indexOf(ep) % WHO_COLORS.length]);
    card.append(h("div", "ep-label", ep.label), h("div", "ep-title", st?.title ?? "준비 중"), h("div", "ep-tag", st?.logline ?? ep.tag));
    if (st) {
      const n = st.endings.length, got = seen[st.id]?.length ?? 0;
      card.append(h("div", "ep-end", `본 결말 ${got} / ${n}`));
      const row = h("div", "ep-btns");
      const save = loadSave(st.id);
      if (save) {
        const cont = button("이어 하기", "primary", () => begin(st, true));
        row.append(cont);
        first ??= cont;
      }
      const start = button("처음부터", save ? "" : "primary", () => begin(st, false));
      row.append(start);
      first ??= start;
      card.append(row);
    }
    $(".eps", scr).append(card);
  }
  first?.focus({ preventScroll: true });
}

function begin(st: Story, cont: boolean) {
  if (!cont) clearSave(st.id);
  run = new Run(st, cont ? loadSave(st.id) : undefined);
  backlog = [];
  lastSpeaker = "";
  (window as any).__run = run;
  $("#screen").className = "hidden";
  $("#menu").classList.remove("hidden");
  enterScene(true);
}

// ── 장면 ──
function enterScene(fresh = false) {
  const r = run!;
  const sc = r.scene;
  writeSave(r);
  art("bg", r.story.id, sc.bg);
  art("cg", r.story.id, sc.cg);
  $(".ph-list").replaceChildren();
  hideAll("#phone", "#item", "#choices");
  pix.hide("item");
  lastSpeaker = "";
  if (r.beat === 0) art("por", r.story.id, undefined);
  const ch = r.chapter;
  const e = r.ending;
  const firstOfChapter = ch && ch.scenes[0].id === sc.id && r.beat === 0;
  const firstOfEnding = e && e.scenes[0].id === sc.id && r.beat === 0;
  if (firstOfChapter || firstOfEnding || fresh) {
    const card = $("#card");
    card.className = "";
    card.replaceChildren();
    if (e) card.append(h("div", "c-date", "결말"), h("div", "c-title", e.title));
    else {
      const no = ch ? r.story.chapters.indexOf(ch) + 1 : 0;
      const cno = h("div", "c-no", `${no}장`);
      cno.dataset.no = String(no).padStart(2, "0");
      card.append(cno, h("div", "c-title", ch?.title ?? ""), h("div", "c-date", ch?.date ?? ""));
    }
    // 장 카드 그림(card_ch1.. / card_ending)이 있으면 카드 뒤에 깖
    const cid = e ? "card_ending" : `card_ch${ch ? r.story.chapters.indexOf(ch) + 1 : 0}`;
    if (ART.has(`${r.story.id}/${cid}`)) art("cg", r.story.id, cid);
    $("#sr").textContent = card.textContent ?? "";
    hideAll("#box");
    waiting = "card";
    if (skipping) window.setTimeout(() => waiting === "card" && closeCard(), 250);
    return;
  }
  showBeat();
}

function closeCard() {
  $("#card").className = "hidden";
  if (run) art("cg", run.story.id, run.scene.cg);
  showBeat();
}

function showBeat() {
  const r = run!;
  const sc = r.scene;
  if (r.visibleBeat() >= sc.beats.length) return endOfScene();
  const b: Beat = sc.beats[r.beat];
  const box = $("#box"), name = $("#name"), text = $("#text");
  box.classList.remove("hidden", "think", "narr", "me");
  $("#item").classList.add("hidden");
  pix.hide("item");
  if (!b.phone) {
    $("#phone").classList.add("hidden");
    $(".ph-list").replaceChildren();
  }
  // 신호: 화면에는 낌새(…?)만, 풀이는 해설에서
  if (b.signal) {
    r.signals.add(b.signal);
    const s = $("#sig");
    s.classList.remove("hidden");
    s.style.animation = "none";
    void s.offsetWidth;
    s.style.animation = "";
    window.setTimeout(() => s.classList.add("hidden"), 1800);
    if (!b.hint && !b.t) {
      r.beat++;
      return showBeat();
    }
  }
  let who = "", line = "", color = "";
  if (b.who && b.who !== "me") {
    const c = r.story.cast[b.who];
    who = c?.name ?? b.who;
    color = whoColor(b.who);
    const expr = b.expr ?? c?.expressions[0] ?? "neutral";
    art("por", r.story.id, `${b.who}_${expr}`, `${who} · ${exprKo(expr)}`, b.who);
    pix.dim("por", false);
    line = b.t ?? "";
  } else if (b.who === "me") {
    who = r.story.protagonist.name;
    box.classList.add("me");
    pix.dim("por", true);
    line = b.t ?? "";
  } else if (b.think) {
    box.classList.add("think");
    pix.dim("por", true);
    line = b.think;
  } else if (b.phone) {
    const ph = $("#phone");
    ph.classList.remove("hidden");
    $(".ph-time").textContent = r.chapter?.date ?? "";
    const msg = h("div", "ph-msg");
    msg.style.setProperty("--who", whoColor(b.phone.from));
    backlog.push({ who: r.story.cast[b.phone.from]?.name ?? b.phone.from, line: b.phone.t, cls: "phone", color: whoColor(b.phone.from) });
    msg.append(h("div", "ph-from", r.story.cast[b.phone.from]?.name ?? b.phone.from), h("div", "ph-t", b.phone.t));
    $(".ph-list").append(msg);
    box.classList.add("narr");
    line = "";
  } else if (b.item) {
    $("#item").classList.remove("hidden");
    art("item", r.story.id, b.item, b.t ?? "");
    box.classList.add("narr");
    line = b.t ?? "";
  } else if (b.cg) {
    art("cg", r.story.id, b.cg);
    box.classList.add("narr");
    line = b.t ?? "";
  } else {
    box.classList.add("narr");
    line = b.n ?? b.t ?? b.hint ?? "";
  }
  if (b.phone && !line) box.classList.add("hidden");
  name.textContent = who;
  name.classList.toggle("hidden", !who);
  box.style.setProperty("--who", color || "transparent");
  const cls = Array.from(box.classList).filter((c) => c !== "hidden" && c !== "in").join(" ");
  // 말하는 사람이 바뀔 때만 대화창이 새로 떠오름
  const speaker = `${cls}|${who}`;
  if (speaker !== lastSpeaker) {
    box.classList.remove("in");
    void box.offsetWidth;
    box.classList.add("in");
    lastSpeaker = speaker;
  }
  if (line) backlog.push({ who, line, cls, color });
  $("#sr").textContent = b.phone ? `${r.story.cast[b.phone.from]?.name ?? b.phone.from}의 메시지: ${b.phone.t}` : `${who ? who + ": " : ""}${line}`;
  type(text, line);
  waiting = "beat";
  if (skipping) window.setTimeout(() => skipping && waiting === "beat" && advance(), 90);
}

function type(el: HTMLElement, full: string) {
  if (typing) clearInterval(typing.timer);
  typing = null;
  const ms = skipping ? 0 : charMs(settings);
  $("#more").classList.add("hidden");
  if (ms === 0 || !full) {
    el.textContent = full;
    $("#more").classList.remove("hidden");
    return;
  }
  el.textContent = "";
  let i = 0;
  const timer = window.setInterval(() => {
    i += 1;
    el.textContent = full.slice(0, i);
    if (i >= full.length) finishTyping();
  }, ms);
  typing = { full, timer };
}
function finishTyping() {
  if (!typing) return;
  clearInterval(typing.timer);
  $("#text").textContent = typing.full;
  typing = null;
  $("#more").classList.remove("hidden");
}

function advance() {
  if (waiting === "card") return closeCard();
  if (waiting !== "beat") return;
  if (typing) return finishTyping();
  run!.beat++;
  writeSave(run!);
  showBeat();
}

function endOfScene() {
  const r = run!;
  const sc = r.scene;
  if (sc.choice) return showChoice(sc.choice.prompt, sc.choice.options, "choice");
  if (sc.input) return void showInput();
  const n = r.after();
  if (n) {
    r.go(n);
    return enterScene();
  }
  const e = r.ending;
  if (e) return debrief(e);
}

function setSkip(on: boolean) {
  skipping = on;
  const b = $("#menu [data-m=skip]");
  b.setAttribute("aria-pressed", String(on));
  b.classList.toggle("on", on);
  if (on && waiting === "beat") {
    finishTyping(); // 글자가 나오는 중이어도 바로 다음 박자로
    advance();
  }
  if (on && waiting === "card") closeCard();
}

function pick(o: Option, kind: "choice" | "input", prompt: string) {
  const r = run!;
  $("#choices").classList.add("hidden");
  choiceButtons = [];
  backlog.push({ who: r.story.protagonist.name, line: o.t, cls: "pick" });
  if (r.choose(o, kind, prompt)) enterScene();
}

function showChoice(prompt: string, options: Option[], kind: "choice" | "input", note = "") {
  waiting = "choice";
  setSkip(false);
  $("#box").classList.add("hidden");
  const box = $("#choices");
  box.className = "";
  box.replaceChildren();
  if (note) box.append(h("div", "q small", note));
  const q = h("div", "q", prompt);
  q.id = "choice-q";
  box.append(q);
  box.setAttribute("role", "group");
  box.setAttribute("aria-labelledby", "choice-q");
  choiceButtons = options.map((o, i) => {
    const b = button("", "opt", () => pick(o, kind, prompt));
    b.style.setProperty("--i", String(i));
    b.append(h("span", "num", String(i + 1)), h("span", "", o.t));
    box.append(b);
    return b;
  });
  $("#sr").textContent = prompt;
  // 첫 선택지에 바로 포커스를 주면 스페이스 연타로 잘못 고를 수 있어 묶음에 포커스 (Tab으로 선택지, 숫자 키로 바로 고르기)
  box.tabIndex = -1;
  box.focus({ preventScroll: true });
}

async function showInput() {
  const r = run!;
  const inp = r.scene.input!;
  waiting = "choice";
  setSkip(false);
  $("#box").classList.add("hidden");
  if (!(await chatAvailable()))
    return showChoice(inp.prompt, inp.fallback_options, "input");
  const npcId = inp.npc ?? "";
  const npc = r.story.cast[npcId];
  const history: ChatTurn[] = [];
  const box = $("#choices");
  box.className = "input chat";
  const log = h("div", "chatlog");
  log.setAttribute("aria-live", "polite");
  box.replaceChildren(h("div", "q", inp.prompt), log);
  const ta = h("textarea");
  ta.maxLength = 200;
  ta.setAttribute("aria-label", "내가 할 말");
  ta.placeholder = npc ? `${npc.name}에게 할 말을 직접 써 보세요 (Enter 보내기)` : "내가 할 말을 직접 써 보세요";
  const row = h("div", "row");
  const send = button("말하기", "opt", () => void submit());
  const alt = button("선택지로 답하기", "opt ghost", () => showChoice(inp.prompt, inp.fallback_options, "input"));
  row.append(send, alt);
  box.append(ta, row);
  ta.onclick = (e) => e.stopPropagation();
  const bubble = (who: string, text: string, me: boolean) => {
    const d = h("div", "bub" + (me ? " me" : ""));
    d.append(h("div", "bub-who", who), h("div", "bub-t", text));
    log.append(d);
    log.scrollTop = log.scrollHeight;
  };
  const submit = async () => {
    const text = ta.value.trim();
    if (!text || send.dataset.busy) return;
    send.dataset.busy = "1";
    send.textContent = "…";
    ta.value = "";
    bubble(r.story.protagonist.name, text, true);
    const res = await chat(r, text, history);
    delete send.dataset.busy;
    send.textContent = "말하기";
    if (!res) return showChoice(inp.prompt, inp.fallback_options, "input");
    history.push({ me: text, npc: res.reply });
    bubble(res.npc_name, res.reply, false);
    if (npc) art("por", r.story.id, `${npcId}_${res.expr}`, `${npc.name} · ${exprKo(res.expr)}`, npcId);
    pix.dim("por", false);
    writeSave(r);
    if (!res.done) return ta.focus();
    const j = inp.judge[res.label];
    ta.remove();
    const said = history.map((x) => x.me).join(" / ");
    const go = button("계속", "opt", () => pick({ t: `「${said}」 (${res.label})`, fx: j?.fx, note: j?.note, next: j?.next }, "input", inp.prompt));
    row.replaceChildren(go);
    go.focus();
  };
  ta.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      void submit();
    }
  };
  ta.focus();
}

// ── 해설 ──
function tacticCard(t: Ending["debrief"]["tactics"][number], status: string) {
  const it = h("div", "tac " + status);
  const head = h("div", "tac-head");
  head.append(h("span", "code", t.code));
  if (status === "got") head.append(h("span", "mark got", "알아챔"));
  if (status === "miss") head.append(h("span", "mark miss", "지나침"));
  it.append(head, h("div", "tac-what", t.what), h("div", "tac-sig", "신호 · " + t.signal));
  return it;
}

function debrief(e: Ending) {
  const r = run!;
  markEnding(r.story.id, e.id);
  clearSave(r.story.id);
  waiting = "none";
  setSkip(false);
  hideAll("#box", "#choices", "#phone", "#item", "#sig", "#menu");
  pix.clear();
  art("bg", r.story.id, "explain_bg"); // 해설 그림 위에 카드
  const scr = $("#screen");
  scr.className = "debrief";
  const d = e.debrief;
  const rv = r.review(e);
  const wrap = h("div", "db");
  wrap.append(h("div", "db-kind", `결말 · ${e.kind}`), h("h2", "", e.title), h("p", "db-sum", d.summary));

  const score = h("div", "db-score");
  score.append(h("div", "sc got", `알아챈 신호 ${rv.got.length}`), h("div", "sc miss", `지나친 신호 ${rv.missed.length}`));
  wrap.append(score);

  if (rv.got.length) {
    wrap.append(h("h3", "", "알아챈 신호"));
    for (const x of rv.got) wrap.append(tacticCard(x.tactic, "got"));
  }
  if (rv.missed.length) {
    wrap.append(h("h3", "", "지나친 신호"));
    for (const x of rv.missed) wrap.append(tacticCard(x.tactic, "miss"));
  }
  const rest = rv.onPath.filter((x) => x.status === "none");
  if (rest.length) {
    wrap.append(h("h3", "", "이 길에서 쓰인 다른 수법"));
    for (const x of rest) wrap.append(tacticCard(x.tactic, ""));
  }
  if (rv.offPath.length) {
    const det = h("details", "offpath");
    det.append(h("summary", "", `이번 길에서는 만나지 않은 수법 ${rv.offPath.length}개`));
    for (const t of rv.offPath) det.append(h("div", "tac-what", `${t.code} · ${t.what}`));
    wrap.append(det);
  }

  const says = rv.onPath.map((x) => x.tactic).filter((t) => t.say);
  if (says.length) {
    wrap.append(h("h3", "", "이런 말을 들으면, 이렇게 말해도 된다"));
    const ul = h("ul", "say");
    for (const t of says) {
      const li = h("li");
      li.append(h("span", "code", t.code), h("span", "", `“${t.say}”`));
      ul.append(li);
    }
    wrap.append(ul);
  }

  if (d.real_cases?.length) {
    wrap.append(h("h3", "", "실제로 있었던 일 (의역)"));
    const ul = h("ul", "real");
    for (const c of d.real_cases) ul.append(h("li", "", c));
    wrap.append(ul);
  }

  const m = r.memory;
  if (m.facts.length || m.promises.length || m.refusals.length) {
    wrap.append(h("h3", "", "포교자의 기록 노트 — 당신에 대해 쌓인 것"));
    wrap.append(h("p", "help", "실제 사례에서 상담 내용은 '선생님들' 사이에 공유되고, 다음 만남의 미끼로 쓰였습니다. 이번 플레이에서 그들이 적어 둔 것:"));
    const ul = h("ul", "real");
    for (const [k, v] of [["알게 된 것", m.facts], ["약속", m.promises], ["거절·의심", m.refusals], ["다음에 노릴 것", m.open]] as const)
      if (v.length) ul.append(h("li", "", `${k}: ${v.join(" · ")}`));
    if (m.feeling) ul.append(h("li", "", `태도: ${m.feeling}`));
    wrap.append(ul);
  }

  if (r.log.length) {
    const det = h("details", "offpath");
    det.append(h("summary", "", `내가 고른 것 ${r.log.length}개 다시 보기`));
    det.append(logList());
    wrap.append(det);
  }

  wrap.append(h("h3", "", "도움받을 곳"));
  const help = h("div", "helpbox");
  help.append(h("p", "help", d.help ?? "혼자 판단하기 어렵다면 믿을 만한 사람에게 지금 있었던 일을 그대로 이야기해 보세요."));
  help.append(h("p", "help small", "거절해도 괜찮습니다. 약속을 미루거나 연락을 끊는 것도 정당한 선택입니다. 위협을 느끼면 112에 신고할 수 있습니다."));
  wrap.append(help);

  const row = h("div", "ep-btns end");
  row.append(button("다시 하기", "primary", () => begin(r.story, false)), button("처음 화면", "", () => title()));
  wrap.append(row);
  scr.replaceChildren(wrap);
  scr.scrollTop = 0;
  $("#sr").textContent = `결말: ${e.title}. 해설 화면입니다.`;
  (row.firstChild as HTMLButtonElement).focus({ preventScroll: true });
}

function logList() {
  const ol = h("ol", "mylog");
  for (const l of run?.log ?? []) {
    const li = h("li");
    li.append(h("div", "lp", l.prompt), h("div", "lt", "→ " + l.picked));
    if (l.note) li.append(h("div", "ln", l.note));
    ol.append(li);
  }
  return ol;
}

// ── 창: 기록 · 설정 ──
let returnFocus: HTMLElement | null = null;
function openModal(titleText: string, body: HTMLElement[], cls = "") {
  returnFocus = document.activeElement as HTMLElement;
  const m = $("#modal");
  const inner = h("div", "md " + cls);
  const h2 = h("h2", "", titleText);
  h2.id = "md-title";
  m.setAttribute("aria-labelledby", "md-title");
  const close = button("닫기", "primary", () => closeModal());
  inner.append(h2, ...body, close);
  m.replaceChildren(inner);
  m.className = "";
  close.focus();
}
function closeModal() {
  const m = $("#modal");
  if (m.classList.contains("hidden")) return;
  m.className = "hidden";
  returnFocus?.focus?.({ preventScroll: true });
}

// 지난 대사: 탭 두 개(지난 대사 · 고른 것), 목록은 스크롤 (맨 아래가 가장 최근)
function backlogList() {
  const ul = h("div", "bl");
  ul.setAttribute("role", "log");
  for (const x of backlog) {
    const it = h("div", "bl-it " + x.cls);
    if (x.color) it.style.setProperty("--who", x.color);
    if (x.who && !x.cls.includes("narr")) it.append(h("div", "bl-who", x.cls === "pick" ? "내 선택" : x.who));
    it.append(h("div", "bl-t", x.line));
    ul.append(it);
  }
  if (!backlog.length) ul.append(h("p", "help", "아직 지나간 대사가 없습니다."));
  return ul;
}
function showLog() {
  const tabs = h("div", "tabs");
  tabs.setAttribute("role", "tablist");
  const panel = h("div", "tabpanel");
  panel.setAttribute("role", "tabpanel");
  const views: [string, () => HTMLElement][] = [
    ["지난 대사", backlogList],
    ["고른 것", () => (run?.log.length ? logList() : h("p", "help", "아직 고른 것이 없습니다."))],
  ];
  const btns = views.map(([label, make], i) => {
    const b = button(label, "tab", () => select(i));
    b.setAttribute("role", "tab");
    tabs.append(b);
    return b;
  });
  function select(i: number) {
    btns.forEach((b, j) => b.setAttribute("aria-selected", String(i === j)));
    const v = views[i][1]();
    panel.replaceChildren(v);
    requestAnimationFrame(() => (panel.scrollTop = panel.scrollHeight));
  }
  openModal("기록", [tabs, panel], "log");
  select(0);
}

function radioGroup<T extends string>(label: string, name: string, items: readonly { id: T; label: string }[], cur: T, onPick: (v: T) => void) {
  const fs = h("fieldset", "opts");
  fs.append(h("legend", "", label));
  for (const it of items) {
    const lab = h("label");
    const inp = h("input");
    inp.type = "radio";
    inp.name = name;
    inp.value = it.id;
    inp.checked = it.id === cur;
    inp.onchange = () => onPick(it.id);
    lab.append(inp, h("span", "", it.label));
    fs.append(lab);
  }
  return fs;
}

function openSettings() {
  const sample = h("p", "sample", "");
  const demo = () => {
    const t = "글자가 이 속도로 나타납니다.";
    const ms = charMs(settings);
    if (!ms) return void (sample.textContent = t);
    let i = 0;
    const tm = window.setInterval(() => {
      sample.textContent = t.slice(0, ++i);
      if (i >= t.length) clearInterval(tm);
    }, ms);
  };
  const speed = radioGroup("글자 속도", "speed", SPEEDS, settings.speed, (v) => {
    settings = { ...settings, speed: v };
    saveSettings(settings);
    demo();
  });
  const size = radioGroup("글자 크기", "size", SIZES, settings.size, (v) => {
    settings = { ...settings, size: v };
    saveSettings(settings);
    applySettings();
  });
  const reset = button("저장한 진행·결말 기록 지우기", "ghost", () => {
    for (const ep of EPISODES) clearSave(ep.id);
    localStorage.removeItem("dajeong:endings");
    reset.textContent = "지웠습니다";
    if (!run) void title();
  });
  const about = h("p", "help small", "실제 피해 사례를 의역해 만든 가상의 이야기입니다. 등장하는 인물·단체는 모두 지어낸 것입니다.");
  openModal("설정", [speed, sample, size, reset, about]);
  demo();
}

// ── 입력: 클릭·터치, 스페이스/엔터, 숫자 키, Esc ──
stage.addEventListener("click", (e) => {
  const t = e.target as HTMLElement;
  if (t.closest("#screen,#choices,#menu,#modal")) return;
  advance();
});
window.addEventListener("keydown", (e) => {
  const t = e.target as HTMLElement;
  if (e.key === "Escape") return closeModal();
  if (!$("#modal").classList.contains("hidden") || !$("#screen").classList.contains("hidden")) return;
  if (t.closest("textarea,input")) return;
  if (waiting === "choice" && /^[1-9]$/.test(e.key)) {
    const b = choiceButtons[Number(e.key) - 1];
    if (b) {
      e.preventDefault();
      b.click();
    }
    return;
  }
  if (t.closest("button,summary")) return; // 포커스된 단추는 제 기능대로
  if (e.key === " " || e.key === "Enter") {
    e.preventDefault();
    advance();
  }
});
$("#menu").addEventListener("click", (e) => {
  e.stopPropagation();
  const btn = (e.target as HTMLElement).closest("button");
  if (e.detail > 0) btn?.blur(); // 마우스·터치로 누른 뒤 스페이스가 메뉴를 다시 누르지 않게
  const m = btn?.dataset.m;
  if (m === "skip") setSkip(!skipping);
  if (m === "log") showLog();
  if (m === "settings") openSettings();
  if (m === "title") void title();
});

// 시험용: ?ep=survey_counselor&scene=ch3_s2 로 바로 들어가기
const q = new URLSearchParams(location.search);
(async () => {
  const ep = q.get("ep");
  const st = ep ? await loadStory(ep) : undefined;
  if (st) {
    begin(st, false);
    const sc = q.get("scene");
    if (sc) {
      run!.go(sc);
      enterScene(true);
    }
  } else void title();
})();
