// 그림 편집 시안 점검: 시안마다 '해 볼 일' 10가지를 실제 브라우저에서 마우스와 자판으로 끝까지 해 본다.
//   node check.mjs <브라우저 실행 파일> [--shots=<화면 그림을 둘 폴더>] [--only=a,b,c,d]
// 결과는 마지막 줄에 JSON 한 줄: {"시안": {"ok": true|false, "done": 완료한 일 수, "actions": 조작 횟수, "detail": "..."}}
// 시안은 Vue 로 옮겼으므로(docs/vue_ui.md 6장) 먼저 빌드하고(poc/ui 의 vite.prototypes.config.js) 그 결과를 이 PC 안의 주소로 연다.
// 빌드하려면 poc/ui 에서 npm ci 를 한 번 해 두어야 한다.
import { launch, sleep } from "./cdp.mjs";
import { fileURLToPath } from "node:url";
import { dirname, extname, join, resolve, sep } from "node:path";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { execFileSync } from "node:child_process";

const args = process.argv.slice(2);
const browser = args.find((a) => !a.startsWith("--"));
const opt = (n) => { const h = args.find((a) => a.startsWith("--" + n + "=")); return h ? h.slice(n.length + 3) : null; };
if (!browser) { console.error("usage: node check.mjs <browser> [--shots=dir] [--only=a,b]"); process.exit(2); }
const here = dirname(fileURLToPath(import.meta.url));
const shots = opt("shots");
if (shots) mkdirSync(shots, { recursive: true });
const only = (opt("only") || "a,b,c,d,e").split(",");

// 빌드하고 빌드 결과(poc/ui/dist-proto)를 내주는 작은 서버를 띄운다(모듈 스크립트는 파일 주소로 열리지 않는다)
const ui = resolve(here, "..", "..", "..", "poc", "ui");
execFileSync(process.execPath, [join(ui, "node_modules", "vite", "bin", "vite.js"), "build", "--config", "vite.prototypes.config.js", "--logLevel", "warn"],
  { cwd: ui, stdio: ["ignore", "ignore", "inherit"] });
const dist = join(ui, "dist-proto");
const TYPES = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".png": "image/png" };
const srv = createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, "http://127.0.0.1").pathname);
  const f = resolve(dist, "." + (path === "/" ? "/index.html" : path));
  if (!f.startsWith(dist + sep) || !existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[extname(f)] || "application/octet-stream" });
  res.end(readFileSync(f));
});
await new Promise((r) => srv.listen(0, "127.0.0.1", r));
/** 시안 주소. name 은 원래 파일 이름(a_slots.html 등)이고, 한 진입 파일에서 ?p= 로 고른다 */
const pageUrl = (name) => `http://127.0.0.1:${srv.address().port}/?p=${name.replace(/\.html$/, "")}`;

const b = await launch(browser, [1920, 1080]);
const snap = async (name) => { if (shots) await b.shot(join(shots, name + ".png")); };
const S = (expr) => b.evaluate(`(() => { const S = P.S; return ${expr}; })()`);
const done = () => b.evaluate("P.TASKS.map((t) => !!t.ok(P.S))");
const must = async (expr, what) => { if (!(await S(expr))) throw new Error("기대와 다름: " + what); };
/** 그림 안 요소(상자·자리·선 표기)의 화면 좌표 가운데. part: [가로 비율, 세로 비율] */
const at = async (id, part = [0.5, 0.5]) => {
  const p = await b.evaluate(`(() => { const q = P.boxById(${JSON.stringify(id)}); const n = q ? null : P.svg.querySelector('[data-id="' + ${JSON.stringify(id)} + '"]');
    if (!q && !n) return null;
    const rect = () => (q ? P.rectOf(q) : n.getBoundingClientRect());
    let r = rect(); const st = P.stage.getBoundingClientRect(), y = r.top + r.height * ${part[1]};
    if (y < st.top + 60 || y > st.bottom - 60) { P.stage.scrollTop += y - (st.top + st.height / 2); r = rect(); }      // 사용자가 스크롤해 보이게 하는 것과 같다
    return [r.left + r.width * ${part[0]}, r.top + r.height * ${part[1]}]; })()`);
  if (!p) throw new Error("그림에 없는 요소: " + id);
  return p;
};
const el = async (selector) => { const p = await b.center(selector); if (!p) throw new Error("화면에 없는 요소: " + selector); return p; };
const clickEl = async (selector) => b.click(...(await el(selector)));
const clickAt = async (id, part) => b.click(...(await at(id, part)));
const typeInto = async (selector, text, enter = true) => {
  await clickEl(selector);
  await b.key("KeyA", "a", 65, 2);
  await b.type(text);
  if (enter) await b.key("Enter", "Enter", 13);
};
const fresh = async (file) => {
  await b.goto(pageUrl(file));
  await b.evaluate("localStorage.clear()");
  await b.goto(pageUrl(file));
  await must("S.groups.length === 0 && S.upper.length === 3", "빈 양식에서 시작");
};
const gid = (i) => S(`S.groups[${i}].id`);
/** 과제 열 가지를 끝낸 시점의 결과를 적어 둔다(그 뒤의 추가 점검은 구성을 다시 바꾼다). */
let taskSnap = null;
const mark = async () => { taskSnap = { done: await done(), actions: await b.evaluate("P.count.actions") }; };

/** 가안과 마안(가안 + 구성 목록): 설비 목록에서 끌어 점선 자리에 놓는다. tag 는 화면 그림 이름의 머리글자 */
async function slotsRun(file, tag) {
  const snap0 = snap;
  {
    const snap = (name) => snap0(name.replace(/^a_/, tag + "_"));
    await fresh(file);
    await snap("a_01_blank");
    const eq = (ref) => el(`#eqBox [data-ref="${ref}"]`);
    await b.drag(await eq("dc"), await at("slot:newcol"));
    await b.drag(await eq("dc"), await at("slot:newcol"), 10, () => snap("a_02_dragging"));
    await must("S.groups.length === 2", "집계 장치 열 2개");
    const g0 = await gid(0), g1 = await gid(1);
    await b.drag(await eq("mixer"), await at("slot:target:" + g0));
    await b.drag(await eq("filler"), await at("col:" + g1));                 // 열 위 아무 데나 놓아도 그 열의 대상 설비
    await must("S.groups[0].targets[0] === 'mixer' && S.groups[1].targets[0] === 'filler'", "대상 설비 연결");
    await clickAt("col:" + g0, [0.5, 0.08]);                                 // 열을 고르면 작은 도구줄이 뜬다
    await snap("a_03_mini");
    await clickAt("slot:plc:" + g0);                                         // 그림의 '+ PLC' 자리
    await must("S.groups[0].plc && S.groups[0].port === 'RS485'", "PLC 거침");
    await clickAt("port:" + g0);
    await snap("a_04_port");
    await clickEl('.pop .chip[data-v="RS232C"]');
    await must("S.groups[0].port === 'RS232C'", "통신 방식");
    await clickAt("data:" + g0);
    await b.type("가동 시간\n비가동 시간");
    await snap("a_05_data");
    await clickEl(".pop .primary");
    await must("S.groups[0].data.join() === '가동 시간,비가동 시간'", "데이터 항목");
    await b.drag(await eq("monitor"), await at("slot:office"));
    await clickEl(`#eqBox [data-ref="tablet"]`);                            // 누른 뒤 자리를 눌러도 놓인다
    await clickAt("slot:input");
    await must("S.office[0].ref === 'monitor' && S.inputs[0].ref === 'tablet'", "사무실 기기와 입력 장치");
    await clickAt("link:upper");
    await clickEl('.pop .chip[data-v="MQTT"]');
    await clickAt("slot:upper-add");
    await snap("a_06_upper");
    await clickEl('.pop .chip[data-v="클라우드"]');
    await must("S.upperLink === 'MQTT' && S.upper[0].name === '클라우드'", "선 표기와 상위 시스템");
    await snap("a_07_hw_done");
    await clickEl("#tabCollect");
    await snap("a_08_collect_blank");
    const plan = async (x, y) => b.evaluate(`(() => { const r = P.rectOf({ x: P.geo.plan.x + ${x}, y: P.geo.plan.y + ${y}, w: 0, h: 0 }); return [r.left, r.top]; })()`);
    await b.drag(await eq("dc"), await plan(1200, 300));
    await b.drag(await eq("mixer"), await plan(1420, 300), 10, () => snap("a_09_collect_drag"));
    await snap("a_10_collect_done");
    await mark();
    // ---- 그 밖의 조작(과제 밖): 순서 바꾸기, 옮기기, 빼기, 위치 다듬기, 실행 취소, 다시 열기
    await must("S.plan.items.length === 2 && S.plan.items[0].group === S.groups[0].id && S.plan.items[1].group === S.groups[0].id", "도면에 놓은 두 설비가 첫 열의 집계 영역");
    const it1 = await S("S.plan.items[1].id");
    await clickAt("it:" + it1);
    await clickEl("#mini button");                                            // 집계 영역 바꾸기
    await snap("a_11_area_pick");
    await clickEl(".pop li:last-child");                                      // 영역에서 빼기
    await must("S.plan.items[1].group === ''", "집계 영역에서 빼기");
    const p1 = await at("it:" + it1), p0 = await at("it:" + (await S("S.plan.items[0].id")));
    await b.drag(p1, [p1[0] + 300, p1[1] + 200]);                             // 멀리 옮긴 뒤
    const far = await at("it:" + it1);
    await b.drag(far, [p0[0] + 70, p0[1] + 6]);                               // 집계 장치 가까이로 끌면 다시 묶인다
    await must("S.plan.items[1].group === S.groups[0].id", "집계 장치 가까이에 놓으면 묶인다");
    await clickEl("#tabHW");
    const u1 = await S("S.upper[1].id");
    await b.dblclick(...(await at("upper:" + u1)));                            // 빠르게 두 번 누르면 이름을 바로 고친다
    await b.until("!!document.querySelector('.pop input')", "두 번 눌러 이름 고치기 창");
    await b.key("KeyA", "a", 65, 2);
    await b.type("AI 서버");
    await b.key("Enter", "Enter", 13);
    await must("S.upper[1].name === 'AI 서버'", "두 번 눌러 상위 시스템 이름 고치기");
    await clickEl("#taskHide");
    await must("document.querySelector('#left').offsetWidth === 0 && !document.querySelector('#taskShow').hidden", "해 볼 일 칸 접기");
    await clickEl("#taskShow");
    await must("document.querySelector('#left').offsetWidth > 100", "해 볼 일 칸 펴기");
    await b.drag(await at("col:" + g1, [0.5, 0.06]), await at("col:" + g0, [0.01, 0.5]));     // 둘째 열을 첫째 앞으로
    await must(`S.groups[0].id === '${g1}'`, "열을 끌어 순서 바꾸기");
    await b.key("KeyZ", "z", 90, 2);
    await must(`S.groups[0].id === '${g0}'`, "실행 취소");
    await b.drag(await at("t:" + g0 + ":0"), await at("slot:target:" + g1));                 // 대상 설비를 다른 열로
    await must("S.groups[0].targets.length === 0 && S.groups[1].targets.join() === 'filler,mixer'", "대상 설비를 다른 열로 옮기기");
    await b.drag(await at("t:" + g1 + ":1"), await el("#eqBox"));                            // 설비 목록에 놓으면 그림에서 뺀다
    await must("S.groups[1].targets.join() === 'filler'", "설비 목록에 놓아 빼기");
    await clickAt("of:" + (await S("S.office[0].id")));
    await b.key("Delete", "Delete", 46);
    await must("S.office.length === 0", "Delete 로 빼기");
    await clickEl("#mMove");
    const c = await at("col:" + g0, [0.5, 0.06]);
    await b.drag(c, [c[0] - 40, c[1] + 30]);
    await must(`!!S.hwOff['g:${g0}'] && S.groups.length === 2`, "위치 다듬기는 구성을 바꾸지 않는다");
    await snap("a_12_move");
    await clickEl("#autoPos");
    await must("Object.keys(S.hwOff).length === 0", "자동 자리로");
    await clickEl("#preview");
    await must("!P.svg.querySelector('.slot')", "완성 그림 보기에서는 자리 표시가 없다");
    await snap("a_13_preview");
    const before = await S("JSON.stringify(S)");
    await b.goto(pageUrl(file));
    if ((await S("JSON.stringify(S)")) !== before) throw new Error("기대와 다름: 다시 열어도 작업 내용이 이어진다");
  }
}

const RUN = {
  a: () => slotsRun("a_slots.html", "a"),
  // 마안(추천안): 가안의 조작에 구성 목록 탭과 '빠진 것 확인'을 더했다
  async e() {
    await slotsRun("e_combined.html", "e");
    const g0 = await gid(0), g1 = await gid(1);
    await must("document.querySelector('#miss .warn') !== null", "빠진 것 확인에 남은 일이 보인다");
    await clickEl("#rtList");
    await snap("e_20_list");
    await must("!document.querySelector('#listPane').hidden && document.querySelector('#eqPane').hidden", "구성 목록 탭");
    await clickEl(`#listPane [data-act="plc"][data-id="${g1}"]`);
    await must("S.groups[1].plc === true", "목록에서 PLC 켜기");
    await clickEl(`#listPane [data-act="target-add"][data-id="${g0}"]`);
    await clickEl(".pop li");
    await must("S.groups[0].targets.length === 1", "목록에서 대상 설비 추가");
    await clickEl(`#listPane [data-act="data"][data-id="${g1}"]`);
    await b.type("충진량");
    await clickEl(".pop .primary");
    await clickEl('#listPane [data-act="office-add"]');
    await clickEl(".pop li");
    await must("S.groups[1].data[0] === '충진량' && S.office.length === 1", "목록에서 데이터 항목과 사무실 기기");
    await clickAt("col:" + g1, [0.5, 0.08]);
    await must(`A.sel === 'g:${g1}' && document.querySelector('#listPane [data-box="g:${g1}"]').classList.contains('on')`, "그림에서 고르면 목록의 줄도 고른 상태가 된다");
    await snap("e_21_linked");
    await clickEl("#tabCollect");
    await must("!!document.querySelector('#listPane [data-act=\"arm\"]')", "도면 탭의 구성 목록");
    await clickEl("#rtEq");
  },
  // 다안: 오른쪽 구성 목록에서 추가하고 고른다
  async c() {
    await fresh("c_outline.html");
    await snap("c_01_blank");
    const act = (name, id, extra = "") => clickEl(`#tree [data-act="${name}"]${id ? `[data-id="${id}"]` : ""}${extra}`);
    const pickItem = async (label) => {
      const p = await b.evaluate(`(() => { const li = [...document.querySelectorAll(".pop li")].find((n) => n.querySelector("span").textContent === ${JSON.stringify(label)}); if (!li) return null; li.scrollIntoView({ block: "nearest" }); const r = li.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
      if (!p) throw new Error("고르기 목록에 없는 항목: " + label);
      await b.click(...p);
    };
    await act("group-add"); await snap("c_02_pick"); await pickItem("데이터 수집장치");
    await act("group-add"); await pickItem("데이터 수집장치");
    await must("S.groups.length === 2", "집계 장치 열 2개");
    const g0 = await gid(0), g1 = await gid(1);
    await act("target-add", g0); await pickItem("혼합기");
    await act("target-add", g1); await pickItem("충진기");
    await act("plc", g0);
    await act("port", g0); await clickEl('.pop .chip[data-v="RS232C"]');
    await act("data", g0); await b.type("가동 시간\n비가동 시간"); await snap("c_03_data"); await clickEl(".pop .primary");
    await must("S.groups[0].plc && S.groups[0].port === 'RS232C' && S.groups[0].data[0] === '가동 시간'", "PLC, 통신 방식, 데이터 항목");
    await act("office-add"); await pickItem("관제 모니터");
    await act("input-add"); await pickItem("태블릿 PC");
    await act("link", "upper"); await clickEl('.pop .chip[data-v="MQTT"]');
    await act("upper-add"); await clickEl('.pop .chip[data-v="클라우드"]');
    await must("S.office[0].ref === 'monitor' && S.inputs[0].ref === 'tablet' && S.upperLink === 'MQTT' && S.upper[0].name === '클라우드'", "사무실 기기, 입력 장치, 선 표기, 상위 시스템");
    await snap("c_04_hw_done");
    // 줄을 끌어 순서 바꾸기: 둘째 열을 첫째 앞으로
    const grip = await el(`#grList .tcard[data-box="g:${g1}"] .grip`), first = await el(`#grList .tcard[data-box="g:${g0}"] .head`);
    await b.drag(grip, [first[0], first[1] - 14], 10, () => snap("c_05_sort"));
    await must(`S.groups[0].id === '${g1}'`, "열 순서 바꾸기");
    await b.key("KeyZ", "z", 90, 2);
    await must(`S.groups[0].id === '${g0}'`, "실행 취소");
    // 그림에서 상자를 끌면 위치만 옮겨진다
    const from = await at("of:" + (await S("S.office[0].id")));
    await b.drag(from, [from[0] + 40, from[1] + 30]);
    await must("Object.keys(S.hwOff).length === 1 && S.office.length === 1", "그림에서 위치만 옮기기");
    await clickEl("#autoPos");
    await must("Object.keys(S.hwOff).length === 0", "자동 자리로");
    await clickEl("#tabCollect");
    const plan = async (x, y) => b.evaluate(`(() => { const r = P.rectOf({ x: P.geo.plan.x + ${x}, y: P.geo.plan.y + ${y}, w: 0, h: 0 }); return [r.left, r.top]; })()`);
    await act("arm", "dc"); await snap("c_06_arm"); await b.click(...(await plan(1200, 300)));
    await act("arm", "mixer"); await b.click(...(await plan(1420, 300)));
    await snap("c_07_collect_done");
  },
  // 라안: 단계를 따라가며 물음에 답한다
  async d() {
    await fresh("d_steps.html");
    await snap("d_01_step1");
    const act = (name, extra = "") => clickEl(`#panel [data-act="${name}"]${extra}`);
    await act("upper-toggle", '[data-v="클라우드"]');
    await must("S.upper[0].name === '클라우드'", "상위 시스템 추가");
    await clickEl("#next");
    await act("dc-plus"); await act("dc-plus");
    await snap("d_02_step2");
    await must("S.groups.length === 2", "집계 장치 열 2개");
    const g0 = await gid(0), g1 = await gid(1);
    await clickEl("#next");
    await act("target-toggle", `[data-id="${g0}"][data-v="mixer"]`);
    await act("target-toggle", `[data-id="${g1}"][data-v="filler"]`);
    await act("plc", `[data-id="${g0}"]`);
    await act("port", `[data-id="${g0}"][data-v="RS232C"]`);
    await clickEl(`#panel textarea[data-data="${g0}"]`);
    await b.type("가동 시간\n비가동 시간");
    await snap("d_03_step3");
    await clickEl("#next");                                                   // 적던 글자는 다른 곳을 누르면 반영된다
    await must("S.groups[0].targets[0] === 'mixer' && S.groups[1].targets[0] === 'filler' && S.groups[0].plc && S.groups[0].port === 'RS232C' && S.groups[0].data[0] === '가동 시간'", "대상 설비, PLC, 데이터 항목");
    await must("D.step.hw === 3", "다음 단계로 이동");
    await act("input-toggle", '[data-v="tablet"]');
    await act("office-toggle", '[data-v="monitor"]');
    await snap("d_04_step4");
    await clickEl("#next");
    await act("link-upper", '[data-v="MQTT"]');
    await snap("d_05_step5");
    await must("S.inputs[0].ref === 'tablet' && S.office[0].ref === 'monitor' && S.upperLink === 'MQTT'", "입력 장치, 사무실 기기, 선 표기");
    await clickEl("#next");
    await snap("d_06_step6");
    const from = await at("of:" + (await S("S.office[0].id")));
    await b.drag(from, [from[0] + 40, from[1] + 30]);
    await must("Object.keys(S.hwOff).length === 1", "마지막 단계에서 위치 옮기기");
    await act("auto");
    await must("Object.keys(S.hwOff).length === 0", "자동 자리로");
    // 그림을 누르면 그 단계로 간다
    await clickAt("upper:" + (await S("S.upper[1].id")));
    await must("D.step.hw === 5", "마지막 단계에서는 누르면 고르기만 한다");
    await clickEl('#steps [data-step="1"]');
    await clickAt("of:" + (await S("S.office[0].id")));
    await must("D.step.hw === 3", "그림의 사무실 기기를 누르면 그 단계로 간다");
    await clickEl('#steps [data-step="5"]');
    await clickEl("#next");                                                   // 데이터 집계 포인트로
    await must("P.board === 'collect'", "마지막 단계의 다음은 데이터 집계 포인트");
    const plan = async (x, y) => b.evaluate(`(() => { const r = P.rectOf({ x: P.geo.plan.x + ${x}, y: P.geo.plan.y + ${y}, w: 0, h: 0 }); return [r.left, r.top]; })()`);
    await act("arm", '[data-v="dc"]'); await b.click(...(await plan(1200, 300)));
    await act("arm", '[data-v="mixer"]'); await snap("d_07_collect_arm"); await b.click(...(await plan(1420, 300)));
    await clickEl("#next");
    await snap("d_08_collect_area");
  },
  // 나안: 아무 곳에나 놓고 선을 직접 잇는다
  async b() {
    await fresh("b_free.html");
    await snap("b_01_blank");
    const eq = (ref) => el(`#eqBox [data-ref="${ref}"]`);
    const cv = async (x, y) => b.evaluate(`(() => { const r = P.rectOf({ x: ${x}, y: ${y}, w: 0, h: 0 }); const st = P.stage.getBoundingClientRect(); if (r.top < st.top + 60 || r.top > st.bottom - 60) P.stage.scrollTop += r.top - (st.top + st.height / 2); const q = P.rectOf({ x: ${x}, y: ${y}, w: 0, h: 0 }); return [q.left, q.top]; })()`);
    const nodeId = (ref, i = 0) => b.evaluate(`B.F().nodes.filter((n) => n.ref === ${JSON.stringify(ref)} || n.name === ${JSON.stringify(ref)} || n.type === ${JSON.stringify(ref)})[${i}].id`);
    const edgeId = (p, q) => b.evaluate(`B.F().edges.find((e) => (e.a === '${p}' && e.b === '${q}') || (e.a === '${q}' && e.b === '${p}')).id`);
    /** 요소에 마우스를 올리면 나오는 파란 점(아래쪽)을 끌어 다른 요소 위에 놓아 선을 잇는다 */
    const link = async (fromId, toId, shot) => {
      const c = await at("n:" + fromId);
      await b.mouse("mouseMoved", c[0], c[1], { button: "none", buttons: 0 });
      await sleep(60);
      const port = await b.evaluate(`(() => { const n = P.svg.querySelectorAll('[data-port="n:${fromId}"]')[2]; if (!n) return null; const r = n.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
      if (!port) throw new Error("선 잇는 점이 보이지 않음: " + fromId);
      await b.drag(port, await at("n:" + toId), 10, shot ? () => snap(shot) : null);
    };
    await clickEl("#zoomAll");                                                // 멀리 떨어진 요소끼리 이으려면 그림 전체가 보여야 한다
    await b.drag(await eq("dc"), await cv(500, 760));
    await b.drag(await eq("dc"), await cv(1150, 760));
    const c0 = await nodeId("dc", 0), c1 = await nodeId("dc", 1), edge = await nodeId("Edge PC");
    await link(c0, edge, "b_02_linking");
    await link(c1, edge);
    await must("S.groups.length === 2 && S.upperLink === 'OPC-UA'", "맨 아래 상위 시스템과 이으면 집계 장치가 된다");
    await b.drag(await eq("mixer"), await cv(500, 1340));
    await b.drag(await eq("filler"), await cv(1150, 1240));
    const mixer = await nodeId("mixer"), filler = await nodeId("filler");
    await link(c0, mixer);
    await link(c1, filler);
    await must("S.groups[0].targets[0] === 'mixer' && S.groups[1].targets[0] === 'filler'", "집계 장치와 이으면 대상 설비가 된다");
    await b.drag(await el('#elBox [data-new="plc"]'), await cv(500, 1080));
    const plc = await nodeId("plc");
    await link(c0, plc);
    await must("S.groups[0].plc && S.groups[0].port === 'RS485'", "PLC 와 이으면 PLC 를 거친다");
    await clickAt("el:" + (await edgeId(c0, plc)));
    await snap("b_03_label");
    await clickEl('.pop .chip[data-v="RS232C"]');
    await must("S.groups[0].port === 'RS232C'", "선 표기 바꾸기");
    await clickAt("data:g" + c0);
    await b.type("가동 시간\n비가동 시간");
    await clickEl(".pop .primary");
    await must("S.groups[0].data[0] === '가동 시간'", "데이터 항목");
    await b.drag(await eq("monitor"), await cv(2000, 700));
    await b.drag(await eq("tablet"), await cv(1500, 1700));
    const mes = await nodeId("MES"), monitor = await nodeId("monitor"), tablet = await nodeId("tablet");
    await link(monitor, mes);
    await link(tablet, mes);
    await must("S.office[0].ref === 'monitor' && S.inputs[0].ref === 'tablet' && S.officeLink === 'TCP-IP'", "다른 상위 시스템과 이으면 사무실 기기·입력 장치가 된다");
    await clickAt("el:" + (await edgeId(c0, edge)));
    await clickEl('.pop .chip[data-v="MQTT"]');
    await must("S.upperLink === 'MQTT' && B.F().edges.filter((e) => e.label === 'MQTT').length === 2", "집계 선 표기는 모든 집계 선에 함께 바뀐다");
    await b.drag(await el('#elBox [data-new="upper"]'), await cv(935, 20));
    await clickEl('.pop .chip[data-v="클라우드"]');
    await must("S.upper[0].name === '클라우드'", "상위 시스템 추가");
    await snap("b_04_hw_done");
    // 집계 장치를 끌면 그 PLC·대상 설비도 함께 움직인다
    const pos = () => b.evaluate(`JSON.stringify(['${c0}', '${plc}', '${mixer}'].map((id) => { const n = B.F().nodes.find((q) => q.id === id); return [n.x, n.y]; }))`);
    const before = JSON.parse(await pos()), from = await at("n:" + c0, [0.5, 0.08]);
    await b.drag(from, [from[0] + 30, from[1] + 20]);
    const after = JSON.parse(await pos());
    if (!before.every((p, i) => after[i][0] !== p[0] || after[i][1] !== p[1])) throw new Error("기대와 다름: 집계 장치를 끌면 열이 함께 움직인다");
    await clickEl("#tidy");
    await snap("b_05_tidy");
    await must("S.groups.length === 2 && S.groups[0].targets[0] === 'mixer' && S.groups[0].plc && S.office.length === 1 && S.inputs.length === 1", "양식대로 정렬해도 구성은 그대로다");
    await clickEl("#tabCollect");
    const plan = async (x, y) => b.evaluate(`(() => { const r = P.rectOf({ x: P.geo.plan.x + ${x}, y: P.geo.plan.y + ${y}, w: 0, h: 0 }); return [r.left, r.top]; })()`);
    await b.drag(await eq("dc"), await plan(1200, 300));
    await b.drag(await eq("mixer"), await plan(1420, 300));
    await snap("b_06_collect_done");
  },
};

const results = {};
try {
  for (const k of only) {
    if (!RUN[k]) continue;
    b.errors.length = 0;
    taskSnap = null;
    try {
      await RUN[k]();
      if (!taskSnap) await mark();
      const d = taskSnap.done, actions = taskSnap.actions;
      const ok = d.every(Boolean) && !b.errors.length;
      results[k] = { ok, done: d.filter(Boolean).length, actions, detail: b.errors.length ? "화면 오류: " + b.errors.join(" | ") : ok ? "" : "끝내지 못한 일: " + d.map((v, i) => (v ? null : i + 1)).filter(Boolean).join(", ") };
    } catch (e) {
      await snap(k + "_fail");
      results[k] = { ok: false, done: (await done().catch(() => [])).filter(Boolean).length, actions: await b.evaluate("P.count.actions").catch(() => -1), detail: e.message + (b.errors.length ? " / 화면 오류: " + b.errors.join(" | ") : "") };
    }
  }
} finally { await b.close(); srv.close(); }
console.log(JSON.stringify(results));
process.exit(Object.values(results).every((r) => r.ok) ? 0 : 1);
