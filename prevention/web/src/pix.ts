// 도트 그림 전용 층: 그림의 한 '도트'가 화면의 정수 개 기기 픽셀이 되도록 그린다.
// 판(#stage)은 창에 맞춰 소수 배율로 늘고 주는데, 그 안에서 도트 그림을 같이 키우면 도트 크기가 2·3·2·3px처럼 들쭉날쭉해진다.
// 그래서 그림은 판 밖의 고정 층(#pix)에 따로 두고, 위치만 판 안의 자리(#por·#item)를 따라간다.
//   - 배경·사건 컷: 창 전체를 덮는 가장 작은 정수 배율 (가운데 맞춤, 넘치는 부분은 잘림)
//   - 초상·사물: 자리 상자에 들어가는 가장 큰 정수 배율 (배경 배율보다 크지 않게 → 도트 크기를 되도록 맞춤)
//   - 위치는 기기 픽셀 경계에 맞춰 반올림 → 흐림 없음
// 파일은 prevention/art 규칙대로 '원 해상도 ×2'(UNIT=2) PNG. 없으면 같은 크기의 임시 판.

export type Kind = "bg" | "por" | "cg" | "item";
export const NATIVE: Record<Kind, [number, number]> = { bg: [480, 270], cg: [480, 270], por: [180, 240], item: [240, 165] };
export const UNIT = 2; // 파일 픽셀 몇 개가 도트 하나인지

/** 덮기(cover): 창을 다 덮는 가장 작은 정수 배율 */
export const coverScale = (vw: number, vh: number, dpr: number, w: number, h: number) =>
  Math.max(1, Math.ceil(Math.max((vw * dpr) / w, (vh * dpr) / h) - 1e-6));
/** 맞추기(contain): 상자에 들어가는 가장 큰 정수 배율 (최소 1) */
export const fitScale = (bw: number, bh: number, dpr: number, w: number, h: number) =>
  Math.max(1, Math.floor(Math.min((bw * dpr) / w, (bh * dpr) / h) + 1e-6));
/** 초상·사물 배율: 배경과 같은 도트 크기가 원칙(같은 격자로 그린 그림이라 섞여도 어색하지 않음).
 *  자리보다 slack배(초상 1.2, 사물 1.0) 넘게 커지면 한 단계씩 줄임 (세로 휴대폰처럼 배경이 크게 잘리는 경우) */
export function fgScale(bg: number, bw: number, bh: number, dpr: number, w: number, h: number, slack = 1.2) {
  let p = bg;
  while (p > 1 && (h * p > bh * dpr * slack || w * p > bw * dpr * slack)) p--;
  return p;
}
/** 기기 픽셀 경계로 반올림한 CSS 좌표 */
export const snap = (v: number, dpr: number) => Math.round(v * dpr) / dpr;

type Slot = { kind: Kind; id: string; node: HTMLElement; size: [number, number]; on: boolean };

export class PixLayer {
  root: HTMLElement;
  slots = new Map<Kind, Slot>();
  anchors: Partial<Record<Kind, HTMLElement>> = {};
  scale = { bg: 1, fg: 1 };
  /** 그림을 못 받았을 때 (서버가 꺼졌는지 확인하는 데 씀) */
  onError?: () => void;

  constructor(root: HTMLElement) {
    this.root = root;
  }

  /** 그림 바꾸기. src가 없으면 make()로 만든 임시 판 */
  set(kind: Kind, id: string | undefined, src: string | undefined, make: () => HTMLElement) {
    const old = this.slots.get(kind);
    if (!id) return this.hide(kind);
    if (old && old.id === id) return this.show(kind);
    let node: HTMLElement;
    const size: [number, number] = [...NATIVE[kind]];
    if (src) {
      const img = new Image();
      img.alt = "";
      img.decoding = "async";
      img.src = src;
      img.onload = () => {
        size[0] = Math.round(img.naturalWidth / UNIT);
        size[1] = Math.round(img.naturalHeight / UNIT);
        this.layout();
      };
      img.onerror = () => {
        this.onError?.();
        const ph = make();
        ph.className += ` px px-${kind} on`;
        img.replaceWith(ph);
        slot.node = ph;
        this.layout();
      };
      node = img;
    } else node = make();
    node.classList.add("px", `px-${kind}`);
    const slot: Slot = { kind, id, node, size, on: true };
    this.slots.set(kind, slot);
    this.root.append(node);
    this.order();
    this.layout();
    // 새 그림은 서서히 나타나고, 옛 그림은 그 뒤에 사라짐 (위치 이동 없이 투명도만 → 도트가 흔들리지 않음)
    // 그 사이 hide·다른 그림으로 바뀌었으면 켜지 않음 (넘기기로 빠르게 지나갈 때 지난 그림이 뒤늦게 켜지는 것 방지)
    requestAnimationFrame(() => {
      if (slot.on && this.slots.get(kind) === slot) node.classList.add("on");
    });
    if (old) {
      old.node.classList.remove("on");
      old.node.classList.add("leaving");
      window.setTimeout(() => old.node.remove(), 450);
    }
  }
  hide(kind: Kind) {
    const s = this.slots.get(kind);
    if (!s) return;
    s.on = false;
    s.node.classList.remove("on");
    const n = s.node;
    window.setTimeout(() => !s.on && n.remove(), 450);
    this.slots.delete(kind);
  }
  show(kind: Kind) {
    const s = this.slots.get(kind);
    if (s) {
      s.on = true;
      s.node.classList.add("on");
    }
  }
  clear() {
    for (const k of [...this.slots.keys()]) this.hide(k);
  }
  dim(kind: Kind, on: boolean) {
    this.slots.get(kind)?.node.classList.toggle("dim", on);
  }
  private order() {
    const z: Record<Kind, number> = { bg: 1, por: 2, cg: 3, item: 4 };
    for (const s of this.slots.values()) s.node.style.zIndex = String(z[s.kind]);
  }

  /** 창 크기·판 배치가 바뀔 때마다 다시 계산 */
  layout() {
    const dpr = window.devicePixelRatio || 1;
    const vw = this.root.clientWidth, vh = this.root.clientHeight;
    if (!vw || !vh) return;
    this.scale.bg = coverScale(vw, vh, dpr, ...NATIVE.bg);
    for (const s of this.slots.values()) {
      const [w, h] = s.size;
      let p: number, left: number, top: number;
      if (s.kind === "bg" || s.kind === "cg") {
        p = coverScale(vw, vh, dpr, w, h);
        left = (vw - (w * p) / dpr) / 2;
        top = (vh - (h * p) / dpr) / 2;
      } else {
        const a = this.anchors[s.kind]?.getBoundingClientRect();
        if (!a || !a.width) continue;
        const r = this.root.getBoundingClientRect();
        p = fgScale(this.scale.bg, a.width, a.height, dpr, w, h, s.kind === "por" ? 1.2 : 1);
        if (s.kind === "por") this.scale.fg = p;
        const cw = (w * p) / dpr, ch = (h * p) / dpr;
        left = a.left - r.left + (a.width - cw) / 2;
        // 초상은 자리 아래에 붙이고, 사물은 자리 가운데
        top = s.kind === "por" ? a.bottom - r.top - ch : a.top - r.top + (a.height - ch) / 2;
      }
      const st = s.node.style;
      st.width = `${(w * p) / dpr}px`;
      st.height = `${(h * p) / dpr}px`;
      st.left = `${snap(left, dpr)}px`;
      st.top = `${snap(top, dpr)}px`;
      s.node.dataset.scale = String(p);
    }
  }
}
