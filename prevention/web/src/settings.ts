// 설정: 글자 속도 · 글자 크기 (브라우저에 저장)
export const SPEEDS = [
  { id: "slow", label: "느리게", ms: 50 },
  { id: "normal", label: "보통", ms: 28 },
  { id: "fast", label: "빠르게", ms: 12 },
  { id: "instant", label: "바로", ms: 0 },
] as const;
export const SIZES = [
  { id: "normal", label: "보통" },
  { id: "large", label: "크게" },
] as const;

// 화면 스타일 시안 (12/14): 기본(도트) · A 메신저 · B 에디토리얼 · C 누아르
export const THEMES = [
  { id: "night", label: "현대 밤 (교단 만들기 계열)" },
  { id: "classic", label: "기본(도트)" },
  { id: "messenger", label: "A 메신저" },
  { id: "editorial", label: "B 에디토리얼" },
  { id: "noir", label: "C 누아르" },
] as const;

export type Settings = { speed: (typeof SPEEDS)[number]["id"]; size: (typeof SIZES)[number]["id"]; theme: (typeof THEMES)[number]["id"] };
const KEY = "dajeong:settings";
// 화면 스타일: 교단 만들기 화면 언어를 현대 밤으로 옮긴 night (12/15, 메신저 시안 대체). 다른 시안은 주소 ?theme= 로만
const DEFAULT: Settings = { speed: "normal", size: "normal", theme: "night" };

export function loadSettings(): Settings {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return {
      speed: SPEEDS.some((x) => x.id === s.speed) ? s.speed : DEFAULT.speed,
      size: SIZES.some((x) => x.id === s.size) ? s.size : DEFAULT.size,
      theme: DEFAULT.theme,
    };
  } catch {
    return { ...DEFAULT };
  }
}
export const saveSettings = (s: Settings) => localStorage.setItem(KEY, JSON.stringify(s));
export const charMs = (s: Settings) => SPEEDS.find((x) => x.id === s.speed)!.ms;
