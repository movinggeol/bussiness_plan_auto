// 그림 편집 화면 시안(docs/prototypes/diagram_editor)의 빌드 설정(docs/vue_ui.md 6장).
//   npm run proto         개발 서버로 시안을 본다(시안 목록: 처음 화면)
//   npm run proto:build   점검(check.mjs)에 쓰는 빌드 결과를 dist-proto 에 만든다
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { cpSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { legacyScripts } from "./legacy-scripts.js";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..", "..", "docs", "prototypes", "diagram_editor");
// 시안마다 shared.js 뒤에 이어 붙이는 스크립트(원래 HTML 의 <script> 순서)
const SCRIPTS = {
  smoke: ["pages/smoke.js"],
  a_slots: ["pages/a_slots.js", "a_core.js"],
  b_free: ["pages/b_free.js"],
  c_outline: ["pages/c_outline.js"],
  d_steps: ["pages/d_steps.js"],
  e_combined: ["pages/e_combined.js", "a_core.js"],
};
const bundles = Object.fromEntries(Object.entries(SCRIPTS).map(([key, files]) => [`virtual:proto/${key}`, {
  files: (r) => ["shared.js", ...files].map((f) => join(r, f)),
  prelude: 'import { mountFrame } from "/frame.js";\n',            // shared.js 의 P.page 가 화면 틀을 붙일 때 쓴다
}]));

export default defineConfig({
  root,
  base: "./",
  resolve: { alias: { vue: join(here, "node_modules", "vue") } },   // 시안 폴더에는 node_modules 가 없다
  plugins: [
    // 미리 보기 그림(shots/*.png)은 점검이 만드는 파일이라 빌드에 넣지 않고 주소 그대로 둔다
    vue({ template: { compilerOptions: { whitespace: "preserve" }, transformAssetUrls: false } }),
    legacyScripts(bundles),
    // 시안 목록의 미리 보기 그림을 빌드 결과에도 둔다(개발 서버는 시안 폴더에서 바로 내준다)
    { name: "copy-shots", apply: "build", closeBundle() { cpSync(join(root, "shots"), join(here, "dist-proto", "shots"), { recursive: true }); } },
  ],
  build: { outDir: join(here, "dist-proto"), emptyOutDir: true, target: "esnext", minify: false, cssMinify: false, chunkSizeWarningLimit: 2000 },
  server: { fs: { allow: [root, here] } },
});
