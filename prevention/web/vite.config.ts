import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";
import { readdirSync, statSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";

// 그림 목록: public/art/<편>/<id>.png 가 있으면 그 그림을, 없으면 임시 판을 쓴다.
// 없는 그림을 요청해 404(콘솔 오류)를 내지 않도록 있는 파일 목록을 모듈로 넘긴다.
// 개발 중 그림이 새로 생기거나 지워지면 목록을 다시 만들고 화면을 새로 고친다.
const ART_DIR = resolve(__dirname, "public/art");
const VIRTUAL = "virtual:art-list";
const RESOLVED = "\0" + VIRTUAL;

function listArt(dir = ART_DIR): string[] {
  let out: string[] = [];
  let names: string[];
  try {
    names = readdirSync(dir);
  } catch {
    return out;
  }
  for (const n of names) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) out = out.concat(listArt(p));
    else if (n.toLowerCase().endsWith(".png")) out.push(relative(ART_DIR, p).split(sep).join("/").replace(/\.png$/i, ""));
  }
  return out;
}

function artList(): Plugin {
  return {
    name: "art-list",
    resolveId: (id) => (id === VIRTUAL ? RESOLVED : undefined),
    load: (id) => (id === RESOLVED ? `export default ${JSON.stringify(listArt())};` : undefined),
    configureServer(server) {
      server.watcher.add(ART_DIR);
      const changed = (file: string) => {
        if (!resolve(file).startsWith(ART_DIR) || !file.toLowerCase().endsWith(".png")) return;
        const mod = server.moduleGraph.getModuleById(RESOLVED);
        if (mod) server.moduleGraph.invalidateModule(mod);
        server.ws.send({ type: "full-reload" });
      };
      server.watcher.on("add", changed);
      server.watcher.on("unlink", changed);
    },
  };
}

// 대본은 ../story/*.json 을 그대로 읽는다 (import.meta.glob). 자유 입력 판정 API는 선택 사항.
export default defineConfig({
  base: "./",
  plugins: [artList()],
  server: {
    port: 5180,
    fs: { allow: [".", "../story"] }, // 화면 폴더와 대본만 (위 폴더 전체를 열지 않음)
    proxy: {
      "/api": {
        target: "http://localhost:8010",
        // 대화 서버가 꺼져 있으면 500 대신 {offline:true} → 화면이 선택지로 대체 (콘솔 오류 없음)
        configure: (proxy) =>
          proxy.on("error", (_err, _req, res) => {
            if ("writeHead" in res && !res.headersSent) {
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify({ offline: true }));
            }
          }),
      },
    },
  },
  test: { environment: "node" },
});
