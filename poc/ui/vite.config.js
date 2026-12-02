// 사업계획서 설비 편집 화면(Vue)의 빌드 설정. 구성과 단계는 docs/vue_ui.md.
// 빌드 결과(dist)는 layout_server.py 가 내준다(원본이 바뀌었으면 화면을 열 때 ui_build.py 가 다시 빌드한다).
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { jsFilesIn, legacyScripts } from "./legacy-scripts.js";

// 개발 서버(npm run dev)가 화면 서버(python bpa.py layout)로 넘기는 주소. 화면 서버는 다른 주소에서 온 요청을 거절하므로
// 환경변수 BPA_ALLOWED_HOSTS=localhost:5173 을 주고 띄운다(docs/layout_tool.md 6장). 프록시에서 Origin 을 바꿔 넘기지 않는다(그 검사를 우회하게 된다)
const SERVER = "http://127.0.0.1:8765";
const SERVER_PATHS = ["/api", "/img", "/bin", "/bizforms", "/legend", "/library", "/out", "/plans", "/review"];

export default defineConfig({
  base: "./",
  plugins: [
    // 공백 처리는 HTML 과 같게 둔다(condense 는 줄바꿈이 든 요소 사이 공백을 지워 글자 사이 간격이 달라질 수 있다)
    vue({ template: { compilerOptions: { whitespace: "preserve" } } }),
    // src/legacy 의 기능별 스크립트를 이름 순서로 이어 붙인 모듈(원래 <script> 하나). main.js 가 화면을 붙인 뒤 읽는다
    legacyScripts({ "virtual:bpa-legacy": { files: jsFilesIn("src/legacy") } }),
  ],
  build: {
    outDir: "dist",
    assetsDir: "ui",              // 서버는 /ui/ 아래 파일을 내준다(layout_server.py)
    target: "esnext",             // 원래 화면처럼 문법을 바꾸지 않는다(최신 Chrome·Edge 에서 쓴다). 주석도 남는다
    minify: false,                // 로컬 도구라 크기보다 오류 위치를 읽기 쉬운 편이 낫다
    cssMinify: false,
    chunkSizeWarningLimit: 2000,
    rollupOptions: { output: { chunkFileNames: "ui/[name]-[hash].js" } },
  },
  server: { proxy: Object.fromEntries(SERVER_PATHS.map((p) => [p, SERVER])) },
});
