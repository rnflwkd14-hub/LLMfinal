import { describe, expect, it } from "vitest";
import { coverScale, fgScale, snap } from "./pix";

// 도트 한 칸이 기기 픽셀 정수 개가 되는지 (흐림·들쭉날쭉한 도트 없음)
describe("도트 배율", () => {
  it("배경은 창을 덮는 가장 작은 정수 배율", () => {
    expect(coverScale(1280, 720, 1.5, 480, 270)).toBe(4); // 1920×1080 기기 픽셀 = 480×4
    expect(coverScale(1920, 1080, 1, 480, 270)).toBe(4);
    expect(coverScale(1366, 768, 1, 480, 270)).toBe(3); // 1440×810 → 가장자리만 조금 잘림
    expect(coverScale(375, 812, 3, 480, 270)).toBe(10); // 휴대폰 세로: 높이에 맞춤
    for (const [w, h, d] of [[1280, 720, 1.5], [1366, 768, 1], [390, 844, 3], [1024, 768, 2]]) {
      const p = coverScale(w, h, d, 480, 270);
      expect(Number.isInteger(p)).toBe(true);
      expect(480 * p).toBeGreaterThanOrEqual(w * d);
      expect(270 * p).toBeGreaterThanOrEqual(h * d);
    }
  });
  it("초상은 배경과 같은 도트 크기, 너무 크면 정수로 한 단계씩 줄임", () => {
    expect(fgScale(4, 453, 667, 1.5, 180, 240)).toBe(4); // 같은 크기
    expect(fgScale(10, 263, 388, 3, 180, 240)).toBe(5); // 세로 휴대폰
    expect(fgScale(10, 330, 247, 3, 240, 165, 1)).toBe(4); // 사물은 자리 안에
  });
  it("위치는 기기 픽셀 경계로", () => {
    expect(snap(693.4, 1.5) * 1.5).toBe(Math.round(693.4 * 1.5));
    expect(Number.isInteger(snap(10.37, 3) * 3)).toBe(true);
  });
});
