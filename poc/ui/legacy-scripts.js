// 기존 화면 스크립트(전역을 함께 쓰던 <script> 들)를 원래 순서대로 이어 붙여 모듈 하나로 만드는 Vite 플러그인(docs/vue_ui.md 3장).
// 설비 편집 화면(vite.config.js)과 그림 편집 시안(vite.prototypes.config.js)이 함께 쓴다.
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";

const slash = (p) => p.replace(/\\/g, "/");

/** 패턴(구조 분해 포함)이 선언하는 이름들 */
function patternNames(p, out = []) {
  if (!p) return out;
  if (p.type === "Identifier") out.push(p.name);
  else if (p.type === "ObjectPattern") p.properties.forEach((q) => patternNames(q.type === "RestElement" ? q.argument : q.value, out));
  else if (p.type === "ArrayPattern") p.elements.forEach((q) => patternNames(q, out));
  else if (p.type === "RestElement") patternNames(p.argument, out);
  else if (p.type === "AssignmentPattern") patternNames(p.left, out);
  return out;
}

/**
 * 최상위 이름을 예전처럼 전역(window)에서도 읽고 쓰게 한다. 원래는 <script> 의 최상위 함수·변수가 전역이어서
 * 점검 스크립트(ui_check.mjs, 시안의 check.mjs)와 개발자 도구가 이름으로 바로 썼다. 모듈에서는 전역이 아니므로 통로를 단다.
 */
function globalBridge(ast) {
  const rows = [];
  for (const s of ast.body) {
    if ((s.type === "FunctionDeclaration" || s.type === "ClassDeclaration") && s.id) rows.push([s.id.name, true]);
    else if (s.type === "VariableDeclaration") for (const d of s.declarations) for (const n of patternNames(d.id)) rows.push([n, s.kind !== "const"]);
  }
  const list = rows.map(([n, w]) => `  [${JSON.stringify(n)}, () => ${n}${w ? `, (v) => { ${n} = v; }` : ""}]`).join(",\n");
  return `\n// ---- 최상위 이름을 window 에서도 보게 한다(legacy-scripts.js 의 globalBridge) ----\n` +
    `for (const [name, get, set] of [\n${list}\n]) Object.defineProperty(window, name, { get, set, configurable: true });\n`;
}

/** 폴더의 .js 파일을 이름 순서로(설비 편집 화면의 src/legacy) */
export const jsFilesIn = (dir) => (root) => readdirSync(join(root, dir)).filter((f) => f.endsWith(".js")).sort().map((f) => join(root, dir, f));

/**
 * bundles: { "virtual:이름": { files: (root) => [파일 경로...], prelude?: 맨 앞에 둘 import 문 } }
 * import("virtual:이름") 은 files 를 차례로 이어 붙인 모듈 하나가 된다(파일끼리 import 없이 서로의 함수·변수를 쓴다).
 */
export function legacyScripts(bundles) {
  let root;
  const watched = new Set();
  return {
    name: "legacy-scripts",
    configResolved(c) { root = c.root; },
    resolveId(id) { return bundles[id] ? "\0" + id : null; },
    load(id) {
      const b = id.startsWith("\0") ? bundles[id.slice(1)] : null;
      if (!b) return null;
      const code = b.files(root).map((f) => {
        this.addWatchFile(f);
        watched.add(slash(f));
        return `// ==== ${slash(relative(root, f))} ====\n` + readFileSync(f, "utf8");
      }).join("");
      // 쓰지 않는 것으로 보이는 코드도 지우지 않는다(no-treeshake). 빌드 결과가 원본과 같아야 동작과 오류 위치가 원래와 같다
      return { code: (b.prelude || "") + code + globalBridge(this.parse(code)), moduleSideEffects: "no-treeshake" };
    },
    // 기존 스크립트는 화면 요소를 직접 다루므로 부분 교체(HMR)를 하지 않고 화면 전체를 다시 읽는다
    handleHotUpdate({ file, server }) {
      if (file.endsWith(".vue") || watched.has(slash(file))) { server.ws.send({ type: "full-reload" }); return []; }
    },
  };
}
