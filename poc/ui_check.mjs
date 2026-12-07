// 설치 위치도 배치 화면(poc/ui, 서버가 내주는 빌드 결과)을 실제 브라우저(머리 없는 Chrome/Edge)에서 조작해 점검한다.
// 페이지의 최상위 함수·변수(S, HW, api 등)는 화면 스크립트 묶음이 window 에 연결해 두므로 이름으로 바로 쓴다(docs/vue_ui.md 3장).
// 새 패키지 없이 Node 22 의 내장 WebSocket 으로 브라우저 원격 조작(CDP)을 쓴다.
//
//   node ui_check.mjs <화면 주소> <브라우저 실행 파일> [--fixtures=<시험 자료 폴더>] [--shot=<화면 그림.png>]
//   화면 그림 경로를 주면 눈으로 확인할 그림 네 장(화면, 설비 정보 창 _equipment, 색 선택 창 _color, 수량 반영 확인 창 _qty)을 저장한다.
//
// 결과는 마지막 줄에 JSON 한 줄로 낸다: {"점검 이름": {"ok": true|false, "detail": "..."}}
// 이 스크립트가 띄운 브라우저(임시 프로필)만 닫는다. 사용자가 열어 둔 브라우저는 건드리지 않는다.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const args = process.argv.slice(2);
const [url, browserPath] = args.filter((a) => !a.startsWith("--"));
const option = (name) => { const hit = args.find((a) => a.startsWith("--" + name + "=")); return hit ? hit.slice(name.length + 3) : null; };
const shotPath = option("shot");          // 눈으로 확인할 화면 그림을 저장할 경로
const fixtures = option("fixtures");      // 시험 자료 폴더(drawing2.png: 지금 도면의 2배 크기 그림)
const only = option("only") ? new Set(option("only").split(",")) : null;   // 고른 점검만(쉼표로 이름, 고칠 때 빨리 다시 보기. 앞 점검이 만든 상태가 필요한 점검은 실패할 수 있다)
if (!url || !browserPath) { console.error("usage: node ui_check.mjs <url> <browser>"); process.exit(2); }

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const profile = mkdtempSync(join(tmpdir(), "bpa-ui-"));
const child = spawn(browserPath, ["--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profile,
  "--no-first-run", "--no-default-browser-check", "--window-size=1600,900", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });

function devtoolsPort() {
  return new Promise((resolve, reject) => {
    let buf = "";
    const timer = setTimeout(() => reject(new Error("browser did not start")), 30000);
    child.stderr.on("data", (d) => {
      buf += d;
      const m = buf.match(/DevTools listening on ws:\/\/[^:]+:(\d+)\//);
      if (m) { clearTimeout(timer); resolve(+m[1]); }
    });
    child.on("exit", () => reject(new Error("browser exited early")));
  });
}

let ws, nextId = 1;
const waiting = new Map();
const listeners = [];
function send(method, params = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => waiting.set(id, { resolve, reject, method }));
}
async function evaluate(expression) {
  const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  // 어느 식에서 났는지 함께 남긴다(2026-12-04: Edge 에서만 가끔 나는 실패의 자리를 알 수 없었다)
  if (r.exceptionDetails) throw new Error("page error: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text).split("\n")[0]
    + " @ " + expression.replace(/\s+/g, " ").slice(0, 160));
  return r.result.value;
}
async function until(expression, what, ms = 8000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (await evaluate(expression)) return;
    await sleep(50);
  }
  throw new Error("timeout: " + what);
}
const key = async (code, keyName, vk, modifiers = 0) => {
  const base = { modifiers, code, key: keyName, windowsVirtualKeyCode: vk };
  await send("Input.dispatchKeyEvent", { type: "rawKeyDown", ...base });
  await send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
};
const SHIFT = 8, CTRL = 2;
const shot = async (suffix) => { if (shotPath) writeFileSync(shotPath.replace(/[.]png$/, suffix + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64")); };
// 누르기 전에 HW 구성도의 새 그림 받기가 끝나기를 기다린다(받는 동안은 상자를 누르지 못한다, 25_boards.js hwSwapImg)
// 상자 자리 요청(hwLoading)이 진행 중인 동안도 기다린다(2026-12-04: 고치기(hwRun)는 구성을 먼저 받고 그림을 나중에 받는다. 점검이 구성만 보고
// 바로 누르면, 누른 뒤에 도착한 그림이 상자를 다시 그려 누른 것이 사라졌다. 바쁜 PC 에서 Chrome·Edge 모두 '그룹 전체 고르기'·'선으로 이음'이 시간을 넘겼다)
async function imgSettled() {
  for (let i = 0; i < 400; i++) {
    if (!(await evaluate("(typeof hwImgBusy === 'function' && hwImgBusy()) || (typeof hwLoading !== 'undefined' && !!hwLoading)"))) return;
    await sleep(50);
  }
}
const mouse = async (type, x, y, extra = {}) => {
  if (type === "mousePressed") await imgSettled();
  return send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: 1, clickCount: 1, ...extra });
};
async function dragMouse(from, to, steps = 8) {
  await mouse("mouseMoved", from[0], from[1], { button: "none", buttons: 0 });
  await mouse("mousePressed", from[0], from[1]);
  for (let i = 1; i <= steps; i++) {
    await mouse("mouseMoved", from[0] + (to[0] - from[0]) * i / steps, from[1] + (to[1] - from[1]) * i / steps);
    await sleep(15);
  }
  await mouse("mouseReleased", to[0], to[1], { buttons: 0 });
}
async function ctrlKey(code, key, vk) {
  const base = { modifiers: 2, code, key, windowsVirtualKeyCode: vk };
  await send("Input.dispatchKeyEvent", { type: "rawKeyDown", ...base });
  await send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
}
const center = (selector) => evaluate(`(() => { const r = document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();
  return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
const item = (i) => evaluate(`JSON.parse(JSON.stringify(S.layout.items[${i}]))`);
const serverLayout = async () => (await (await fetch(new URL("/api/state", url))).json()).layout;
const savedAs = async (expected, what) => {
  const end = Date.now() + 5000;
  while (Date.now() < end) {
    if (JSON.stringify((await serverLayout()).items) === JSON.stringify(expected)) return;
    await sleep(100);
  }
  throw new Error("not saved: " + what);
};

const results = {};
async function check(name, fn) {
  if (only && !only.has(name)) return;
  try { results[name] = { ok: true, detail: String((await fn()) ?? "") }; }
  catch (e) { results[name] = { ok: false, detail: e.message }; }
  // 점검이 끝난 뒤 열린 창(모달)이 남으면 뒤 점검의 마우스 입력을 모두 막는다. 어느 점검이 남겼는지 결과에 적는다(2026-11-30)
  // 실패한 점검이 남긴 창은 닫는다. 기다림 시간을 넘긴 점검 하나가 창을 연 채 끝나 뒤 점검 9개가 연달아 실패했다(2026-11-30).
  // 통과한 점검의 창은 뒤 점검이 이어 쓸 수 있으므로 적기만 한다
  try {
    const failed = !results[name].ok;
    const open = await evaluate(`[...document.querySelectorAll('dialog[open]')].map((d) => { ${failed ? "d.close();" : ""} return d.id; })`);
    if (open && open.length) results[name].detail += ` [${failed ? "닫은" : "열린"} 창: ${open.join(", ")}]`;
  } catch (e) { /* 페이지가 없으면 넘어간다 */ }
}

async function main() {
  const port = await devtoolsPort();
  const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = () => reject(new Error("devtools connection failed")); });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && waiting.has(msg.id)) {
      const w = waiting.get(msg.id);
      waiting.delete(msg.id);
      if (msg.error) w.reject(new Error(w.method + ": " + msg.error.message)); else w.resolve(msg.result);
    } else if (msg.method) for (const fn of listeners) fn(msg);
  };
  const requests = [];
  listeners.push((m) => { if (m.method === "Network.requestWillBeSent") requests.push(m.params.request.url); });
  listeners.push((m) => { if (m.method === "Page.javascriptDialogOpening") send("Page.handleJavaScriptDialog", { accept: true }); });   // 삭제 확인 창은 '확인'으로 답한다
  await send("Page.enable");
  await send("Network.enable");
  await send("Page.navigate", { url });
  await until("typeof S !== 'undefined' && S !== null && !!document.querySelector('[data-item]')", "화면 불러오기", 20000);
  await until("!!imgUrl.drawing", "도면 그림 받기", 20000);
  // 앱 안의 확인 창(ask, 01_state.js)도 브라우저 확인창처럼 '확인'으로 답한다. window.__askReply 가 false 면 '취소'.
  // 물은 문장은 window.__asked 에 남는다(브라우저 기본 확인창 대신 쓴다, 2026-12-02 사용자 점검)
  await evaluate(`new MutationObserver(() => { const d = document.getElementById('askDlg'); if (!d.open) return;
    window.__asked = document.getElementById('askText').textContent;
    document.getElementById(window.__askReply === false ? 'askNo' : 'askOk').click(); })
    .observe(document.getElementById('askDlg'), { attributes: true, attributeFilter: ['open'] }); 0`);
  await sleep(300);

  // 1. 끄는 동안 그림을 다시 받아 오면 도면이 비었다가 다시 나타난다(회귀 점검).
  await check("drag_does_not_reload_images", async () => {
    await evaluate("window.__bg = svg.querySelector('image'); 0");
    const from = await center('[data-item="0"]');
    const before = requests.length;
    await dragMouse(from, [from[0] + 60, from[1] + 40]);
    await sleep(200);
    const img = requests.slice(before).filter((u) => u.includes("/img/"));
    if (img.length) throw new Error("끄는 동안 그림 요청 " + img.length + "건");
    if (!(await evaluate("window.__bg === svg.querySelector('image') && window.__bg.isConnected"))) throw new Error("도면 그림 요소가 바뀌었습니다");
  });
  // 설치 지점 기능은 없앴다. 이전 자료의 설치 지점(시험 배치의 0번)은 설비 위치로 옮겨지고, 저장된 파일에도 남지 않는다.
  // 이전 판 자료(시험 배치 0번: x, y 카드 / ax, ay 설치 지점)는 x, y 설치 위치 / cx, cy 카드로 바뀌어 읽히고 저장된다.
  await check("old_anchor_data_upgraded", async () => {
    if (await evaluate("S.layout.items.some((it) => 'ax' in it || 'ay' in it)")) throw new Error("화면의 배치에 ax, ay 가 남아 있습니다");
    const it0 = await item(0);
    if (it0.cx - it0.x !== 548 - 250 || it0.cy - it0.y !== 37 - 400) throw new Error("옮긴 위치: " + JSON.stringify(it0));
    if (await evaluate("!!document.querySelector('[data-anchor]')")) throw new Error("번호 방식인데 설치 지점이 그려졌습니다");
    const c = await center('[data-item="0"]');
    await mouse("mousePressed", c[0], c[1]);
    await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    const buttons = await evaluate(`[...document.querySelectorAll("#sel button")].map((b) => b.textContent)`);
    if (buttons.some((b) => b.includes("카드"))) throw new Error("번호 방식인데 카드 단추가 있습니다: " + buttons.join(", "));
    await until("document.getElementById('status').textContent === '저장됨'", "앞선 저장");
    if ((await serverLayout()).items.some((it) => "ax" in it || "ay" in it)) throw new Error("저장된 파일에 설치 지점이 남아 있습니다");
    await key("Escape", "Escape", 27);
  });

  // 2. 실행 취소·다시 실행
  await check("undo_redo_keys", async () => {
    const start = await item(1);
    const from = await center('[data-item="1"]');
    await dragMouse(from, [from[0] - 50, from[1] + 70]);
    const moved = await item(1);
    if (moved.x === start.x && moved.y === start.y) throw new Error("설비가 움직이지 않았습니다");
    await ctrlKey("KeyZ", "z", 90);
    const undone = await item(1);
    if (undone.x !== start.x || undone.y !== start.y) throw new Error("Ctrl+Z 후 위치 " + JSON.stringify(undone));
    await savedAs(await evaluate("JSON.parse(JSON.stringify(S.layout.items))"), "실행 취소 결과");
    await ctrlKey("KeyY", "y", 89);
    const redone = await item(1);
    if (redone.x !== moved.x || redone.y !== moved.y) throw new Error("Ctrl+Y 후 위치 " + JSON.stringify(redone));
    await savedAs(await evaluate("JSON.parse(JSON.stringify(S.layout.items))"), "다시 실행 결과");
  });
  await check("undo_redo_buttons_and_delete", async () => {
    const n = await evaluate("S.layout.items.length");
    const c = await center('[data-item="2"]');
    await mouse("mousePressed", c[0], c[1]);
    await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    await evaluate(`[...document.querySelectorAll("#sel button")].find((b) => b.textContent === "삭제").click(); 0`);
    if (await evaluate("S.layout.items.length") !== n - 1) throw new Error("삭제되지 않았습니다");
    if (await evaluate("document.getElementById('redo').disabled") !== true) throw new Error("새 변경 뒤에는 다시 실행이 꺼져야 합니다");
    await evaluate("document.getElementById('undo').click(); 0");
    if (await evaluate("S.layout.items.length") !== n) throw new Error("실행 취소 단추가 동작하지 않습니다");
    await evaluate("document.getElementById('redo').click(); 0");
    if (await evaluate("S.layout.items.length") !== n - 1) throw new Error("다시 실행 단추가 동작하지 않습니다");
    await evaluate("document.getElementById('undo').click(); 0");
  });

  // 3. 설비 목록은 도면 오른쪽에 있다.
  await check("equipment_list_on_right", async () => {
    const ok = await evaluate(`document.getElementById("eqList").getBoundingClientRect().left >= document.getElementById("stage").getBoundingClientRect().right`);
    if (!ok) throw new Error("설비 목록이 도면 오른쪽에 있지 않습니다");
  });
  // 왼쪽 칸 전체 접기(2026-11-26 사용자 요청): 접으면 좁은 띠만 남고 작업판이 넓어진다. 띠를 누르면 펴진다(이 브라우저에 기억)
  await check("left_drawer_fold", async () => {
    const geo = () => evaluate(`({ left: document.getElementById("wsBox").getBoundingClientRect().width, stage: document.getElementById("stageBox").getBoundingClientRect().width,
      list: document.getElementById("coList").getClientRects().length > 0, saved: localStorage.getItem("bpa.leftFold") })`);
    const open = await geo();
    await evaluate("document.getElementById('leftFold').click(); 0");
    await until("document.body.classList.contains('leftFold')", "왼쪽 칸 접기");
    const shut = await geo();
    await shot("_leftfold");
    if (!(shut.left < 60 && shut.stage > open.stage + 150 && !shut.list && shut.saved === "1")) throw new Error("접은 왼쪽 칸: " + JSON.stringify([open, shut]));
    const [x, y] = await center(".railName");
    await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 });
    await until("!document.body.classList.contains('leftFold')", "띠를 눌러 펴기");
    const back = await geo();
    if (Math.abs(back.left - open.left) > 1 || !back.list || back.saved !== "") throw new Error("편 왼쪽 칸: " + JSON.stringify([open, back]));
  });
  // 좁은 화면(2026-12-02 사용자 점검: 도면 영역이 아주 작았다): 작업판이 최소 너비보다 좁아지면 왼쪽부터 저절로 접고, 그래도 좁으면 오른쪽도 접는다.
  // 좁은 화면에서 직접 편 칸은 넓어질 때까지 저절로 접지 않고, 넓어지면 저절로 접은 칸을 다시 편다. 오른쪽 칸도 단추로 접고 띠를 눌러 편다
  await check("narrow_auto_fold", async () => {
    const st = () => evaluate(`({ left: document.body.classList.contains("leftFold"), side: document.body.classList.contains("sideFold"),
      stage: document.getElementById("stageBox").getBoundingClientRect().width, min: parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--w-stage-min")),
      sl: localStorage.getItem("bpa.leftFold") || "", ss: localStorage.getItem("bpa.sideFold") || "" })`);
    const size = (w) => send("Emulation.setDeviceMetricsOverride", { width: w, height: 800, deviceScaleFactor: 1, mobile: false });
    const isOn = (l, s) => `${l ? "" : "!"}document.body.classList.contains('leftFold') && ${s ? "" : "!"}document.body.classList.contains('sideFold')`;
    const press = async (sel) => { const [x, y] = await center(sel); await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 }); };
    try {
      const wide = await st();
      if (wide.left || wide.side) throw new Error("넓은 화면에서 접혀 있습니다: " + JSON.stringify(wide));
      await size(1000);
      await until(isOn(true, false), "1000px: 왼쪽만 저절로 접기");
      const a = await st();
      await shot("_narrowfold");
      if (a.stage < a.min || a.sl !== "") throw new Error("1000px: " + JSON.stringify(a));
      await size(700);
      await until(isOn(true, true), "700px: 두 칸 모두 저절로 접기");
      // 좁은 화면에서도 머리줄의 '확인 필요'는 다 보이고 누를 수 있다(2026-12-04 기능 점검: 742px 에서 잘려 누를 수 없었다)
      const chk = await evaluate(`(() => { const b = document.getElementById("sumCheck"); if (b.hidden) return "숨김";
        const r = b.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return JSON.stringify([b.scrollWidth <= b.clientWidth + 1, !!hit && b.contains(hit), r.right <= document.getElementById("sumBar").getBoundingClientRect().right + 1]); })()`);
      if (chk !== "숨김" && chk !== "[true,true,true]") throw new Error("700px 의 '확인 필요' 단추: " + chk);
      const b = await st();
      if (b.stage < b.min || b.sl !== "" || b.ss !== "") throw new Error("700px: " + JSON.stringify(b));
      await size(1000);
      await until(isOn(true, false), "1000px: 저절로 접은 오른쪽 다시 펴기");
      // 좁은 화면에서 왼쪽을 직접 펴면 편 채로 두고(기억 "0") 오른쪽을 접는다. 다시 맞춰도 그대로다
      await press("#wsBox .railName");
      await until(isOn(false, true), "좁은 화면에서 왼쪽을 펴면 오른쪽 접기");
      await evaluate("paneFit(); 0");
      const c = await st();
      if (c.left || !c.side || c.sl !== "0" || c.stage < c.min) throw new Error("좁은 화면에서 편 왼쪽 칸: " + JSON.stringify(c));
      // 넓어지면 직접 편 기억을 지우고 두 칸을 편다
      await send("Emulation.clearDeviceMetricsOverride");
      await until(isOn(false, false), "넓은 화면: 두 칸 펴기");
      if ((await st()).sl !== "") throw new Error("넓어진 뒤에도 '직접 폄' 기억이 남았습니다");
      // 오른쪽 칸 단추로 접기(기억 "1"), 띠를 눌러 펴기
      await evaluate("document.getElementById('sideFold').click(); 0");
      await until(isOn(false, true), "오른쪽 칸 접기");
      const d = await st();
      if (d.ss !== "1" || !(d.stage > wide.stage + 150)) throw new Error("접은 오른쪽 칸: " + JSON.stringify([wide, d]));
      await press("#listBox .railName");
      await until(isOn(false, false), "오른쪽 띠를 눌러 펴기");
      const e = await st();
      if (e.ss !== "" || Math.abs(e.stage - wide.stage) > 1) throw new Error("편 오른쪽 칸: " + JSON.stringify([wide, e]));
    } finally {
      await send("Emulation.clearDeviceMetricsOverride");
      await evaluate("paneStore('left', ''); paneStore('side', ''); paneFit(); 0");
    }
  });
  // 설치 위치도의 배치를 한꺼번에 지우기(2026-12-02 사용자 점검: 13개를 하나씩 지웠다): 고른 것이 없으면 선택 항목 칸에 '모두 선택',
  // 모두 고른 뒤 '삭제'는 확인을 받고(취소하면 그대로), 관리 창 '변경 기록'에 남으며, 실행 취소로 되돌린다
  await check("layout_select_all_delete", async () => {
    await evaluate("select(null); 0");
    const count = () => evaluate("JSON.stringify([S.layout.items.length, S.layout.elements.length])");
    const n = await count();
    const btn = (t) => `[...document.querySelectorAll("#sel button")].find((b) => b.textContent === "${t}")`;
    if (!(await evaluate(`!!${btn("모두 선택")}`))) throw new Error("고른 것이 없을 때 '모두 선택'이 없습니다");
    await evaluate(`${btn("모두 선택")}.click(); 0`);
    if ((await evaluate("JSON.stringify([selItems().length, selEls().length])")) !== n) throw new Error("모두 선택: " + n);
    if (await evaluate(`!!${btn("모두 선택")}`)) throw new Error("고른 뒤에도 '모두 선택'이 남았습니다");
    const asked = await evaluate(`(async () => { window.__askReply = false; window.__asked = "";
      ${btn("삭제")}.click(); await new Promise((r) => setTimeout(r, 300));
      window.__askReply = undefined; return window.__asked; })()`);
    if (!asked.includes("모두 삭제하시겠습니까") || (await count()) !== n) throw new Error("모두 지우기 확인(취소): " + JSON.stringify([asked, n, await count()]));
    await evaluate(`${btn("삭제")}.click(); 0`);                  // 앱 안의 확인 창에 '확인'으로 답한다(처음 연 뒤 단 MutationObserver)
    await until("S.layout.items.length === 0 && S.layout.elements.length === 0", "모두 지우기");
    // 변경 기록(2026-12-03): 저장하면 누가·어느 창에서 지웠는지와 지우기 전 사본이 남고, 관리 창에 '되돌리기'가 보인다
    const hist = await evaluate(`(async () => { await flushSave(); const m = await api("/api/manage", undefined, true);
      await openManage(); const row = [...document.querySelectorAll("#mgHistory li")][0];
      const out = [m.history[0].action, m.history[0].window === clientId, !!m.history[0].backup, row ? row.textContent : ""];
      $("manageDlg").close(); return JSON.stringify(out); })()`);
    const [act, mine, kept, row] = JSON.parse(hist);
    if (act !== "배치 삭제" || !mine || !kept || !row.includes("이 시점으로 전체 복원")) throw new Error("변경 기록: " + hist);
    await evaluate("document.getElementById('undo').click(); 0");
    await until(`JSON.stringify([S.layout.items.length, S.layout.elements.length]) === '${n}'`, "실행 취소로 되돌리기");
  });
  // 설비 표(2026-11-25 사용자 요청): 범례 같은 카드 대신 2.2 도입예정 장비 세부내역과 같은 표. 행은 설비(번호, 그림·명칭, 단가),
  // 열은 설치 위치(정하지 않은 고객사는 공정)마다 신규·기존 수량 칸, 합계·금액, 놓기 칸의 [신규 n/n] 아래 [기존 n/n] 표.
  await check("equipment_cards", async () => {
    const cards = await evaluate(`[...document.querySelectorAll("#eqList .eq")].map((c) => { const e = S.equipment.find((x) => x.id === c.dataset.eq);
      return { name: c.querySelector(".nm b").textContent, chips: [...c.querySelectorAll(".chip")].map((x) => x.textContent).join(","),
        img: !!c.querySelector(".pic img"), has: e.has_image, nw: e.nw, inputs: c.querySelectorAll("input.q").length, tag: c.tagName }; })`);
    if (cards.length !== (await evaluate("S.equipment.length"))) throw new Error("표의 행 수가 설비 수와 다릅니다");
    const heads = await evaluate(`[...document.querySelectorAll("#eqList thead tr:first-child th.loc")].map((t) => t.textContent)`);
    const cols = await evaluate("S.columns");
    if (!cols.length || JSON.stringify(heads.slice(0, cols.length)) !== JSON.stringify(cols)) throw new Error("표의 위치 열: " + JSON.stringify([heads, cols]));
    // 2026-11-26 사용자 요청: 화면에서 연 고객사는 수량 열이 설치 위치다(처음 열 때 지금 열을 설치 위치로 정한다).
    // 좁게 봐도(처음 보기) 위치별 열을 숨기지 않는다(옆으로 밀어 본다)
    if (!(await evaluate("Array.isArray(S.locations) && JSON.stringify(S.locations) === JSON.stringify(S.columns)"))) throw new Error("설치 위치로 정하지 않았습니다: " + await evaluate("JSON.stringify(S.locations)"));
    // 오른쪽 설비 표는 No.·설비·놓기만 보이고, 위치별 열은 "자세히" 창에서 본다(2026-11-26 사용자 요청)
    if (!(await evaluate(`[...document.querySelectorAll("#eqList thead th.loc, #eqList input.q")].every((x) => x.getClientRects().length === 0)`)))
      throw new Error("오른쪽 설비 표에 위치별 열이 보입니다");
    // 설치 위치 단추는 자세히 창 아래에만 둔다(설비 표 머리에는 없다, 2026-11-26 사용자 요청. 2026-12-01 집계 포인트 머리에서도 뺌)
    if (await evaluate("!!document.getElementById('locBtn') || document.getElementById('eqFullLoc').textContent !== '설치 위치'"))
      throw new Error("설치 위치 단추가 설비 표 머리에 보입니다");
    await evaluate("document.getElementById('wideBtn').click(); 0");
    await until("document.getElementById('eqFullDlg').open && document.querySelectorAll('#eqFull input.q').length > 0", "자세히 창");
    const shown = await evaluate(`[...document.querySelectorAll("#eqFull thead th.loc, #eqFull input.q")].every((x) => x.getClientRects().length > 0)
      && [...document.querySelectorAll("#eqFull thead tr:first-child th.loc")].map((t) => t.textContent).join() === S.columns.join()`);
    if (!shown) throw new Error("자세히 창에 위치별 열이 보이지 않습니다");
    // 합계·미정 열은 설비 바로 옆(위치 열 앞)에 두고, 미정 칸은 위치에 나누지 않은 수량을 보인다. 신규·기존 머리글은 서로 다른 색이다(2026-11-27)
    const lay = await evaluate(`(() => {
      const h = [...document.querySelectorAll("#eqFull thead tr:first-child th")].map((t) => t.textContent);
      const kd = [...document.querySelectorAll("#eqFull thead th.kd")].slice(0, 2).map((t) => getComputedStyle(t).color);
      const un = S.equipment.filter((e) => !e.nw).every((e) => {
        const n = e.by_process.new["-"] || 0, c = document.querySelector('#eqFull .eq[data-eq="' + e.id + '"] td.un[data-kind="new"]');
        return n ? c.textContent === String(n) && c.classList.contains("todo") : !c.classList.contains("todo");
      });
      return { h: h.slice(0, 4).join(), diff: kd[0] !== kd[1], un };
    })()`);
    if (lay.h !== "No.,설비,합계,미정" || !lay.diff || !lay.un) throw new Error("자세히 창 열 구성: " + JSON.stringify(lay));
    // 설비 정보 창은 설비 칸을 누를 때만 열린다. 단가·미정·수량 칸 둘레를 눌러도 열리지 않는다(2026-11-27 사용자 요청)
    const opened = await evaluate(`(() => {
      const row = document.querySelector("#eqFull tbody tr.eq"), seen = [];
      for (const c of [row.querySelector("td.un"), row.cells[row.cells.length - 2], row.querySelector("input.q").parentElement]) {
        c.click(); seen.push(document.getElementById("eqDlg").open);
      }
      row.querySelector(".nmc").click(); seen.push(document.getElementById("eqDlg").open);
      document.getElementById("eqDlg").close();
      return seen.join();
    })()`);
    if (opened !== "false,false,false,true") throw new Error("설비 정보 창을 여는 칸: " + opened);
    // 자세히 창 아래 "설비 추가"는 설비 정보 창(추가)을 이 창 위에 연다(2026-11-27 시연 회의)
    await evaluate("document.getElementById('eqFullAdd').click(); 0");
    await until("document.getElementById('eqDlg').open && document.getElementById('eqFullDlg').open && document.getElementById('eqName').value === ''", "자세히 창의 설비 추가");
    await evaluate("document.getElementById('eqClose').click(); 0");
    await shot("_eqfull");
    await evaluate("document.getElementById('eqFullClose').click(); 0");
    for (const c of cards) {
      if (!/^신규 \d+\/\d+,기존 \d+\/\d+$/.test(c.chips) || c.img !== c.has || c.inputs !== heads.length * 2 + (c.nw ? 0 : 2) || c.tag !== "TR") throw new Error("표 행 구성: " + JSON.stringify(c));
    }
    const dc = cards.find((c) => c.name === "데이터 수집장치");
    if (dc.chips !== "신규 1/2,기존 0/1") throw new Error("데이터 수집장치 수량 표시: " + dc.chips);
    // [신규 n/n] 아래에 [기존 n/n]이 배치된다.
    const stacked = await evaluate(`(() => { const [a, b] = document.querySelectorAll('#eqList .eq[data-eq="data_collector"] .chip');
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect(); return rb.top >= ra.bottom && Math.abs(ra.left - rb.left) < 1; })()`);
    if (!stacked) throw new Error("신규·기존 표가 위아래로 놓이지 않았습니다");
  });
  // 설비 표의 칸에 수량을 넣으면 바로 저장되고, "설치 위치" 창에서 이름을 바꾸면 그 위치의 수량이 따라간다(2026-11-25).
  // 공정을 쓰던 고객사는 저장하면 설치 위치가 생기고 공정 목록은 그대로다. 수량이 있는 위치는 뺄 수 없다. 끝에 원래 이름과 수량으로 되돌린다
  await check("equipment_table_locations", async () => {
    const eq = "data_collector", col = await evaluate("S.columns[0]"), procs = await evaluate("JSON.stringify(S.processes)");
    const qty = (name) => evaluate(`S.equipment.find((e) => e.id === "${eq}").by_process.existing[${JSON.stringify(name)}] || 0`);
    const setCell = (name, v) => evaluate(`(() => { const i = document.querySelector('#eqList .eq[data-eq="${eq}"] input.q[data-col=${JSON.stringify(name)}][data-kind="existing"]');
      i.value = ${JSON.stringify(String(v))}; i.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    const rename = async (from, to) => {
      await evaluate("openLocDlg(); 0");
      await until("document.getElementById('locDlg').open && document.querySelectorAll('#locList li').length === S.columns.length", "설치 위치 창");
      await evaluate(`(() => { const i = [...document.querySelectorAll('#locList li input')].find((x) => x.value === ${JSON.stringify(from)}); i.value = ${JSON.stringify(to)}; return 0; })()`);
      await evaluate("document.getElementById('locSave').click(); 0");
      await until(`!document.getElementById('locDlg').open && S.locations && S.columns.includes(${JSON.stringify(to)})`, "설치 위치 저장");
    };
    const total = () => evaluate(`S.equipment.find((e) => e.id === "${eq}").qty_existing`);
    const before = await qty(col), T = await total(), un0 = await qty("-");
    // 수량을 먼저 정하고 위치는 나중에 나눈다(2026-11-26 사용자 요청): 합계 칸을 늘리면 '미정'이 늘고, 위치 칸에 넣으면 '미정'에서 가져온다
    await setCell("*total", T + 2);
    await until(`S.equipment.find((e) => e.id === "${eq}").qty_existing === ${T + 2}`, "합계 칸 저장");
    if ((await qty("-")) !== un0 + 2 || (await qty(col)) !== before) throw new Error("합계를 늘린 뒤 미정: " + await qty("-"));
    await setCell(col, before + 2);
    await until(`(S.equipment.find((e) => e.id === "${eq}").by_process.existing[${JSON.stringify(col)}] || 0) === ${before + 2}`, "표에서 수량 저장");
    if ((await qty("-")) !== un0 || (await total()) !== T + 2) throw new Error("위치에 나눈 뒤 미정·합계: " + JSON.stringify([await qty("-"), await total()]));
    // 위치 칸의 합이 합계보다 많아지면 막지 않고 표시한다: 합계 칸은 정한 수량 그대로 빨간 글씨, 미정 칸에 "+n 초과", 확인 필요에도 알린다.
    // 미정 칸을 누르면 합계를 위치 합으로 올려 해소한다(2026-11-27 사용자 결정)
    const P = T + 2 - un0, eqOf = `S.equipment.find((e) => e.id === "${eq}")`;
    await setCell("*total", P);
    await until(`${eqOf}.qty_existing === ${P} && !(${eqOf}.by_process.existing["-"])`, "합계를 위치 합으로");
    await setCell(col, before + 3);
    await until(`${eqOf}.qty_existing === ${P + 1} && ${eqOf}.qty_plan.existing === ${P}`, "넘치게 나누기");
    const over = await evaluate(`(() => { const r = document.querySelector('#eqList .eq[data-eq="${eq}"]');
      return [r.querySelector('td.un[data-kind="existing"]').textContent, r.querySelector('input.q[data-col="*total"][data-kind="existing"]').value,
        r.querySelector('input.q[data-col="*total"][data-kind="existing"]').classList.contains("over"), S.checks.some((c) => c.includes("합계 칸에 정한"))]; })()`);
    if (JSON.stringify(over) !== JSON.stringify(["+1 초과", String(P), true, true])) throw new Error("넘친 수량 표시: " + JSON.stringify(over));
    await evaluate(`document.querySelector('#eqList .eq[data-eq="${eq}"] td.un.over').click(); 0`);
    await until(`${eqOf}.qty_existing === ${P + 1} && !("existing" in (${eqOf}.qty_plan || {})) && !document.querySelector('#eqList .eq[data-eq="${eq}"] .over')`, "합계 올려 해소");
    await setCell(col, before + 2);
    await until(`(${eqOf}.by_process.existing[${JSON.stringify(col)}] || 0) === ${before + 2}`, "위치 되돌리기");
    await setCell("*total", T + 2);
    await until(`${eqOf}.qty_existing === ${T + 2} && (${eqOf}.by_process.existing["-"] || 0) === ${un0}`, "합계 되돌리기");
    // 같은 값을 다시 넣으면 저장하지 않는다(저장 뒤 다시 읽기가 다음 작업과 겹쳤다, 2026-11-27)
    await evaluate(`(() => { window.__posts = 0; const f = window.fetch; window.__fetch = f;
      window.fetch = (u, o) => { if (o && o.method === "POST" && String(u).includes("/api/equipment/")) window.__posts++; return f(u, o); }; return 0; })()`);
    await setCell("*total", T + 2);
    await sleep(300);
    const posts = await evaluate("window.fetch = window.__fetch, window.__posts");
    if (posts) throw new Error("같은 값인데 저장했습니다: " + posts);
    await rename(col, col + "실");
    if ((await qty(col + "실")) !== before + 2 || (await evaluate("JSON.stringify(S.processes)")) !== procs) throw new Error("이름을 바꾼 위치의 수량·공정 목록");
    if ((await evaluate("document.querySelector('#eqList thead th.loc').textContent")) !== col + "실") throw new Error("표의 위치 열 이름");
    // 자세히 창에서 위치 칸을 고쳐도 같은 처리로 저장되고, 창의 표도 다시 그려진다(2026-11-26 사용자 요청: "넓게"를 창으로)
    await evaluate("document.getElementById('wideBtn').click(); 0");
    await until("document.getElementById('eqFullDlg').open", "자세히 창");
    await evaluate(`(() => { const i = document.querySelector('#eqFull .eq[data-eq="${eq}"] input.q[data-col=${JSON.stringify(col + "실")}][data-kind="existing"]');
      i.value = ${JSON.stringify(String(before + 3))}; i.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await until(`(S.equipment.find((e) => e.id === "${eq}").by_process.existing[${JSON.stringify(col + "실")}] || 0) === ${before + 3}
      && document.querySelector('#eqFull .eq[data-eq="${eq}"] input.q[data-col=${JSON.stringify(col + "실")}][data-kind="existing"]').value === "${before + 3}"`, "자세히 창에서 수량 저장");
    await shot("_eqtable");
    await evaluate("document.getElementById('eqFullClose').click(); 0");
    await setCell(col + "실", before + 2);
    await until(`(S.equipment.find((e) => e.id === "${eq}").by_process.existing[${JSON.stringify(col + "실")}] || 0) === ${before + 2}`, "수량 되돌리기(창)");
    // 수량이 있는 위치를 빼면 거부하지 않고(확인 창은 '확인') 그 수량을 '미정'으로 돌린다. 합계는 그대로다(2026-11-26 사용자 요청)
    const locSave = async (prep, cond, what) => {
      await evaluate("openLocDlg(); 0");
      await until("document.getElementById('locDlg').open", "설치 위치 창 다시");
      await evaluate(`(() => { ${prep} document.getElementById('locSave').click(); return 0; })()`);
      await until(cond, what);
    };
    await locSave(`document.getElementById('locAdd').click(); [...document.querySelectorAll('#locList li input')].pop().value = "임시";`,
      `!document.getElementById('locDlg').open && S.columns.includes("임시")`, "임시 위치 추가");
    await setCell("임시", 1);
    await until(`(S.equipment.find((e) => e.id === "${eq}").by_process.existing["임시"] || 0) === 1`, "임시 위치 수량");
    const t1 = await total(), d1 = await qty("-");
    await locSave(`[...document.querySelectorAll('#locList li')].find((li) => li.querySelector("input").value === "임시").querySelector("button.danger").click();`,
      `!document.getElementById('locDlg').open && !S.columns.includes("임시")`, "수량이 있는 위치 빼기");
    if ((await total()) !== t1 || (await qty("-")) !== d1 + 1 || !(await evaluate("document.getElementById('notice').textContent")).includes("'미정'으로 돌렸습니다"))
      throw new Error("뺀 위치의 수량: " + JSON.stringify([await total(), t1, await qty("-"), d1, await evaluate("document.getElementById('notice').textContent")]));
    // 이름을 바꾸면 저장 전에 옮길 수량을 확인받고, 바꾼 이름이 삭제한 위치와 같아 합쳐지면 따로 알린다. 저장 뒤 알림에 옮긴 수량을 적는다.
    // 확인 창에서 취소하면 저장하지 않는다(2026-12-02 사용자 점검: 화장실 수량이 알림 없이 완제품 냉동실로 넘어갔다). 끝에 합계 되돌리기로 미정을 맞춘다
    await locSave(`document.getElementById('locAdd').click(); [...document.querySelectorAll('#locList li input')].pop().value = "임시";
      document.getElementById('locAdd').click(); [...document.querySelectorAll('#locList li input')].pop().value = "임시2";`,
      `!document.getElementById('locDlg').open && S.columns.includes("임시") && S.columns.includes("임시2")`, "임시 위치 둘 추가");
    await setCell("임시", 1);
    await until(`(${eqOf}.by_process.existing["임시"] || 0) === 1`, "임시 위치 수량");
    await setCell("임시2", 2);
    await until(`(${eqOf}.by_process.existing["임시2"] || 0) === 2`, "임시2 위치 수량");
    await evaluate("window.__asked = ''; 0");                                   // 앱 안의 확인 창(ask)이 물은 문장
    try {
      await locSave(`const rows = [...document.querySelectorAll('#locList li')];
        rows.find((li) => li.querySelector("input").value === "임시").querySelector("button.danger").click();
        rows.find((li) => li.querySelector("input").value === "임시2").querySelector("input").value = "임시";`,
        `!document.getElementById('locDlg').open && !S.columns.includes("임시2") && (${eqOf}.by_process.existing["임시"] || 0) === 3`, "삭제한 위치 이름으로 바꾸기");
      const said = await evaluate("[window.__asked, document.getElementById('notice').textContent]");
      if (!said[0].includes("임시2 2대 → 임시") || !said[0].includes("남아 있던 1대와 합쳐 3대") || said[0].includes("'미정'")
        || !said[1].includes("수량을 옮겼습니다: 임시2 2대 → 임시(합쳐 3대)")) throw new Error("이름 바꾸기 확인·알림: " + JSON.stringify(said));
      await evaluate("window.__askReply = false; openLocDlg(); 0");
      await until("document.getElementById('locDlg').open", "설치 위치 창(취소)");
      await evaluate(`(() => { [...document.querySelectorAll('#locList li input')].find((x) => x.value === "임시").value = "임시3"; document.getElementById('locSave').click(); return 0; })()`);
      await sleep(300);
      if (!(await evaluate("document.getElementById('locDlg').open && S.columns.includes('임시') && !S.columns.includes('임시3')"))) throw new Error("확인 창에서 취소했는데 저장했습니다");
      await evaluate("document.getElementById('locClose').click(); 0");
    } finally {
      await evaluate("window.__askReply = undefined; 0");
    }
    await locSave(`[...document.querySelectorAll('#locList li')].find((li) => li.querySelector("input").value === "임시").querySelector("button.danger").click();`,
      `!document.getElementById('locDlg').open && !S.columns.includes("임시")`, "임시 위치 빼기");
    await rename(col + "실", col);
    await setCell(col, before || "");
    await until(`(S.equipment.find((e) => e.id === "${eq}").by_process.existing[${JSON.stringify(col)}] || 0) === ${before}`, "수량 되돌리기");
    await setCell("*total", T);
    await until(`S.equipment.find((e) => e.id === "${eq}").qty_existing === ${T}`, "합계 되돌리기");
    if ((await qty("-")) !== un0) throw new Error("미정 되돌리기: " + await qty("-"));
  });
  // 자세히 표를 옆으로 민 채 다시 그려도 왼쪽 고정 열(No.·설비·합계·미정)은 같은 자리에 붙는다(2026-12-04 기능 점검: 스크롤 264px 에서
  // 다시 그리자 민 만큼 더해진 자리에 붙어 어느 줄의 칸인지 알 수 없었다, freezeLeft)
  await check("equipment_full_frozen_after_scroll", async () => {
    await send("Emulation.setDeviceMetricsOverride", { width: 760, height: 800, deviceScaleFactor: 1, mobile: false });
    try {
      await evaluate("openEqFull(); 0");
      await until("document.getElementById('eqFullDlg').open && document.querySelectorAll('#eqFull input.q').length > 0", "자세히 창");
      const lefts = `JSON.stringify([...document.querySelector('#eqFull table').tBodies[0].rows[0].cells].slice(0, 6).map((c) => c.style.left))`;
      const a = await evaluate(lefts);
      const moved = await evaluate(`(() => { let s = document.querySelector('#eqFull table').parentElement;
        while (s && !(s.scrollWidth > s.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(s).overflowX))) s = s.parentElement;
        if (!s) return -1; s.scrollLeft = 264; drawList(); return s.scrollLeft; })()`);
      if (moved <= 0) throw new Error("옆으로 밀 수 있는 표가 아닙니다: " + moved);
      const b = await evaluate(lefts);
      if (a !== b) throw new Error("민 채 다시 그린 고정 열 자리: " + a + " → " + b);
    } finally {
      await evaluate("document.getElementById('eqFullDlg').open && document.getElementById('eqFullClose').click(); 0");
      await send("Emulation.clearDeviceMetricsOverride");
    }
  });
  // 다른 창에서 이 창의 고객사를 지우면 1분마다의 알림(또는 탭으로 돌아올 때)으로 알아채고 편집을 막는다. 새로 고쳐도 이 탭이 보던 고객사를
  // 연다(탭 저장소 bpa.view). 2026-12-04 기능 점검: 지워진 고객사 화면에서 단추가 모두 눌렸고, 새로 고치면 다른 탭이 연 고객사가 열렸다
  await check("stale_tab_notice", async () => {
    const saved = await evaluate(`JSON.parse(sessionStorage.getItem("bpa.view") || "null")`);
    if (!saved || saved.company !== await evaluate("view.company")) throw new Error("탭 저장소의 고객사: " + JSON.stringify(saved));
    const r = await evaluate(`(async () => { const keep = view.company; view.company = "없는고객사_점검"; await aliveTick(); view.company = keep;
      const on = [document.body.classList.contains("stale"), !document.getElementById("stale").hidden, document.getElementById("staleText").textContent.includes("새로 고치십시오"),
        getComputedStyle(document.querySelector("body > main")).pointerEvents];
      document.body.classList.remove("stale"); document.getElementById("stale").hidden = true; return JSON.stringify(on); })()`);
    if (r !== '[true,true,true,"none"]') throw new Error("낡은 창 알림: " + r);
    await evaluate("aliveTick()");
    if (await evaluate(`document.body.classList.contains("stale")`)) throw new Error("있는 고객사인데 낡은 창으로 보았습니다");
  });
  // 설비 표의 칸을 빠르게 이어 고쳐도 앞 칸이 남는다(2026-12-04 기능 점검: 40ms 간격 4칸 중 마지막 칸만 남았다. saveTableQty 가 저장을 줄 세운다).
  // 0~999 정수가 아닌 값은 저장하지 않고 칸을 되돌린다(같은 점검: "2.5"가 25로 저장됐다)
  await check("equipment_table_fast_typing", async () => {
    const eq = "data_collector", col = await evaluate("S.columns[0]"), eqOf = `S.equipment.find((e) => e.id === "${eq}")`;
    const at = (kind) => `(${eqOf}.by_process.${kind}[${JSON.stringify(col)}] || 0)`;
    const [n0, e0, tn, te] = JSON.parse(await evaluate(`JSON.stringify([${at("new")}, ${at("existing")}, ${eqOf}.qty_new, ${eqOf}.qty_existing])`));
    const put = (pairs) => evaluate(`(() => { for (const [k, c, v] of ${JSON.stringify(pairs)}) {
      const i = document.querySelector('#eqList .eq[data-eq="${eq}"] input.q[data-col=' + JSON.stringify(c) + '][data-kind="' + k + '"]');
      i.value = String(v); i.dispatchEvent(new Event("change", { bubbles: true })); } return 0; })()`);
    await put([["new", col, n0 + 1], ["existing", col, e0 + 1]]);              // 기다리지 않고 두 칸
    await until(`${at("new")} === ${n0 + 1} && ${at("existing")} === ${e0 + 1}`, "이어 고친 두 칸 저장");
    await evaluate(`(() => { window.__posts = 0; const f = window.fetch; window.__fetch = f;
      window.fetch = (u, o) => { if (o && o.method === "POST" && String(u).includes("/api/equipment/")) window.__posts++; return f(u, o); }; return 0; })()`);
    await put([["existing", col, "2.5"]]);
    await sleep(300);
    const bad = await evaluate(`[window.fetch = window.__fetch, window.__posts][1] + "|" + document.querySelector('#eqList .eq[data-eq="${eq}"] input.q[data-col=${JSON.stringify(col)}][data-kind="existing"]').value
      + "|" + document.getElementById("notice").textContent.includes("0~999")`);
    if (bad !== "0|" + (e0 + 1) + "|true") throw new Error("틀린 값 2.5: " + bad);
    await put([["new", col, n0 || ""]]);
    await until(`${at("new")} === ${n0}`, "신규 되돌리기");
    await put([["existing", col, e0 || ""]]);
    await until(`${at("existing")} === ${e0}`, "기존 되돌리기");
    await put([["new", "*total", tn]]);
    await until(`${eqOf}.qty_new === ${tn}`, "신규 합계 되돌리기");
    await put([["existing", "*total", te]]);
    await until(`${eqOf}.qty_existing === ${te}`, "기존 합계 되돌리기");
  });
  // 곧은 지시선(bends 가 비었거나 한 줄 위에만 있는 선, 자동 배치가 남긴다)의 카드·설치 지점을 옮기면 꺾이는 점이 새로 생긴다
  // (2026-11-26 사용자 발견: 비스듬한 선이 되었다). 가로 선은 가로-세로-가로, 세로 선은 세로-가로-세로. 자동 선과 한 줄 위 이동은 그대로다
  // 오래 걸리는 작업의 진행률 막대(2026-11-26 사용자 요청): 실행 중이면 진행 문구 아래에 막대와 %, 끝나면 숨긴다
  // 데이터 수집 구성 창의 상위 시스템 항목을 누르면 상위 시스템 창(명칭·사진)이 열린다(2026-11-27 사용자 요청). 명칭은 그 창의 목록만 바뀌고
  // "저장" 전에는 서버 구성이 그대로다. ×(빼기)를 누르면 창이 열리지 않는다
  // 수정 창 '닫기'는 고친 것이 있으면 열었을 때로 되돌린다(2026-12-02). 다른 점검은 앞 점검이 만든 그룹 등을 이어 쓰므로 창만 닫고(colDlg.close),
  // 닫기의 되돌리기는 col_before_after 가 본다
  await check("collection_upper_edit", async () => {
    await evaluate("openCollection(); 0");
    try {
    await until("document.getElementById('colDlg').open && document.querySelectorAll('#colUpperChips .tag').length > 1", "데이터 수집 구성 창");
    const before = await evaluate("JSON.stringify(S.collection.upper)"), first = await evaluate("S.collection.upper[0]");
    await evaluate("document.querySelector('#colUpperChips .tag').click(); 0");
    await until(`document.getElementById('upDlg').open && document.getElementById('upName').value === ${JSON.stringify(first)}`, "상위 시스템 창");
    await evaluate("document.getElementById('upName').value = '시험 상위'; document.getElementById('upOk').click(); 0");
    await until("!document.getElementById('upDlg').open && document.getElementById('colUpper').value.split(',')[0].trim() === '시험 상위'"
      + " && document.querySelector('#colUpperChips .tag').firstChild.textContent === '시험 상위'", "목록의 명칭");
    if ((await evaluate("JSON.stringify(S.collection.upper)")) !== before) throw new Error("저장 전에 서버 구성이 바뀌었습니다");
    // 상위 시스템은 한 행에 하나, 행마다 사진 칸(2026-11-30 사용자 요청). 아래쪽 단추 줄에 '설비 이미지'도 '새 창으로 띄우기'도 없다(2026-12-01: 미리 보기와 같은 그림)
    // 사진이 없는 행은 '없음' 칸 없이 명칭만(2026-12-02 사용자 지시). 사진을 다 읽은 뒤(실패한 것은 칸을 뺀 뒤) 본다
    await until("[...document.querySelectorAll('#colUpperChips img.uth, #colOfficeChips img.uth')].every((i) => i.complete && i.naturalWidth > 0)", "행 사진 읽기");
    const rows = await evaluate(`(() => { const t = [...document.querySelectorAll('#colUpperChips .tag')], w = document.getElementById('colUpperChips').clientWidth;
      return { tops: new Set(t.map((e) => e.offsetTop)).size === t.length, wide: t.every((e) => e.offsetWidth > w * 0.8), pic: !document.querySelector('#colUpperChips .uth.none, #colOfficeChips .uth.none'),
        foot: !document.getElementById('colPicBtn').closest('.qfoot, footer, .foot') && !document.getElementById('hwBtn') }; })()`);
    if (!rows.tops || !rows.wide || !rows.pic || !rows.foot) throw new Error("상위 시스템 행: " + JSON.stringify(rows));
    const n = await evaluate("document.querySelectorAll('#colUpperChips .tag').length");
    await evaluate("document.querySelectorAll('#colUpperChips .tag')[1].querySelector('button').click(); 0");
    if (await evaluate("document.getElementById('upDlg').open") || (await evaluate("document.querySelectorAll('#colUpperChips .tag').length")) !== n - 1)
      throw new Error("× 로 빼기");
    } finally {                                    // 실패해도 창을 닫아 뒤의 점검을 막지 않는다
      await evaluate("document.getElementById('upDlg').close(); document.getElementById('colDlg').close(); 0");
    }
    await until("!document.getElementById('colDlg').open", "창 닫기");
  });
  // 선택 도구줄 묶음(2026-12-02 사용자 지시: ui-grouping 기준, 보이는 항목 4개 이하). 단추 목록을 그대로 넣어 hwGroupActs 가 묶은 결과를 본다.
  // PLC가 있는 집계 장치는 6개, 옮기고 늘인 구역 요소는 5개가 늘어섰다. 옮기고 늘인 메모 상자는 4개(글 수정·형태·원복 ▾·제외)
  await check("mini_bar_groups", async () => {
    const shown = (list) => evaluate(`hwGroupActs(${JSON.stringify(list)}.map(([l, d]) => [l, "", () => 0, !!d]))
      .map((a) => ({ l: a[0], t: a[1], items: a.items || null }))`);
    const cases = {
      collector: [["데이터 항목"], ["PLC 제외"], ["대상 설비 추가"], ["통신 방식"], ["집계 장치 바꾸기"], ["열 삭제", 1]],
      collectorMoved: [["크기 원래대로"], ["원래 위치로"], ["데이터 항목"], ["PLC 제외"], ["대상 설비 추가"], ["통신 방식"], ["집계 장치 바꾸기"], ["열 삭제", 1]],
      zoneItem: [["크기 원래대로"], ["원래 위치로"], ["글 수정"], ["앞으로"], ["뒤로"], ["제외", 1]],
      note: [["크기 원래대로"], ["원래 위치로"], ["글 수정"], ["형태"], ["제외", 1]],
    };
    const want = {
      collector: ["데이터 항목", "구성 ▾", "열 삭제"],
      collectorMoved: ["데이터 항목", "구성 ▾", "원복 ▾", "열 삭제"],
      zoneItem: ["글 수정", "순서 ▾", "원복 ▾", "제외"],
      note: ["글 수정", "형태", "원복 ▾", "제외"],
    };
    for (const k of Object.keys(cases)) {
      const got = await shown(cases[k]);
      if (JSON.stringify(got.map((a) => a.l)) !== JSON.stringify(want[k])) throw new Error(k + ": " + JSON.stringify(got.map((a) => a.l)));
      const long = got.filter((a) => a.t.length > 30);
      if (long.length) throw new Error(k + " 풍선 도움말 30자 초과: " + JSON.stringify(long.map((a) => a.t)));
    }
    const setup = (await shown(cases.collector)).find((a) => a.l === "구성 ▾").items;
    if (JSON.stringify(setup) !== JSON.stringify(["PLC 제외", "대상 설비 추가", "통신 방식", "집계 장치 바꾸기"])) throw new Error("구성 ▾ 안: " + JSON.stringify(setup));
    // 실제 단추 목록(2026-12-02 사용자 지시): 상위 시스템 메모의 왼쪽·오른쪽은 '형태' 창 안, 사람 입력 그룹의 붙일 곳·틀 안·아래는 '연결 설정' 창 하나.
    // 시험용 메모·붙일 곳은 화면 자료에만 잠시 넣고 바로 되돌린다(서버에 보내지 않는다)
    const lists = await evaluate(`(() => { const c = S.collection, notes = c.upper_notes, g = c.groups.find((x) => x.manual), host0 = g && g.host;
      try {
        c.upper_notes = (notes || []).concat([{ lines: ["시험"], side: "right", style: "memo" }]);
        if (g) g.host = (c.groups.find((x) => !x.manual) || {}).id;
        return { unote: hwMiniButtons("unote:" + (c.upper_notes.length - 1)).map((a) => a[0]), manual: g ? hwMiniButtons("manual:" + g.id).map((a) => a[0]) : null };
      } finally { if (notes) c.upper_notes = notes; else delete c.upper_notes; if (g) { if (host0) g.host = host0; else delete g.host; } } })()`);
    if (!lists.unote.includes("형태") || lists.unote.some((t) => /쪽으로$/.test(t))) throw new Error("상위 시스템 메모 도구줄: " + JSON.stringify(lists.unote));
    if (lists.manual && (!lists.manual.includes("연결 설정") || lists.manual.some((t) => t.startsWith("붙일 곳") || /^틀 (안|아래)로$/.test(t))))
      throw new Error("사람 입력 그룹 도구줄: " + JSON.stringify(lists.manual));
    return lists.manual ? "사람 입력 그룹 포함" : "사람 입력 그룹 없음";
  });
  // 2.8 표준연계 창(2026-11-30 사용자 요청): HW 구성도 도구 줄의 '표준연계' 단추로 열고(2026-12-01, 전에는 왼쪽 목록 줄), 시스템(한 행에 하나, 표시 방식)과 설비를 고쳐 저장한다.
  // 미리 보기는 휠로 확대·축소, 끌어 이동. '자동 구성으로'는 저장한 값을 지운다
  await check("std_dialog", async () => {
    // 2026-12-01 사용자 요청: 왼쪽 목록에 따로 두지 않고 HW 구성도 도구 줄의 제목 오른쪽, '수정' 왼쪽 단추로 연다
    const prevBoard = await evaluate("board");
    await evaluate("setBoard('hw'); 0");
    const pos = await evaluate(`(() => { const t = document.getElementById("boardName").getBoundingClientRect(), b = document.getElementById("stdBtn").getBoundingClientRect(),
      c = document.getElementById("colBtn").getBoundingClientRect(); return [!!document.querySelector("#hwList li[data-std]"), b.width > 0, t.right <= b.left, b.right <= c.left, Math.abs(b.top - c.top) < 4]; })()`);
    if (JSON.stringify(pos) !== "[false,true,true,true,true]") throw new Error("표준연계 단추 자리(목록 줄 없음, 보임, 제목 오른쪽, 수정 왼쪽, 같은 줄): " + JSON.stringify(pos));
    await evaluate("document.getElementById('stdBtn').click(); 0");
    await until("document.getElementById('stdDlg').open && document.querySelectorAll('#stdChain li[data-i]').length >= 2 && document.getElementById('stdPrev').naturalWidth > 0", "표준연계 창");
    try {
      const st = await evaluate(`[stdDraft.chain.map((c) => c.name + ":" + c.style).join("|"), document.querySelectorAll('#stdChain li select').length, document.getElementById("stdState").textContent]`);
      if (!st[0].includes("HUB:pic") || st[1] !== (await evaluate("stdDraft.chain.length")) || !st[2].includes("자동")) throw new Error("처음 값: " + JSON.stringify(st));
      // 시스템 직접 추가(맨 위), 표시 방식 바꾸기, 설비 추가
      await evaluate("document.getElementById('stdAddSys').click(); 0");
      await until("!!document.querySelector('.hwPop input')", "시스템 추가 창");
      await evaluate("{ const i = document.querySelector('.hwPop input'); i.value = 'NAVER CLOUD PLATFORM'; document.querySelector('.hwPop .row button').click(); } 0");
      await until("stdDraft.chain[0].name === 'NAVER CLOUD PLATFORM' && document.querySelector('#stdChain li .nm').textContent === 'NAVER CLOUD PLATFORM'", "시스템 추가");
      await evaluate("{ const s = document.querySelector('#stdChain li select'); s.value = 'pill_pic'; s.dispatchEvent(new Event('change')); } 0");
      const n0 = await evaluate("stdDraft.targets.length");
      await evaluate("document.getElementById('stdAddEq').click(); 0");
      await until("document.querySelectorAll('.hwPop li').length > 0", "설비 추가 창");
      await evaluate("document.querySelector('.hwPop li').click(); 0");
      await until(`stdDraft.targets.length === ${n0} + 1 && document.querySelectorAll('#stdTargets li .nm').length === ${n0} + 1`, "설비 추가");
      // 미리 보기 확대·이동
      const w0 = await evaluate("(async () => { const s = stdSeq; await new Promise((ok) => { const t = setInterval(() => { if (!document.getElementById('stdPrev').complete) return; clearInterval(t); ok(); }, 50); }); return document.getElementById('stdPrev').offsetWidth; })()");
      const pb = await center("#stdPrevBox");
      await send("Input.dispatchMouseEvent", { type: "mouseWheel", x: pb[0], y: pb[1], deltaX: 0, deltaY: -600 });
      await until(`document.getElementById('stdPrev').offsetWidth > ${w0}`, "휠 확대");
      await evaluate("{ const b = document.getElementById('stdPrevBox'); b.scrollLeft = (b.scrollWidth - b.clientWidth) / 2; b.scrollTop = (b.scrollHeight - b.clientHeight) / 2; } 0");
      const s0 = await evaluate("[document.getElementById('stdPrevBox').scrollLeft, document.getElementById('stdPrevBox').scrollTop]");
      await dragMouse(pb, [pb[0] - 40, pb[1] - 30]);
      const s1 = await evaluate("[document.getElementById('stdPrevBox').scrollLeft, document.getElementById('stdPrevBox').scrollTop]");
      if (!(s1[0] > s0[0] + 20 || s1[1] > s0[1] + 15)) throw new Error("끌어 이동: " + JSON.stringify([s0, s1]));
      // 저장하면 collection.json 의 std 에 적힌다
      await evaluate("document.getElementById('stdSave').click(); 0");
      await until("S.collection.std && S.collection.std.chain[0].name === 'NAVER CLOUD PLATFORM' && S.collection.std.chain[0].style !== 'pic'", "표준연계 저장");
      if (!(await evaluate("document.getElementById('stdSave').disabled"))) throw new Error("저장 뒤 저장 단추");
      // 자동 구성: 체크 목록에서 고른 설비로 다시 구성한다(2026-12-02 사용자 결정 가안). 미리 보기에만 반영되고 '저장'해야 저장된다
      await evaluate("document.getElementById('stdAuto').click(); 0");
      await until("document.querySelectorAll('.hwPop li input[type=checkbox]').length > 0", "자동 구성 체크 목록");
      await evaluate("(() => { [...document.querySelectorAll('.hwPop li input')].forEach((x, i) => { x.checked = i === 0; }); document.querySelector('.hwPop [data-k=\"ok\"]').click(); return 0; })()");
      await until("stdDraft.targets.length === 1 && stdDraft.chain[0].name !== 'NAVER CLOUD PLATFORM' && document.getElementById('stdState').textContent.includes('자동')", "고른 설비로 다시 구성");
      if (await evaluate("!S.collection.std || S.collection.std.chain[0].name !== 'NAVER CLOUD PLATFORM'")) throw new Error("자동 구성: 저장 전에 바뀌었습니다");
      await evaluate("document.getElementById('stdSave').click(); 0");
      await until("S.collection.std && S.collection.std.targets.length === 1", "고른 설비 저장");
      await evaluate("postJson('/api/std', { std: null }).then(() => load(false)); 0");   // 다음 점검을 위해 자동으로 되돌린다
      await until("!S.collection.std", "자동으로 되돌리기");
    } finally {
      await evaluate("document.getElementById('upDlg').open && document.getElementById('upDlg').close(); if (typeof hwClosePop === 'function') hwClosePop(); stdSaved = ''; document.getElementById('stdDlg').close(); 0");
    }
    await until("!document.getElementById('stdDlg').open", "창 닫기");
    if (prevBoard !== "hw") await evaluate(`setBoard(${JSON.stringify(prevBoard)}); 0`);
  });
  // 확인 필요 항목을 누르면 고칠 곳으로 간다(2026-11-27 사용자 요청): 문구에서 대상을 읽고(배치 수, 단가 0원, 빠진 것·수집 구성의 그룹 N, 도면),
  // 배치 수가 모자라면 그 설비를 놓을 준비를, 단가는 설비 정보 창을, 빠진 것은 수정 창의 그 그룹 입력 칸을 연다
  await check("check_goto", async () => {
    const r = await evaluate(`(() => { const e = S.equipment.find((x) => x.in_legend), n = e.name;
      const t = (m) => JSON.stringify(checkTarget(m));
      return { id: e.id, a: t(n + "(신규): 설비 표는 9대인데 설치 위치도에는 0대입니다"), b: t("기준정보: '" + n + "' 단가가 0원입니다(신규 1대). …"),
        c: t("데이터 수집 구성: 그룹 1: 집계 장치 'x'이(가) 기준정보에 없습니다. …"), g1: S.collection.groups.length ? S.collection.groups[0].id : null,
        d: t("도면이 없습니다. 왼쪽 '도면'에서 도면을 추가하십시오."),
        e: t("아무 문구"), f: t("빠진 것: 집계 선 표기가 없습니다") }; })()`);
    if (r.a !== JSON.stringify({ go: "place", eq: r.id, kind: "new" }) || r.b !== JSON.stringify({ go: "equipment", eq: r.id })
      || r.c !== JSON.stringify({ go: "collection", gid: r.g1 }) || r.d !== JSON.stringify({ go: "drawAdd" }) || r.e !== "null"
      || r.f !== JSON.stringify({ go: "collection", gid: null })) throw new Error("대상 읽기: " + JSON.stringify(r));
    // 목록 항목을 누르면 간다: 모자란 배치는 놓을 준비, 단가 0원은 설비 정보 창
    const e0 = await evaluate("S.equipment.find((x) => x.in_legend && remaining(x.id, 'new') + 1 > 0).id");
    await evaluate(`showChecks([S.equipment.find((x) => x.id === "${e0}").name + "(신규): 설비 표는 99대인데 설치 위치도에는 0대입니다", "기준정보: '" + S.equipment.find((x) => x.id === "${e0}").name + "' 단가가 0원입니다"]); 0`);
    if ((await evaluate("document.querySelectorAll('#checks li.go').length")) !== 2) throw new Error("누를 수 있는 항목 수");
    await evaluate(`(() => { S.equipment.find((x) => x.id === "${e0}").qty_new += 99; document.querySelector('#checks li.go').click(); return 0; })()`);
    const placing0 = await evaluate("JSON.stringify(placing)");
    await evaluate(`setPlacing(null); S.equipment.find((x) => x.id === "${e0}").qty_new -= 99; 0`);
    if (placing0 !== JSON.stringify({ eq: e0, kind: "new" })) throw new Error("놓을 준비: " + placing0);
    await evaluate("document.querySelectorAll('#checks li.go')[1].click(); 0");
    await until(`document.getElementById('eqDlg').open`, "설비 정보 창");
    await evaluate("document.getElementById('eqClose').click(); showChecks(S.checks); 0");
  });
  await check("progress_bar", async () => {
    const r = await evaluate(`(() => { const a = document.getElementById("syncStep");
      showProgress(a, { state: "running", pct: 42 });
      const bar = a.nextElementSibling, on = [bar.classList.contains("prog"), bar.hidden, bar.querySelector("b").textContent, bar.querySelector("i").style.width];
      showProgress(a, { state: "done", pct: 100 });
      return on.concat(bar.hidden, document.querySelectorAll("#syncStep + .prog").length); })()`);
    if (JSON.stringify(r) !== JSON.stringify([true, false, "42%", "42%", true, 1])) throw new Error("진행률 막대: " + JSON.stringify(r));
  });
  await check("straight_leader_rebends", async () => {
    const r = await evaluate(`(() => {
      const run = (it, f, dx, dy) => { f(it, dx, dy); return JSON.stringify(it.bends === undefined ? "auto" : it.bends); };
      return [
        run({ x: 100, y: 200, cx: 100, cy: 100, bends: [] }, moveCard, 40, 0),
        run({ x: 200, y: 100, cx: 100, cy: 100, bends: [] }, moveCard, 0, 30),
        run({ x: 100, y: 200, cx: 100, cy: 100, bends: [[100, 150]] }, moveAnchor, 50, 0),
        run({ x: 100, y: 200, cx: 100, cy: 100, bends: [] }, moveCard, 0, -20),
        run({ x: 100, y: 200, cx: 100, cy: 100 }, moveCard, 40, 0),
        run({ x: 100, y: 200, cx: 140, cy: 100, bends: [[140, 150], [100, 150]] }, moveCard, 10, 0)];
    })()`);
    const want = ["[[140,150],[100,150]]", "[[150,130],[150,100]]", "[[100,150],[150,150]]", "[]", '"auto"', "[[150,150],[100,150]]"];
    if (JSON.stringify(r) !== JSON.stringify(want)) throw new Error("꺾이는 점: " + JSON.stringify(r));
  });
  // 비스듬한 지시선(꺾이는 점이 비었는데 카드와 지점이 한 줄 위에 있지 않은 선, 이전 자동 배치가 남겼다)의 카드·지점·토막을 옮기면
  // 직각으로 다시 꺾는다(2026-11-27 사용자 요청: 비스듬한 채로 따라왔다). 카드가 도면 위 밖이면 세로로, 왼쪽 밖이면 가로로 나간다
  await check("slanted_leader_reroutes", async () => {
    const r = await evaluate(`(() => {
      const run = (it, f, dx, dy) => { f(it, dx, dy); return [JSON.stringify(it.bends), orthoRoute(it)]; };
      const seg = (it, dx, dy) => moveSegment(it, 0, dx, dy);
      return [
        run({ x: 100, y: 200, cx: 160, cy: 100, bends: [] }, moveCard, 10, 0),
        run({ x: 100, y: 200, cx: 400, cy: -60, bends: [] }, moveCard, 0, -10),
        run({ x: 100, y: 200, cx: -60, cy: 400, bends: [] }, moveCard, -10, 0),
        run({ x: 100, y: 200, cx: 100, cy: 100, bends: [[130, 150]] }, moveAnchor, 0, 10),
        run({ x: 100, y: 200, cx: 160, cy: 100, bends: [] }, seg, 5, 0)];
    })()`);
    const want = [["[[170,150],[100,150]]", true], ["[[400,65],[100,65]]", true], ["[[15,400],[15,200]]", true], ["[]", true],
      ["[[160,150],[100,150]]", true]];
    if (JSON.stringify(r) !== JSON.stringify(want)) throw new Error("비스듬한 지시선: " + JSON.stringify(r));
  });
  // 끌어서 순서 바꾸기는 손잡이(⋮⋮)를 눌렀을 때만 된다(2026-11-26 사용자 요청: 설치 위치·범례 창은 줄 어디를 눌러도 끌렸다).
  // 설비 표도 손잡이를 끌어 순서(범례 번호)를 바꾼다. 끝에 원래 순서로 되돌린다
  await check("drag_reorder_by_grip", async () => {
    const ids = await evaluate(`[...document.querySelectorAll("#eqList .eq")].filter((r) => r.querySelector(".nob .grip")).slice(0, 2).map((r) => r.dataset.eq)`);
    if (ids.length < 2) throw new Error("번호가 있는 설비가 둘 미만입니다");
    const [a, b] = ids, num = (id) => evaluate(`S.equipment.find((e) => e.id === ${JSON.stringify(id)}).number`);
    const na = await num(a), nb = await num(b);
    // 실제 마우스로 끈다(2026-12-02 사용자 점검: 앱에 내장된 브라우저에서는 HTML5 끌어 놓기가 일어나지 않아 포인터 이벤트로 바꿨다. 전에는 점검이
    // DragEvent 를 직접 보내 통과했다). 줄의 이름을 끌면 순서가 바뀌지 않고, 손잡이를 끌어 b 줄의 아래쪽 절반에 놓으면 a 가 b 뒤로 간다
    const gripDrag = (from, to) => evaluate(`(() => { const f = document.querySelector(${JSON.stringify(from)}), t = document.querySelector(${JSON.stringify(to)});
      f.scrollIntoView({ block: "center" }); const a = f.getBoundingClientRect(), b = t.getBoundingClientRect();
      return [[a.left + a.width / 2, a.top + a.height / 2], [b.left + b.width / 2, b.bottom - 3]]; })()`).then(([s, e]) => dragMouse(s, e));
    const rowSel = (id) => `#eqList .eq[data-eq="${id}"]`;
    await gripDrag(rowSel(a) + " .nm", rowSel(b));
    await sleep(300);
    if ((await num(a)) !== na) throw new Error("손잡이가 아닌 곳을 끌었는데 순서가 바뀌었습니다");
    await evaluate("document.getElementById('eqDlg').open && document.getElementById('eqClose').click(); 0");
    await gripDrag(rowSel(a) + " .nob .grip", rowSel(b));
    await until(`S.equipment.find((e) => e.id === ${JSON.stringify(a)}).number === ${nb} && S.equipment.find((e) => e.id === ${JSON.stringify(b)}).number === ${na}`, "설비 표 순서 바꾸기");
    await evaluate(`setNumber(S.equipment.find((e) => e.id === ${JSON.stringify(a)}), ${na}).then(() => 0)`);
    await until(`S.equipment.find((e) => e.id === ${JSON.stringify(a)}).number === ${na}`, "순서 되돌리기");
    // 설치 위치 창과 범례 창의 줄도 손잡이로 끈다: 첫 줄 손잡이를 둘째 줄 아래쪽 절반에 놓으면 두 줄이 바뀐다(닫으면 저장하지 않는다)
    for (const [btn, list, close] of [["eqFullLoc", "locList", "locClose"], ["lgBtn", "lgList", "lgClose"]]) {
      await evaluate(`document.getElementById("${btn}").click(); 0`);
      await until(`document.querySelectorAll("#${list} li").length > 1`, list + " 창");
      const names = `[...document.querySelectorAll("#${list} li")].slice(0, 2).map((li) => li.dataset.id || li.querySelector("input").value)`;
      const n0 = await evaluate(names);
      await gripDrag(`#${list} li:nth-child(1) .grip`, `#${list} li:nth-child(2)`);
      await until(`JSON.stringify(${names}) === ${JSON.stringify(JSON.stringify([n0[1], n0[0]]))}`, list + " 손잡이로 순서 바꾸기");
      await evaluate(`document.getElementById("${close}").click(); 0`);
    }
  });
  // 설비 표의 수량 칸(2026-11-25 사용성 점검에서 찾은 문제): 표를 다시 그리는 사이에 치던 숫자를 잃지 않는다(앞 칸의 저장이 끝나기 전에
  // 다음 칸에 친 두 자리 수의 첫 숫자가 사라졌다). 위아래 화살표와 Enter 는 값을 바꾸지 않고 아래·위 설비의 같은 칸으로 간다.
  // 초점이 있는 칸 위에서 휠을 굴려도 값이 바뀌지 않는다(바뀐 값이 저장되기까지 했다). 끝에 원래 수량으로 되돌린다
  await check("equipment_table_typing_keys_wheel", async () => {
    const eq = "data_collector", col = await evaluate("S.columns[0]");
    const sel = `#eqFull .eq[data-eq="${eq}"] input.q[data-col=${JSON.stringify(col)}][data-kind="existing"]`;
    const saved = `(S.equipment.find((e) => e.id === "${eq}").by_process.existing[${JSON.stringify(col)}] || 0)`;
    const before = await evaluate(saved), T0 = await evaluate(`S.equipment.find((e) => e.id === "${eq}").qty_existing`);   // 위치 칸을 늘리면 합계도 늘 수 있다(끝에 되돌린다)
    const focus = () => evaluate(`(() => { const i = document.querySelector(${JSON.stringify(sel)}); i.focus(); i.select(); return 0; })()`);
    const value = () => evaluate(`document.querySelector(${JSON.stringify(sel)}).value`);
    const rowOf = () => evaluate(`document.activeElement.closest(".eq") ? document.activeElement.closest(".eq").dataset.eq : ""`);
    // 수량 칸은 "자세히" 창의 표에서 친다(2026-11-26: 오른쪽 표는 No.·설비·놓기만 보인다)
    await evaluate("openEqFull(); 0");
    await until("document.getElementById('eqFullDlg').open && !!document.querySelector(" + JSON.stringify(sel) + ")", "자세히 창");
    // 같은 열의 칸(쓸 수 있는 것)에서 이 설비의 위·아래 설비
    const rows = await evaluate(`[...document.querySelectorAll('#eqFull input.q[data-col=${JSON.stringify(col)}][data-kind="existing"]:not(:disabled)')].map((i) => i.closest(".eq").dataset.eq)`);
    const at = rows.indexOf(eq), down = at + 1 < rows.length;       // 맨 아래 설비이면 위로 먼저 간다
    const other = rows[at + (down ? 1 : -1)];
    if (at < 0 || !other) throw new Error("수량 칸이 있는 설비: " + JSON.stringify(rows));
    const [K1, K2] = down ? [["ArrowDown", 40], ["ArrowUp", 38]] : [["ArrowUp", 38], ["ArrowDown", 40]];
    try {
      // 1) 첫 숫자를 친 뒤 표가 다시 그려져도 이어 친 숫자와 합쳐 저장된다
      await focus();
      await send("Input.insertText", { text: "1" });
      await evaluate("drawList(); 0");
      if ((await value()) !== "1" || (await rowOf()) !== eq) throw new Error("다시 그린 뒤 치던 값: " + JSON.stringify([await value(), await rowOf()]));
      await send("Input.insertText", { text: "2" });
      await evaluate("document.activeElement.blur(); 0");
      await until(saved + " === 12", "이어 친 수량 저장", 20000);      // 저장과 다시 읽기를 기다린다(부하에서 8초를 넘은 적이 있다)
      // 다시 그린 뒤 더 치지 않고 칸을 떠나도 저장된다
      await focus();
      await send("Input.insertText", { text: "7" });
      await evaluate("drawList(); 0");
      await evaluate("document.activeElement.blur(); 0");
      await until(saved + " === 7", "다시 그린 뒤 칸을 떠날 때 저장", 20000);
      await until(`document.querySelector(${JSON.stringify(sel)}).value === "7"`, "저장 뒤 표", 20000);
      // 2) 위아래 화살표와 Enter: 값은 그대로 두고 아래·위 설비의 같은 칸으로 간다
      await focus();
      await key(K1[0], K1[0], K1[1]);
      if ((await rowOf()) !== other || (await value()) !== "7") throw new Error(K1[0] + ": " + JSON.stringify([await rowOf(), await value()]));
      await key(K2[0], K2[0], K2[1]);
      if ((await rowOf()) !== eq || (await value()) !== "7") throw new Error(K2[0] + ": " + JSON.stringify([await rowOf(), await value()]));
      await key("Enter", "Enter", 13, down ? 0 : SHIFT);
      if ((await rowOf()) !== other) throw new Error("Enter: " + await rowOf());
      await key("Enter", "Enter", 13, down ? SHIFT : 0);
      if ((await rowOf()) !== eq || (await evaluate(saved)) !== 7) throw new Error("Enter 로 돌아오기: " + JSON.stringify([await rowOf(), await evaluate(saved)]));
      // 3) 초점이 있는 칸 위에서 휠을 굴려도 값이 바뀌지 않는다
      const [x, y] = await center(sel);
      await send("Input.dispatchMouseEvent", { type: "mouseWheel", x, y, deltaX: 0, deltaY: -120 });
      await sleep(150);
      await send("Input.dispatchMouseEvent", { type: "mouseWheel", x, y, deltaX: 0, deltaY: 120 });
      await sleep(150);
      if ((await value()) !== "7") throw new Error("휠을 굴린 뒤의 값: " + await value());
      await evaluate("document.activeElement.blur(); 0");
      await sleep(200);
      if ((await evaluate(saved)) !== 7) throw new Error("휠을 굴린 뒤 저장된 값: " + await evaluate(saved));
      // 4) 좌우 화살표는 같은 줄의 옆 칸으로 가고, 칸에 들어오면 값 전체가 골라져 숫자를 치면 바뀐다(2026-11-27 시연 회의)
      await focus();
      await key("ArrowRight", "ArrowRight", 39);
      const side = await evaluate("[document.activeElement.closest('.eq') && document.activeElement.closest('.eq').dataset.eq, document.activeElement.dataset.col + '/' + document.activeElement.dataset.kind]");
      if (side[0] !== eq || side[1] === col + "/existing") throw new Error("ArrowRight: " + JSON.stringify(side));
      await key("ArrowLeft", "ArrowLeft", 37);
      if ((await evaluate("document.activeElement.dataset.col + '/' + document.activeElement.dataset.kind")) !== col + "/existing") throw new Error("ArrowLeft 로 돌아오기");
      await send("Input.insertText", { text: "8" });
      if ((await value()) !== "8") throw new Error("칸에 들어와 친 숫자가 값을 바꾸지 않았습니다: " + await value());
      await evaluate("document.activeElement.blur(); 0");
      await until(saved + " === 8", "바꾼 값 저장", 20000);
      // 5) 칸을 고른 직후 표가 다시 그려져도 값 전체를 고른 채로 둔다: 치면 값이 바뀐다(전에는 "8"에 9 를 쳐서 "89", 2026-11-30)
      await focus();
      await evaluate("drawList(); 0");
      await send("Input.insertText", { text: "9" });
      if ((await value()) !== "9") throw new Error("다시 그린 뒤 친 숫자가 값을 바꾸지 않았습니다: " + await value());
      await evaluate("document.activeElement.blur(); 0");
      await until(saved + " === 9", "다시 그린 뒤 바꾼 값 저장", 20000);
    } finally {                                                        // 실패해도 뒤의 점검이 쓰는 상태(수량, 표 너비)를 되돌린다
      await evaluate(`(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
        const i = document.querySelector(${JSON.stringify(sel)}); i.value = ${JSON.stringify(before ? String(before) : "")};
        i.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
      await until(saved + " === " + before, "수량 되돌리기").catch(() => {});
      await evaluate(`(() => { const i = document.querySelector('#eqFull .eq[data-eq="${eq}"] input.q[data-col="*total"][data-kind="existing"]');
        i.value = "${T0}"; i.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
      await until(`S.equipment.find((e) => e.id === "${eq}").qty_existing === ${T0}`, "합계 되돌리기").catch(() => {});
      await evaluate("document.getElementById('eqFullDlg').close(); 0");
    }
    if ((await evaluate(saved)) !== before) throw new Error("수량을 되돌리지 못했습니다");
  });
  // 설치 위치 창의 도면 읽기(2026-11-30 사용자 요청): 읽어 둔 장소(미리 넣은 rooms.json, 실제 Claude 는 부르지 않는다)를 행마다 고르고,
  // 고르면 이름 칸에 들어간다. 2026-12-02 사용자 요청: 마우스로만 고르는 선택 상자 대신 이름 칸에 글을 치면 맞는 장소만 남는 목록(가나다순).
  // 목록에 없는 이름은 그대로 쓴다(대체 이름). 저장하지 않고 닫는다
  await check("location_names_from_drawing", async () => {
    await evaluate("openLocDlg(); 0");
    await until("document.getElementById('locDlg').open && document.getElementById('locList').classList.contains('rooms')", "읽은 장소 목록");
    if ((await evaluate("document.getElementById('locRead').textContent")) !== "다시 읽기") throw new Error("도면 읽기 단추");
    if (await evaluate("!!document.querySelector('#locList select')")) throw new Error("선택 상자가 남아 있습니다");
    // 다른 줄이 쓴 장소는 목록에서 빠진다(2026-12-04 사용자 요청: 같은 위치를 두 번 넣지 않게). 시험 도면의 장소는 지금 위치 이름과 같으므로,
    // 모든 장소를 보려고 원래 줄의 이름을 잠시 바꿔 둔다(저장하지 않고 닫는다)
    await evaluate(`(() => { for (const i of document.querySelectorAll('#locList li input')) if (locHit(i.value)) i.value += " 이전"; locNotes(); return 0; })()`);
    const drop = () => evaluate("(() => { const u = document.getElementById('locDrop'); return u.hidden ? null : [...u.children].map((o) => o.textContent); })()");
    // 위치 추가: 새 이름 칸에 포커스가 가고 읽은 장소가 모두 가나다순으로 펼쳐진다
    await evaluate("document.getElementById('locAdd').click(); 0");
    const lastInp = "[...document.querySelectorAll('#locList li input')].pop()";
    if (!(await evaluate(`document.activeElement === ${lastInp}`))) throw new Error("새 행의 이름 칸에 포커스가 없습니다");
    const names = await drop();
    if (!names || !names.length) throw new Error("읽은 장소 목록이 펼쳐지지 않았습니다");
    const sorted = [...names].sort((a, b) => a.localeCompare(b, "ko"));
    if (JSON.stringify(names) !== JSON.stringify(sorted)) throw new Error("가나다순이 아닙니다: " + JSON.stringify(names));
    // 실제 키보드로 글을 치면 그 글을 품는 장소만 남는다(띄어쓰기 무시)
    const pickName = names.find((n) => n.replace(/\s+/g, "").length >= 2) || names[0];
    const part = pickName.replace(/\s+/g, "").slice(-2);
    await send("Input.insertText", { text: part });
    let left = await drop();
    const want = names.filter((n) => n.replace(/\s+/g, "").includes(part));
    if (JSON.stringify(left) !== JSON.stringify(want)) throw new Error("거른 목록: " + JSON.stringify([part, left, want]));
    // 아래 화살표·Enter 로 고르면 이름 칸에 들어가고 목록이 닫힌다
    await key("ArrowDown", "ArrowDown", 40);
    await key("Enter", "Enter", 13);
    const cur = () => evaluate(`(() => { const li = [...document.querySelectorAll('#locList li')].pop(); return [li.querySelector('input').value, li.classList.contains('picked')]; })()`);
    if (JSON.stringify(await cur()) !== JSON.stringify([want[0], true]) || (await drop())) throw new Error("화살표·Enter 로 고르기: " + JSON.stringify([want[0], await cur(), await drop()]));
    // 글을 칠 때는 장소 이름과 똑같아도 거른다. 이미 읽은 장소가 들어 있으면 화살표·누르기로 다시 펼칠 때 모두 보이고, 마우스로 다른 장소를 고를 수 있다
    await key("ArrowDown", "ArrowDown", 40);
    if (JSON.stringify(await drop()) !== JSON.stringify(names)) throw new Error("고른 뒤 다시 펼친 목록: " + JSON.stringify(await drop()));
    const other = names.find((n) => n !== want[0]);
    if (other) {
      await evaluate(`(() => { const o = [...document.querySelectorAll('#locDrop li')].find((x) => x.textContent === ${JSON.stringify(other)});
        o.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true })); o.click(); return 0; })()`);
      if ((await cur())[0] !== other || (await drop())) throw new Error("마우스로 고르기: " + JSON.stringify(await cur()));
    }
    // 같은 위치는 두 번 넣지 못한다(2026-12-04 사용자 요청): 줄을 더하면 다른 줄이 쓴 장소는 목록에 없고, 띄어쓰기만 다른 같은 이름을 적으면
    // 두 줄 모두 표시되며 저장하지 않는다. 한 줄을 지우면 표시가 사라진다
    const used = (await cur())[0];
    await evaluate("document.getElementById('locAdd').click(); 0");
    // 새 줄까지 창 안이 밀려도 펼친 목록은 닫히지 않고 이름 칸 바로 아래를 따라간다(2026-12-04 사용자 요청: 위치 추가 뒤 목록이 닫혔다).
    // 밀리는 칸을 조금 더 밀어 보아도 그대로다
    const under = `(() => { const u = document.getElementById('locDrop'), r = ${lastInp}.getBoundingClientRect(), d = u.getBoundingClientRect();
      return !u.hidden && Math.abs(d.left - r.left) < 2 && (Math.abs(d.top - r.bottom - 2) < 2 || Math.abs(d.bottom - r.top + 2) < 2); })()`;
    await sleep(150);
    if (!(await evaluate(under))) throw new Error("위치 추가 뒤 펼친 목록이 닫히거나 이름 칸에서 떨어졌습니다");
    const scrolled = await evaluate(`(() => { for (let e = ${lastInp}.parentElement; e; e = e.parentElement)
      if (e.scrollHeight > e.clientHeight + 4 && e.scrollTop > 4) { e.scrollTop -= 4; return true; } return false; })()`);
    await sleep(150);
    if (scrolled && !(await evaluate(under))) throw new Error("창 안을 밀자 펼친 목록이 닫히거나 이름 칸에서 떨어졌습니다");
    const d2 = await drop();
    if (!d2 || d2.includes(used) || d2.length !== names.length - 1) throw new Error("다른 줄이 쓴 장소: " + JSON.stringify([used, d2]));
    await evaluate("locDropHide(); 0");                  // Esc 는 목록이 이미 닫혔으면 창을 닫으므로 쓰지 않는다
    const dupSt = await evaluate(`(() => { const i = ${lastInp}; i.value = " " + ${JSON.stringify(used.replace(/\s+/g, ""))} + " ";
      i.dispatchEvent(new Event("input", { bubbles: true })); const marked = document.querySelectorAll('#locList li.dup').length;
      document.getElementById('locSave').click();
      return [marked, document.getElementById('locMsg').textContent, document.getElementById('locDlg').open, document.activeElement === i]; })()`);
    if (dupSt[0] !== 2 || !dupSt[1].includes("같은 위치가 두 번") || !dupSt[2] || !dupSt[3]) throw new Error("같은 위치 겹침: " + JSON.stringify(dupSt));
    const dupAfter = await evaluate(`(() => { [...document.querySelectorAll('#locList li')].pop().querySelector("button.danger").click();
      ${lastInp}.focus(); return document.querySelectorAll('#locList li.dup').length; })()`);
    if (dupAfter) throw new Error("줄을 지운 뒤에도 겹침 표시: " + dupAfter);
    await evaluate("document.getElementById('locMsg').textContent = ''; 0");
    // Esc 는 펼친 목록만 닫고 창은 그대로 둔다
    await key("ArrowDown", "ArrowDown", 40);
    if (!(await drop())) throw new Error("화살표로 목록이 펼쳐지지 않았습니다");
    await key("Escape", "Escape", 27);
    await sleep(150);
    if ((await drop()) || !(await evaluate("document.getElementById('locDlg').open"))) throw new Error("Esc 는 목록만 닫아야 합니다");
    // 목록에 없는 이름은 그대로 쓴다(대체 이름): 목록은 닫히고 행은 읽은 장소와 맞지 않는다
    await evaluate(`(() => { const i = ${lastInp}; i.select(); return 0; })()`);
    await send("Input.insertText", { text: "직접 적은 곳" });
    if ((await drop()) || (await evaluate(`${lastInp}.value`)) !== "직접 적은 곳") throw new Error("목록에 없는 이름: " + JSON.stringify(await drop()));
    await evaluate(`${lastInp}.blur(); 0`);
    if ((await cur())[1]) throw new Error("직접 적은 이름이 읽은 장소로 맞춰졌습니다");
    // 띄어쓰기만 다르면 읽은 장소와 자동으로 맞추고 이름 칸의 글은 그대로 둔다. 비슷하면 행 오른쪽에 '도면: <장소>'를 보이고 누르면 바꾼다(2026-12-02 사용자 요청)
    // 행 오른쪽에 그 위치에 나눈 수량을 보인다
    const qn = await evaluate(`(() => { const li = [...document.querySelectorAll('#locList li')].find((x) => x.dataset.old && qtyAt(x.dataset.old) > 0);
      return li ? [qtyAt(li.dataset.old), li.querySelector('.locInfo').textContent] : null; })()`);
    if (qn && !qn[1].includes(qn[0] + "대")) throw new Error("위치별 수량 표시: " + JSON.stringify(qn));
    // 다른 행이 맞춘 장소는 권하지 않으므로, 읽은 장소와 맞은 다른 행은 빼 둔다(저장하지 않고 닫는다)
    await evaluate(`(() => { const rows = [...document.querySelectorAll('#locList li')]; rows.pop();
      for (const li of rows) if (locHit(li.querySelector('input').value)) li.remove(); locNotes(); return 0; })()`);
    const free = names.filter((n) => n.replace(/\s+/g, "").length >= 2);
    if (!free.length) throw new Error("시험할 읽은 장소가 없습니다: " + JSON.stringify(names));
    const k0 = free[0].replace(/\s+/g, ""), spaced = k0[0] + " " + k0.slice(1);
    const setLast = (v) => evaluate(`(() => { const i = [...document.querySelectorAll('#locList li input')].pop(); i.value = ${JSON.stringify(v)}; i.dispatchEvent(new Event("change")); return 0; })()`);
    const lastRow = () => evaluate(`(() => { const li = [...document.querySelectorAll('#locList li')].pop(); return [locHit(li.querySelector('input').value), li.classList.contains('picked'), li.querySelector('input').value, li.querySelector('.locInfo').textContent]; })()`);
    await setLast(spaced);
    let row = await lastRow();
    if (row[0] !== free[0] || !row[1] || row[2] !== spaced) throw new Error("띄어쓰기 무시 자동 맞춤: " + JSON.stringify(row));
    await setLast(k0 + "구역");                 // 읽은 장소를 품는 이름
    row = await lastRow();
    if (row[0] !== "" || row[1] || !row[3].startsWith("도면: ")) throw new Error("비슷한 장소 알림: " + JSON.stringify(row));
    const sim = row[3].slice(4);
    await evaluate("[...document.querySelectorAll('#locList li')].pop().querySelector('.locSim').click(); 0");
    row = await lastRow();
    if (row[0] !== sim || !row[1] || row[2] !== sim) throw new Error("비슷한 장소로 바꾸기: " + JSON.stringify([sim, row]));
    await setLast("도면에 전혀 없는 곳");
    if (!(await lastRow())[3].includes("도면에 없음")) throw new Error("도면에 없음 알림: " + JSON.stringify(await lastRow()));
    await evaluate("document.getElementById('locClose').click(); 0");
    if (await evaluate("S.columns.includes('직접 적은 곳') || S.columns.includes('도면에 전혀 없는 곳')")) throw new Error("닫았는데 저장되었습니다");
  });
  // 창 크기 조정(2026-12-02 사용자 요청): 오른쪽 아래 모서리를 끌면 왼쪽 위는 그대로이고 모서리가 마우스를 따라간다. 바꾼 크기는 이 브라우저에
  // 창마다 기억해 다시 열 때 쓰고, 머리글을 두 번 누르면 원래 크기로 돌아가며 기억도 지운다
  // 팝업 옮기기(2026-12-02 사용자 요청: 메모 형태 같은 팝업이 미리 보기를 가린다): 제목 줄을 실제 마우스로 끌면 팝업이 끈 만큼 따라가고 닫히지 않는다.
  // 같은 제목의 팝업은 다음에 열 때 옮긴 자리에 뜬다
  await check("popup_drag_by_header", async () => {
    const open = () => evaluate("hwPop({ left: 300, right: 340, top: 200, bottom: 220, width: 40, height: 20 }, (box) => { box.innerHTML = '<h4>팝업 시험</h4><p>내용</p>'; }); 0");
    const at = () => evaluate("(() => { const p = document.querySelector('.hwPop'); if (!p) return null; const r = p.getBoundingClientRect(); return [r.left, r.top]; })()");
    try {
      await open();
      await until("!!document.querySelector('.hwPop > h4.popHead')", "팝업 머리");
      const r0 = await at();
      const h = await center(".hwPop > h4");
      await dragMouse(h, [h[0] + 120, h[1] + 70]);
      const r1 = await at();
      if (!r1 || Math.abs(r1[0] - r0[0] - 120) > 3 || Math.abs(r1[1] - r0[1] - 70) > 3) throw new Error("머리 끌기: " + JSON.stringify([r0, r1]));
      await evaluate("hwClosePop(); 0");
      await open();
      const r2 = await at();
      if (Math.abs(r2[0] - r1[0]) > 2 || Math.abs(r2[1] - r1[1]) > 2) throw new Error("다시 열 때 옮긴 자리: " + JSON.stringify([r1, r2]));
    } finally {
      await evaluate("hwClosePop(); delete hwPopAt['팝업 시험']; 0");
    }
  });
  await check("dialog_resize_remember", async () => {
    const rect = () => evaluate("(() => { const r = document.getElementById('locDlg').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()");
    await evaluate("localStorage.removeItem('bpa.dlgSize'); openLocDlg(); 0");
    await until("document.getElementById('locDlg').open", "설치 위치 창");
    const r0 = await rect();
    // 2026-12-02 사용자 요청: 보통 창처럼 네 변·네 모서리 어디서나 커서가 방향 화살표로 바뀌고 끌 수 있다(오른쪽 아래만이 아니다)
    const cursorAt = async (x, y) => { await mouse("mouseMoved", x, y, { button: "none", buttons: 0 }); await sleep(30);
      return evaluate(`getComputedStyle(document.elementFromPoint(${x}, ${y})).cursor`); };
    const mid = [r0[0] + r0[2] / 2, r0[1] + r0[3] / 2];
    for (const [x, y, want] of [[r0[0] + 2, mid[1], "ew-resize"], [r0[0] + r0[2] - 2, mid[1], "ew-resize"], [mid[0], r0[1] + 2, "ns-resize"],
      [mid[0], r0[1] + r0[3] - 2, "ns-resize"], [r0[0] + 2, r0[1] + 2, "nwse-resize"], [r0[0] + r0[2] - 2, r0[1] + 2, "nesw-resize"], [r0[0] + r0[2] - 2, r0[1] + r0[3] - 2, "nwse-resize"]]) {
      const c = await cursorAt(x, y);
      if (c !== want) throw new Error("가장자리 커서: " + JSON.stringify([x - r0[0], y - r0[1], c, want]));
    }
    if ((await cursorAt(mid[0], r0[1] + 40)) === "ns-resize") throw new Error("가장자리가 아닌 곳의 커서가 바뀌었습니다");
    // 왼쪽 변: 오른쪽 변은 그대로이고 왼쪽 변이 마우스를 따라간다. 위 변도 같다
    await dragMouse([r0[0] + 2, mid[1]], [r0[0] - 58, mid[1]]);
    let r = await rect();
    if (Math.abs(r[0] + r[2] - (r0[0] + r0[2])) > 2 || Math.abs(r[2] - r0[2] - 60) > 4 || Math.abs(r[3] - r0[3]) > 2) throw new Error("왼쪽 변 끌기: " + JSON.stringify([r0, r]));
    const ra = r;
    await dragMouse([mid[0], ra[1] + 2], [mid[0], ra[1] - 28]);
    r = await rect();
    if (Math.abs(r[1] + r[3] - (ra[1] + ra[3])) > 2 || Math.abs(r[3] - ra[3] - 30) > 4 || Math.abs(r[2] - ra[2]) > 2) throw new Error("위 변 끌기: " + JSON.stringify([ra, r]));
    if (!(await evaluate("document.getElementById('locDlg').open"))) throw new Error("가장자리를 끌었더니 창이 닫혔습니다");
    // 오른쪽 아래 모서리: 왼쪽 위는 그대로이고 모서리가 마우스를 따라간다
    const rb = r, x = rb[0] + rb[2] - 3, y = rb[1] + rb[3] - 3;
    await dragMouse([x, y], [x + 120, y + 60]);
    const r1 = await rect();
    if (Math.abs(r1[0] - rb[0]) > 2 || Math.abs(r1[1] - rb[1]) > 2 || Math.abs(r1[2] - rb[2] - 120) > 6 || Math.abs(r1[3] - rb[3] - 60) > 6)
      throw new Error("모서리 끌기: " + JSON.stringify([rb, r1]));
    const kept = await evaluate("JSON.parse(localStorage.getItem('bpa.dlgSize') || '{}').locDlg || null");
    if (!kept || Math.abs(kept.w - r1[2]) > 2 || Math.abs(kept.h - r1[3]) > 2) throw new Error("크기 기억: " + JSON.stringify([kept, r1]));
    await evaluate("document.getElementById('locClose').click(); openLocDlg(); 0");
    await until("document.getElementById('locDlg').open", "설치 위치 창 다시");
    const r2 = await rect();
    if (Math.abs(r2[2] - r1[2]) > 2 || Math.abs(r2[3] - r1[3]) > 2) throw new Error("다시 열 때 기억한 크기: " + JSON.stringify([r1, r2]));
    await evaluate("document.querySelector('#locDlg > h2').dispatchEvent(new MouseEvent('dblclick', { bubbles: true })); 0");
    const r3 = await rect();
    if (Math.abs(r3[2] - r0[2]) > 2 || Math.abs(r3[3] - r0[3]) > 2 || (await evaluate("'locDlg' in JSON.parse(localStorage.getItem('bpa.dlgSize') || '{}')")))
      throw new Error("두 번 눌러 원래 크기: " + JSON.stringify([r0, r3]));
    await evaluate("document.getElementById('locClose').click(); 0");
  });
  // 장소별 자동 배치(2026-11-25): 도면을 읽어 둔 결과(시험에서는 미리 넣은 rooms.json, 실제 Claude 는 부르지 않는다)로 설치 위치를 장소와
  // 맞추고, 자세히 창 도면의 "자동 배치"가 아직 놓지 않은 수량을 그 방(사각형) 안에 놓는다. 실행 취소 한 번으로 되돌린다.
  // 장소를 표로 고르던 '장소별 배치' 창은 같은 일이라 뺐다(2026-12-01 사용자 지시)
  await check("place_by_room_names", async () => {
    const before = await evaluate("JSON.stringify(S.layout.items)");
    await evaluate("S.layout.items = []; selected = null; changed(); 0");
    if (await evaluate("!!document.getElementById('roomDlg') || !!document.getElementById('roomBtn')")) throw new Error("'장소별 배치' 창이 남아 있습니다");
    await evaluate("openEqFull(); 0");
    await until("document.getElementById('eqFullDlg').open && document.getElementById('lpImg').naturalWidth > 0 && !document.getElementById('lpPlace').hidden", "자세히 창의 도면");
    const want = await evaluate("S.equipment.filter((e) => !e.nw && e.in_legend).reduce((n, e) => n + (e.by_process.new['침지'] || 0) + (e.by_process.existing['침지'] || 0), 0)");
    await evaluate("document.getElementById('lpPlace').click(); 0");
    await until(`S.layout.items.length === ${want}`, "자동 배치");
    const out = await evaluate("S.layout.items.filter((it) => !(it.x > 10 && it.x < 360 && it.y > 150 && it.y < 480)).length");
    if (out) throw new Error("방 밖에 놓인 표시 " + out + "개");
    // 놓은 것을 함께 선택해 두지 않는다(2026-12-01 사용자 요청: 자동 배치 직후 카드 하나를 끌면 모두 함께 옮겨졌다)
    if ((await evaluate("selItems().length")) !== 0) throw new Error("자동 배치 뒤에 설비가 선택되어 있습니다: " + await evaluate("selItems().length"));
    // 이미 다 놓였어도 "자동 배치"는 방 밖으로 옮긴 표시를 다시 방 안에 놓는다(2026-11-26 사용자 요청, 개수는 그대로)
    await evaluate("for (const it of S.layout.items) { it.x = 700; it.y = 60; } changed(); 0");
    await evaluate("document.getElementById('lpPlace').click(); 0");
    await until(`S.layout.items.length === ${want} && S.layout.items.every((it) => it.x > 10 && it.x < 360 && it.y > 150 && it.y < 480)`, "다시 배치");
    await evaluate("document.getElementById('eqFullClose').click(); 0");
    await evaluate("undo(); 0");
    if (!(await evaluate("S.layout.items.every((it) => it.x === 700 && it.y === 60)"))) throw new Error("다시 배치를 실행 취소 한 번으로 되돌리지 못했습니다");
    await evaluate("undo(); undo(); 0");
    if ((await evaluate("S.layout.items.length")) !== 0) throw new Error("실행 취소 한 번으로 되돌아가지 않았습니다");
    await evaluate("undo(); 0");
    await until(`JSON.stringify(S.layout.items) === ${JSON.stringify(before)}`, "원래 배치로");
    await until("!unsaved", "저장");
  });
  await check("drop_from_list", async () => {
    const n = await evaluate("S.layout.items.length");
    const at = await center("#stage");
    await evaluate(`(() => { const dt = new DataTransfer(); dt.setData("text/plain", JSON.stringify({ eq: S.equipment[0].id, kind: "new" }));
      svg.dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: dt, clientX: ${at[0]}, clientY: ${at[1]} })); return 0; })()`);
    if (await evaluate("S.layout.items.length") !== n + 1) throw new Error("놓은 설비가 추가되지 않았습니다");
    await ctrlKey("KeyZ", "z", 90);
    if (await evaluate("S.layout.items.length") !== n) throw new Error("배치를 실행 취소하지 못했습니다");
  });

  // 목록의 "신규"·"기존"을 누른 뒤 도면을 누르면 그 자리에 하나씩 배치된다(누르기로 배치).
  await check("click_to_place_from_list", async () => {
    const n = await evaluate("S.layout.items.length");
    const eq = await evaluate("S.equipment[2].id");
    const chipOf = (kind) => `#eqList .eq[data-eq="${eq}"] .chip[data-kind="${kind}"]`;
    const press = async (x, y, button = "left") => {
      const buttons = button === "right" ? 2 : 1;
      await mouse("mouseMoved", x, y, { button: "none", buttons: 0 });
      await mouse("mousePressed", x, y, { button, buttons });
      await mouse("mouseReleased", x, y, { button, buttons: 0 });
    };
    const toModel = (p) => evaluate(`(() => { const q = svg.createSVGPoint(); q.x = ${p[0]}; q.y = ${p[1]};
      const r = q.matrixTransform(svg.getScreenCTM().inverse()); return [Math.round(r.x), Math.round(r.y)]; })()`);
    const armed = () => evaluate(`[...document.querySelectorAll("#eqList .chip.armed")].map((c) => c.dataset.eq + "/" + c.dataset.kind)`);
    const box = await evaluate(`(() => { const r = svg.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
    const p1 = [box[0] - 60, box[1] - 30], p2 = [box[0] + 50, box[1] + 40];
    const noticeText = () => evaluate("document.getElementById('notice').hidden ? '' : document.getElementById('notice').textContent");
    await evaluate(`document.querySelector(${JSON.stringify(chipOf("existing"))}).scrollIntoView({ block: "center" }); 0`);
    const c = await center(chipOf("existing"));
    // 0) 정해진 수량까지만 배치하는다: 기존 수량이 0 이면 "기존"을 눌러도 켜지지 않고 수량을 늘리라고 알린다.
    await press(c[0], c[1]);
    if ((await armed()).length) throw new Error("수량이 0 인데 배치가 켜졌습니다");
    if (!(await noticeText()).includes("수량을 늘리")) throw new Error("수량 안내: " + await noticeText());
    // 설비를 눌러 설비 정보 창에서 기존 3대, 신규 3대로 늘리면 배치할 수 있다.
    await evaluate(`document.querySelector('#eqList .eq[data-eq="${eq}"] .nm').click(); 0`);
    await evaluate(`(() => { for (const [kind, v] of [["existing", 3], ["new", 3]]) { const i = document.querySelector('#eqQty input[data-kind="' + kind + '"][data-proc="침지"]');
      i.value = v; i.dispatchEvent(new Event("input", { bubbles: true })); } return 0; })()`);
    await evaluate("document.getElementById('eqSave').click(); 0");
    await until(`!document.getElementById("eqDlg").open && S.equipment[2].qty_existing === 3 && S.equipment[2].qty_new === 3`, "수량 늘리기");
    // 설치 위치 수량을 저장하면 그 장소에 자동으로 놓인다(2026-11-30 사용자 요청, placeSaved). 놓였으면 실행 취소로 되돌리고 손으로 놓기를 본다
    await sleep(1500);
    if ((await evaluate("S.layout.items.length")) > n) {
      const auto = await evaluate(`S.layout.items.slice(${n}).map((it) => it.eq + "/" + it.kind)`);   // 안내 문구는 곧 "저장됨"으로 바뀌어 놓인 설비로 본다
      if (!auto.every((x) => x.startsWith(eq + "/"))) throw new Error("자동 배치: " + JSON.stringify(auto));
      await evaluate("undo(); 0");
      await until(`S.layout.items.length === ${n}`, "자동 배치 실행 취소");
    }
    // 1) "기존"을 누르면 배치가 켜진다(설비 정보 창은 열리지 않는다).
    await press(c[0], c[1]);
    if (JSON.stringify(await armed()) !== JSON.stringify([eq + "/existing"])) throw new Error("켜진 표: " + JSON.stringify(await armed()));
    if (await evaluate("document.getElementById('eqDlg').open")) throw new Error("표를 눌렀는데 설비 정보 창이 열렸습니다");
    const hint = await evaluate("document.getElementById('placeHint').hidden ? '' : document.getElementById('placeHint').textContent");
    if (!hint.includes("기존 배치") || !hint.includes(await evaluate(`S.equipment[2].name`)) || !hint.includes("남은 수량 3대")) throw new Error("안내: " + hint);
    // 2) 도면 위에서는 놓일 모양이 마우스를 따라다닌다.
    await mouse("mouseMoved", p1[0], p1[1], { button: "none", buttons: 0 });
    if ((await evaluate("ghost.getAttribute('visibility')")) !== "visible") throw new Error("미리 보기가 보이지 않습니다");
    // 3) 누를 때마다 그 자리에 하나씩 배치된다(배치는 켜진 채로 있다).
    await press(p1[0], p1[1]);
    await press(p2[0], p2[1]);
    if ((await evaluate("S.layout.items.length")) !== n + 2) throw new Error("배치된 수: " + ((await evaluate("S.layout.items.length")) - n));
    if (JSON.stringify(await armed()) !== JSON.stringify([eq + "/existing"])) throw new Error("남은 수량이 있는데 배치가 끝났습니다");
    const [a, b] = [await item(n), await item(n + 1)];
    const [m1, m2] = [await toModel(p1), await toModel(p2)];
    if (a.eq !== eq || a.kind !== "existing" || a.x !== m1[0] || a.y !== m1[1] || b.x !== m2[0] || b.y !== m2[1]) throw new Error("배치된 자리: " + JSON.stringify([a, b, m1, m2]));
    if (JSON.stringify(await evaluate("selItems()")) !== JSON.stringify([n + 1])) throw new Error("방금 놓은 설비가 선택되지 않았습니다");
    if (!(await evaluate(`document.querySelector(${JSON.stringify(chipOf("existing"))}).textContent`)).startsWith("기존 2/")) throw new Error("목록의 배치 수가 늘지 않았습니다");
    await savedAs(await evaluate("JSON.parse(JSON.stringify(S.layout.items))"), "놓은 설비");
    // 4) Esc 로 끝내면 도면을 눌러도 놓이지 않는다.
    await key("Escape", "Escape", 27);
    if ((await armed()).length || !(await evaluate("document.getElementById('placeHint').hidden"))) throw new Error("Esc 로 끝나지 않았습니다");
    await press(p1[0], p1[1] + 20);
    if ((await evaluate("S.layout.items.length")) !== n + 2) throw new Error("끝낸 뒤에도 놓였습니다");
    // 5) 같은 표를 다시 누르면 끝나고, 오른쪽 단추로도 끝난다. 다른 표를 누르면 그 설비로 바뀐다.
    await press(c[0], c[1]); await press(c[0], c[1]);
    if ((await armed()).length) throw new Error("같은 표를 다시 눌러도 끝나지 않았습니다");
    await press(c[0], c[1]);
    const cn = await center(chipOf("new"));
    await press(cn[0], cn[1]);
    if (JSON.stringify(await armed()) !== JSON.stringify([eq + "/new"])) throw new Error("다른 표로 바뀌지 않았습니다");
    await press(p1[0], p1[1], "right");
    if ((await armed()).length) throw new Error("오른쪽 단추로 끝나지 않았습니다");
    // 6) 놓은 것은 번호(번호 점)만 그려지고 설비 그림은 없다. 누른 자리가 곧 설치 위치다.
    await press(cn[0], cn[1]);
    await press(p2[0], p2[1]);
    const d = await item(n + 2);
    const tr = await evaluate(`document.querySelector('[data-item="${n + 2}"]').getAttribute("transform")`);
    if (d.kind !== "new" || tr !== "translate(" + m2[0] + " " + m2[1] + ")") throw new Error("번호 점 배치: " + JSON.stringify([d, tr, m2]));
    const parts = await evaluate(`[...document.querySelector('[data-item="${n + 2}"]').children].map((c) => c.tagName).join(",")`);
    if (parts !== "circle,text") throw new Error("놓은 것의 구성: " + parts);
    await shot("_place");
    // 7) 정해진 수량을 다 배치하면 배치가 저절로 끝나고, 다시 눌러도 켜지지 않는다.
    await key("Escape", "Escape", 27);
    await press(c[0], c[1]);
    await press(p1[0], p1[1] + 40);
    if ((await armed()).length) throw new Error("수량을 다 놓았는데 배치가 켜져 있습니다");
    if (!(await noticeText()).includes("모두 배치했습니다")) throw new Error("다 놓은 뒤의 안내: " + await noticeText());
    await press(c[0], c[1]);
    if ((await armed()).length || (await evaluate("S.layout.items.length")) !== n + 4) throw new Error("수량을 넘어 배치가 켜졌습니다");
    // 8) 놓은 것은 하나씩 실행 취소된다.
    for (let i = 0; i < 4; i++) await key("KeyZ", "z", 90, CTRL);      // 배치 4번
    if ((await evaluate("S.layout.items.length")) !== n) throw new Error("실행 취소 결과가 처음과 다릅니다");
  });

  // 목록의 "신규" 표를 실제 마우스로 끌어 도면에 배치하는다(브라우저의 끌어다 배치 전체 과정).
  await check("real_mouse_drag_from_list", async () => {
    const n = await evaluate("S.layout.items.length");
    const eq = await evaluate("S.equipment[0].id");                         // 신규 수량이 남아 있는 설비
    await evaluate(`document.querySelector('#eqList .eq[data-eq="${eq}"] .chip').scrollIntoView({ block: "center" }); 0`);
    const from = await center(`#eqList .eq[data-eq="${eq}"] .chip`);
    const to = await center("#stage");
    let data = null;
    const onDrag = (m) => { if (m.method === "Input.dragIntercepted") data = m.params.data; };
    listeners.push(onDrag);
    await send("Input.setInterceptDrags", { enabled: true });
    try {
      await mouse("mouseMoved", from[0], from[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", from[0], from[1]);
      for (let i = 1; i <= 5 && !data; i++) { await mouse("mouseMoved", from[0] - 8 * i, from[1] + 4 * i); await sleep(60); }
      if (!data) throw new Error("끌기가 시작되지 않았습니다");
      for (const type of ["dragEnter", "dragOver", "drop"]) await send("Input.dispatchDragEvent", { type, x: to[0], y: to[1], data });
      await mouse("mouseReleased", to[0], to[1], { buttons: 0 });
    } finally {
      await send("Input.setInterceptDrags", { enabled: false });
      listeners.splice(listeners.indexOf(onDrag), 1);
    }
    await until("S.layout.items.length === " + (n + 1), "놓은 설비 추가");
    const it = await item(n);
    const at = await center(`[data-item="${n}"]`);
    if (it.eq !== eq || it.kind !== "new" || Math.abs(at[0] - to[0]) > 3 || Math.abs(at[1] - to[1]) > 3) throw new Error("배치된 위치: " + JSON.stringify([it, at, to]));
    await key("KeyZ", "z", 90, CTRL);
    if (await evaluate("S.layout.items.length") !== n) throw new Error("실행 취소되지 않았습니다");
  });

  // 선택한 설비는 설비 목록에서도 표시된다(누를 때, 끄는 동안).
  await check("selected_equipment_marked_in_list", async () => {
    const marked = () => evaluate(`[...document.querySelectorAll("#eqList .eq.on")].map((r) => r.dataset.eq)`);
    const eq4 = await evaluate("S.layout.items[4].eq");
    const c = await center('[data-item="4"]');
    await mouse("mousePressed", c[0], c[1]);
    await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    if (JSON.stringify(await marked()) !== JSON.stringify([eq4])) throw new Error("누른 설비가 목록에 표시되지 않았습니다: " + await marked());
    const eq0 = await evaluate("S.layout.items[0].eq");
    const a = await center('[data-item="0"]');
    await mouse("mousePressed", a[0], a[1]);
    await mouse("mouseMoved", a[0] + 10, a[1] + 10);
    const during = await marked();
    await mouse("mouseMoved", a[0], a[1]);
    await mouse("mouseReleased", a[0], a[1], { buttons: 0 });
    if (JSON.stringify(during) !== JSON.stringify([eq0])) throw new Error("끄는 동안 목록 표시: " + during);
    const empty = await evaluate(`(() => { const r = document.getElementById("stage").getBoundingClientRect();
      for (let y = r.y + 30; y < r.bottom - 30; y += 20) for (let x = r.x + 30; x < r.right - 30; x += 20) {
        const t = document.elementFromPoint(x, y);
        if (t && t.tagName === "image" && !t.hasAttribute("data-el") && !t.closest("[data-item]")) return [x, y];
      } return null; })()`);
    await mouse("mousePressed", empty[0], empty[1]);
    await mouse("mouseReleased", empty[0], empty[1], { buttons: 0 });
    if ((await marked()).length) throw new Error("선택을 풀어도 목록 표시가 남았습니다");
  });

  // 4. 확대·축소
  await check("zoom_wheel_and_buttons", async () => {
    const width = () => evaluate("svg.getBoundingClientRect().width");
    const w0 = await width();
    const at = await center('[data-item="4"]');
    await mouse("mouseWheel", at[0], at[1], { button: "none", buttons: 0, deltaX: 0, deltaY: -600 });
    await sleep(100);
    const w1 = await width();
    if (!(w1 > w0 * 1.3)) throw new Error("휠로 확대되지 않았습니다: " + w0 + " -> " + w1);
    const after = await center('[data-item="4"]');
    if (Math.abs(after[0] - at[0]) > 3 || Math.abs(after[1] - at[1]) > 3) throw new Error("휠 위치가 고정되지 않았습니다: " + at + " -> " + after);
    await evaluate("document.getElementById('zoomIn').click(); 0");
    const w2 = await width();
    if (!(w2 > w1 * 1.1)) throw new Error("+ 단추로 확대되지 않았습니다");
    await evaluate("document.getElementById('zoomOut').click(); 0");
    const w3 = await width();
    if (!(w3 < w2 * 0.95)) throw new Error("- 단추로 축소되지 않았습니다");
    // 확대한 상태에서도 끈 거리만큼 도면 좌표가 맞게 바뀐다.
    const start = await item(4);
    const scale = (await evaluate("svg.getScreenCTM().a"));
    const from = await center('[data-item="4"]');
    await dragMouse(from, [from[0] + 90, from[1] + 45]);
    const moved = await item(4);
    if (Math.abs(moved.x - start.x - 90 / scale) > 2 || Math.abs(moved.y - start.y - 45 / scale) > 2)
      throw new Error("확대 상태의 이동 좌표가 맞지 않습니다: " + JSON.stringify([start, moved, scale]));
    await evaluate("document.getElementById('zoomReset').click(); 0");
    const w4 = await width();
    if (Math.abs(w4 - w0) > 2) throw new Error("맞춤으로 돌아오지 않았습니다: " + w0 + " -> " + w4);
    return "배율 " + (w1 / w0).toFixed(2);
  });
  await check("pan_by_dragging_empty_area", async () => {
    await evaluate("document.getElementById('zoomIn').click(); document.getElementById('zoomIn').click(); document.getElementById('zoomIn').click(); 0");
    const before = await evaluate("[stage.scrollLeft, stage.scrollTop]".replace(/stage/g, "document.getElementById('stage')"));
    const box = await evaluate(`(() => { const r = document.getElementById("stage").getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()`);
    const empty = await evaluate(`(() => { const r = document.getElementById("stage").getBoundingClientRect();
      for (let y = r.y + 30; y < r.bottom - 30; y += 20) for (let x = r.x + 30; x < r.right - 30; x += 20) {
        const t = document.elementFromPoint(x, y);
        if (t && t.tagName === "image" && !t.hasAttribute("data-el") && !t.closest("[data-item]")) return [x, y];
      } return null; })()`);
    if (!empty) throw new Error("빈 곳을 찾지 못했습니다 " + box);
    // Space 를 누른 채 끌면 화면이 옮겨진다(빈 곳을 그냥 끌면 범위 고르기다)
    const space = { code: "Space", key: " ", windowsVirtualKeyCode: 32 };
    await send("Input.dispatchKeyEvent", { type: "rawKeyDown", ...space });
    await dragMouse(empty, [empty[0] - 40, empty[1] - 30]);
    await send("Input.dispatchKeyEvent", { type: "keyUp", ...space });
    const after = await evaluate("[document.getElementById('stage').scrollLeft, document.getElementById('stage').scrollTop]");
    if (!(after[0] > before[0] + 20 && after[1] > before[1] + 10)) throw new Error("화면이 옮겨지지 않았습니다: " + before + " -> " + after);
    await evaluate("document.getElementById('zoomReset').click(); 0");
  });

  // 빈 곳에서 끌면 범위 안의 설비와 꾸밈 요소를 함께 고르고, 고른 것 하나를 끌면 전체가 같은 거리만큼 옮겨진다.
  await check("band_select_items_and_elements", async () => {
    const keep = await evaluate("JSON.stringify({ items: S.layout.items, elements: S.layout.elements })");   // 뒤 점검을 위해 끝나면 되돌린다
    await evaluate(`S.layout.items = [{ eq: S.equipment[0].id, kind: "new", x: 100, y: 100 }, { eq: S.equipment[1].id, kind: "new", x: 160, y: 120 },
      { eq: S.equipment[2].id, kind: "new", x: 700, y: 450 }];
      S.layout.elements = [{ type: "text", x: 90, y: 150, size: 14, text: "묶음" }]; selected = null; changed(); 0`);
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved && S.element_boxes.length === 1 && S.element_boxes[0].sig", "저장");
    const scr = (x, y) => evaluate(`(() => { const q = svg.createSVGPoint(); q.x = ${x}; q.y = ${y}; const r = q.matrixTransform(svg.getScreenCTM()); return [r.x, r.y]; })()`);
    const a = await scr(60, 70), b = await scr(260, 200);
    await dragMouse(a, b);
    const sel = await evaluate("[selItems(), selEls()]");
    if (JSON.stringify(sel) !== "[[0,1],[0]]") throw new Error("범위 고르기: " + JSON.stringify(sel));
    if (!(await evaluate("document.getElementById('sel').textContent.includes('설비 2개, 요소 1개 선택')"))) throw new Error("선택 항목 표시");
    const from = await scr(100, 100);
    await dragMouse(from, [from[0] + 50, from[1] + 30]);
    const got = await evaluate("[S.layout.items[0].x - 100, S.layout.items[0].y - 100, S.layout.items[1].x - 160, S.layout.elements[0].x - 90, S.layout.elements[0].y - 150, S.layout.items[2].x]");
    if (!(got[0] > 5 && got[0] === got[2] && got[0] === got[3] && got[1] === got[4] && got[5] === 700)) throw new Error("함께 옮기기: " + JSON.stringify(got));
    await ctrlKey("KeyZ", "z", 90);
    if (await evaluate("S.layout.elements[0].x") !== 90) throw new Error("함께 옮긴 것이 한 번에 실행 취소되지 않았습니다");
    await key("Escape", "Escape", 27);
    await evaluate(`(() => { const k = JSON.parse(${JSON.stringify(keep)}); S.layout.items = k.items; S.layout.elements = k.elements; changed(); return 0; })()`);
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "되돌리기 저장");
  });

  // 여러 개 다루기: Shift 로 고르기, 함께 끌기, 복사·붙여넣기, 방향키, 정렬
  await check("multi_select_copy_paste_nudge_align", async () => {
    const xy = () => evaluate("S.layout.items.map((it) => [it.x, it.y])");
    const picked = () => evaluate("selItems()");
    // 앞선 점검들이 옮긴 설비가 겹치지 않도록 1~4번을 처음 자리로 되돌려 놓고 시작한다.
    await evaluate(`[[660, 60], [720, 60], [780, 60], [584, 108]].forEach(([x, y], k) => { S.layout.items[k + 1].x = x; S.layout.items[k + 1].y = y; }); selected = null; changed(); 0`);
    const c1 = await center('[data-item="1"]'), c2 = await center('[data-item="2"]');
    await mouse("mousePressed", c1[0], c1[1]); await mouse("mouseReleased", c1[0], c1[1], { buttons: 0 });
    await mouse("mousePressed", c2[0], c2[1], { modifiers: SHIFT }); await mouse("mouseReleased", c2[0], c2[1], { buttons: 0, modifiers: SHIFT });
    if (JSON.stringify(await picked()) !== "[1,2]") throw new Error("Shift 로 고른 설비: " + await picked());
    if ((await evaluate(`document.querySelectorAll("#eqList .eq.on").length`)) !== 2) throw new Error("목록에 두 설비가 표시되지 않았습니다");
    if (!(await evaluate(`document.querySelector("#sel span").textContent`)).includes("2개")) throw new Error("선택 수 표시가 없습니다");
    // 고른 것 가운데 하나를 끌면 함께 움직인다.
    const before = await xy();
    const scale = (await evaluate("svg.getScreenCTM().a"));
    await dragMouse(c1, [c1[0] + 40, c1[1] + 24]);
    let now = await xy();
    for (const i of [1, 2]) if (Math.abs(now[i][0] - before[i][0] - 40 / scale) > 2 || Math.abs(now[i][1] - before[i][1] - 24 / scale) > 2) throw new Error("함께 움직이지 않았습니다: " + JSON.stringify([before, now]));
    if (now[0][0] !== before[0][0]) throw new Error("고르지 않은 설비가 움직였습니다");
    await key("KeyZ", "z", 90, CTRL);
    // 복사·붙여넣기
    const n = before.length;
    await mouse("mousePressed", c1[0], c1[1]); await mouse("mouseReleased", c1[0], c1[1], { buttons: 0 });
    await mouse("mousePressed", c2[0], c2[1], { modifiers: SHIFT }); await mouse("mouseReleased", c2[0], c2[1], { buttons: 0, modifiers: SHIFT });
    await key("KeyC", "c", 67, CTRL);
    await key("KeyV", "v", 86, CTRL);
    // 1번(식품 물성 측정기)은 신규 수량이 다 찼으므로 빠지고, 2번(관제모니터)만 붙는다.
    if ((await evaluate("S.layout.items.length")) !== n + 1 || JSON.stringify(await picked()) !== JSON.stringify([n])) throw new Error("붙여넣기 결과: " + await picked());
    if (!(await evaluate("document.getElementById('notice').textContent")).includes("1개는 붙이지 않았습니다")) throw new Error("붙여넣기 안내가 없습니다");
    const pasted = await item(n), source = await item(2);
    if (pasted.eq !== source.eq || pasted.x === source.x) throw new Error("붙여 넣은 설비가 원본과 겹칩니다");
    await key("KeyZ", "z", 90, CTRL);
    if ((await evaluate("S.layout.items.length")) !== n) throw new Error("붙여넣기를 실행 취소하지 못했습니다");
    // 방향키: 이어서 누른 것은 실행 취소 한 단계
    await mouse("mousePressed", c1[0], c1[1]); await mouse("mouseReleased", c1[0], c1[1], { buttons: 0 });
    for (let i = 0; i < 3; i++) await key("ArrowRight", "ArrowRight", 39);
    await key("ArrowDown", "ArrowDown", 40, SHIFT);
    now = await xy();
    if (now[1][0] !== before[1][0] + 3 || now[1][1] !== before[1][1] + 10) throw new Error("방향키 이동: " + JSON.stringify([before[1], now[1]]));
    await key("KeyZ", "z", 90, CTRL);
    now = await xy();
    if (now[1][0] !== before[1][0] || now[1][1] !== before[1][1]) throw new Error("방향키 이동이 한 번에 취소되지 않았습니다: " + JSON.stringify(now[1]));
    // 전체 선택 후 정렬: '정렬 ▾'을 누르면 왼쪽·오른쪽·위쪽·아래쪽이 뜨고(2026-12-03 사용자 지시), 셋 이상이면 '동일 간격 ▾'도 있다.
    // 왼쪽은 가장 왼쪽, 아래쪽은 가장 아래쪽 설비에 맞춘다. 펼친 메뉴는 화면 안에 보인다
    await key("KeyA", "a", 65, CTRL);
    if ((await picked()).length !== n) throw new Error("전체 선택이 되지 않았습니다");
    const selBtn = (t) => `[...document.querySelectorAll("#sel button")].find((b) => b.textContent === ${JSON.stringify(t)})`;
    const menu = async (group, item) => {
      await evaluate(`${selBtn(group + " ▾")}.click(); 0`);
      const r = await evaluate(`(() => { const p = ${selBtn(group + " ▾")}.nextElementSibling, b = p.getBoundingClientRect();
        return [p.hidden, [...p.children].map((x) => x.textContent).join(","), b.top >= 0 && b.bottom <= innerHeight && b.left >= 0 && b.right <= innerWidth]; })()`);
      if (r[0] || !r[2]) throw new Error(group + " 펼침: " + JSON.stringify(r));
      await evaluate(`${selBtn(item)}.click(); 0`);
      return r[1];
    };
    if (await evaluate(`[...document.querySelectorAll("#sel > button")].some((b) => ["왼쪽 맞춤", "위쪽 맞춤", "가로 간격", "세로 간격"].includes(b.textContent))`))
      throw new Error("정렬·간격 단추가 묶이지 않았습니다");
    // 묶음 단추는 다른 단추와 같은 간격으로 붙어 있다(2026-12-03 사용자 지적: 안내 글자처럼 늘어나 사이가 벌어졌다)
    const gaps = await evaluate(`(() => { const bs = [...document.querySelectorAll("#sel > button, #sel > .mnu > .mbtn")].map((b) => b.getBoundingClientRect());
      const out = []; for (let i = 1; i < bs.length; i++) if (Math.abs(bs[i].top - bs[i - 1].top) < 2) out.push(Math.round(bs[i].left - bs[i - 1].right)); return out; })()`);
    if (!gaps.length || gaps.some((g) => g > 12)) throw new Error("선택 항목 단추 사이: " + JSON.stringify(gaps));
    await shot("_selmenu");
    if ((await menu("정렬", "왼쪽")) !== "왼쪽,오른쪽,위쪽,아래쪽") throw new Error("정렬 메뉴 항목");
    now = await xy();
    const left = Math.min(...before.map((p) => p[0]));
    if (!now.every((p) => p[0] === left)) throw new Error("왼쪽 정렬 결과: " + JSON.stringify(now));
    await key("KeyZ", "z", 90, CTRL);
    await key("KeyA", "a", 65, CTRL);                // 실행 취소 뒤에는 다시 고른다
    await menu("정렬", "아래쪽");
    now = await xy();
    const bottom = Math.max(...before.map((p) => p[1]));
    if (!now.every((p) => p[1] === bottom)) throw new Error("아래쪽 정렬 결과: " + JSON.stringify(now));
    await key("KeyZ", "z", 90, CTRL);
    await key("KeyA", "a", 65, CTRL);
    if (n > 2 && (await menu("동일 간격", "가로 간격")) !== "가로 간격,세로 간격") throw new Error("동일 간격 메뉴 항목");
    if (n > 2) await key("KeyZ", "z", 90, CTRL);
    await key("Escape", "Escape", 27);
    if ((await picked()).length) throw new Error("Esc 로 선택이 풀리지 않았습니다");
  });

  // 번호+사진(2026-11-24 사용자 요청): 설치 자리에 사진 카드(왼쪽 위 번호)를 두고 지시선·위치점은 없다. 끌면 설치 자리가 옮겨진다.
  await check("photo_style_cards_at_position", async () => {
    const pick = (v) => evaluate(`(() => { const s = document.getElementById("style"); s.value = "${v}"; s.dispatchEvent(new Event("change")); return 0; })()`);
    const before = await evaluate("S.layout.style || 'dot'");
    await pick("photo");
    await until("styleOf() === 'photo' && !unsaved", "번호+사진 저장");
    if (await evaluate("(S.layout.style || '') !== 'photo' || !document.getElementById('leader').hidden")) throw new Error("번호+사진 방식(지시선 고르기 없음)");
    const st = await evaluate(`(() => { const g = document.querySelector('[data-item="0"]'), it = S.layout.items[0];
      return { rect: !!g.querySelector('rect'), lines: document.querySelectorAll('[data-leader]').length, anchors: document.querySelectorAll('[data-anchor]').length,
        at: g.getAttribute('transform'), want: 'translate(' + it.x + ' ' + it.y + ')' }; })()`);
    if (!st.rect || st.lines || st.anchors || st.at !== st.want) throw new Error("번호+사진 그리기: " + JSON.stringify(st));
    const saved = (await (await fetch(new URL("/api/state", url))).json()).layout.style;
    if (saved !== "photo") throw new Error("서버에 저장된 방식: " + saved);
    await pick(before);
    await until(`styleOf() === ${JSON.stringify(before)} && !unsaved`, "방식 되돌리기");
  });

  // 설비는 번호(번호 점)으로만 그린다. 크기 조절 칸은 번호의 크기를 바꾼다.
  await check("number_dots_only_and_size", async () => {
    const setInput = (id, v, events) => evaluate(`(() => { const i = document.getElementById("${id}"); i.value = "${v}";
      for (const n of ${JSON.stringify(events)}) i.dispatchEvent(new Event(n, { bubbles: true })); return 0; })()`);
    const radius = () => evaluate(`+document.querySelector('[data-item="1"] circle').getAttribute("r")`);
    if ((await evaluate("[document.getElementById('style').value, [...document.getElementById('style').options].map((o) => o.value).join(',')].join('/')")) !== "dot/dot,photo,card")
      throw new Error("표시 방식의 기본값은 번호이어야 합니다");
    const kinds = await evaluate(`[...document.querySelectorAll("[data-item]")].map((g) => [...g.children].map((c) => c.tagName).join(",")).filter((x) => x !== "circle,text")`);
    if (kinds.length) throw new Error("번호이 아닌 표시: " + kinds.join(" | "));
    const auto = await evaluate("S.auto_card");
    if (Math.abs((await radius()) - 13 * auto / 46) > 0.01) throw new Error("자동 크기의 반지름: " + await radius());
    await setInput("cardSize", 80, ["input", "change"]);
    if (Math.abs((await radius()) - 13 * 80 / 46) > 0.01) throw new Error("크기를 바꿔도 번호이 커지지 않았습니다: " + await radius());
    await until("document.getElementById('status').textContent === '저장됨'", "크기 저장");
    const saved = await serverLayout();
    if (saved.card !== 80 || saved.style !== "dot") throw new Error("저장된 배치: " + JSON.stringify({ card: saved.card, style: saved.style }));
    await shot("_dot");
    await evaluate("document.getElementById('cardAuto').click(); 0");
    if (Math.abs((await radius()) - 13 * auto / 46) > 0.01) throw new Error("자동 크기로 돌아오지 않았습니다");
    // 번호은 설비 위치에 찍는다.
    const it0 = await item(0);
    const tr = await evaluate(`document.querySelector('[data-item="0"]').getAttribute("transform")`);
    if (tr !== "translate(" + it0.x + " " + it0.y + ")") throw new Error("번호 점 위치: " + tr + " / " + JSON.stringify(it0));
  });

  // 도면 밖(회색 작업 영역)에도 배치할 수 있고, 그림 영역(흰 바탕)이 그만큼 넓어져 화면과 만든 그림이 같다.
  // 캔버스 밖 배경에도 누르기로 배치된다(2026-11-24 사용자 요청). 놓은 자리까지 작업 영역이 넓어지고, 가운데 단추로 배경을 끌면 화면이 옮겨진다.
  await check("place_on_background", async () => {
    const keep = await evaluate("JSON.stringify(S.layout.items)");
    await evaluate("setZoom(0.6); 0");
    const eq = await evaluate(`(S.equipment.find((e) => remaining(e.id, "new") > 0) || {}).id`);
    if (!eq) throw new Error("배치할 수 있는 설비가 없습니다");
    const chipSel = `#eqList .eq[data-eq="${eq}"] .chip[data-kind="new"]`;
    await evaluate(`document.querySelector(${JSON.stringify(chipSel)}).scrollIntoView({ block: "center" }); 0`);
    const c = await center(chipSel);
    await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    const p = await evaluate(`(() => { const r = svg.getBoundingClientRect(); return [r.left - 20, r.top + r.height / 2]; })()`);
    if (await evaluate(`document.elementFromPoint(${p[0]}, ${p[1]}) !== document.getElementById("stage")`)) throw new Error("배경을 찾지 못했습니다");
    const ws0 = await evaluate("ws.slice()");
    const n = await evaluate("S.layout.items.length");
    await mouse("mouseMoved", p[0], p[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", p[0], p[1]); await mouse("mouseReleased", p[0], p[1], { buttons: 0 });
    const it = await item(n);
    if (!it || !(it.x < ws0[0])) throw new Error("배경에 배치되지 않았습니다: " + JSON.stringify([it, ws0]));
    if (!(await evaluate(`ws[0] < ${it.x}`))) throw new Error("작업 영역이 넓어지지 않았습니다");
    await evaluate("setPlacing(null); 0");
    // 가운데 단추로 배경을 끌면 화면이 옮겨진다
    await evaluate("setZoom(3); 0");
    const s0 = await evaluate("[stage.scrollLeft, stage.scrollTop]");
    const q = await evaluate(`(() => { const r = document.getElementById("stage").getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
    await mouse("mouseMoved", q[0], q[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", q[0], q[1], { button: "middle", buttons: 4 });
    for (let i = 1; i <= 6; i++) { await mouse("mouseMoved", q[0] - 10 * i, q[1] - 6 * i, { button: "middle", buttons: 4 }); await sleep(15); }
    await mouse("mouseReleased", q[0] - 60, q[1] - 36, { button: "middle", buttons: 0 });
    const s1 = await evaluate("[stage.scrollLeft, stage.scrollTop]");
    if (!(s1[0] > s0[0] + 30 && s1[1] > s0[1] + 15)) throw new Error("가운데 단추로 화면이 옮겨지지 않았습니다: " + s0 + " -> " + s1);
    await evaluate(`S.layout.items = JSON.parse(${JSON.stringify(keep)}); selected = null; changed(); setZoom(1); 0`);
  });

  await check("place_outside_drawing", async () => {
    const n = await evaluate("S.layout.items.length");
    const saved = () => until("document.getElementById('status').textContent === '저장됨' && !unsaved", "저장");
    const toScreen = (x, y) => evaluate(`(() => { const m = svg.getScreenCTM(); return [m.a * ${x} + m.e, m.d * ${y} + m.f]; })()`);
    const outBox = () => evaluate("['x', 'y', 'width', 'height'].map((k) => +outRect.getAttribute(k))");
    const before = await outBox();
    // 신규 수량이 남은 설비(콩 자동 투입기)를 도면 왼쪽 밖 (-80, 100)에 배치하는다.
    const eq = await evaluate("S.equipment[0].id");
    const chipSel = `#eqList .eq[data-eq="${eq}"] .chip[data-kind="new"]`;
    await evaluate(`document.querySelector(${JSON.stringify(chipSel)}).scrollIntoView({ block: "center" }); 0`);
    const c = await center(chipSel);
    await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    const p = await toScreen(-80, 100);
    await mouse("mouseMoved", p[0], p[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", p[0], p[1]); await mouse("mouseReleased", p[0], p[1], { buttons: 0 });
    const it = await item(n);
    if (!it || Math.abs(it.x + 80) > 1 || Math.abs(it.y - 100) > 1) throw new Error("도면 밖에 놓지 못했습니다: " + JSON.stringify(it));
    const after = await outBox();
    if (!(after[0] < it.x - 14) || after[2] <= before[2]) throw new Error("그림 영역이 넓어지지 않았습니다: " + JSON.stringify([before, after]));
    const ws = await evaluate("ws");
    if (!(ws[0] < after[0])) throw new Error("작업 영역이 그림 영역보다 넓지 않습니다");
    await saved();
    let st = await (await fetch(new URL("/api/state", url))).json();
    if (JSON.stringify(st.bounds.layout) !== JSON.stringify(await evaluate("canvasBounds()"))) throw new Error("서버와 화면의 그림 영역이 다릅니다: " + JSON.stringify([st.bounds.layout, await evaluate("canvasBounds()")]));
    // 만든 그림의 크기가 화면의 흰 영역과 같다(3배).
    await fetch(new URL("/api/render?view=layout", url), { method: "POST" });
    const png = new DataView(await (await fetch(new URL("/img/layout", url))).arrayBuffer());
    const b = st.bounds.layout;
    if (png.getUint32(16) !== (b[2] - b[0]) * 3 || png.getUint32(20) !== (b[3] - b[1]) * 3) throw new Error("만든 그림 크기: " + [png.getUint32(16), png.getUint32(20), b]);
    // 카드 방식에서 카드를 도면 위쪽 밖에 두어도 같다.
    await evaluate(`(() => { const s = document.getElementById("style"); s.value = "card"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await evaluate(`S.layout.items[${n}].cx = -80; S.layout.items[${n}].cy = -150; changed(); 0`);
    await saved();
    st = await (await fetch(new URL("/api/state", url))).json();
    if (JSON.stringify(st.bounds.layout) !== JSON.stringify(await evaluate("canvasBounds()")) || !(st.bounds.layout[1] < -150 - 23)) throw new Error("카드 방식의 그림 영역: " + JSON.stringify([st.bounds.layout, await evaluate("canvasBounds()")]));
    await shot("_outside");
    for (let i = 0; i < 3; i++) await key("KeyZ", "z", 90, CTRL);      // 카드 위치, 표시 방식, 배치
    await saved();
    if ((await evaluate("S.layout.items.length")) !== n || (await evaluate("styleOf()")) !== "dot") throw new Error("뒷정리");
  });

  // 카드 방식: 숫자+그림 카드를 설치 지점과 가로·세로로만 꺾이는 점선으로 잇고, 선 토막을 끌어 꺾이는 곳을 정한다.
  await check("card_style_anchor_and_bends", async () => {
    const setStyle = (v) => evaluate(`(() => { const s = document.getElementById("style"); s.value = "${v}"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    const ortho = (i) => evaluate(`routeOf(S.layout.items[${i}]).every((p, k, a) => k === 0 || p[0] === a[k - 1][0] || p[1] === a[k - 1][1])`);
    const segs = () => evaluate(`document.querySelectorAll("[data-seg]").length`);
    const press = async (x, y) => { await mouse("mouseMoved", x, y, { button: "none", buttons: 0 }); await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 }); };
    const toModel = (p) => evaluate(`(() => { const q = svg.createSVGPoint(); q.x = ${p[0]}; q.y = ${p[1]};
      const r = q.matrixTransform(svg.getScreenCTM().inverse()); return [Math.round(r.x), Math.round(r.y)]; })()`);
    const saved = () => until("document.getElementById('status').textContent === '저장됨' && !unsaved", "저장");
    // 1번은 사용자가 "사진 숨김"을 고른 설비, 2번은 번호 방식에서 놓아 카드 위치가 없는 설비다.
    await setStyle("dot");
    await evaluate(`(() => { const a = S.layout.items[1], b = S.layout.items[2]; a.nocard = true;
      for (const it of [a, b]) { delete it.cx; delete it.cy; delete it.bends; } delete b.nocard; changed(); return 0; })()`);
    await setStyle("card");
    // 1) 사진 표시인 0번은 카드·꺾인 선·설치 지점이 보이고, 사진 숨김으로 고른 1번은 번호 표시 보인다.
    //    카드 위치가 없던 2번에는 카드 방식으로 바꿀 때 카드가 붙는다(표시 방식을 바꿔도 그대로이던 문제의 회귀 점검).
    const parts = (i) => evaluate(`[...document.querySelector('[data-item="${i}"]').children].map((c) => c.tagName).join(",")`);
    if (!(await parts(0)).startsWith("rect") || !(await evaluate(`!!document.querySelector('[data-anchor="0"]')`))) throw new Error("사진 표시 설비: " + await parts(0));
    if ((await parts(1)) !== "circle,text" || (await evaluate(`!!document.querySelector('[data-anchor="1"]')`))) throw new Error("사진 숨김 설비: " + await parts(1));
    if (!(await parts(2)).startsWith("rect") || (await evaluate("S.layout.items[2].cy")) == null) throw new Error("카드 방식으로 바꿨는데 카드가 붙지 않았습니다: " + await parts(2));
    if (!(await ortho(0))) throw new Error("자동 선이 직각으로 꺾이지 않습니다");
    // 2) 누르기로 배치하면 누른 자리가 설치 지점이고 카드는 그 위에 배치된다.
    const n = await evaluate("S.layout.items.length");
    const eq = await evaluate("S.equipment[2].id");                         // 앞 점검에서 신규 수량을 늘린 설비
    const chipSel = `#eqList .eq[data-eq="${eq}"] .chip[data-kind="new"]`;
    await evaluate(`document.querySelector(${JSON.stringify(chipSel)}).scrollIntoView({ block: "center" }); 0`);   // 목록이 내려가 있으면 표가 가려진다
    const cn = await center(chipSel);
    await press(cn[0], cn[1]);
    const box = await evaluate(`(() => { const r = svg.getBoundingClientRect(); return [r.x + r.width * 0.45, r.y + r.height * 0.7]; })()`);
    await press(box[0], box[1]);
    await key("Escape", "Escape", 27);
    const m = await toModel(box), up = Math.round(1.6 * (await evaluate("cardSize()")));
    let it = await item(n);
    if (it.x !== m[0] || it.y !== m[1] || it.cx !== m[0] || it.cy !== m[1] - up) throw new Error("카드 방식으로 놓은 자리: " + JSON.stringify([it, m, up]));
    if (JSON.stringify(await evaluate("selItems()")) !== JSON.stringify([n])) throw new Error("놓은 설비가 선택되지 않았습니다");
    if ((await segs()) !== 1) throw new Error("곧은 선의 손잡이 수: " + await segs());
    // 3) 설치 지점을 오른쪽으로 끌면 카드는 그대로이고 선은 세로-가로-세로로 꺾인다.
    const a = await center(`[data-anchor="${n}"]`);
    await dragMouse(a, [a[0] + 90, a[1] + 10]);
    it = await item(n);
    if (it.cx !== m[0] || it.x <= m[0] || !(await ortho(n)) || (await segs()) !== 3) throw new Error("설치 지점 끌기: " + JSON.stringify(it) + " 손잡이 " + await segs());
    // 4) 가운데(가로) 토막을 아래로 끌면 꺾이는 높이가 바뀌고 꺾이는 점이 저장된다.
    const h1 = await center('[data-seg="1"]');
    await dragMouse(h1, [h1[0], h1[1] + 25]);
    it = await item(n);
    const auto = await evaluate(`autoBends(S.layout.items[${n}])`);
    if (!it.bends || it.bends.length !== 2 || it.bends[0][1] === auto[0][1] || !(await ortho(n))) throw new Error("가로 토막 끌기: " + JSON.stringify([it, auto]));
    await saved();
    if (JSON.stringify((await serverLayout()).items[n].bends) !== JSON.stringify(it.bends)) throw new Error("꺾이는 점이 저장되지 않았습니다");
    // 5) 카드에 붙은 첫 토막(세로)을 옆으로 끌면 꺾이는 점이 늘고 선은 여전히 직각이다.
    const h0 = await center('[data-seg="0"]');
    await dragMouse(h0, [h0[0] - 40, h0[1]]);
    it = await item(n);
    if (it.bends.length <= 2 || !(await ortho(n))) throw new Error("첫 토막 끌기: " + JSON.stringify(it));
    // 6) 카드를 끌어도 선은 직각을 지킨다.
    const c = await center(`[data-item="${n}"]`);
    await dragMouse(c, [c[0] - 30, c[1] - 20]);
    if (!(await ortho(n))) throw new Error("카드를 끈 뒤 선이 비스듬합니다: " + JSON.stringify(await item(n)));
    await shot("_card");
    // 7) 지시선 자동, 사진 숨김(번호 표시), 사진 표시
    const btn = (label) => evaluate(`[...document.querySelectorAll("#sel button")].find((b) => b.textContent === "${label}").click(); 0`);
    // 사진 숨김 전 카드 자리와 꺾인 선을 기억했다가 사진 표시로 같은 자리에 되살린다(2026-11-26 사용자 요청). 숨긴 동안 번호를 옮기면 같은 간격으로 따라온다
    const shown0 = await item(n);
    await btn("이미지 숨김");
    it = await item(n);
    if ("cx" in it || (await parts(n)) !== "circle,text" || (await evaluate(`!!document.querySelector('[data-anchor="${n}"]')`))) throw new Error("사진 숨김: " + JSON.stringify(it));
    if (!it.hidden_card || it.hidden_card.dx !== shown0.cx - shown0.x || it.hidden_card.dy !== shown0.cy - shown0.y) throw new Error("숨긴 사진 자리: " + JSON.stringify(it));
    await evaluate(`S.layout.items[${n}].x += 15; S.layout.items[${n}].y += 10; changed(); 0`);
    await btn("이미지 표시");
    it = await item(n);
    if (it.cx !== shown0.cx + 15 || it.cy !== shown0.cy + 10 || JSON.stringify(it.bends || null) !== JSON.stringify((shown0.bends || null) && shown0.bends.map(([a, b]) => [a + 15, b + 10]))
      || "hidden_card" in it || !(await parts(n)).startsWith("rect")) throw new Error("사진 표시로 되살린 자리: " + JSON.stringify([shown0, it]));
    await btn("지시선 자동");
    if ("bends" in (await item(n))) throw new Error("지시선 자동이 되지 않았습니다");
    await saved();
    // 8) 만든 그림도 카드 방식이다(서버 이미지 생성 성공). 시험한 설비를 지우고 번호 방식으로 돌아간다.
    if (!(await (await fetch(new URL("/api/render", url), { method: "POST" })).json()).ok) throw new Error("이미지 생성 실패");
    if ((await serverLayout()).style !== "card") throw new Error("표시 방식이 저장되지 않았습니다");
    await key("Delete", "Delete", 46);
    await setStyle("dot");
    await saved();
    if ((await evaluate("S.layout.items.length")) !== n || (await serverLayout()).style !== "dot") throw new Error("뒷정리");
  });

  // 서버에 연결하지 못하면 알리고, 연결되면 스스로 다시 저장한다.
  await check("save_failure_notice_and_retry", async () => {
    await until("document.getElementById('status').textContent === '저장됨'", "앞선 저장");
    await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
    try {
      await evaluate("S.layout.items[1].x += 7; changed(); 0");
      await until("!document.getElementById('offline').hidden && document.getElementById('status').classList.contains('bad')", "저장 실패 안내");
      await shot("_offline");
    } finally {
      await send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
    }
    await until("document.getElementById('offline').hidden && document.getElementById('status').textContent === '저장됨'", "다시 저장", 12000);
    await savedAs(await evaluate("JSON.parse(JSON.stringify(S.layout.items))"), "연결된 뒤의 배치");
  });
  // 저장 단추 앞의 배치 저장(flushSave)은 바뀐 배치가 있을 때만 한다(2026-12-02 반응 지연 점검). 저장 요청이 가는 사이에 또 바꾸면
  // 앞선 응답이 '저장할 것 없음'으로 덮지 않아, 400ms 타이머 전에 부른 flushSave 도 마지막 변경을 저장한다(saveSeq)
  await check("flush_save_only_when_changed", async () => {
    await until("!unsaved", "앞선 저장");
    const r = await evaluate(`(async () => {
      const f0 = window.fetch, posts = []; let gate = null;
      window.fetch = (u, o) => {
        if (String(u).startsWith("/api/layout") && o && o.method === "POST") {
          posts.push(JSON.parse(o.body).items[1].x);
          if (posts.length === 1) return new Promise((res) => { gate = () => res(f0(u, o)); });
        }
        return f0(u, o);
      };
      const x0 = S.layout.items[1].x, out = {};
      try {
        await flushSave(); out.idle = posts.length;                 // 바뀐 것이 없으면 보내지 않는다
        S.layout.items[1].x = x0 + 3; changed(); const first = save();   // 저장 요청이 가는 중에
        S.layout.items[1].x = x0 + 6; changed(); clearTimeout(saveTimer);   // 또 바꾼다(400ms 타이머가 돌기 전에 부른 것과 같게 타이머는 끈다)
        while (!gate) await new Promise((res) => setTimeout(res, 5));
        gate(); await first;                                        // 앞선 응답이 온다
        out.after = unsaved;
        await flushSave(); out.posts = posts.slice(); out.left = unsaved;
      } finally {
        window.fetch = f0;
        S.layout.items[1].x = x0; changed(); await flushSave();
      }
      out.x0 = x0;
      return out; })()`);
    const want = { idle: 0, after: true, posts: [r.x0 + 3, r.x0 + 6], left: false, x0: r.x0 };
    if (JSON.stringify(r) !== JSON.stringify(want)) throw new Error("flushSave: " + JSON.stringify([r, want]));
    await until("!unsaved", "되돌린 배치 저장");
  });
  // 서버의 배치가 바뀐 뒤 다시 불러오면 없는 번호의 선택을 버린다(2026-12-02: flushSave 가 바뀐 배치가 있을 때만 저장하면서 드러났다.
  // 다른 창이 저장했거나 서버가 표시를 지우면 고른 표시를 그리다 멈춰 수정 창 '저장'이 닫히지 않았다)
  await check("load_drops_missing_selection", async () => {
    await until("!unsaved", "앞선 저장");
    const keep = await evaluate(`JSON.stringify({ zones: S.layout.zones, items: S.layout.items, card: S.layout.card || null, fit: S.layout.fit || null,
      style: styleOf(), leader: leaderOf(), elements: S.layout.elements, margin: margin() })`);
    const post = async (body) => (await (await fetch(new URL("/api/layout", url), { method: "POST", headers: { "Content-Type": "application/json" }, body })).json()).ok;
    try {
      await evaluate("selectItems(S.layout.items.map((it, i) => i)); 0");
      const one = JSON.parse(keep);
      one.items = one.items.slice(0, 1);
      if (!(await post(JSON.stringify(one)))) throw new Error("서버 배치 바꾸기");
      const got = await evaluate("(async () => { await load(false); return JSON.stringify([S.layout.items.length, selItems()]); })()");
      if (got !== "[1,[0]]") throw new Error("다시 불러온 뒤 배치·선택: " + got);
    } finally {
      await post(keep);
      await evaluate("(async () => { await load(false); select(null); return 0; })()");
    }
  });
  // 저장류 단추(주 실행 단추)의 처리 중 표시(2026-12-02 사용자 점검: 첫 클릭이 무시된 것처럼 보여 두 번 눌렀다): 누르면 바로 막고,
  // 0.2초가 넘으면 '저장 중…', 다시 눌러도 요청을 또 보내지 않으며, 요청이 끝나면 원래 이름으로 푼다
  // (스스로 막는 처리가 없는 범례 창 '저장'으로 본다)
  await check("save_button_busy", async () => {
    await evaluate("document.getElementById('lgBtn').click(); 0");
    await until("document.getElementById('legendDlg').open", "범례 창");
    await new Promise((r) => setTimeout(r, 500));                         // 창을 열며 보낸 요청(미리 보기)이 끝나게
    await evaluate(`(() => { const f0 = window.fetch; window.__f0 = f0; window.__lgPosts = 0; window.__gate = null;
      window.fetch = (u, o) => {
        if (String(u).split("?")[0] === "/api/legend" && o && o.method === "POST") {
          window.__lgPosts++;
          return new Promise((res) => { window.__gate = () => res(f0(u, o)); });
        }
        return f0(u, o);
      }; return 0; })()`);
    try {
      const [x, y] = await center("#lgSave");
      await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 });
      if ((await evaluate("document.getElementById('lgSave').getAttribute('aria-busy')")) !== "true") throw new Error("누른 즉시 막지 않았습니다");
      await until("document.getElementById('lgSave').textContent === '저장 중…'", "0.2초 뒤 '저장 중…'");
      await evaluate("document.getElementById('lgSave').click(); 0");          // 처리 중에 다시 누름(키보드 Enter 와 같은 click)
      await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 });
      await new Promise((r) => setTimeout(r, 200));
      if ((await evaluate("window.__lgPosts")) !== 1) throw new Error("처리 중에 다시 눌러 요청을 또 보냈습니다: " + (await evaluate("window.__lgPosts")));
      await evaluate("window.__gate(); 0");
      await until("!document.getElementById('legendDlg').open", "저장하고 닫힘", 20000);
      await until("!document.getElementById('lgSave').hasAttribute('aria-busy') && document.getElementById('lgSave').textContent === '저장'", "처리 중 표시 풀기", 20000);
    } finally {
      await evaluate("window.fetch = window.__f0; if (window.__gate) window.__gate(); if (document.getElementById('legendDlg').open) document.getElementById('legendDlg').close(); 0");
    }
  });

  // 설비 정보 창: 신규 수량 합계가 견적서 수량과 다르면 합계 옆에 주황 '!'를 두고, 마우스를 대면 견적서·도면의 신규·기존을 두 칸으로 보인다
  // (2026-12-02 사용자 요청: 전에는 표 아래 문구 줄 "견적서 수량 N대 / 신규 수량 합계 M대"). 같으면 표시가 없다
  await check("equipment_quote_quantity", async () => {
    await until("quoteQty.data_collector != null", "견적서 수량 받기", 30000);
    const quote = await evaluate("quoteQty.data_collector");
    await evaluate(`document.querySelector('#eqList .eq[data-eq="data_collector"] .nm').click(); 0`);
    await until("document.getElementById('eqDlg').open", "설비 정보 창");
    if (!(await evaluate("document.getElementById('eqQuote').hidden"))) throw new Error("견적서와 같은데 '!'가 보입니다");
    const old = await evaluate("+document.getElementById('eqSumOld').textContent");
    await evaluate(`(() => { const i = document.querySelector('#eqQty input[data-kind="new"]'); i.value = +i.value + 5; i.dispatchEvent(new Event("input", { bubbles: true })); return 0; })()`);
    const mark = await evaluate(`(() => { const m = document.getElementById('eqQuote'); m.scrollIntoView({ block: "center" }); const r = m.getBoundingClientRect(), s = getComputedStyle(m);
      return [m.hidden, m.textContent, r.width > 0, s.borderRadius, m.closest('th') && m.closest('tfoot') ? 1 : 0, r.x + r.width / 2, r.y + r.height / 2]; })()`);
    if (mark[0] || mark[1] !== "!" || !mark[2] || mark[3] !== "50%" || !mark[4]) throw new Error("다를 때의 '!' 표시: " + JSON.stringify(mark));
    await mouse("mouseMoved", mark[5], mark[6], { button: "none", buttons: 0 });
    const hit = await evaluate(`(() => { const e = document.elementFromPoint(${mark[5]}, ${mark[6]}); return e ? (e.id || e.className || e.tagName) : null; })()`);
    if (hit !== "eqQuote") throw new Error("'!' 위를 다른 요소가 덮습니다: " + hit);
    try { await until("!!document.querySelector('.richTip.qcmp')", "마우스를 대면 툴팁", 3000); }
    catch (e) {                                                         // 진단: 마우스가 닿았는지(:hover), 직접 보낸 이벤트로는 뜨는지
      const d = await evaluate(`(() => { const m = document.getElementById('eqQuote'), hov = m.matches(':hover');
        let err = ""; try { m.dispatchEvent(new PointerEvent('pointerenter')); } catch (x) { err = String(x); }
        return [hov, !!document.querySelector('.richTip.qcmp'), err, typeof richTip]; })()`);
      throw new Error(e.message + " " + JSON.stringify(d));
    }
    const tip = await evaluate("[...document.querySelectorAll('.richTip.qcmp > *')].map((x) => x.textContent)");
    const want = ["견적서", "도면", "- 신규 " + quote + "대", "- 신규 " + (quote + 5) + "대", "- 기존 0대", "- 기존 " + old + "대", "견적서와 다릅니다."];
    if (JSON.stringify(tip) !== JSON.stringify(want)) throw new Error("툴팁 내용: " + JSON.stringify(tip));
    await shot("_eq_quote_tip");
    await mouse("mouseMoved", mark[5] + 200, mark[6] - 200, { button: "none", buttons: 0 });
    await until("!document.querySelector('.richTip')", "마우스를 떼면 툴팁 닫힘");
    await evaluate("document.getElementById('eqClose').click(); 0");
  });

  // 라이브러리 사진 고르기: 이름이 같은 폴더의 사진이 앞에 나오고, 누르면 그 설비의 그림이 된다(test_ui 가 시험용 라이브러리를 만든다)
  // 설비 추가 창의 명칭 ▼(자주 쓰는 설비, 2026-11-27 시연 회의): 라이브러리 이름이 목록에 있고, 고르면 그 이름의 라이브러리 사진을 골라 둔다.
  // 저장하지 않고 닫는다(시험 작업 폴더에는 다른 고객사가 없어 값 채우기는 단위 테스트 test_library.TestPresets 에서 본다)
  await check("equipment_presets_pick", async () => {
    // 앞서 연 창이 남긴 목록을 비우고 연다: 목록이 다시 찬 뒤에야 이번 loadPresets 가 끝난 것이다(2026-12-03, Edge 에서 늦게 온 응답이
    // 아래에서 바꿔 넣은 eqPresets 를 덮었다)
    await evaluate("document.getElementById('eqPresets').innerHTML = ''; openEquipment(null); 0");
    await until("document.getElementById('eqDlg').open && document.getElementById('eqName').getAttribute('list') === 'eqPresets' && document.querySelectorAll('#eqPresets option').length > 0", "자주 쓰는 설비 목록");
    await evaluate(`(() => { const i = document.getElementById("eqName"); i.value = "데이터 수집장치"; i.dispatchEvent(new Event("input", { bubbles: true })); return 0; })()`);
    const got = await evaluate("[eqPending && eqPending.lib, !!document.querySelector('#eqPic img'), document.getElementById('eqMsg').textContent]");
    if (got[0] !== "데이터 수집장치/1.png" || !got[1] || !got[2].includes("이미지를 선택했습니다")) throw new Error("고른 설비의 그림: " + JSON.stringify(got));
    // 빈 칸과 자동으로 채운 그대로인 칸만 채운다(2026-12-02 사용자 점검: 모델명이 두 번 들어간 것처럼 보였다). 이미 입력한 칸은 두고 알리며, 명칭 글자를
    // 칠 때마다 다시 채우지 않는다. 값이 다른 고객사가 여럿이면 '값 출처'에서 고른다(시험 작업 폴더에는 다른 고객사가 없어 목록을 바꿔 넣는다)
    await evaluate(`(() => { const v = (m, p, k, s) => ({ group: S.groups[0][0], subgroup: S.groups[0][1], model: m, unit_price: p, maker: k, spec: s });
      eqPresets = [{ name: "시험 프리셋", count: 2, pick: null, values: v("M-1", 100, "가사", "규격1"),
        sources: [{ company: "가", values: v("M-1", 100, "가사", "규격1") }, { company: "나", values: v("M-2", 200, "나사", "규격2") }] }];
      eqAuto = {}; eqPresetKey = "";
      for (const id of ["eqMaker", "eqSpec"]) document.getElementById(id).value = "";
      document.getElementById("eqPrice").value = 0; document.getElementById("eqModel").value = "MINE";
      const i = document.getElementById("eqName");
      for (const x of ["시험 프리셋", "시험 프리셋 "]) { i.value = x; i.dispatchEvent(new Event("input", { bubbles: true })); } return 0; })()`);
    const fields = () => evaluate(`["eqModel", "eqPrice", "eqMaker", "eqSpec"].map((id) => document.getElementById(id).value)
      .concat([String(document.getElementById("eqPresetFrom").hidden), String(document.getElementById("eqPresetFrom").options.length), document.getElementById("eqMsg").textContent])`);
    const from = (i) => evaluate(`(() => { const s = document.getElementById("eqPresetFrom"); s.value = "${i}"; s.dispatchEvent(new Event("change")); return 0; })()`);
    let f = await fields();
    if (f.slice(0, 6).join("|") !== "MINE|100|가사|규격1|false|2" || !f[6].includes("이미 입력한 칸(모델명)")) throw new Error("빈 칸만 채우기: " + JSON.stringify(f));
    await from(1);
    f = await fields();
    if (f.slice(0, 4).join("|") !== "MINE|200|나사|규격2" || !f[6].includes("나의 값")) throw new Error("값 출처 바꾸기: " + JSON.stringify(f));
    await evaluate(`document.getElementById("eqMaker").value = "직접"; 0`);
    await from(0);
    f = await fields();
    if (f.slice(0, 4).join("|") !== "MINE|100|직접|규격1" || !f[6].includes("이미 입력한 칸(모델명·제조사)")) throw new Error("손으로 고친 칸 두기: " + JSON.stringify(f));
    await evaluate("document.getElementById('eqClose').click(); 0");
    await evaluate("openEquipment(S.equipment[0].id); 0");                       // 고칠 때는 목록을 붙이지 않는다
    if (await evaluate("document.getElementById('eqName').hasAttribute('list')")) throw new Error("설비 정보 창에 자주 쓰는 설비 목록이 붙었습니다");
    await evaluate("document.getElementById('eqClose').click(); 0");
  });
  await check("equipment_library_pick", async () => {
    await evaluate(`document.querySelector('#eqList .eq[data-eq="data_collector"] .nm').click(); 0`);
    await until("document.getElementById('eqDlg').open && !document.getElementById('eqLibBtn').hidden", "설비 정보 창");
    await evaluate("document.getElementById('eqLibBtn').click(); 0");
    await until("document.querySelectorAll('#eqLibList button').length === 2", "라이브러리 목록");
    const first = await evaluate("[document.querySelector('#eqLibList button').className, document.querySelector('#eqLibList button').title]");
    if (first[0] !== "hit" || first[1] !== "데이터 수집장치/1.png") throw new Error("이름이 같은 사진이 앞에 오지 않습니다: " + JSON.stringify(first));
    await until("document.querySelector('#eqLibList img').naturalWidth > 0", "라이브러리 사진 보기");
    // 찾기 칸(2026-11-30): 글자와 비슷한 이름만 보인다. 아이콘 폴더(NAS)가 없으면 아이콘 추가 줄은 숨긴다(test_ui 는 사진 폴더만 준다)
    if (!(await evaluate("document.getElementById('eqLibAdd').hidden"))) throw new Error("아이콘 폴더가 없는데 아이콘 추가가 보입니다");
    const typeFind = (v) => evaluate(`(() => { const f = document.getElementById('eqLibFind'); f.value = ${JSON.stringify(v)};
      f.dispatchEvent(new Event("input", { bubbles: true })); })(); 0`);
    await typeFind("plc");
    await until("document.querySelectorAll('#eqLibList button').length === 1 && document.querySelector('#eqLibList button').title === 'PLC.png'", "이름으로 찾기");
    await typeFind("");
    await until("document.querySelectorAll('#eqLibList button').length === 2 && document.querySelector('#eqLibList button').className === 'hit'", "찾기 지우기");
    await evaluate("document.querySelector('#eqLibList button').click(); 0");
    await until("document.getElementById('eqMsg').textContent.includes('라이브러리 이미지로 바꿨습니다')", "라이브러리 사진 고르기");
    if (!(await evaluate("S.equipment.find((e) => e.id === 'data_collector').has_image"))) throw new Error("그림이 정해지지 않았습니다");
    await evaluate("document.getElementById('eqClose').click(); 0");
    return "고른 사진: 데이터 수집장치/1.png";
  });

  // 설비 정보 창: 추가, 수량 조정, 그림 올리기·내려받기, 삭제
  await check("equipment_add_edit_image_delete", async () => {
    const setVal = (selector, v) => evaluate(`(() => { const i = document.querySelector(${JSON.stringify(selector)}); i.value = ${JSON.stringify(v)};
      i.dispatchEvent(new Event("input", { bubbles: true })); return 0; })()`);
    const click = (selector) => evaluate(`document.querySelector(${JSON.stringify(selector)}).click(); 0`);
    const n0 = await evaluate("S.equipment.length");
    await click("#eqAdd");
    await setVal("#eqName", "시험 설비");
    await setVal("#eqPrice", "1500000");
    await setVal('#eqQty input[data-kind="new"]', "2");
    if (await evaluate("document.getElementById('eqSumNew').textContent") !== "2") throw new Error("수량 합계가 맞지 않습니다");
    // 저장 중에는 단추를 막아 연달아 눌러도 한 번만 추가한다. 추가하면 수정처럼 창을 닫고 알린다(2026-12-02 사용자 점검: 추가 뒤 같은 창이
    // '설비 정보'로 다시 열려 첫 저장이 무시된 것처럼 보였다)
    await evaluate("document.getElementById('eqSave').click(); document.getElementById('eqSave').click(); 0");
    await until("S.equipment.length === " + (n0 + 1) + " && !document.getElementById('eqDlg').open && document.getElementById('notice').textContent.includes('시험 설비')", "설비 추가");
    await sleep(500);
    if ((await evaluate("S.equipment.length")) !== n0 + 1) throw new Error("저장을 연달아 눌러 두 번 추가했습니다");
    const id = await evaluate(`S.equipment.find((e) => e.name === "시험 설비").id`);
    const row = await evaluate(`document.querySelector('#eqList .eq[data-eq="${id}"]').textContent`);
    if (!row.includes("시험 설비") || !row.includes("신규 0/2")) throw new Error("목록 표시: " + row);
    await evaluate(`openEquipment(${JSON.stringify(id)}); 0`);
    await until("document.getElementById('eqDlg').open && document.getElementById('eqTitle').textContent === '설비 정보'", "추가한 설비 열기");
    // 그림 올리기
    const png = join(profile, "eq.png");
    writeFileSync(png, Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64"));
    const { root } = await send("DOM.getDocument");
    const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#eqFile" });
    await send("DOM.setFileInputFiles", { nodeId, files: [png] });
    await until(`S.equipment.find((e) => e.id === "${id}").has_image && !!document.querySelector("#eqPic img") && !document.getElementById("eqDown").hidden`, "그림 올리기");
    await shot("_equipment");
    // 그림 내려받기: 설비 명칭을 파일 이름으로 보낸다
    const res = await fetch(new URL(await evaluate("document.getElementById('eqDown').getAttribute('href')"), url));
    const cd = res.headers.get("content-disposition") || "";
    if (!res.ok || !cd.startsWith("attachment") || !cd.includes(encodeURIComponent("시험 설비") + ".png")) throw new Error("내려받기 응답: " + res.status + " " + cd);
    await click("#eqClose");
    // 견적서에서 온 설비는 모델명·단가가 잠겨 있고 명칭(문서 표기)과 수량은 바꿀 수 있다. 견적서의 명칭은 따로 남는다.
    await click('#eqList .eq[data-eq="data_collector"] .nm');
    if (!(await evaluate("document.getElementById('eqDlg').open && document.getElementById('eqModel').disabled && document.getElementById('eqPrice').disabled && !document.getElementById('eqName').disabled")))
      throw new Error("견적서 설비의 잠금: 명칭만 열려 있어야 합니다");
    const proc = await evaluate("S.processes[0]");
    const quoted = await evaluate("document.getElementById('eqName').value");
    await setVal("#eqName", quoted + " 시험");
    await setVal('#eqQty input[data-kind="existing"]', "3");
    await click("#eqSave");
    await until(`!document.getElementById("eqDlg").open && S.equipment.find((e) => e.id === "data_collector").by_process.existing[${JSON.stringify(proc)}] === 3`, "수량 저장");
    const renamed = await evaluate(`(() => { const e = S.equipment.find((x) => x.id === "data_collector"); return [e.name, e.quote_name]; })()`);
    if (renamed[0] !== quoted + " 시험" || renamed[1] !== quoted) throw new Error("견적서 설비 명칭 바꾸기: " + JSON.stringify(renamed));
    await click('#eqList .eq[data-eq="data_collector"] .nm');
    if (!(await evaluate(`document.getElementById("eqSrc").textContent.includes("견적서의 명칭: " + ${JSON.stringify(quoted)})`))) throw new Error("견적서의 명칭을 보이지 않습니다");
    await setVal("#eqName", quoted);                 // 견적서 표기로 되돌린다(뒤 점검은 원래 명칭을 쓴다)
    await click("#eqSave");
    await until(`!document.getElementById("eqDlg").open && S.equipment.find((e) => e.id === "data_collector").quote_name === ""`, "명칭 되돌리기");
    // 도면에 놓은 뒤 설비를 삭제하면 표시도 함께 사라진다.
    const at = await center("#stage");
    await evaluate(`(() => { const dt = new DataTransfer(); dt.setData("text/plain", JSON.stringify({ eq: "${id}", kind: "new" }));
      svg.dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: dt, clientX: ${at[0]}, clientY: ${at[1]} })); return 0; })()`);
    await click(`#eqList .eq[data-eq="${id}"] .nm`);
    await click("#eqDelete");
    await until(`S.equipment.length === ${n0} && !S.layout.items.some((it) => it.eq === "${id}") && !document.getElementById("eqDlg").open`, "설비 삭제");
    const st = await (await fetch(new URL("/api/state", url))).json();
    if (st.equipment.some((e) => e.id === id) || st.layout.items.some((it) => it.eq === id)) throw new Error("서버에 삭제가 반영되지 않았습니다");
    if (!(await evaluate("document.getElementById('undo').disabled"))) throw new Error("삭제 뒤에는 실행 취소 이력을 비워야 합니다");
    // 새 설비도 저장 전에 그림을 고르고, 저장하면 추가와 그림 올리기가 한 번에 된다(2026-11-24 사용자 요청)
    await click("#eqAdd");
    if (await evaluate("document.getElementById('eqUp').hidden")) throw new Error("새 설비 창에 그림 고르기가 없습니다");
    await setVal("#eqName", "그림 먼저 설비");
    await setVal('#eqQty input[data-proc="-"][data-kind="existing"]', "2");      // 공정 없음(사무실 등) 줄
    const { root: r2 } = await send("DOM.getDocument");
    const { nodeId: n2 } = await send("DOM.querySelector", { nodeId: r2.nodeId, selector: "#eqFile" });
    await send("DOM.setFileInputFiles", { nodeId: n2, files: [png] });
    await until("!!document.querySelector('#eqPic img') && eqPending && !!eqPending.file", "저장 전 그림 고르기");
    if (await evaluate("S.equipment.length") !== n0) throw new Error("저장 전에 설비가 생겼습니다");
    await click("#eqSave");
    await until(`S.equipment.some((e) => e.name === "그림 먼저 설비" && e.has_image) && !document.getElementById("eqDlg").open
      && document.getElementById("notice").textContent.includes("이미지도 업로드했습니다")`, "추가와 그림 한 번에");
    if (await evaluate(`S.equipment.find((e) => e.name === "그림 먼저 설비").by_process.existing["-"]`) !== 2) throw new Error("공정 없음 수량");
    const id2 = await evaluate(`S.equipment.find((e) => e.name === "그림 먼저 설비").id`);
    await evaluate(`openEquipment(${JSON.stringify(id2)}); 0`);
    await click("#eqDelete");
    await until(`S.equipment.length === ${n0} && !S.equipment.some((e) => e.id === "${id2}")`, "시험 설비 지우기");
  });

  // 관리 창: 삭제한 설비 복원, 기준정보 백업으로 되돌리기
  await check("manage_restore_equipment_and_backup", async () => {
    const names = () => evaluate("S.equipment.map((e) => e.name)");
    const n0 = (await names()).length;
    await evaluate("document.getElementById('manageBtn').click(); 0");
    await until("document.getElementById('manageDlg').open && document.querySelectorAll('#mgBackups button').length > 0", "관리 창");
    const removed = await evaluate(`[...document.querySelectorAll("#mgRemoved li")].map((li) => li.textContent)`);
    if (!removed.some((x) => x.includes("시험 설비") && x.includes("복원"))) throw new Error("삭제한 설비 목록: " + removed.join(" | "));
    await shot("_manage");
    await evaluate(`[...document.querySelectorAll("#mgRemoved li")].find((li) => li.textContent.includes("시험 설비")).querySelector("button").click(); 0`);
    await until("S.equipment.some((e) => e.name === '시험 설비')", "설비 복원");
    if ((await names()).length !== n0 + 1) throw new Error("되살린 뒤 설비 수: " + (await names()).length);
    if (!(await evaluate("S.equipment.find((e) => e.name === '시험 설비').manual && S.equipment.find((e) => e.name === '시험 설비').has_image"))) throw new Error("되살린 설비의 값이 다릅니다");
    // 가장 오래된 백업(첫 변경 전)으로 되돌리면 시험 설비가 없고 수집장치의 기존 수량도 처음 값이다.
    await until("!document.getElementById('manageMsg').textContent.includes('의 상태로 복원')", "안내 문구");
    await evaluate(`[...document.querySelectorAll("#mgBackups button")].pop().click(); 0`);
    await until("!S.equipment.some((e) => e.name === '시험 설비') && document.getElementById('manageMsg').textContent.includes('의 상태로 복원했습니다')", "백업으로 되돌리기");
    const dc = await evaluate("S.equipment.find((e) => e.id === 'data_collector').qty_existing");
    if (dc !== 1) throw new Error("되돌린 뒤 수집장치 기존 수량: " + dc);
    await evaluate("document.getElementById('manageClose').click(); 0");
  });

  // 5. 설비 색상: 색 견본·색상 코드로 신규·기존 색을 정한다. 빨간색 계열은 적용할 수 없다.
  await check("color_dialog", async () => {
    const type = (id, text) => evaluate(`(() => { const i = document.getElementById("${id}"); i.focus(); i.value = "${text}";
      i.dispatchEvent(new Event("input", { bubbles: true })); i.blur(); return 0; })()`);
    await evaluate("document.getElementById('colorBtn').click(); 0");
    if (!(await evaluate("document.getElementById('colorDlg').open"))) throw new Error("색 선택 창이 열리지 않았습니다");
    const shown = await evaluate("[document.getElementById('hexExisting').value, document.getElementById('hexNew').value]");
    if (shown[0] !== "#2E75B6" || shown[1] !== "#7030A0") throw new Error("현재 색 표시: " + shown);
    // 기존 색을 색 견본으로 바꾼다.
    await evaluate(`document.querySelector('input[name="ctarget"][value="existing"]').click(); 0`);
    const sw = await evaluate(`(() => { const b = document.querySelectorAll("#swatches .sw")[12 * 4 + 6]; b.click(); return b.dataset.hex; })()`);
    if (await evaluate("document.getElementById('hexExisting').value") !== sw) throw new Error("견본을 눌러도 기존 색이 바뀌지 않았습니다");
    // 신규 색에 빨간색을 넣어도 막지 않고, 칸 바로 옆에 작은 알림을 띄운다(2026-12-02 사용자 결정)
    await type("hexNew", "#FF0000");
    const redPick = await evaluate(`(() => { const n = document.querySelector('#colorDlg .sideNote'), h = document.getElementById('hexNew').getBoundingClientRect();
      return [document.getElementById('colorApply').disabled, !!n && n.textContent.includes('빨간색'), n ? Math.round(n.getBoundingClientRect().left - h.right) : -1]; })()`);
    if (redPick[0] || !redPick[1] || redPick[2] < 0 || redPick[2] > 20) throw new Error("빨간색 고르기: " + JSON.stringify(redPick));
    await type("hexNew", "12");
    if (!(await evaluate("document.getElementById('colorApply').disabled"))) throw new Error("형식이 틀린 코드인데 적용할 수 있습니다");
    await type("hexNew", "#00b050");
    await shot("_color");
    await evaluate("document.getElementById('colorApply').click(); 0");
    await until("!document.getElementById('colorDlg').open", "색 적용");
    const st = await (await fetch(new URL("/api/state", url))).json();
    if (st.new_color !== "#00B050" || st.existing_color !== sw) throw new Error("저장된 색: " + st.new_color + ", " + st.existing_color);
    const stroke = await evaluate(`(() => { const i = S.layout.items.findIndex((it, n) => it.kind === "new" && !selItems().includes(n));
      return document.querySelector('[data-item="' + i + '"] circle').getAttribute("fill"); })()`);
    if (stroke !== "#00B050") throw new Error("도면의 신규 장비 색: " + stroke);
    // 사용자가 고른 빨간색은 서버도 받는다(2026-12-02 사용자 결정). 확인한 뒤 원래 색으로 되돌린다
    const red = await (await fetch(new URL("/api/color", url), { method: "POST", body: JSON.stringify({ new: "#E00000" }) })).json();
    if (red.ok !== true || red.new_color !== "#E00000") throw new Error("서버가 빨간색을 거부했습니다: " + JSON.stringify(red));
    if ((await (await fetch(new URL("/api/color", url), { method: "POST", body: JSON.stringify({ new: "#00B050" }) })).json()).ok !== true) throw new Error("색 되돌리기");
  });

  // 꾸밈 요소(제목, 신규·기존 범례, 설치 장비 목록)와 기본 여백: 도면 둘레의 여백에 놓고 옮기며, 만든 그림에 그대로 들어간다.
  await check("elements_and_margin_wysiwyg", async () => {
    const els = () => evaluate("JSON.parse(JSON.stringify(S.layout.elements))");
    const pick = (value) => evaluate(`(() => { const s = document.getElementById("addEl"); s.value = "${value}"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    const saved = () => until("document.getElementById('status').textContent === '저장됨' && !unsaved", "저장");
    const start = await els();
    if (start.length !== 1 || start[0].type !== "key") throw new Error("처음에는 신규·기존 범례 하나가 있어야 합니다: " + JSON.stringify(start));
    await until(`!!document.querySelector('[data-el="0"]').getAttribute("href")`, "신규·기존 범례 그림");
    // 여백 버튼은 없고, 도면 둘레에 기본 여백(도면 긴 변의 15%, 최소 80)이 있는 흰 캔버스가 있다.
    // 없앤 단추가 다시 생기지 않는다(2026-12-01 사용자 지시로 뺀 것: 설비 표 머리 '설치 위치', '장소별 배치' 창, 집계 포인트 '선택 해제',
    // 수정 창 '선택 상자 자동 자리'·'새 창으로 띄우기', 표준연계 창 '새 창으로 띄우기', 설비 색상 창 R·G·B 칸)
    if (await evaluate("['marginBtn', 'modeZone', 'applyQty', 'locBtn', 'roomDlg', 'roomBtn', 'colZoneClear', 'colAutoSel', 'hwBtn', 'stdOpen', 'cR', 'cG', 'cB', 'addDlg'].some((id) => !!document.getElementById(id))"))
      throw new Error("없앤 기능의 단추가 남아 있습니다");
    const size = await evaluate("[S.drawing.w, S.drawing.h]");
    const m = Math.max(80, Math.round(0.15 * Math.max(...size)));
    if (JSON.stringify(await evaluate("ws")) !== JSON.stringify([-m, -m, size[0] + m, size[1] + m])) throw new Error("기본 여백: " + JSON.stringify([await evaluate("ws"), m]));
    const vb = await evaluate("['x', 'y', 'width', 'height'].map((k) => +outRect.getAttribute(k)).join(' ')");
    if (vb !== `0 0 ${size[0]} ${size[1]}`) throw new Error("놓은 것이 없을 때의 그림 영역은 도면이어야 합니다: " + vb);
    // 설치 위치도 도구는 머리줄이 아니라 가운데 도구 줄에 있다.
    if (!(await evaluate("['style', 'cardSize', 'cardAuto', 'addEl', 'render', 'undo'].every((id) => !!document.getElementById(id).closest('#tools'))"))) throw new Error("설치 위치도 도구가 도구 줄에 없습니다");
    // 검증 결과는 기본으로 보이지 않고 머리 줄의 "확인 필요"를 누르면 그 아래에 뜬다(2026-11-26 사용자 요청). Esc 로 닫는다
    if (!(await evaluate("document.getElementById('checkPop').hidden && !document.getElementById('sumCheck').hidden"))) throw new Error("검증 결과가 처음부터 보입니다");
    await evaluate("document.getElementById('sumCheck').click(); 0");
    const pop = await evaluate(`(() => { const p = document.getElementById("checkPop"), b = document.getElementById("sumCheck").getBoundingClientRect(), r = p.getBoundingClientRect();
      return { shown: !p.hidden && r.height > 0, below: r.top >= b.bottom, items: document.querySelectorAll("#checks li").length }; })()`);
    if (!pop.shown || !pop.below || !pop.items) throw new Error("검증 결과 창: " + JSON.stringify(pop));
    await key("Escape", "Escape", 27);
    if (!(await evaluate("document.getElementById('checkPop').hidden"))) throw new Error("Esc 로 검증 결과가 닫히지 않습니다");
    // 실행 취소·다시 실행 단추는 보이지 않는다(Ctrl+Z·Ctrl+Y, 2026-11-26 사용자 요청)
    if (await evaluate("['undo', 'redo', 'hwUndo', 'hwRedo'].some((id) => document.getElementById(id).getClientRects().length > 0)")) throw new Error("실행 취소 단추가 보입니다");
    // 제목과 설치 장비 목록을 배치하는다.
    await pick("text");
    await pick("list");
    await saved();
    let now = await els();
    if (now.length !== 3 || now[1].type !== "text" || now[2].type !== "list") throw new Error("도면 요소: " + JSON.stringify(now));
    if (now[1].y >= 0 || now[2].y < size[1]) throw new Error("제목은 도면 위, 목록은 도면 아래 여백에 놓여야 합니다: " + JSON.stringify(now));
    await until(`[...document.querySelectorAll("[data-el]")].every((n) => !!n.getAttribute("href"))`, "요소 그림");
    // 제목 글자를 고치면 그림과 크기가 바뀐다.
    const c1 = await center('[data-el="1"]');
    await mouse("mousePressed", c1[0], c1[1]); await mouse("mouseReleased", c1[0], c1[1], { buttons: 0 });
    const w0 = await evaluate("S.element_boxes[1].w");
    await evaluate(`(() => { const i = document.getElementById("elText"); i.value = "주요 장비 설치 위치도 (시험)"; i.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await until("S.element_boxes[1] && S.element_boxes[1].w > " + w0, "제목 크기 갱신");
    await evaluate(`[...document.querySelectorAll("#sel button")].find((b) => b.textContent === "크게").click(); 0`);
    await saved();
    if (!((await els())[1].size > now[1].size)) throw new Error("글자가 커지지 않았습니다");
    // 끌어 옮기면 좌표가 바뀌고 실행 취소된다.
    const before = (await els())[1];
    const c = await center('[data-el="1"]');
    const scale = (await evaluate("svg.getScreenCTM().a"));
    await dragMouse(c, [c[0] + 60, c[1] + 6]);
    const moved = (await els())[1];
    if (Math.abs(moved.x - before.x - 60 / scale) > 2 || Math.abs(moved.y - before.y - 6 / scale) > 2) throw new Error("요소 이동: " + JSON.stringify([before, moved, scale]));
    await key("KeyZ", "z", 90, CTRL);
    if ((await els())[1].x !== before.x) throw new Error("요소 이동을 실행 취소하지 못했습니다");
    await key("KeyY", "y", 89, CTRL);
    await saved();
    await shot("_elements");
    // 화면에 보이는 요소 그림은 서버가 그린 것이고, 만든 그림에는 여백까지 들어간다.
    const st = await (await fetch(new URL("/api/state", url))).json();
    if (JSON.stringify(st.layout.elements) !== JSON.stringify(await els())) throw new Error("저장된 요소가 화면과 다릅니다");
    const hrefs = await evaluate(`[...document.querySelectorAll("[data-el]")].map((n) => n.dataset.img)`);
    if (JSON.stringify(hrefs) !== JSON.stringify(st.element_boxes.map((b) => "el/" + b.sig))) throw new Error("화면의 요소 그림이 서버의 것과 다릅니다");
    const made = await (await fetch(new URL("/api/render", url), { method: "POST" })).json();
    if (!made.ok) throw new Error("이미지 생성 실패");
    const png = new DataView(await (await fetch(new URL("/img/layout", url))).arrayBuffer());
    const dims = [png.getUint32(16), png.getUint32(20)], b = st.bounds.layout;
    if (dims[0] !== (b[2] - b[0]) * 3 || dims[1] !== (b[3] - b[1]) * 3 || !(b[1] < 0 && b[3] > size[1])) throw new Error("만든 그림의 크기: " + [dims, b]);
    // 요소를 지울 수 있다.
    const c0 = await center('[data-el="0"]');
    await mouse("mousePressed", c0[0], c0[1]); await mouse("mouseReleased", c0[0], c0[1], { buttons: 0 });
    await key("Delete", "Delete", 46);
    if ((await els()).length !== 2 || (await els())[0].type !== "text") throw new Error("요소 삭제");
    await key("KeyZ", "z", 90, CTRL);
    await saved();
    // 선택 항목의 "삭제" 단추를 실제 마우스로 눌러 지운다(2026-11-23 사용자 보고: 추가만 되고 삭제가 안 됨).
    // (1) 고르기만 한 제목, (2) 글자 칸을 고친 뒤 곧바로 "삭제"를 누른 제목.
    const delBtn = () => center('#sel button.danger');
    const pickEl = async (i) => { const p = await center(`[data-el="${i}"]`); await mouse("mousePressed", p[0], p[1]); await mouse("mouseReleased", p[0], p[1], { buttons: 0 }); };
    const clickAt = async ([x, y]) => { await mouse("mouseMoved", x, y, { button: "none", buttons: 0 }); await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 }); };
    const n0 = (await els()).length;
    await pickEl(1);
    if ((await evaluate("JSON.stringify(selected)")) !== '{"type":"el","index":1}') throw new Error("요소 고르기: " + await evaluate("JSON.stringify(selected)"));
    await clickAt(await delBtn());
    if ((await els()).length !== n0 - 1) throw new Error("삭제 단추로 지우지 못했습니다: " + JSON.stringify(await els()));
    await key("KeyZ", "z", 90, CTRL);
    await saved();
    await pickEl(1);
    const inp = await center("#elText");
    await clickAt(inp);
    await send("Input.insertText", { text: "가" });
    await clickAt(await delBtn());
    await until(`S.layout.elements.length === ${n0 - 1}`, "글자를 고친 뒤 삭제 단추로 지우기", 3000);
    await key("KeyZ", "z", 90, CTRL);
    await key("KeyZ", "z", 90, CTRL);
    await saved();
    if ((await els()).length !== n0) throw new Error("되돌리기: " + JSON.stringify(await els()));
    return "만든 그림 " + dims.join("×");
  });

  // 크기가 다른 도면으로 바꾸면 배치를 새 크기에 맞출지 묻고, 맞추면 좌표가 배율만큼 바뀐다.
  if (fixtures) await check("drawing_replace_rescale", async () => {
    await until("document.getElementById('status').textContent === '저장됨' || !unsaved", "앞선 저장");
    const before = await evaluate("JSON.parse(JSON.stringify({ items: S.layout.items, zones: S.layout.zones, w: S.drawing.w, h: S.drawing.h }))");
    const { root } = await send("DOM.getDocument");
    const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#file" });
    await send("DOM.setFileInputFiles", { nodeId, files: [join(fixtures, "drawing2.png")] });
    await until("document.getElementById('fitDlg').open", "도면 크기 확인 창", 20000);
    // 도면을 올리면 장소를 읽어 둔다(2026-12-02 사용자 결정: 설치 위치 창에서 '도면 읽기'를 먼저 누르지 않아도 고른다).
    // 이 도면(2배 그림)은 미리 읽어 두지 않았고, 점검 서버는 실제 Claude 대신 fake_rooms 로 읽는다(test_ui.py)
    await until("api('/api/rooms', undefined, true).then((r) => !!(r.found && r.found.rooms.length && r.found.size[0] === S.drawing.w))", "올린 도면의 장소 읽기", 20000);
    const text = await evaluate("document.getElementById('fitText').textContent");
    if (!text.includes(before.w + "×" + before.h) || !text.includes(before.w * 2 + "×" + before.h * 2)) throw new Error("크기 안내: " + text);
    await shot("_fit");
    await evaluate("document.getElementById('fitOk').click(); 0");
    const after = await evaluate("JSON.parse(JSON.stringify({ items: S.layout.items, zones: S.layout.zones, w: S.drawing.w }))");
    if (after.w !== before.w * 2) throw new Error("새 도면 너비: " + after.w);
    before.items.forEach((it, i) => { const a = after.items[i];
      if (a.x !== it.x * 2 || a.y !== it.y * 2) throw new Error("설비 좌표: " + JSON.stringify([it, a])); });
    before.zones.forEach((z, i) => { const a = after.zones[i];
      if (a.x !== z.x * 2 || a.w !== z.w * 2 || a.h !== z.h * 2) throw new Error("구역 좌표: " + JSON.stringify([z, a])); });
    await until("document.getElementById('status').textContent === '저장됨'", "맞춘 배치 저장");
    await key("KeyZ", "z", 90, CTRL);          // 맞추기 전으로 되돌릴 수 있다
    if ((await item(0)).x !== before.items[0].x) throw new Error("크기 맞춤을 실행 취소하지 못했습니다");
    await key("KeyY", "y", 89, CTRL);
  });

  // 반영 창의 결과물은 수정본·수정전후 대비표 두 개(2026-12-04 사용자 지시, 둘 다 .hwpx). 'PDF로도 저장'과 그 밖의 분류는 없다.
  // 한글이 없는 PC(서버 등)는 대비표를 그림·쪽 번호 없이 만든다고 알린다. 설치 여부는 WS.office 를 바꿔 흉내 낸다(docs/no_office.md)
  await check("sync_result_choices", async () => {
    const state = `[[...document.querySelectorAll("#nasCats input")].map((c) => c.value).join(), !!document.getElementById("syncPdf"),
      document.getElementById("syncCtText").textContent]`;
    const open = async (hangul) => {
      await evaluate(`WS.office = { hangul: ${hangul}, powerpoint: true }; document.getElementById("syncBtn").click(); 0`);
      await until("document.getElementById('syncDlg').open", "사업계획서 반영 창");
      const got = await evaluate(state);
      await evaluate("document.getElementById('syncClose').click(); 0");
      await until("!document.getElementById('syncDlg').open", "반영 창 닫기");
      return got;
    };
    const saved = await evaluate("JSON.stringify(WS.office || null)");
    try {
      const none = await open(false), with_ = await open(true);
      if (none[0] !== "doc,change_table" || none[1] || !none[2].includes("그림·쪽 번호 없이")) throw new Error("한글 없음: " + JSON.stringify(none));
      if (with_[0] !== "doc,change_table" || !with_[2].startsWith("수정전후 대비표(.hwpx")) throw new Error("한글 있음: " + JSON.stringify(with_));
    } finally {
      await evaluate(`(() => { const o = JSON.parse(${JSON.stringify(saved)}); if (o) WS.office = o; else delete WS.office; return 0; })()`);
    }
  });

  // 사업계획서 반영: 화면에서 실행하고 결과 파일을 받는다(PDF 없이).
  await check("sync_document", async () => {
    await evaluate("document.getElementById('syncBtn').click(); 0");
    await until("document.getElementById('syncDlg').open", "사업계획서 반영 창");
    const docs = await evaluate("readyPlans()");
    if (!docs.length) {
      if (!(await evaluate("document.getElementById('syncRun').disabled && document.getElementById('syncMsg').textContent.includes('사업계획서')"))) throw new Error("문서가 없을 때의 안내가 없습니다");
      await evaluate("document.getElementById('syncClose').click(); 0");
      return "문서 없음: 안내만 확인";
    }
    // 처음 반영: 표는 미리 골라져 있고, 표시가 없는 설치 위치도 그림은 그림을 보여 주며 고르지 않은 상태다(사용자가 확인하고 고른다)
    // 반영 전 점검(그림 글자 읽기 OCR, 견적서 읽기)은 처음 열 때 10초 넘게 걸려(2026-11-25 측정 13초) 항목 목록과 따로 묻는다(/api/sync/check).
    // 항목은 점검을 기다리지 않고 먼저 보인다. 여러 시험이 함께 돌면 느려지므로 대기는 넉넉히 둔다
    await until("document.querySelectorAll('#syncItems li').length > 3", "반영할 항목", 20000);
    const items = await evaluate(`[...document.querySelectorAll("#syncItems li")].map((li) => [li.dataset.key, li.querySelector("input").checked, !!li.querySelector("img")])`);
    // 항목 이름에는 장 번호를 붙이지 않는다(2026-11-30 사용자 요청: 양식마다 구성·순서가 다르다)
    const numbered = await evaluate(`[...document.querySelectorAll("#syncItems li")].map((li) => li.textContent.trim()).filter((t) => /(^|[(\\s])\\d+\\.\\d/.test(t))`);
    if (numbered.length) throw new Error("장 번호가 붙은 반영 항목: " + JSON.stringify(numbered));
    const lay = items.find((x) => x[0].startsWith("layout:"));
    if (!items.find((x) => x[0] === "tables")[1] || !lay || lay[1] || !lay[2]) throw new Error("처음 반영 항목: " + JSON.stringify(items));
    // 반영 전 점검(명령줄 check 와 같은 점검)을 반영 항목 아래에 보인다(따로 받아 "N건"이 붙으면 끝난 것이다)
    await until("/^반영 전 점검 \\d+건$/.test(document.getElementById('syncCheckHead').textContent)", "반영 전 점검 결과", 40000);
    const head = await evaluate("document.getElementById('syncCheckHead').textContent");
    const nCheck = await evaluate("document.querySelectorAll('#syncCheck li').length");
    if (!/^반영 전 점검/.test(head) || !nCheck) throw new Error("반영 전 점검: " + head + " / " + nCheck);
    // 양식 판별 한 줄(form_probe): 시험 문서(풀잎라인 v5.0)는 기본값(제조AI특화) 설정으로 설비 표 5개를 모두 읽는다
    const formLine = await evaluate("document.getElementById('syncForm').textContent");
    if (!formLine.includes("양식: 제조AI특화 2026 · 설비 표 5개 중 5개 읽음")) throw new Error("양식 판별: " + formLine);
    // 가운데 미리 보기(2026-12-04 사용자 요청): 창은 세 칸(왼쪽 1~3단계, 가운데 미리 보기, 오른쪽 결과)이고, 항목 이름을 누르면
    // 고른 상태는 그대로 두고 기존 문서와 수정안을 보인다. 표 항목은 바뀌는 칸을 표시하고, 그림 항목은 반영 전·후 그림을 보인다
    const cols = await evaluate(`[".syncIn", ".syncPrev", ".syncOut"].map((q) => { const r = document.querySelector("#syncDlg " + q).getBoundingClientRect(); return [Math.round(r.left), Math.round(r.width)]; })`);
    if (!(cols[0][0] < cols[1][0] && cols[1][0] < cols[2][0] && cols[1][1] > cols[0][1])) throw new Error("반영 창 세 칸: " + JSON.stringify(cols));
    const pv = async (key, sel, what) => {
      const was = await evaluate(`document.querySelector('#syncItems li[data-key="${key}"] input').checked`);
      await evaluate(`document.querySelector('#syncItems li[data-key="${key}"] > label').click(); 0`);
      await until(`document.querySelector("#syncPrevBody ${sel}") || document.querySelector("#syncPrevBody .msgtxt")`, what, 60000);
      const err = await evaluate(`document.querySelector("#syncPrevBody .msgtxt")?.textContent || ""`);
      if (err) throw new Error(what + ": " + err);
      if (was !== (await evaluate(`document.querySelector('#syncItems li[data-key="${key}"] input').checked`))) throw new Error(what + ": 항목 이름을 누르니 고른 상태가 바뀌었습니다");
      if (!(await evaluate(`document.querySelector('#syncItems li[data-key="${key}"]').classList.contains("pv")`))) throw new Error(what + ": 미리 보는 항목 표시 없음");
    };
    await pv("tables", ".pvSide.after td.chg", "표 미리 보기");
    // 기존 문서는 고른 사업계획서 파일에서 읽는다(2026-12-04 사용자 확인). 어느 버전인지 머리에 적는다
    const srcLine = await evaluate(`[document.querySelector("#syncPrevBody .pvSrc")?.textContent || "", document.getElementById("syncDoc").selectedOptions[0].textContent]`);
    if (!srcLine[0].startsWith("기존 문서: ") || !srcLine[0].includes(srcLine[1].split(" (")[0])) throw new Error("미리 보기의 기존 문서 표시: " + JSON.stringify(srcLine));
    if (!(await evaluate(`document.querySelector("#syncPrevBody .pvSide.before td.chg") && document.querySelector("#syncPrevBody ul.pvChg li")`))) throw new Error("표 미리 보기: 기존 문서 표시나 변경 목록 없음");
    await pv(lay[0], ".pvSide.after img", "그림 미리 보기");
    await until(`document.querySelector("#syncPrevBody .pvSide.after img").naturalWidth > 0`, "그림 미리 보기 그림");
    await shot("_sync_preview");
    await evaluate("document.getElementById('syncCheckHead').scrollIntoView(); 0");
    await shot("_sync");
    await until(`document.querySelector('#syncItems li[data-key="${lay[0]}"] img').naturalWidth > 0`, "바꿀 그림 보기");
    await evaluate(`document.querySelector('#syncItems li[data-key="${lay[0]}"] input').click(); 0`);
    await evaluate("S.beforeSync = true; document.getElementById('syncCt').checked = false; document.getElementById('syncRun').click(); 0");
    await until("!document.getElementById('syncResult').hidden || document.getElementById('syncMsg').textContent !== ''", "사업계획서 반영 끝", 240000);
    const msg = await evaluate("document.getElementById('syncMsg').textContent");
    if (msg) throw new Error(msg);
    // 반영이 끝나면 화면이 상태를 다시 읽는다(양식 초안 반영이 기준정보에 넣은 라이브러리 그림이 새로 고치지 않아도 보인다)
    await until("!S.beforeSync", "반영 뒤 설비 목록 다시 읽기");
    await shot("_sync");
    const links = await evaluate(`[...document.querySelectorAll("#syncFiles a")].map((a) => [a.textContent, a.getAttribute("href")])`);
    if (links.length !== 2 || !links[0][1].includes("_synced.hwpx")) throw new Error("결과 파일: " + JSON.stringify(links));
    const res = await fetch(new URL(links[0][1], url));
    const body = new Uint8Array(await res.arrayBuffer());
    if (!res.ok || !(res.headers.get("content-disposition") || "").startsWith("attachment") || body[0] !== 0x50 || body[1] !== 0x4b) throw new Error("결과 문서 내려받기: " + res.status);
    const count = await evaluate("document.getElementById('syncCount').textContent");
    if (!/^변경 \d+건$/.test(count)) throw new Error("변경 건수 표시: " + count);
    const budget = await evaluate(`[...document.querySelectorAll("#syncBudget tbody tr")].map((tr) => [...tr.cells].map((td) => td.textContent))`);
    if (!budget.some((r) => r[0] === "4.1 총사업비(천원)" && r[1] === r[2])) throw new Error("사업비 표: " + JSON.stringify(budget));
    const notes = await evaluate(`[...document.querySelectorAll("#syncNotes li")].map((li) => li.textContent)`);
    if (!notes.some((x) => x.includes("설치 위치도 그림을 다시 그렸습니다"))) throw new Error("알림: " + notes.join(" | "));
    // 결과물 저장(docs/nas_store.md): 분류를 고르면 파일 목록을 먼저 보이고, 고른 파일을 이 PC 에 내려받거나 NAS 에 저장한다
    // (test_ui 가 임시 폴더를 NAS 로 준다). 이 PC 에 내려받기는 하나면 브라우저 내려받기다: 내려받기 링크를 누르는 것을 가로채 파일 이름을 본다
    const nasPick = (on) => evaluate(`(() => { for (const v of ["doc"]) { const c = document.querySelector('#nasCats input[value="' + v + '"]');
      c.checked = ${on}; c.dispatchEvent(new Event("change", { bubbles: true })); } })(); 0`);
    const nasDone = async (what) => {
      await until("!/중입니다/.test(document.getElementById('nasMsg').textContent) && document.getElementById('nasMsg').textContent !== ''", what);
      return evaluate("document.getElementById('nasMsg').textContent");
    };
    if (await evaluate("!!document.getElementById('nasDl')")) throw new Error("내려받을 폴더 칸이 남아 있습니다");
    await nasPick(true);
    await until("!document.getElementById('nasBox').hidden && document.querySelectorAll('#nasList li.copy input:checked').length === 1 && !document.getElementById('nasPut').disabled", "저장할 목록");
    const nasFolder = await evaluate("document.getElementById('nasFolder').textContent");
    if (!nasFolder.includes("nas_save")) throw new Error("넣을 곳: " + nasFolder);
    await evaluate(`(() => { window.__dl = []; const click = HTMLAnchorElement.prototype.click;
      HTMLAnchorElement.prototype.click = function () { if (this.download) { window.__dl.push(this.download); return; } return click.call(this); }; })(); 0`);
    await evaluate("document.getElementById('nasPc').click(); 0");                      // 수정본 하나: 브라우저 내려받기
    await until("window.__dl.length === 1 && !document.getElementById('nasPc').disabled", "이 PC 에 내려받기(파일 하나)");
    const one = await evaluate("window.__dl[0] + '|' + document.getElementById('nasMsg').textContent");
    if (!/_synced\.hwpx\|$/.test(one)) throw new Error("이 PC 에 내려받기(이름|문장): " + one);
    // 둘 이상은 zip 이 아니라 폴더 선택 창에서 고른 곳에 쓴다(2026-11-30 사용자 결정). 결과물이 수정본·대비표 둘로 줄어(2026-12-04) 이 점검의 반영
    // (대비표 없이)에서는 파일이 하나라, 폴더 이름 정하기(nasNewFolder)만 가짜 폴더로 본다
    await evaluate(`(() => { window.__fs = {}; window.__dirH = (name, pre) => ({ kind: "directory", name,
        async getDirectoryHandle(n, o) { const p = pre + n + "/";
          if (!(o && o.create) && !(p in window.__fs)) { const e = new Error("없음"); e.name = "NotFoundError"; throw e; }
          if (!(p in window.__fs)) window.__fs[p] = 0;
          return window.__dirH(n, p); } }); window.__fs["결과물/"] = 0; })(); 0`);
    const top = "결과물/";
    const again2 = await evaluate(`(async () => (await nasNewFolder(window.__dirH("Downloads", ""), ${JSON.stringify(top.slice(0, -1))})).name)()`);
    if (again2 !== top.slice(0, -1) + " (2)") throw new Error("같은 이름의 폴더가 있을 때: " + again2);
    await evaluate("document.getElementById('nasPut').click(); 0");
    const nasMsg = await nasDone("NAS 에 저장");
    if (!nasMsg.includes("nas_save") || !nasMsg.endsWith(" 에 저장했습니다.")) throw new Error("NAS 에 저장: " + nasMsg);
    if (await evaluate("document.getElementById('nasMsgCopy').hidden")) throw new Error("저장한 경로의 복사 단추가 보이지 않습니다");
    await until("document.querySelectorAll('#nasList li.skip').length === 1", "저장 뒤 목록(이미 있음)");
    await nasPick(false);                                // 고른 분류는 이 PC 에 기억하므로 뒤의 점검을 위해 되돌린다
    if (!(await evaluate("document.getElementById('nasBox').hidden"))) throw new Error("분류를 모두 빼도 저장 목록이 보입니다");
    // 같은 원본으로 다시 열면 반영할 수 있는 항목과 확인한 그림이 모두 미리 골라진다(지난 반영과 비교하지 않는다)
    await evaluate("loadSyncPlan(); 0");
    await until(`!!document.querySelector('#syncItems li[data-key="${lay[0]}"]')`, "다시 연 반영 항목");
    const again = await evaluate(`document.querySelector('#syncItems li[data-key="${lay[0]}"] input').checked && document.querySelector('#syncItems li[data-key="tables"] input').checked`);
    if (!again) throw new Error("반영할 수 있는 항목이 미리 골라지지 않았습니다");
    await evaluate("document.getElementById('syncClose').click(); 0");
    return count;
  });

  // 설비 부분 찾기 창: 미리 넣어 둔 찾기 결과(test_ui.seed_review)를 보여 주고, 고친 결과를 새 버전으로 등록한다.
  await check("plan_review_dialog", async () => {
    const pid = await evaluate("(readyPlans()[0] || {}).id || ''");
    if (!pid) return "문서 없음";
    const n0 = await evaluate("S.plans.length");
    await evaluate(`[...document.querySelectorAll('#planList button')].find((b) => b.textContent === '설비 찾기').click(); 0`);
    await until("document.getElementById('reviewDlg').open && document.querySelectorAll('#rvList li').length === 2", "설비 찾기 창");
    const rows = await evaluate(`[...document.querySelectorAll("#rvList li")].map((li) => { const c = li.querySelector("input");
      return [c.value, c.checked, c.disabled, li.textContent.includes("PDF 23쪽")]; })`);
    if (JSON.stringify(rows[0]) !== '["f1",true,false,true]' || !rows[1][2]) throw new Error("찾은 곳: " + JSON.stringify(rows));
    // 도구 대조(check): 시험 자료는 1.6 표의 설비명 표기 차이(표·범례의 명칭 통일, 2026-11-24), 4.3 표 차이(둘 다 고를 수 있음),
    // 공급기업 표기 참고(고칠 수 없음) 세 묶음이다
    await until("document.querySelectorAll('#rvCheck > li').length === 3", "도구 대조");
    const groups = await evaluate(`[...document.querySelectorAll("#rvCheck > li")].map((li) => { const c = li.querySelector("input");
      return [c.value, c.checked, c.disabled, li.querySelectorAll(".only").length > 0]; })`);
    if (JSON.stringify(groups) !== '[["chk:t16",true,false,true],["chk:tables",true,false,true],["chk:none",false,true,false]]')
      throw new Error("도구 대조: " + JSON.stringify(groups));
    if (!(await evaluate("document.getElementById('rvForm').textContent")).includes("양식: 제조AI특화 2026")) throw new Error("양식 판별 줄");
    await evaluate("document.getElementById('rvCheck').scrollIntoView(); 0");
    await shot("_review");
    await until("[...document.querySelectorAll('#rvList img, #rvPairs img')].every((i) => i.naturalWidth > 0)", "캡처 그림");
    if (await evaluate("document.getElementById('rvPreview').hidden || document.querySelectorAll('#rvPairs .pair img').length !== 2"))
      throw new Error("고치기 전후 그림이 없습니다");
    if (!(await evaluate("document.getElementById('rvVersion').value.endsWith('설비 검토')"))) throw new Error("새 버전 이름");
    await evaluate("document.getElementById('rvVersion').value = 'v5 설비 검토'; document.getElementById('rvAdopt').click(); 0");
    await until("!document.getElementById('reviewDlg').open", "새 버전 등록");
    await until(`S.plans.length === ${n0 + 1}`, "버전 목록");
    return await evaluate("S.plans[S.plans.length - 1].version");
  });

  // 그림 메뉴의 이미지 파일 주고받기(2026-12-04 사용자 지시: PPT 는 빼고 이미지 파일로만, docs/figure_image.md):
  // PNG 로 받고, 올린 그림은 메뉴에 알리고 다운로드도 그 그림이며, 넣을 그림을 고르고(2026-12-07), "올린 그림 지우기"로 지운다
  await check("figure_image_files", async () => {
    const n = await evaluate("[document.querySelectorAll('.pptBtn, .pptInBtn').length, document.querySelectorAll('.figDown').length, document.querySelectorAll('.figUp').length]");
    if (n[0] !== 0 || n[1] !== 2 || n[2] !== 2) throw new Error("단추 수(PPT, 다운로드, 업로드): " + JSON.stringify(n));
    const r = await evaluate("postJson('/api/figure/png', { key: figureKey() })");
    if (!r.ok || r.uploaded || !/\.png$/.test(r.file)) throw new Error("그림 만들기: " + JSON.stringify(r));
    const res = await fetch(new URL("/out/" + encodeURIComponent(r.file) + "?download=1", url));
    const body = new Uint8Array(await res.arrayBuffer());
    if (!res.ok || body[0] !== 0x89 || body[1] !== 0x50) throw new Error("PNG 내려받기: " + res.status);
    // 업로드(파일 고르기 창 대신 같은 요청을 보낸다): 메뉴가 올린 그림을 알리고 되돌리기 단추를 보인다
    const up = await evaluate(`(async () => { const c = document.createElement('canvas'); c.width = 40; c.height = 30;
      const g = c.getContext('2d'); g.fillStyle = '#7030A0'; g.fillRect(0, 0, 40, 30);
      const f = await new Promise((ok) => c.toBlob(ok, 'image/png'));
      figKey = figureKey(); const dt = new DataTransfer(); dt.items.add(new File([f], '고친 그림.png', { type: 'image/png' }));
      figInput.files = dt.files; figInput.dispatchEvent(new Event('change')); return 1; })()`);
    await until("(S.figure_uploads || {})[figureKey()]", "그림 업로드");
    // 올린 그림은 작업판 위 흰 도화지에 띄우고(2026-12-04 사용자 요청), '이미지 올림' 버전으로 남긴다
    await until("!document.getElementById('figView').hidden && document.getElementById('figViewImg').naturalWidth === 40", "올린 그림 띄우기");
    const vs = await evaluate("api('/api/versions?key=' + encodeURIComponent(figureKey()), undefined, true)");
    if (!vs.ok || vs.versions[0].source !== "이미지 올림" || vs.current !== vs.versions[0].v) throw new Error("올린 그림 버전: " + JSON.stringify(vs.versions && vs.versions[0]));
    await evaluate("document.getElementById('figViewAuto').click(); 0");
    await until("document.getElementById('figView').hidden", "자동 그림 보기");
    await evaluate("document.querySelector('#layTools .mnu.files .mbtn').click(); 0");
    if (await evaluate("document.querySelector('#layTools .figShow').hidden")) throw new Error("'올린 그림 보기' 단추가 없습니다");
    await evaluate("document.querySelector('#layTools .figShow').click(); 0");
    await until("!document.getElementById('figView').hidden", "올린 그림 다시 보기");
    await evaluate("document.querySelector('#layTools .mnu.files .mbtn').click(); 0");
    const menu = await evaluate("[document.querySelector('#layTools .figNow').textContent, document.querySelector('#layTools .figRevert').hidden]");
    if (!menu[0].includes("고친 그림.png") || menu[1]) throw new Error("올린 그림 알림: " + JSON.stringify(menu));
    const r2 = await evaluate("postJson('/api/figure/png', { key: figureKey() })");
    if (!r2.ok || !r2.uploaded) throw new Error("올린 그림 내려받기: " + JSON.stringify(r2));
    // 넣을 그림 고르기(2026-12-07 사용자 요청): 자동 그림을 고르면 올린 그림은 남고 작업판을 보이며 다운로드는 자동 그림이다
    await evaluate("document.querySelector('#layTools .figUse input[value=auto]').click(); 0");
    await until("(S.figure_uploads || {})[figureKey()] && S.figure_uploads[figureKey()].use === false && document.getElementById('figView').hidden", "자동 그림 고르기");
    const r3 = await evaluate("postJson('/api/figure/png', { key: figureKey() })");
    if (!r3.ok || r3.uploaded) throw new Error("자동 그림 내려받기: " + JSON.stringify(r3));
    const t3 = await evaluate("[document.querySelector('#layTools .figNow').textContent, document.querySelector('#layTools .figUse input[value=auto]').checked]");
    if (!t3[0].includes("자동 그림을 넣습니다") || !t3[1]) throw new Error("자동 그림 알림: " + JSON.stringify(t3));
    await shot("_figure_use");
    await evaluate("document.querySelector('#layTools .figUse input[value=up]').click(); 0");
    await until("S.figure_uploads[figureKey()].use === true && !document.getElementById('figView').hidden", "올린 그림 고르기");
    await evaluate("window.__asked = ''; document.querySelector('#layTools .figRevert').click(); 0");   // 확인 창은 점검이 '확인'으로 답한다
    await until("!(S.figure_uploads || {})[figureKey()] && document.getElementById('figView').hidden", "올린 그림 지우기");
    if (!(await evaluate("String(window.__asked).includes('올린 그림')"))) throw new Error("지우기 확인 문구: " + await evaluate("window.__asked"));
    return r.file + ", " + up;
  });

  // PPT 올리기와 그림 버전(2026-11-26, docs/ppt_roundtrip.md): 버전 저장·되돌리기, 내보낸 PPT 를 그대로 올리면 바뀐 것이 없다
  // PPT 단추는 화면에서 뺐다(2026-12-04). PPT 올리기는 서버 요청으로만 확인한다
  await check("ppt_reimport_and_versions", async () => {
    const n = await evaluate("document.querySelectorAll('.verBtn').length");
    if (n !== 2) throw new Error("버전 단추 수: " + n);
    const x0 = await evaluate("S.layout.items[0].x");
    await evaluate("document.querySelector('#layTools .verBtn').click(); 0");
    await until("document.getElementById('verDlg').open", "버전 창");
    await evaluate("document.getElementById('verSave').click(); 0");
    await until("/저장했습니다|같아/.test(document.getElementById('verMsg').textContent)", "버전 저장");
    const v1 = await evaluate("+document.querySelector('#verTable tbody tr td').textContent.slice(1)");
    await evaluate("document.getElementById('verClose').click(); S.layout.items[0].x += 37; changed(); 0");
    await until("!unsaved", "배치 저장");
    await evaluate("document.querySelector('#layTools .verBtn').click(); 0");
    await until("document.getElementById('verDlg').open && document.querySelectorAll('#verTable tbody tr').length >= 1", "버전 창 다시");
    await evaluate("document.getElementById('verSave').click(); 0");
    await until(`document.getElementById('verMsg').textContent.includes('v${v1 + 1}로 저장')`, "두 번째 버전");
    const rows0 = await evaluate("document.querySelectorAll('#verTable tbody tr').length");
    await evaluate(`[...document.querySelectorAll('#verTable tbody tr')].find((tr) => tr.cells[0].textContent === 'v${v1}').querySelector('button').click(); 0`);
    await until(`document.getElementById('verMsg').textContent.includes('v${v1}로 복원했습니다') && S.layout.items[0].x === ${x0}`, "되돌리기", 15000);
    // 되돌리기는 버전을 만들지 않는다. "지금" 표시는 되돌린 버전에 붙는다(2026-11-26 사용자 요청)
    const after = await evaluate(`[document.querySelectorAll('#verTable tbody tr').length, [...document.querySelectorAll('#verTable tbody tr')].find((tr) => tr.cells[0].textContent === 'v${v1}').cells[4].textContent]`);
    if (after[0] !== rows0 || after[1] !== "지금") throw new Error("되돌린 뒤 버전 목록: " + JSON.stringify([rows0, after]));
    // 되돌린 상태를 다시 저장해도 같은 버전이 있으면 새로 만들지 않는다
    await evaluate("document.getElementById('verSave').click(); 0");
    await until(`document.getElementById('verMsg').textContent.includes('v${v1}와 같아')`, "같은 상태 저장");
    await evaluate("document.getElementById('verClose').click(); 0");
    // 내보낸 PPT 를 고치지 않고 올리면 바뀐 것이 없다
    // 그림마다 따로(2026-11-27 사용자 요청): 지금 그림(설치 위치도)만 내보내고(범례 한 장을 붙인다), 올리면 그 그림만 반영 대상이다
    const r = await evaluate(`(async () => { const e = await postJson('/api/export/pptx', { key: figureKey() });
      const f = await (await fetch('/out/' + encodeURIComponent(e.file) + '?download=1')).blob();
      const r = await api('/api/pptx/read', { method: 'POST', headers: { 'X-Filename': encodeURIComponent('도면.pptx'), 'X-Figure': encodeURIComponent(figureKey()) }, body: f }, true);
      return { ...r, exported: e.slides }; })()`);
    if (!r.ok || r.figures.length !== 1 || r.figures[0].key !== "layout:" + (await evaluate("S.drawing_id")) || r.figures.some((f) => f.changes.length)
      || r.exported.length !== 2 || r.exported[1] !== "범례") throw new Error("PPT 읽기: " + JSON.stringify(r).slice(0, 300));
    return r.figures.map((f) => f.label).join(", ");
  });

  if (shotPath) {   // 눈으로 확인할 화면 그림: 설비 하나를 선택하고 조금 확대한 상태
    const c = await center('[data-item="4"]');
    await mouse("mousePressed", c[0], c[1]);
    await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    await mouse("mouseWheel", c[0], c[1], { button: "none", buttons: 0, deltaX: 0, deltaY: -200 });
    await sleep(300);
    writeFileSync(shotPath, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
  }

  // 데이터 수집 구성: 창에서 그룹을 만들어 저장한다. 데이터 집계(2.7.1) 보기는 없앴다(이전 자료의 그룹 지정은 저장할 때 빠진다).
  await check("collection_dialog_without_collect_view", async () => {
    const val = (id, v) => evaluate(`(() => { const e = document.getElementById("${id}"); e.value = ${JSON.stringify(v)};
      e.dispatchEvent(new Event("change", { bubbles: true })); e.dispatchEvent(new Event("input", { bubbles: true })); return 0; })()`);
    await evaluate(`S.layout.items = [{ eq: "data_collector", kind: "new", x: 584, y: 300 }, { eq: "texture_analyzer", kind: "new", x: 650, y: 300 },
      { eq: "tablet_pc", kind: "new", x: 300, y: 300 }]; selected = null; changed(); 0`);
    // 도면 작업판에서 그림을 다시 받아도 오류가 나지 않는다('수정' 창 저장·동기화가 부른다, 2026-12-01: SB[board] 가 없어 'reading api' 오류)
    const lh = await evaluate(`(async () => { if (sbOn()) return "board:" + board; try { await loadHw(); return "ok"; } catch (e) { return String(e); } })()`);
    if (lh !== "ok") throw new Error("도면 작업판에서 loadHw: " + lh);
    // 창을 여는 단추 이름은 "수정"이다(2026-11-26 사용자 요청: "데이터 수집 구성"은 창 이름이라 단추에 맞지 않는다)
    if ((await evaluate("document.getElementById('colBtn').textContent")) !== "수정") throw new Error("데이터 수집 구성 단추 이름이 '수정'이 아닙니다");
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until("document.getElementById('colDlg').open", "데이터 수집 구성 창");
    if (!(await evaluate("document.getElementById('colGroups').textContent.includes('수집 그룹이 없습니다')"))) throw new Error("빈 구성 안내가 없습니다");
    await evaluate("document.getElementById('colAdd').click(); 0");
    if (await evaluate("document.getElementById('colForm').hidden")) throw new Error("그룹 입력 칸이 열리지 않았습니다");
    // 구분(신규·기존)은 집계 장치의 것이라 집계 장치와 같은 줄 옆에 둔다(2026-11-27 사용자 요청)
    if (!(await evaluate("document.getElementById('cgKind').parentElement === document.getElementById('cgCollector').parentElement && document.getElementById('cgDlg').open")))
      throw new Error("구분 자리 또는 그룹 창");
    // HW 구성도 모양에는 2.1 그림에 쓰는 칸만 보인다(2026-11-25 사용자 요청): 연결·데이터 유형·수집 주기는 없고,
    // 공정은 공정별 열에서만, 라인 묶음은 수집 그룹별 열에서만, 통신 방식은 PLC 를 고를 때만 보인다.
    // 표준 연계(2.8)는 2026-11-26 부터 이 모양에서 고른다(데이터 집계 포인트 모양에는 수집 그룹 칸이 없다)
    // 라인 묶음 칸은 2026-11-30 부터 보이지 않는다(사용자 지시: 그룹 합치기는 구성 탭의 그림에서)
    // 설치 위치 칸은 없다(2026-12-04 사용자 요청: 없애고 그림의 메모로 적는다). 칸·이름표가 없고 그룹 값에도 넣지 않는다
    const noLoc = await evaluate(`[document.getElementById("cgLocation") === null,
      [...document.querySelectorAll("#cgDlg .cgrid > label")].some((l) => l.textContent.trim() === "설치 위치"), "location" in (readGroupForm().g || {})]`);
    if (JSON.stringify(noLoc) !== "[true,false,false]") throw new Error("그룹 창의 설치 위치 칸: " + JSON.stringify(noLoc));
    const shown = () => evaluate(`["cgLink", "cgStandard", "cgType", "cgCycle", "cgProcess", "cgPort", "cgPortDown", "colLines"]
      .map((id) => id === "colLines" ? !!document.getElementById("colLineBox") : !document.getElementById(id).closest(".cgrid .sub, .cgrid > *").hidden)`);
    // PLC·통신 방식·PLC 아래 통신은 한 줄 세 칸(2026-12-03 사용자 요청): 같은 줄에 있고 위 끝이 같다
    const plcRow = await evaluate(`(() => { const r = document.getElementById("cgPlc").closest(".cgrid > *");
      return [r === document.getElementById("cgPort").closest(".cgrid > *"), r === document.getElementById("cgPortDown").closest(".cgrid > *")]; })()`);
    if (plcRow.join() !== "true,true") throw new Error("PLC 줄: " + JSON.stringify(plcRow));
    const cols0 = await evaluate("document.getElementById('colColumns').value");   // 새 고객사는 공정별로 시작한다
    await val("colColumns", "group");
    let vis = await shown();
    if (JSON.stringify(vis) !== "[false,true,false,false,false,true,true,false]") throw new Error("HW 구성도 모양의 칸: " + JSON.stringify(vis));
    await val("colColumns", "process");
    await evaluate("document.getElementById('cgPlc').click(); 0");
    vis = await shown();
    if (JSON.stringify(vis) !== "[false,true,false,false,true,false,false,false]") throw new Error("공정별 열·PLC 없음의 칸: " + JSON.stringify(vis));
    await evaluate("document.getElementById('cgPlc').click(); 0");
    await val("colColumns", cols0);
    // 빈 그룹(2026-12-03 사용자 결정): 집계 장치 '(없음)'이면 PLC·통신·표준 연계 칸이 숨고 상위 시스템 선은 기본 꺼짐, 그룹 값은 PLC 없음
    await val("cgCollector", "");
    const empty = await evaluate(`(() => { const r = readGroupForm(); return [["cgPlc", "cgPort", "cgStandard"].map((id) => !document.getElementById(id).closest(".cgrid .sub, .cgrid > *").hidden),
      document.getElementById("cgUpper").checked, r.err || "", r.g && r.g.collector, r.g && r.g.plc, r.g && "upper_line" in r.g]; })()`);
    if (JSON.stringify(empty) !== JSON.stringify([[false, false, false], false, "", "", false, false])) throw new Error("빈 그룹 칸: " + JSON.stringify(empty));
    await evaluate("document.getElementById('cgUpper').click(); 0");
    if (!(await evaluate("readGroupForm().g.upper_line === true"))) throw new Error("빈 그룹의 상위 시스템 선 켜기");
    // 사람이 입력하면 PLC 를 끄고 칸을 숨긴다. 집계 장치가 없어도 알리지 않고 받는다(2026-12-04 사용자 요청: 사람이 입력하는 그룹은
    // 집계 장치를 고르게 하지 않고 틀만 남겨, 연결 기기를 끌어다 놓게 한다. 2026-12-03 에는 바로 알렸다)
    await evaluate("document.getElementById('cgManual').click(); document.getElementById('cgDlg').dispatchEvent(new Event('change')); 0");
    const man = await evaluate(`(() => { const r = readGroupForm(); return [document.getElementById("cgMsg").textContent, r.err || "", !!r.g && r.g.manual, r.g && r.g.collector, r.g && r.g.plc]; })()`);
    if (JSON.stringify(man) !== JSON.stringify(["", "", true, "", false])) throw new Error("사람 입력·집계 장치 없음(틀만 그리는 그룹): " + JSON.stringify(man));
    await val("cgCollector", "data_collector");
    await evaluate("document.getElementById('cgPlc').checked = true; document.getElementById('cgManual').click(); document.getElementById('cgManual').click(); 0");
    const manPlc = await evaluate(`[document.getElementById("cgPlc").checked, !document.getElementById("cgPlc").closest(".cgrid .sub, .cgrid > *").hidden, readGroupForm().g.plc]`);
    if (JSON.stringify(manPlc) !== "[false,false,false]") throw new Error("사람 입력 그룹의 PLC: " + JSON.stringify(manPlc));
    await evaluate("document.getElementById('cgManual').click(); document.getElementById('cgPlc').checked = true; applyColFields(); 0");
    // 사람이 입력을 다시 끄면 체크하기 전의 PLC 로 되돌린다(2026-12-03 사용자 점검: 꺼도 PLC 가 켜지지 않았다)
    const plcBack = await evaluate("document.getElementById('cgManual').click(); const a = document.getElementById('cgPlc').checked; document.getElementById('cgManual').click(); [a, document.getElementById('cgPlc').checked]");
    if (JSON.stringify(plcBack) !== "[false,true]") throw new Error("사람 입력을 끈 뒤 PLC: " + JSON.stringify(plcBack));
    // 숨긴 칸의 값도 지우지 않고 저장한다(공정은 공정별 열에서 고친다)
    await val("cgCollector", "data_collector");
    await val("cgProcess", "침지");
    await val("cgStandard", "OPC-UA");
    await val("cgData", "경도\n응집성");
    await evaluate(`document.querySelector('#cgTargets input[value="texture_analyzer"]').click(); 0`);
    // 대상 설비는 체크 상자로 늘어놓지 않고 고른 것만 항목 단추로(2026-11-27 사용자 요청). "추가…"에 집계 장치는 없다
    {
      const t = await evaluate(`[document.getElementById('cgTargets').offsetParent === null, [...document.querySelectorAll('#cgTargetChips .tag')].map((x) => x.firstChild.textContent).join("|"),
        [...document.querySelectorAll('#cgTargetChips select option')].some((o) => o.value === "eq:" + document.getElementById('cgCollector').value),
        [...document.querySelectorAll('#cgTargetChips select option')].some((o) => o.value === "eq:feeder")]`);
      if (!t[0] || t[1] !== await evaluate("S.equipment.find((e) => e.id === 'texture_analyzer').name") || t[2]) throw new Error("대상 설비 항목 단추: " + JSON.stringify(t));
      // "추가…"에서 고르면 넣고 × 로 빼면 뺀다(순서는 고른 순서)
      const add = await evaluate(`(() => { const s = document.querySelector('#cgTargetChips select'); const o = [...s.options].find((x) => x.value.startsWith("eq:") && x.value !== "eq:texture_analyzer");
        s.value = o.value; s.dispatchEvent(new Event("change", { bubbles: true })); return o.value.slice(3); })()`);
      if (JSON.stringify(await evaluate("targetList()")) !== JSON.stringify(["texture_analyzer", add])) throw new Error("대상 설비 추가 순서: " + JSON.stringify(await evaluate("targetList()")));
      await evaluate("document.querySelectorAll('#cgTargetChips .tag button')[1].click(); 0");
      if (JSON.stringify(await evaluate("targetList()")) !== '["texture_analyzer"]') throw new Error("대상 설비 빼기");
    }
    // 집계 장치를 대상으로도 고르면 받지 않는다
    await evaluate(`document.querySelector('#cgTargets input[value="data_collector"]').click(); document.getElementById('cgApply').click(); 0`);
    if (!(await evaluate("document.getElementById('cgMsg').textContent.includes('대상 설비로 선택할 수 없습니다')"))) throw new Error("집계 장치를 대상으로 받았습니다");
    await evaluate(`document.querySelector('#cgTargets input[value="data_collector"]').click(); document.getElementById('cgApply').click(); 0`);
    // '그룹 적용'은 바로 저장하고 작업판 그림에 반영한다(2026-12-07 사용자 요청: 저장 전 미리 보기를 눌러야 저장되며 창을 다시 그렸다)
    await until("S.collection.groups.length === 1 && colMoveShown && document.getElementById('colMsg').textContent === '그룹을 추가했습니다.'", "그룹 적용 바로 저장", 20000);
    // HW 구성도의 그룹 카드: 첫 줄 "그룹 N"·신규/기존, 아래에 든 설비를 한 줄에 하나씩 "- 명칭"(2026-12-02 사용자 지시). 그룹 이름은 툴팁
    const row = await evaluate(`(() => { const li = document.querySelector('#colGroups li .geqs')?.closest('li'); if (!li) return [document.getElementById('colGroups').textContent];
      return [[...li.querySelectorAll('.geqs > div')].map((d) => d.textContent), li.querySelector('.gt > span:nth-child(3)').title, li.querySelector('.gt .gn').textContent, li.querySelector('.gt .gk').textContent]; })()`);
    if (JSON.stringify(row[0]) !== '["- 데이터 수집장치","- 식품 물성 측정기"]' || !String(row[1]).includes("침지 · 식품 물성 측정기 ← 데이터 수집장치(신규)") || row[3] !== "신규")
      throw new Error("그룹 목록: " + JSON.stringify(row));
    // 묶음 배치(2026-11-27 사용자 요청): 열 기준이 공정별이면 공정 머리줄 아래에 그 공정의 그룹과 "공정 목록" 단추, 수집 그룹별이면
    // 머리줄 없이 그룹 카드와 라인 묶음. 기준정보에 없는 설비의 그림은 "설비 이미지" 창에서 본다
    const cols1 = await evaluate("document.getElementById('colColumns').value");
    await val("colColumns", "process");
    const pv = await evaluate(`[[...document.querySelectorAll('#colGroups li.phd')].map((li) => li.firstChild.textContent).join(), !document.getElementById('colProcEdit').hidden,
      !document.getElementById('colLineBox'), document.getElementById('colGroupsHead').textContent]`);
    if (!pv[0].includes("침지") || !pv[1] || !pv[2] || pv[3] !== "공정별 수집 그룹") throw new Error("공정별 묶음: " + JSON.stringify(pv));
    // 공정 머리줄에는 '그룹 추가'가 없고, 공정 안 카드마다 그 공정 이름 표가 있다(2026-12-03 사용자 지적)
    const pcard = await evaluate(`[document.querySelectorAll('#colGroups li.phd button').length,
      [...document.querySelectorAll('#colGroups li.inp')].every((li) => { let h = li.previousElementSibling; while (h && !h.classList.contains('phd')) h = h.previousElementSibling;
        return !!h && (li.querySelector('.gp') || {}).textContent === h.firstChild.textContent; }), document.querySelectorAll('#colGroups li.inp').length > 0]`);
    if (JSON.stringify(pcard) !== "[0,true,true]") throw new Error("공정별 카드의 공정 표: " + JSON.stringify(pcard));
    // 공정별 그림에는 그 그림에 나오는 그룹만 보인다(2026-12-01 사용자 지시: 그룹별 그림의 그룹이 '나오지 않는 그룹'으로 함께 떴다).
    // 공간에 없는 공정의 그룹을 하나 더해 보고, 카드로 나오지 않고 목록 끝에 번호만 알리는지 본다(2026-12-03 사용자 점검: 찾지 못해 지우지 못했다)
    const pv2 = await evaluate(`(() => { colEdit.groups.push({ ...clone(colEdit.groups[0]), id: "gx", process: "" }); drawColGroups();
      const cards = [...document.querySelectorAll('#colGroups li:not(.phd)')].filter((li) => li.querySelector('.gn')).length;
      const want = colEdit.groups.filter((g) => colSpaces().includes(g.process)).length;
      const r = [cards, want, document.getElementById('colGroups').lastElementChild.textContent.includes('공정별 그림에 나오지 않는 그룹: 그룹 ' + colEdit.groups.length)];
      colEdit.groups.pop(); drawColGroups(); return r; })()`);
    if (pv2[0] !== pv2[1] || !pv2[2]) throw new Error("공정별 그림의 그룹 목록: " + JSON.stringify(pv2));
    // 새 그룹의 공정은 마지막 그룹의 공정을 따른다(2026-12-03 사용자 점검: 다른 칸과 달리 첫 공정으로 돌아갔다)
    const lastP = await evaluate(`(() => { const sp = colSpaces(); if (sp.length < 2) return "공간 하나"; const g = colEdit.groups[colEdit.groups.length - 1], keep = g.process;
      g.process = sp[1]; document.getElementById('colAdd').click(); const r = document.getElementById('cgProcess').value === sp[1];
      g.process = keep; document.getElementById('cgCancel').click(); return r; })()`);
    if (lastP !== true && lastP !== "공간 하나") throw new Error("새 그룹의 공정: " + JSON.stringify(lastP));
    // 그룹 '수정' → '그룹 적용'은 창에 칸이 없는 값(캔버스에서 넣은 수량 counts)을 지우지 않는다(2026-12-04 기능 점검, cgMerged)
    // 적용하면 바로 저장하므로(2026-12-07) 저장된 값까지 보고, 점검용 수량을 빼고 다시 저장한다
    const kept = await evaluate(`(async () => { const g = colEdit.groups[0], had = g.counts ? { ...g.counts } : null; g.counts = { ...(had || {}), "t:점검": 3 };
      openGroupForm(0); document.getElementById('cgApply').click();
      const r = [document.getElementById('colForm').hidden, (colEdit.groups[0].counts || {})["t:점검"]];
      while (colSyncing) await colSyncing; r.push((S.collection.groups[0].counts || {})["t:점검"]);
      if (had) colEdit.groups[0].counts = had; else delete colEdit.groups[0].counts;
      await colSyncSaved(); return JSON.stringify(r); })()`);
    if (kept !== "[true,3,3]") throw new Error("그룹 적용 뒤 수량: " + kept);
    await val("colColumns", "group");
    const gv = await evaluate(`[document.querySelectorAll('#colGroups li.phd').length, document.getElementById('colProcEdit').hidden, !document.getElementById('colLineBox')]`);
    if (JSON.stringify(gv) !== "[0,false,true]") throw new Error("수집 그룹별 묶음: " + JSON.stringify(gv));   // 공정 목록 단추는 그룹별 그림에서도(12-01)
    await val("colColumns", cols1);
    if (await evaluate("!!document.querySelector('#colDlg .qbody #colPics')")) throw new Error("그림 목록이 수정 창 안에 있습니다");
    await evaluate("document.getElementById('colPicBtn').click(); 0");
    await until("document.getElementById('picDlg').open && document.querySelectorAll('#colPics li').length > 0", "설비 이미지 창");
    // 이미지가 있는 설비는 글 대신 이미지를 작게 보인다(2026-12-01 사용자 요청). 행마다 이미지 또는 빈 칸
    const thumbs = await evaluate(`(() => { const rows = [...document.querySelectorAll('#colPics li:not(.cat)')].filter((li) => li.querySelector('button'));
      return [rows.length, rows.filter((li) => li.querySelector('.thumb')).length, rows.filter((li) => !li.classList.contains('nopic') && li.querySelector('img.thumb')).length,
        rows.filter((li) => !li.classList.contains('nopic')).length, [...document.querySelectorAll('#colPics li small')].some((x) => x.textContent.includes('이미지 있음'))]; })()`);
    if (thumbs[0] !== thumbs[1] || thumbs[2] !== thumbs[3] || thumbs[4]) throw new Error("설비 이미지 창의 이미지: " + JSON.stringify(thumbs));
    // 이 창에서 이미지를 삭제한다(2026-12-01 사용자 요청): 첫 설비에 작은 이미지를 올리고 '이미지 삭제'를 누르면 이미지 없음으로 돌아간다
    const pname = await evaluate(`(async () => { const name = S.free_names[0]; if (!name) return "";
      const c = document.createElement("canvas"); c.width = 8; c.height = 8; c.getContext("2d").fillRect(0, 0, 8, 8);
      const blob = await new Promise((ok) => c.toBlob(ok, "image/png"));
      const r = await fetch("/api/collection/picture", { method: "POST", headers: { "X-Filename": "t.png", "X-Name": encodeURIComponent(name) }, body: blob });
      if (!(await r.json()).ok) return ""; await load(false); drawColPics(); return name; })()`);
    if (!pname) throw new Error("이미지를 올릴 기준정보 밖 설비가 없거나 올리지 못했습니다");
    {
      const delSel = `[...document.querySelectorAll('#colPics li:not(.cat)')].find((li) => li.firstElementChild && li.firstElementChild.tagName === 'IMG' && li.textContent.includes(${JSON.stringify(pname)}))`;
      await until(`!!(${delSel}) && !!(${delSel}).querySelector('button.danger')`, "이미지 삭제 단추");
      await evaluate(`(${delSel}).querySelector('button.danger').click(); 0`);
      await until(`!(S.collection.pictures || {})[${JSON.stringify(pname)}] && document.getElementById('picMsg').textContent.includes('삭제했습니다')
        && [...document.querySelectorAll('#colPics li.nopic')].some((li) => li.textContent.includes(${JSON.stringify(pname)}))`, "이미지 삭제", 15000);
      // 이미지 선택(2026-12-03 사용자 요청): 설비 정보 창과 같은 라이브러리 목록에서 골라 그 설비의 이미지로 올린다. 확인한 뒤 다시 지운다
      const rowSel = `[...document.querySelectorAll('#colPics li:not(.cat)')].find((li) => li.textContent.includes(${JSON.stringify(pname)}))`;
      await evaluate(`[...(${rowSel}).querySelectorAll('button')].find((b) => b.textContent === '이미지 선택').click(); 0`);
      await until("!document.getElementById('picLib').hidden && document.querySelectorAll('#picLibList button').length > 0", "설비 이미지 창의 라이브러리 목록", 15000);
      await evaluate("document.querySelector('#picLibList button').click(); 0");
      await until(`!!(S.collection.pictures || {})[${JSON.stringify(pname)}] && document.getElementById('picLib').hidden && document.getElementById('picMsg').textContent.includes('업로드했습니다')`, "라이브러리 이미지로 정함", 15000);
      await until(`!!(${delSel}) && !!(${delSel}).querySelector('button.danger')`, "가져온 이미지 삭제 단추");
      await evaluate(`(${delSel}).querySelector('button.danger').click(); 0`);
      await until(`!(S.collection.pictures || {})[${JSON.stringify(pname)}]`, "가져온 이미지 지우기", 15000);
    }
    await evaluate("document.getElementById('picClose').click(); 0");
    // 연결 기기(2026-11-27 사용자 요청: 체크 상자 나열 대신 고른 것만 항목 단추로): "추가…"에서 기준정보 설비와 기준정보 밖 기기를 고른다
    if (await evaluate("document.querySelectorAll('#colSecOffice input[type=checkbox]').length && document.getElementById('colOffice').offsetParent !== null")) throw new Error("연결 기기 체크 상자가 보입니다");
    const ofSel = "#colOfficeChips select";
    const firstEq = await evaluate(`[...document.querySelector("${ofSel}").options].find((o) => o.value.startsWith("eq:")).value`);
    await evaluate(`(() => { const s = document.querySelector("${ofSel}"); s.value = ${JSON.stringify(firstEq)}; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    if (!(await evaluate(`[...document.querySelectorAll('#colOffice input:checked')].some((x) => x.value === ${JSON.stringify(firstEq.slice(3))}) && document.querySelectorAll('#colOfficeChips .tag').length === 1`)))
      throw new Error("연결 기기 고르기");
    await evaluate("document.querySelector('#colOfficeChips .tag button').click(); 0");
    if (await evaluate("document.querySelectorAll('#colOffice input:checked').length + document.querySelectorAll('#colOfficeChips .tag').length")) throw new Error("연결 기기 빼기");
    await val("colOfficeFree", "Mobile");
    await shot("_collection");
    await evaluate("document.getElementById('colSave').click(); 0");
    await until("!document.getElementById('colDlg').open && S.collection.groups.length === 1", "데이터 수집 구성 저장");
    const saved = (await (await fetch(new URL("/api/state", url))).json()).collection;
    const g = saved.groups[0];
    if (g.id !== "g1" || g.collector !== "data_collector" || g.standard !== "OPC-UA" || JSON.stringify(g.targets) !== '["texture_analyzer"]'
        || JSON.stringify(g.data) !== '["경도","응집성"]' || JSON.stringify(saved.office) !== '["Mobile"]') throw new Error("저장된 구성: " + JSON.stringify(saved));
    // 데이터 집계(2.7.1) 보기는 없앴다: 보기 선택, 수집 그룹 지정, 상위 시스템 상자 요소가 없다
    await evaluate("selectItems([0, 1]); 0");
    if (await evaluate("!!document.getElementById('itemGroup') || !!document.getElementById('elOnly') || !!document.getElementById('view') || [...document.getElementById('addEl').options].some((o) => o.value === 'system')"))
      throw new Error("데이터 집계 보기의 기능이 남아 있습니다");
    // 이전 화면이 보낸 수집 그룹·상위 시스템 상자는 거부하지 않고 빼고 저장한다
    const old = await (await fetch(new URL("/api/layout", url), { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zones: [], items: [{ eq: "data_collector", kind: "new", x: 584, y: 300, group: "g1" }],
        elements: [{ type: "system", x: 0, y: 0, size: 12 }, { type: "text", x: 0, y: -40, size: 20, text: "제목", only: "layout" }] }) })).json();
    const lay = await serverLayout();
    if (!old.ok || "group" in lay.items[0] || lay.elements.length !== 1 || "only" in lay.elements[0]) throw new Error("이전 자료 저장: " + JSON.stringify([old, lay]));
    const r = await (await fetch(new URL("/api/render", url), { method: "POST" })).json();
    if (!r.ok || !r.file.endsWith("layout.png")) throw new Error("설치 위치도 그림: " + JSON.stringify(r));
    const hw = await fetch(new URL("/img/hw", url));
    if (hw.status !== 200 || hw.headers.get("content-type") !== "image/png") throw new Error("HW 구성도 미리 보기: " + hw.status);
  });

  // 데이터 수집 구성 창의 입력 도우미(2026-11-24 사용자 요청): 집계 선 표기는 OPC-UA·TCP-IP 를 고르거나 직접 적는다.
  // 상위 시스템·그 밖의 기기는 골라서 더하고 ×로 뺀다. 라인 묶음은 이름을 적고 그룹을 체크한다.
  await check("collection_dialog_pickers", async () => {
    const pick = (id, v) => evaluate(`(() => { const s = document.getElementById("${id}"); s.value = ${JSON.stringify(v)}; s.dispatchEvent(new Event("change")); return 0; })()`);
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until("document.getElementById('colDlg').open", "데이터 수집 구성 창");
    // 데이터 집계 포인트 탭 밖에서 열면 HW 구성도 모양: 2.1 그림에 쓰는 칸과 표준 연계(2026-11-26 부터)만 보인다(데이터 유형은 없고, 라인 묶음은 수집 그룹별 열에서만)
    if (!(await evaluate(`document.getElementById("colTitle").textContent === "HW 구성도 수정" && document.getElementById("cgType").closest(".cgrid > *").hidden
      && !document.getElementById("cgStandard").closest(".cgrid > *").hidden
      && !document.getElementById("colLineBox")`)))
      throw new Error("HW 구성도 모양의 수집 구성 창");
    const opts = await evaluate("[...document.getElementById('colUpperLinkPick').options].map((o) => o.textContent)");
    if (JSON.stringify(opts) !== '["OPC-UA","TCP-IP","직접 입력…"]') throw new Error("집계 선 표기 선택지: " + JSON.stringify(opts));
    if (!(await evaluate("document.getElementById('colUpperLink').hidden && document.getElementById('colUpperLinkPick').value === 'OPC-UA'"))) throw new Error("저장된 값 고르기");
    await pick("colUpperLinkPick", "\u0001직접");
    if (await evaluate("document.getElementById('colUpperLink').hidden")) throw new Error("직접 입력 칸이 보이지 않습니다");
    await evaluate("document.getElementById('colUpperLink').value = 'MQTT'; 0");
    await pick("colOfficeLinkPick", "OPC-UA");
    const chips = await evaluate("[...document.querySelectorAll('#colUpperChips .tag')].map((c) => c.firstChild.textContent)");
    if (JSON.stringify(chips) !== '["AI Server","MES","Edge PC"]') throw new Error("상위 시스템 항목: " + JSON.stringify(chips));
    await evaluate("document.querySelector('#colUpperChips .tag button').click(); 0");               // AI Server 빼기
    await evaluate(`(() => { const s = document.querySelector('#colUpperChips select'); s.value = "ERP"; s.dispatchEvent(new Event("change")); return 0; })()`);
    if (await evaluate("document.getElementById('colUpper').value") !== "MES, Edge PC, ERP") throw new Error("상위 시스템 고치기: " + await evaluate("document.getElementById('colUpper').value"));
    // 상위 시스템 순서는 끌어 놓아 바꾼다: ERP 를 MES 앞으로(2026-11-24 사용자 요청). 실제 마우스로 끌고(포인터 이벤트, 2026-12-02),
    // 끈 뒤에는 누르기로 보지 않아 명칭·이미지 창이나 팝업이 열리지 않는다
    const up = await evaluate(`(() => { const tags = document.querySelectorAll('#colUpperChips .tag'); tags[2].scrollIntoView({ block: "center" });
      const a = tags[2].getBoundingClientRect(), b = tags[0].getBoundingClientRect();
      return [[a.left + a.width / 2, a.top + a.height / 2], [b.left + b.width / 2, b.top + 3]]; })()`);
    await dragMouse(up[0], up[1]);
    await until("document.getElementById('colUpper').value === 'ERP, MES, Edge PC'", "끌어서 순서 바꾸기");
    await sleep(200);
    if (await evaluate("document.getElementById('upDlg').open || !!document.querySelector('.hwPop')")) throw new Error("끈 뒤에 창이 열렸습니다");
    // 수집 그룹은 카드로 보이고, 오른쪽에 저장 전 내용으로 그린 미리 보기가 나온다
    if (await evaluate("document.querySelectorAll('#colGroups.cards li .gt').length") !== 1) throw new Error("수집 그룹 카드");
    await until("document.getElementById('colPrev').naturalWidth > 0 && document.getElementById('colPrev').src.startsWith('blob:')", "미리 보기", 15000);
    // 카드와 미리 보기에 같은 그룹 번호(2026-11-27 사용자 요청: 각 수집 그룹이 어느 것인지 모르겠다)
    if (await evaluate("document.querySelector('#colGroups.cards li .gn').textContent") !== "그룹 1") throw new Error("카드의 그룹 번호");
    await until("[...document.querySelectorAll('#colPrevMark .gno text')].some((t) => t.textContent === '그룹 1')", "미리 보기의 그룹 번호");
    const before = await evaluate("document.getElementById('colPrev').src");
    // 고치면 미리 보기를 다시 그린다(AI Server 를 다시 넣었다 뺀다. 라인 묶음 칸은 2026-11-30 부터 없다)
    await evaluate(`(() => { const s = document.querySelector('#colUpperChips select'); s.value = "AI Server"; s.dispatchEvent(new Event("change")); return 0; })()`);
    await until(`document.getElementById('colPrev').src !== ${JSON.stringify(before)}`, "고친 뒤 미리 보기 다시 그리기", 15000);
    await evaluate("[...document.querySelectorAll('#colUpperChips .tag')].find((t) => t.firstChild.textContent === 'AI Server').querySelector('button').click(); 0");
    await shot("_collection_pickers");
    await evaluate("document.getElementById('colSave').click(); 0");
    await until("!document.getElementById('colDlg').open", "저장");
    const saved = (await (await fetch(new URL("/api/state", url))).json()).collection;
    if (saved.upper_link !== "MQTT" || saved.office_link !== "OPC-UA" || JSON.stringify(saved.upper) !== '["ERP","MES","Edge PC"]'
        || (saved.lines || []).length) throw new Error("저장된 구성: " + JSON.stringify(saved));
    // 다시 열면 직접 적은 값은 '직접 입력…'과 칸으로 보인다. 원래 값으로 되돌려 다음 점검에 넘긴다
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until("document.getElementById('colDlg').open", "다시 연 창");
    if (!(await evaluate("!document.getElementById('colUpperLink').hidden && document.getElementById('colUpperLink').value === 'MQTT'"))) throw new Error("직접 적은 값 보이기");
    await pick("colUpperLinkPick", "OPC-UA"); await pick("colOfficeLinkPick", "TCP-IP");
    await evaluate("document.getElementById('colUpper').value = 'AI Server, MES, Edge PC'; 0");
    await evaluate("document.getElementById('colSave').click(); 0");
    await until("!document.getElementById('colDlg').open && S.collection.upper_link === 'OPC-UA' && !S.collection.lines.length", "되돌리기");
  });

  // 왼쪽 "HW 구성도"를 누르면 가운데가 HW 구성도 작업판이 된다. 상자를 끌면 위치가 저장되고 실행 취소·자동 배치로 되돌린다.
  await check("hw_board_drag_undo_auto", async () => {
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && HW && HW.boxes.some((b) => b.id === 'group:g1/collector') && document.getElementById('hwImg').naturalWidth > 0", "HW 구성도 작업판");
    if (!(await evaluate("!document.getElementById('hwStage').hidden && document.getElementById('stage').hidden && document.getElementById('layTools').hidden && document.getElementById('boardName').textContent.includes('HW')")))
      throw new Error("작업판 전환");
    // 보기 전용 작업판에는 고를 것이 없어 '선택 항목' 칸이 없고, 설비 목록에 끌어 놓을 곳 없는 신규·기존 칩(구분 열)도 없다(2026-12-01 사용자 지시)
    if (await evaluate("document.getElementById('infoBox').getClientRects().length > 0 || !!document.querySelector('#eqList .compact .chip') || [...document.querySelectorAll('#eqList thead th')].some((t) => t.textContent === '구분')"))
      throw new Error("보기 전용 HW 작업판에 선택 항목 칸이나 신규·기존 칩이 있습니다");
    // 기본 작업판은 보기만 한다(2026-11-27 사용자 요청): 상자를 끌어도 위치가 바뀌지 않고, 자동 정렬 묶음도 없다
    await until("HW && HW.slots === false && document.getElementById('hwImg').naturalWidth > 0", "HW 구성도 그림");
    {
      const c0 = await center('#hwSvg rect[data-hw="group:g1/collector"]');
      await dragMouse(c0, [c0[0] + 60, c0[1] + 40]);
      await sleep(300);
      if (await evaluate("!!HW.boxes.find((b) => b.id === 'group:g1/collector').offset || !!document.getElementById('hwAutoAll')"))
        throw new Error("기본 작업판에서 위치가 바뀌었거나 자동 정렬이 보입니다");
      // 보기 전용 작업판은 배경(상자 위 포함)을 끌면 화면이 움직인다(2026-11-27 사용자 요청: 휠 = 확대·축소, 끌기 = 이동)
      await evaluate("setHwZoom(2); const s = document.getElementById('hwStage'); s.scrollLeft = 200; s.scrollTop = 100; 0");
      const s0 = await evaluate("[document.getElementById('hwStage').scrollLeft, document.getElementById('hwStage').scrollTop]");
      const m = await center("#hwStage");
      await dragMouse(m, [m[0] - 80, m[1] - 40]);
      const s1 = await evaluate("[document.getElementById('hwStage').scrollLeft, document.getElementById('hwStage').scrollTop]");
      if (!(s1[0] > s0[0] + 40 && s1[1] > s0[1] + 20)) throw new Error("보기 전용 작업판 끌어 이동: " + JSON.stringify([s0, s1]));
      // 기본 작업판도 확대하면 그림 둘레에 여백이 있어 그림 끝 너머까지 옮길 수 있다(2026-12-01 사용자 요청). 100%(맞춤)에서는 여백이 없다
      const padZ = await evaluate("[hwInDialog(), hwPad(), parseFloat(document.getElementById('hwImg').style.left) || 0]");
      if (padZ[0] || !(padZ[1] > 0 && padZ[2] > 0)) throw new Error("확대한 HW 구성도 둘레 여백: " + JSON.stringify(padZ));
      await evaluate("setHwZoom(1); 0");
      if (await evaluate("hwPad() || parseFloat(document.getElementById('hwImg').style.left) || 0")) throw new Error("100% 에서 여백이 있습니다");
      await evaluate("setHwZoom(1); 0");
    }
    // 위치 다듬기는 '수정' 창 미리 보기의 탭에서(처음 열면 이 탭이다): 작업판 그림이 창 안으로 옮겨 온다
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until("document.getElementById('colDlg').open && hwInDialog() && colTab === 'move' && !document.getElementById('colMoveNote') && !document.getElementById('colAutoAll').hidden", "창의 위치 다듬기", 15000);
    // 위치 탭은 그림 둘레에 도화지 여백을 두고(viewBox 가 음수에서 시작), 선 손잡이(wire:)를 준다(2026-11-30 사용자 요청)
    if (!(await evaluate("document.getElementById('hwSvg').viewBox.baseVal.x < 0 && hwPad() > 0 && HW.boxes.some((b) => b.kind === 'wire' && b.id.startsWith('wire:obus:'))")))
      throw new Error("위치 탭 도화지 여백·선 손잡이");
    // 선 손잡이는 끄는 동안 이어진 선의 자리(snap)에 붙는다(2026-12-03 사용자 요청, PPT 처럼). 맞출 자리에서 4 떨어진 곳으로 끌면 그 자리로
    // 이 그림에 이어진 선이 없으면 첫 선 손잡이에 맞출 자리를 하나 주어 화면의 맞춤만 본다(서버의 자리 계산은 test_hw_diagram 이 본다)
    const ws = await evaluate(`(() => { let b = HW.boxes.find((x) => x.kind === "wire" && (x.snap || []).length);
      if (!b) { const w = HW.boxes.find((x) => x.kind === "wire"); if (!w) return "없음"; b = { ...w, snap: [(w.axis === "x" ? w.x + w.w / 2 : w.y + w.h / 2) + 10] }; }
      const vert = b.axis === "x", own = vert ? b.x + b.w / 2 : b.y + b.h / 2, t = b.snap[0], m = t - own + 4;
      const d = { type: "move", ids: [b.id], raw: vert ? [m, 0] : [0, m], start: { x: 0, y: 0 } }, keep = hwDrag; hwDrag = d;
      try { hwWireSnap(d, b, 16); return [d.snapped, Math.round((vert ? d.dx : d.dy) * 10) / 10 === Math.round((t - own) * 10) / 10]; } finally { hwDrag = keep; hwClearGuides(); drawHw(); } })()`);
    if (JSON.stringify(ws) !== "[true,true]") throw new Error("선 손잡이 맞춤: " + JSON.stringify(ws));
    // 펼친 메뉴가 있을 때의 Esc 는 메뉴만 닫는다(2026-12-03 사용자 점검: '되돌리고 닫기'를 물었다)
    const esc = await evaluate(`(() => { const m = document.getElementById('colAlignMnu'), hid = m.hidden; m.hidden = false; m.querySelector('.mbtn').click();
      const open1 = !m.querySelector('.mpop').hidden; document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      const r = [open1, m.querySelector('.mpop').hidden, document.getElementById('askDlg').open, document.getElementById('colDlg').open];
      if (document.getElementById('askDlg').open && askDone) askDone(false); m.hidden = hid; return r; })()`);
    if (JSON.stringify(esc) !== "[true,true,false,true]") throw new Error("메뉴가 열린 때의 Esc: " + JSON.stringify(esc));
    // 상자 도구줄: 집계 장치에도 수량(상자마다 적은 대수, 2026-12-03 사용자 결정). 숫자로 정하는 '위치·크기'는 없다(2026-12-04 사용자 지시: 끌어서 크기)
    const mb = await evaluate("hwMiniButtons('group:g1/collector').map((b) => b[0])");
    if (!mb.some((t) => /^수량 \d+대$/.test(t)) || mb.includes("위치·크기")) throw new Error("집계 장치 도구줄: " + JSON.stringify(mb));
    await shot("_hw");
    // 확대·축소는 설치 위치도와 같은 오른쪽 아래 단추를 쓰고, 배율은 작업판마다 따로 기억한다
    const w0 = await evaluate("document.getElementById('hwCanvas').offsetWidth");
    await evaluate("document.getElementById('zoomIn').click(); 0");
    if (!(await evaluate(`!document.getElementById('zoom').hidden && document.getElementById('hwCanvas').offsetWidth > ${w0} && document.getElementById('zoomReset').textContent === '125%'`)))
      throw new Error("HW 구성도 확대");
    await evaluate("document.getElementById('zoomReset').click(); 0");
    if (await evaluate("document.getElementById('hwCanvas').offsetWidth") !== w0) throw new Error("HW 구성도 배율 되돌리기");
    // 가운데 두기(2026-11-23 사용자 요청): 작업판보다 작으면 가로·세로 가운데, 크면 위·왼쪽이 잘리지 않고 끝까지 스크롤된다
    const hwGeo = () => evaluate(`(() => { const st = document.getElementById("hwStage"), s = st.getBoundingClientRect(), v = document.getElementById("hwCanvas").getBoundingClientRect();
      return { dx: (v.left + v.width / 2) - (s.left + st.clientWidth / 2), dy: (v.top + v.height / 2) - (s.top + st.clientHeight / 2),
        left: v.left - s.left + st.scrollLeft, top: v.top - s.top + st.scrollTop, sw: st.scrollWidth, sh: st.scrollHeight, vw: v.width, vh: v.height }; })()`);
    await evaluate("setHwZoom(0.5); 0");
    const small = await hwGeo();
    if (Math.abs(small.dx) > 2 || Math.abs(small.dy) > 2) throw new Error("HW 구성도가 가운데가 아닙니다: " + JSON.stringify(small));
    await evaluate(`setHwZoom(3); const st = document.getElementById("hwStage"); st.scrollLeft = 0; st.scrollTop = 0; 0`);
    const large = await hwGeo();
    if (Math.abs(large.left) > 1 || Math.abs(large.top) > 1 || large.sw < large.vw || large.sh < large.vh) throw new Error("확대한 HW 구성도가 잘립니다: " + JSON.stringify(large));
    await evaluate("setHwZoom(1); 0");
    // '수정'은 좌표 배치다(2026-12-04 사용자 지시로 위치 조정 방식을 없앰): 끌면 그 상자의 좌표가 바뀌고, 실행 취소·다시 실행이 된다.
    // 맞춤·정렬·순서는 hw_canvas_edit 이 본다
    const at = (id) => evaluate(`(() => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(id)}); return b ? [b.x, b.y] : null; })()`);
    const c0xy = await at("group:g1/collector");
    const c = await center('#hwSvg rect[data-hw="group:g1/collector"]');
    await dragMouse(c, [c[0] + 60, c[1] + 40]);
    await until(`(() => { const b = HW.boxes.find((x) => x.id === 'group:g1/collector'); return b.x > ${c0xy[0]} && b.y > ${c0xy[1]}; })()`, "상자 옮기기 저장");
    await ctrlKey("KeyZ", "z", 90);
    await until(`(() => { const b = HW.boxes.find((x) => x.id === 'group:g1/collector'); return b.x === ${c0xy[0]} && b.y === ${c0xy[1]}; })()`, "실행 취소");
    await ctrlKey("KeyY", "y", 89);
    await until(`HW.boxes.find((x) => x.id === 'group:g1/collector').x > ${c0xy[0]}`, "다시 실행");
    // 누른 뒤 방향키로 1씩, Shift 와 함께 10씩 옮긴다(2026-11-30 사용자 요청). 멈추면 한 번에 저장한다
    {
      const u0 = await at("upper:0");
      const c3 = await center('#hwSvg rect[data-hw="upper:0"]');
      await mouse("mousePressed", c3[0], c3[1]); await mouse("mouseReleased", c3[0], c3[1], { buttons: 0 });
      await until("JSON.stringify(hwSel) === '[\"upper:0\"]'", "상위 시스템 고르기");
      for (let k = 0; k < 3; k++) await key("ArrowRight", "ArrowRight", 39);
      await key("ArrowDown", "ArrowDown", 40, SHIFT);
      await until(`(() => { const b = HW.boxes.find((x) => x.id === 'upper:0'); return Math.abs(b.x - ${u0[0]} - 3) < 0.01 && Math.abs(b.y - ${u0[1]} - 10) < 0.01; })()`, "방향키로 옮기기 저장");
    }
    // 끄는 동안의 방향키(2026-12-04 사용자 요청): 마우스로 든 채 아래 방향키를 다섯 번 누르면 놓은 자리가 그만큼 더 내려간다(맞춤 뒤에 더한다)
    {
      await sleep(600);                                      // 앞의 방향키 저장(0.35초 뒤)이 끝나게
      const u1 = await at("upper:0");
      const c4 = await center('#hwSvg rect[data-hw="upper:0"]');
      await mouse("mouseMoved", c4[0], c4[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", c4[0], c4[1]);
      for (let k = 1; k <= 8; k++) await mouse("mouseMoved", c4[0] + 5 * k, c4[1], { button: "left", buttons: 1 });
      for (let k = 0; k < 5; k++) await key("ArrowDown", "ArrowDown", 40);
      if (!(await evaluate("!!hwDrag && hwDrag.ky === 5"))) throw new Error("끄는 중 방향키: " + await evaluate("JSON.stringify(hwDrag && [hwDrag.kx, hwDrag.ky])"));
      await mouse("mouseReleased", c4[0] + 40, c4[1], { buttons: 0 });
      await until(`(() => { const b = HW.boxes.find((x) => x.id === 'upper:0'); return b.x > ${u1[0]} && Math.abs(b.y - ${u1[1]} - 5) < 0.01; })()`, "끄는 중 방향키 저장");
    }
    // 맞춤 기준에서 뜻 없는 상자(선 표기, 그림·명칭 조각, 선 손잡이, 그리지 않는 안쪽 틀)는 뺀다(2026-12-02 사용자 지적)
    const skip = await evaluate("(() => { const s = HW.boxes.filter((b) => ['part', 'link', 'ilink', 'wire'].includes(b.kind) || b.inner); return [s.length, s.filter((b) => hwSnapRef(b, [])).map((b) => b.id), HW.boxes.filter((b) => b.kind === 'target' && hwSnapRef(b, [])).length]; })()");
    if (!skip[0] || skip[1].length || !skip[2]) throw new Error("맞춤 기준 상자: " + JSON.stringify(skip));
    // 원복(2026-12-02 사용자 지시): 최근 저장본(창을 열 때)으로 돌린다. '원복 선택'을 누르면 원복할 상자를 고르는 상태(누른 상자는 옮기지 않고
    // 넣고 뺀다), 고른 것이 없으면 '원복 (전체)', 고른 만큼 '원복 (n개)'. 다시 누르면 묻고(점검은 '확인'으로 답한다) 원복한다
    const label = () => evaluate("document.getElementById('colAutoAll').textContent");
    await evaluate(`window.__asSaved = (id) => { const b = HW.boxes.find((x) => x.id === id), s = hwCanvasSnapFig(), c = HW.canvas;
      if (!b || !b.ckey || !s || !c) return true; return JSON.stringify(s.boxes[b.ckey] || null) === JSON.stringify(c.boxes[b.ckey] || null); }; 0`);
    const asSaved = (id) => `__asSaved(${JSON.stringify(id)})`;
    if ((await label()) !== "원복 선택") throw new Error("원복 단추 기본 이름: " + await label());
    const changedIds = await evaluate("HW.boxes.filter((b) => !b.parent && b.kind !== 'slot' && !__asSaved(b.id)).map((b) => b.id)");   // 창을 연 뒤 옮긴 상자
    if (!changedIds.length) throw new Error("옮긴 상자가 원복 대상에 없습니다");
    await evaluate("document.getElementById('colAutoAll').click(); 0");
    if ((await label()) !== "원복 (전체)" || (await evaluate("document.getElementById('colAutoAll').getAttribute('aria-pressed')")) !== "true") throw new Error("원복 선택 상태: " + await label());
    {
      const pick = (id) => evaluate(`(() => { const e = document.querySelector('#hwSvg [data-hw=' + JSON.stringify(${JSON.stringify(id)}) + ']');
        e.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, button: 0, pointerId: 1 })); return 0; })()`);
      const before = JSON.stringify(await at(changedIds[0]));
      await pick(changedIds[0]);
      if ((await label()) !== "원복 (1개)" || !(await evaluate(`document.querySelector('#hwSvg [data-hw=' + JSON.stringify(${JSON.stringify(changedIds[0])}) + ']').classList.contains('on') && !document.getElementById('hwMini')`)))
        throw new Error("원복할 상자 고르기: " + await label());
      if (JSON.stringify(await at(changedIds[0])) !== before) throw new Error("고르는 동안 상자가 옮겨졌습니다");
      await evaluate("document.getElementById('colAutoAll').click(); 0");
      await until(`${asSaved(changedIds[0])} && document.getElementById('colAutoAll').textContent === '원복 선택'`, "고른 상자 원복", 20000);
      if (changedIds.length > 1 && (await evaluate(asSaved(changedIds[1])))) throw new Error("고르지 않은 상자까지 원복했습니다");
      await evaluate("document.getElementById('colAutoAll').click(); 0");
    }
    // 고르지 않고 다시 누르면 모든 상자를 최근 저장본으로
    await evaluate("document.getElementById('colAutoAll').click(); 0");
    await until("HW.boxes.filter((b) => !b.parent && b.kind !== 'slot').every((b) => __asSaved(b.id))", "전체 원복", 20000);
    if ((await label()) !== "원복 선택") throw new Error("원복 뒤 단추 이름: " + await label());
    await evaluate("hwSel = []; drawHw(); 0");
    // 구성·위치 탭은 하나다(2026-12-01 사용자 지시로 합침): 탭이 없고, 같은 그림에서 자동 자리 단추가 보인다('구역 추가'는 2026-12-01 뺐다). 창을 닫으면 작업판은 다시 보기만
    await until("hwInDialog() && hwEditing() && !document.getElementById('colTabs') && !document.getElementById('colTabBuild') && !document.getElementById('colZoneAdd') && !document.getElementById('colAutoAll').hidden && !document.querySelector('#colPrevMark [data-slot]')", "탭 없는 한 화면", 20000);
    await evaluate("document.getElementById('colDlg').close(); 0");
    await until("!document.getElementById('colDlg').open && !hwInDialog() && hwReadOnly()", "창 닫기");
    const r = await (await fetch(new URL("/api/hw/render", url), { method: "POST" })).json();
    if (!r.ok || !r.file.endsWith("hw.png")) throw new Error("HW 구성도 그림: " + JSON.stringify(r));
    await evaluate(`document.querySelector('#drList li').click(); 0`);
    await until("board === 'layout' && !document.getElementById('stage').hidden && document.getElementById('hwStage').hidden", "설치 위치도로 돌아가기");
    if (await evaluate("document.getElementById('zoomReset').textContent") !== (await evaluate("Math.round(zoom * 100)")) + "%") throw new Error("설치 위치도 배율 표시");
  });

  // HW 구성도의 사진·명칭·설명은 개별 요소다(2026-11-24 사용자 요청): 한 번 누르면 상자, 두 번 누르면 그 요소만 골라 따로 옮긴다.
  await check("hw_parts_separate", async () => {
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    await evaluate("document.getElementById('colBtn').click(); 0");                   // 위치 다듬기는 '수정' 창의 탭에서(2026-11-27)
    await until("document.getElementById('colDlg').open && hwInDialog() && colTab === 'move'", "창의 위치 다듬기", 15000);
    await until("board === 'hw' && HW && HW.fixed && HW.boxes.some((b) => b.id === 'group:g1/collector#pic')", "개별 요소 손잡이");   // 좌표 배치 그림을 받은 뒤
    const sel = '#hwSvg rect[data-hw="group:g1/collector#pic"]';
    const c = await center(sel);
    await mouse("mouseMoved", c[0], c[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    // 수집 그룹은 기본으로 그룹이다(2026-12-04 사용자 지시): 한 번 누르면 그 수집 그룹 전체, 두 번 누르면 그 상자, 다시 두 번 누르면 사진과 명칭
    const s1 = await evaluate("hwSel");
    if (!s1.includes("group:g1/collector") || !s1.includes("group:g1/plc") || s1.length < 3) throw new Error("한 번 누르면 수집 그룹: " + JSON.stringify(s1));
    await mouse("mousePressed", c[0], c[1], { clickCount: 2 }); await mouse("mouseReleased", c[0], c[1], { buttons: 0, clickCount: 2 });
    if (JSON.stringify(await evaluate("hwSel")) !== '["group:g1/collector"]') throw new Error("두 번 누르면 상자: " + JSON.stringify(await evaluate("hwSel")));
    await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    await mouse("mousePressed", c[0], c[1], { clickCount: 2 }); await mouse("mouseReleased", c[0], c[1], { buttons: 0, clickCount: 2 });
    // 사진과 그 명칭은 함께 고르고 함께 옮긴다(2026-12-02 사용자 요청: 이미지와 이미지의 명칭은 같이 움직인다)
    await until(`JSON.stringify(hwSel) === '["group:g1/collector#pic","group:g1/collector#name"]'`, "두 번 누르면 사진과 명칭");
    // '수정'은 좌표 배치(2026-12-04): 옮긴 거리(offset) 대신 자리로 본다
    const xs = () => evaluate("['group:g1/collector', 'group:g1/collector#pic', 'group:g1/collector#name'].map((i) => HW.boxes.find((b) => b.id === i).x)");
    const x0 = await xs();
    await dragMouse(c, [c[0] + 50, c[1] + 20]);
    await until(`(() => { const b = (i) => HW.boxes.find((x) => x.id === i).x; return b('group:g1/collector#pic') > ${x0[1]} && b('group:g1/collector#name') > ${x0[2]}; })()`, "사진과 명칭 옮기기 저장");
    if ((await xs())[0] !== x0[0]) throw new Error("상자까지 옮겨졌습니다");
    // 집계 선 표기 띠도 끌어 옮긴다(link:upper, 2026-11-24 사용자 요청)
    const lk = await center('#hwSvg rect[data-hw="link:upper"]');
    await dragMouse(lk, [lk[0] + 40, lk[1] - 15]);
    await until("(HW.boxes.find((b) => b.id === 'link:upper').offset || {}).dx > 0", "집계 선 표기 옮기기 저장");
    const same = "JSON.stringify(HW.canvas.boxes) === JSON.stringify(hwCanvasSnapFig().boxes) && JSON.stringify(HW.canvas.wires || {}) === JSON.stringify(hwCanvasSnapFig().wires || {})";
    await evaluate("hwCanvasRevert([]); 0");                           // 창을 열 때의 배치로 되돌린다(원복 전체)
    await until(same, "원복 전체");
    // 그림 바깥의 빈 작업판에서도 범위 선택을 시작한다. 틀과 안쪽 상자를 함께 골라 끌면 틀만 기록하고 안쪽은 틀을 따라간다
    // (2026-11-26 사용자 요청: 그림 밖에서는 끌리지 않았고, 함께 끌면 안쪽만 두 번 옮겨져 겉과 속이 갈라졌다)
    await evaluate("setHwZoom(0.5); 0");
    const rc = (s) => evaluate(`(() => { const r = document.querySelector(${JSON.stringify(s)}).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()`);
    const fid = await evaluate("HW.boxes.find((b) => b.id === 'group:g1/collector').frame");
    if (!fid) throw new Error("수집 장치 상자의 틀(frame)이 없습니다");
    const cv = await rc("#hwCanvas"), fr = await rc(`#hwSvg rect[data-hw="${fid}"]`);
    if (!(cv[0] - 6 > (await rc("#hwStage"))[0])) throw new Error("그림 바깥 빈 자리가 없습니다");
    await dragMouse([cv[0] - 6, fr[1] - 4], [fr[2] + 4, fr[3] + 4]);
    await until(`hwSel.includes(${JSON.stringify(fid)}) && hwSel.includes('group:g1/collector')`, "그림 밖에서 시작한 범위 선택");
    const cc = await center('#hwSvg rect[data-hw="group:g1/collector"]');
    const f0 = await evaluate(`[HW.boxes.find((b) => b.id === ${JSON.stringify(fid)}).x, HW.boxes.find((b) => b.id === 'group:g1/collector').x]`);
    await dragMouse(cc, [cc[0] + 30, cc[1] + 20]);
    await until(`HW.boxes.find((b) => b.id === ${JSON.stringify(fid)}).x > ${f0[0]}`, "틀 옮기기 저장");
    const f1 = await evaluate(`[HW.boxes.find((b) => b.id === ${JSON.stringify(fid)}).x, HW.boxes.find((b) => b.id === 'group:g1/collector').x]`);
    if (Math.abs((f1[0] - f0[0]) - (f1[1] - f0[1])) > 0.01) throw new Error("틀과 안의 상자가 다르게 옮겨졌습니다: " + JSON.stringify([f0, f1]));
    await evaluate("hwCanvasRevert([]); setHwZoom(1); 0");
    await until(same, "원복 전체");
    // 상위 시스템 상자를 두 번 누르면 이름·사진 창이 열린다. 이름을 바꾸고 사진을 올리면 데이터 수집 구성에 남고, 이름을 되돌려도 사진이 따라간다
    if (fixtures) {
      await evaluate(`document.querySelector('#hwSvg rect[data-hw="upper:0"]').scrollIntoView({ block: "center", inline: "center" }); 0`);   // 창 안 그림 칸에서 보이게
      const u = await center('#hwSvg rect[data-hw="upper:0"]');
      await mouse("mouseMoved", u[0], u[1], { button: "none", buttons: 0 });
      for (let i = 0; i < 2; i++) { await mouse("mousePressed", u[0], u[1], { clickCount: i + 1 }); await mouse("mouseReleased", u[0], u[1], { buttons: 0, clickCount: i + 1 }); }
      await until("document.getElementById('upDlg').open", "상위 시스템 창");
      const first = await evaluate("document.getElementById('upName').value");
      if (first !== await evaluate("S.collection.upper[0]")) throw new Error("창의 명칭: " + first);
      await evaluate("document.getElementById('upName').value = '시험 서버'; 0");
      const { root } = await send("DOM.getDocument");
      const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#upFile" });
      await send("DOM.setFileInputFiles", { nodeId, files: [join(fixtures, "drawing2.png")] });
      await evaluate("document.getElementById('upFile').dispatchEvent(new Event('change')); 0");
      await evaluate("document.getElementById('upOk').click(); 0");
      await until("!document.getElementById('upDlg').open && S.collection.upper[0] === '시험 서버' && !!(S.collection.pictures || {})['시험 서버']", "이름·사진 저장");
      // 앞 저장의 처리 중 표시(busy_buttons, 처리 중에는 다시 누름을 버린다)가 풀린 뒤 누른다(2026-12-03: Edge 에서 두 번째 누름이 버려졌다)
      await until("!document.getElementById('upOk').hasAttribute('aria-busy')", "앞 저장 끝");
      await evaluate("openUpper(0); document.getElementById('upName').value = " + JSON.stringify(first) + "; document.getElementById('upOk').click(); 0");
      await until(`!document.getElementById('upDlg').open && S.collection.upper[0] === ${JSON.stringify(first)} && !!S.collection.pictures[${JSON.stringify(first)}]`, "이름 되돌리기(사진이 따라감)");
    }
    await evaluate("document.getElementById('colDlg').close(); 0");
    await until("!document.getElementById('colDlg').open && !hwInDialog()", "창 닫기");
    await evaluate(`document.querySelector('#drList li').click(); 0`);
    await until("board === 'layout'", "설치 위치도로 돌아가기");
  });

  // 데이터 집계 포인트 탭(2026-11-23 사용자 요청): 도면 작업판에서 탭으로 바꾸면 그 도면의 배치 위에 집계 영역·상위 시스템·통신 방식이
  // 그려진다. 영역을 끌면 그 도면의 위치 조정(collect_layout.json)에 남고, 실행 취소가 되며, 이미지 생성은 두 그림을 함께 만든다.
  // 구성 탭의 고치기는 위치 탭으로 합쳤다(2026-11-30 사용자 결정): 위치 탭에서 상자를 누르면 고치기 도구줄이 뜨고 바로 저장한다(Ctrl+Z 로 되돌림).
  // 구성 탭은 같은 작업판 그림 위의 구역 편집이다: 틀을 눌러 크기 점으로 늘이고, 여러 틀을 한 틀로 묶고 풀며, 구역을 더해 요소를 넣는다
  await check("hw_build_mode_slots", async () => {
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW && document.getElementById('hwImg').naturalWidth > 0", "HW 구성도 작업판");
    // 옛 '구성' 모드의 탭·빈 자리는 없다(2026-12-02 전사 점검 4단계에서 지웠다)
    if (!(await evaluate("!document.getElementById('hwModes') && typeof hwBuild === 'undefined' && HW.slots === false && !HW.boxes.some((b) => b.kind === 'slot')")))
      throw new Error("작업판은 위치 다듬기만: " + await evaluate("JSON.stringify({ tabs: !!document.getElementById('hwModes'), slots: HW.slots })"));
    await evaluate("document.getElementById('colBtn').click(); 0");
    try {
    await until("document.getElementById('colDlg').open && colTab === 'move' && hwInDialog()", "창(탭 없는 한 화면)", 20000);
    await evaluate("(() => { const s = document.getElementById('colColumns'); s.value = 'group'; s.dispatchEvent(new Event('change', { bubbles: true })); return 0; })()");
    await until("hwInDialog() && HW && HW.mode === 'group' && !colDirty()", "그룹별 그림", 20000);
    if (await evaluate("!!document.getElementById('colDocFig')")) throw new Error("'문서에 넣기' 칸이 남아 있습니다");
    {   // 그룹 강조(2026-12-04 사용자 요청): 그림의 그룹 위에 마우스를 두면 그 그룹 카드가, 카드에 두면 그림의 그 그룹이 강조된다
      const move = (p) => mouse("mouseMoved", p[0], p[1], { button: "none", buttons: 0 });
      const fid = await evaluate("(HW.boxes.find((b) => /^frame:[^/#]+$/.test(b.id) && document.querySelector('#colGroups li[data-gid=\"' + b.id.slice(6) + '\"]')) || {}).id");
      if (!fid) throw new Error("카드가 있는 그룹 틀이 없습니다");
      const gid = fid.slice(6), sel = `#colGroups li[data-gid="${gid}"]`;
      const state = () => evaluate(`JSON.stringify({ hov: [...document.querySelectorAll('#colGroups li.hov')].map((li) => li.dataset.gid), ghl: document.querySelectorAll('#hwSvg .ghl rect').length })`);
      await evaluate(`document.querySelector('#hwSvg rect[data-hw="${fid}"]').scrollIntoView({ block: "center", inline: "center" }); 0`);
      await sleep(300);
      await move(await evaluate(`(() => { const r = document.querySelector('#hwSvg rect[data-hw="${fid}"]').getBoundingClientRect(); return [r.x + r.width * 0.5, r.y + 6]; })()`));
      await until(`document.querySelector('${sel}').classList.contains('hov') && document.querySelectorAll('#colGroups li.hov').length === 1 && !!document.querySelector('#hwSvg .ghl rect')`, "그림 → 카드 강조").catch(async (e) => { throw new Error(e.message + " " + await state()); });
      await move(await evaluate(`(() => { const li = document.querySelector('${sel}'); li.scrollIntoView({ block: "nearest" }); const r = li.getBoundingClientRect(); return [r.x + 20, r.y + r.height / 2]; })()`));
      await until(`document.querySelector('${sel}').classList.contains('hov') && !!document.querySelector('#hwSvg .ghl rect')`, "카드 → 그림 강조").catch(async (e) => { throw new Error(e.message + " " + await state()); });
      await shot("_group_hover");
      await move(await evaluate(`(() => { const r = document.getElementById('colSave').getBoundingClientRect(); return [r.x - 40, r.y + r.height / 2]; })()`));
      await until("!document.querySelector('#colGroups li.hov') && !document.querySelector('#hwSvg .ghl')", "마우스를 떼면 강조 없음").catch(async (e) => { throw new Error(e.message + " " + await state()); });
      // 공정별 그림: 그룹 틀이 없어 그룹의 상자들을 감싼 영역 하나로 강조하고, 상자 사이 빈 곳(집계 장치와 PLC 사이)에서도 그 그룹을 찾는다
      await evaluate("(() => { const s = document.getElementById('colColumns'); s.value = 'process'; s.dispatchEvent(new Event('change', { bubbles: true })); return 0; })()");
      await until("hwInDialog() && HW && HW.mode === 'process' && !colDirty() && colMoveShown", "공정별 그림", 20000);
      const pg = await evaluate(`(() => { const b = HW.boxes.find((x) => /^group:[^/]+\\/collector$/.test(x.id) && document.querySelector('#colGroups li[data-gid="' + x.id.slice(6).split('/')[0] + '"]'));
        if (!b) return null; const gid = b.id.slice(6).split('/')[0], a = colGroupAreas(HW.boxes).get(gid)[0];
        return { gid, n: HW.boxes.filter((x) => colBoxGid(x) === gid).length, frame: HW.boxes.some((x) => x.id === 'frame:' + gid), a, c: [b.x, b.y, b.w, b.h] }; })()`);
      if (!pg) throw new Error("공정별 그림에 카드가 있는 그룹이 없습니다 " + await evaluate("JSON.stringify(HW.boxes.map((b) => b.id))"));
      if (pg.frame || pg.n < 2) throw new Error("공정별 그림의 그룹 상자: " + JSON.stringify(pg));
      // 집계 장치 상자 바로 아래(영역 안, 상자 밖)
      const gap = [pg.c[0] + pg.c[2] / 2, pg.c[1] + pg.c[3] + Math.min(8, (pg.a.y + pg.a.h - pg.c[1] - pg.c[3]) / 2)];
      const onFig = await evaluate(`(() => { const sv = document.getElementById('hwSvg'); sv.scrollIntoView({ block: "nearest" });
        const r = document.querySelector('#hwSvg rect[data-hw="group:${pg.gid}/collector"]'); r.scrollIntoView({ block: "center", inline: "center" });
        const p = new DOMPoint(${gap[0]}, ${gap[1]}).matrixTransform(sv.getScreenCTM()); return [p.x, p.y]; })()`);
      await sleep(300);
      await move(await evaluate(`(() => { const sv = document.getElementById('hwSvg'), p = new DOMPoint(${gap[0]}, ${gap[1]}).matrixTransform(sv.getScreenCTM()); return [p.x, p.y]; })()`));
      const psel = `#colGroups li[data-gid="${pg.gid}"]`;
      await until(`document.querySelector('${psel}').classList.contains('hov') && document.querySelectorAll('#hwSvg .ghl rect').length === 1`, "공정별 그림 → 카드 강조").catch(async (e) => { throw new Error(e.message + " " + JSON.stringify({ pg, onFig }) + " " + await state()); });
      await shot("_group_hover_process");
      await move(await evaluate(`(() => { const li = document.querySelector('${psel}'); li.scrollIntoView({ block: "nearest" }); const r = li.getBoundingClientRect(); return [r.x + 20, r.y + r.height / 2]; })()`));
      await until(`document.querySelector('${psel}').classList.contains('hov') && document.querySelectorAll('#hwSvg .ghl rect').length === 1`, "카드 → 공정별 그림 강조").catch(async (e) => { throw new Error(e.message + " " + await state()); });
      await move(await evaluate(`(() => { const r = document.getElementById('colSave').getBoundingClientRect(); return [r.x - 40, r.y + r.height / 2]; })()`));
      await evaluate("(() => { const s = document.getElementById('colColumns'); s.value = 'group'; s.dispatchEvent(new Event('change', { bubbles: true })); return 0; })()");
      await until("hwInDialog() && HW && HW.mode === 'group' && !colDirty()", "그룹별 그림으로", 20000);
    }
    const tapHw = async (id, fx = 0.5, fy = 0.5, shift = false, twice = false) => {
      await evaluate(`document.querySelector('#hwSvg rect[data-hw="${id}"]').scrollIntoView({ block: "center", inline: "center" }); 0`);
      // 그림이 멈춘 뒤 누른다(움직이는 중에 누르면 브라우저가 보낸 이동이 끌기로 쳐진다)
      const at = () => evaluate(`(() => { const r = document.querySelector('#hwSvg rect[data-hw="${id}"]').getBoundingClientRect(); return [r.x + r.width * ${fx}, r.y + r.height * ${fy}]; })()`);
      let p = await at();
      for (let i = 0; i < 20; i++) { await sleep(150); const q = await at(); if (Math.abs(q[0] - p[0]) < 0.5 && Math.abs(q[1] - p[1]) < 0.5) break; p = q; }
      const m = shift ? 8 : 0;
      await mouse("mouseMoved", p[0], p[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", p[0], p[1], { modifiers: m }); await mouse("mouseReleased", p[0], p[1], { buttons: 0, modifiers: m });
      // twice: 바로 한 번 더 누른다(그룹 안 상자 하나 고르기, 2026-12-04)
      if (twice) { await sleep(120); await mouse("mousePressed", p[0], p[1], { modifiers: m }); await mouse("mouseReleased", p[0], p[1], { buttons: 0, modifiers: m }); }
      await sleep(400);
    };
    // 도구줄 단추는 묶음 메뉴(추가 ▾·원복 ▾) 안에 있을 수 있다(2026-12-01 사용자 요청으로 묶음). 메뉴 단추의 data-items 에 든 단추도 찾고,
    // 메뉴 안의 단추는 메뉴를 연 뒤 누른다. 메뉴 안에는 짧은 이름('위치'·'크기')이 보이고 원래 이름은 data-full 에 있다(2026-12-02)
    const miniHas = (text) => `[...document.querySelectorAll('#hwMini button')].some((b) => b.textContent.startsWith(${JSON.stringify(text)})
      || (b.dataset.items || "").split("|").some((t) => t.startsWith(${JSON.stringify(text)})))`;
    const mini = async (text) => {
      const T = JSON.stringify(text);
      const where = await evaluate(`(() => { const bs = [...document.querySelectorAll('#hwMini button')];
        const b = bs.find((x) => x.textContent.startsWith(${T})); if (b) { b.click(); return "bar"; }
        const m = bs.find((x) => (x.dataset.items || "").split("|").some((t) => t.startsWith(${T}))); if (m) { m.click(); return "menu:" + m.textContent.replace(" ▾", ""); } return ""; })()`);
      if (where.startsWith("menu:")) {
        const word = where.slice(5);
        await until(`[...document.querySelectorAll('.hwPop.menu .opt')].some((x) => x.dataset.full.startsWith(${T}))`, "도구줄 메뉴 " + text);
        // 메뉴 안의 이름은 묶음 단추의 말을 되풀이하지 않고(원복 → 위치·크기, 추가 → '…'), 제목 줄도 없다(2026-12-02 사용자 지시)
        const said = await evaluate(`[...document.querySelectorAll('.hwPop.menu .opt')].map((x) => x.textContent)`);
        // 묶음 이름은 단추마다 다르므로 누른 묶음 단추의 말로 본다('구성 ▾' 안의 '대상 설비 추가'는 되풀이가 아니다, 2026-12-02)
        if (await evaluate("!!document.querySelector('.hwPop.menu h4')") || said.some((t) => t.includes(word) || /원래/.test(t))) throw new Error("도구줄 메뉴 이름: " + JSON.stringify(said));
        await evaluate(`[...document.querySelectorAll('.hwPop.menu .opt')].find((x) => x.dataset.full.startsWith(${T})).click(); 0`);
      } else if (!where) throw new Error("도구줄에 없는 단추: " + text);
    };
    const saved0 = await evaluate("JSON.stringify(S.collection)");
    // 진단: 도구줄을 닫은 호출 경로를 남긴다(실패할 때 알림에 붙인다)
    await evaluate(`(() => { if (window.__mcOn) return 0; window.__mcOn = true; window.__mc = []; const c = hwCloseMini, d = hwDialogMini, z = hwZoneMini;
      hwCloseMini = function () { if (document.getElementById("hwMini")) window.__mc.push("close " + new Error().stack.split(String.fromCharCode(10)).slice(2, 6).map((x) => x.trim().split(" ")[1]).join("<")); return c(); };
      hwDialogMini = function (id) { window.__mc.push("dialogMini " + id); return d(id); };
      hwZoneMini = function () { window.__mc.push("zoneMini " + hwSel.join()); return z(); }; return 0; })()`);
    const diag = () => evaluate("JSON.stringify((window.__mc || []).slice(-8))");
    const gid = await evaluate("S.collection.groups.find((g) => !g.manual && HW.boxes.some((b) => b.id === 'group:' + g.id + '/collector')).id");
    // 1) 위치 탭: 집계 장치를 누르면 그 수집 그룹 전체(기본 그룹, 2026-12-04 사용자 지시)를 고르고 '그룹 해제'. 두 번 누르면 집계 장치만 고르고
    //    그 상자의 도구줄(바로 저장). 도구줄에는 왼쪽 패널에서 고치는 것(데이터 항목, PLC, 대상 설비 추가 등)이 없다(2026-12-04 사용자 지시)
    await tapHw(`group:${gid}/collector`, 0.5, 0.15);
    await until(`hwSel.length > 2 && hwSel.includes('frame:${gid}') && ` + miniHas("그룹 해제"), "집계 장치를 누르면 그룹 전체");
    await tapHw(`group:${gid}/collector`, 0.5, 0.15, false, true);
    try { await until(`JSON.stringify(hwSel) === '["group:${gid}/collector"]' && ` + miniHas("수량"), "집계 장치 도구줄"); }
    catch (e) {
      throw new Error(e.message + " " + await evaluate(`JSON.stringify({ sel: hwSel, mini: [...document.querySelectorAll('#hwMini button')].map((b) => b.textContent),
        dlg: hwInDialog(), tab: colTab, edit: hwEditing(), mode: HW && HW.mode, gid: ${JSON.stringify(gid)} })`) + " " + await diag());
    }
    const bar = await evaluate("[...document.querySelectorAll('#hwMini button')].flatMap((b) => [b.textContent].concat((b.dataset.items || '').split('|')))");
    if (bar.some((t) => /^(데이터 항목|PLC|대상 설비 추가|통신 방식|집계 장치 바꾸기|열 삭제|구성)/.test(t))) throw new Error("왼쪽 패널과 겹치는 단추: " + JSON.stringify(bar));
    const cnt = `(S.collection.groups.find((g) => g.id === '${gid}').counts || {})['c:' + S.collection.groups.find((g) => g.id === '${gid}').collector]`;
    await mini("수량");
    await until(`!!document.querySelector('#colDlg .hwPop .opt[data-v="2"]')`, "수량 고르기");
    await evaluate(`document.querySelector('#colDlg .hwPop .opt[data-v="2"]').click(); 0`);
    await until(`${cnt} === 2`, "수량 고치기(바로 저장)", 20000);
    if (!(await evaluate("document.getElementById('colMsg').textContent.includes('Ctrl+Z')"))) throw new Error("되돌림 안내");
    // 2) Ctrl+Z 로 되돌리면 처음 구성(창의 구성도 함께)
    await evaluate("hwUndo(); 0"); await sleep(1500);
    await until(`JSON.stringify(S.collection.groups) === ${JSON.stringify(JSON.stringify(JSON.parse(saved0).groups))}`, "되돌리기", 20000);
    // 창의 구성도 되돌린 값으로 맞춘다(hwStep: load 바로 뒤 setColForm, 그다음 loadHw. 2026-12-04 순서를 바꿨다). 맞출 때까지 기다린다
    await until(`JSON.stringify(colEdit.groups) === ${JSON.stringify(JSON.stringify(JSON.parse(saved0).groups))}`, "되돌린 뒤 창의 구성", 20000);
    // 3) 왼쪽 칸을 고치면 저장 전 미리 보기(휠 확대), 되돌리면 작업판 그림
    {
      const link0 = await evaluate("document.getElementById('colUpperLink').value");
      await evaluate("(() => { const s = document.getElementById('colUpperLink'); s.value = 'MQTT'; s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })); return 0; })()");
      await until("!document.getElementById('colPrevBox').hidden && document.getElementById('colPrev').naturalWidth > 0", "저장 전 미리 보기", 20000);
      await evaluate("setColZoom(1); 0");
      const pb = await center("#colPrevBox");
      await send("Input.dispatchMouseEvent", { type: "mouseWheel", x: pb[0], y: pb[1], deltaX: 0, deltaY: -1200 });
      await until("colZoom > 4", "미리 보기 휠 확대");               // 저장 전 미리 보기를 누르면 저장하고 작업판 그림으로 돌아가므로 끌기는 보지 않는다
      await evaluate("setColZoom(1); 0");
      await evaluate(`(() => { const s = document.getElementById('colUpperLink'); s.value = ${JSON.stringify(link0)}; s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })); return 0; })()`);
      await until("!colDirty() && hwInDialog() && document.getElementById('colPrevBox').hidden", "되돌리면 작업판 그림", 20000);
    }
    // 3-2) '그룹 추가'만 누르면 미리 보기는 그대로(작업판 그림, 2026-12-01 사용자 지적). 칸을 고치면 저장 전 미리 보기, 취소하면 다시 작업판 그림
    await evaluate("document.getElementById('colAdd').click(); 0");
    await until("!document.getElementById('colForm').hidden", "그룹 추가 칸");
    await sleep(800);
    if (!(await evaluate("colMoveShown && hwInDialog() && document.getElementById('colPrevBox').hidden && draftGroups() === null")))
      throw new Error("그룹 추가만 눌렀는데 미리 보기가 바뀌었습니다");
    await evaluate(`(() => { const t = document.getElementById('cgData'); t.value = '시험 항목'; t.dispatchEvent(new Event('input', { bubbles: true })); return 0; })()`);
    await until("!!draftGroups() && !document.getElementById('colPrevBox').hidden", "고치면 저장 전 미리 보기", 15000);
    // 그룹 칸 너비(2026-12-01 사용자 요청: 칸 너비가 제각각이었다): 보이는 줄마다 마지막 선택 상자·입력 칸이 같은 오른쪽 끝에 닿는다
    const rights = await evaluate(`(() => { const g = document.querySelector('#cgDlg .cgrid'), R = g.getBoundingClientRect().right, out = [];
      for (const e of g.children) { if (e.tagName === 'LABEL' || !e.offsetParent || e.matches('.ticks')) continue;
        const cs = e.matches('select, input, textarea') ? [e] : [...e.querySelectorAll('select, input:not([type=checkbox]), textarea')].filter((x) => x.offsetParent);
        if (cs.length) out.push([e.id || e.className, Math.round(R - Math.max(...cs.map((x) => x.getBoundingClientRect().right)))]); }
      return out; })()`);
    if (!rights.length || rights.some((r) => Math.abs(r[1]) > 2)) throw new Error("그룹 칸 오른쪽 끝: " + JSON.stringify(rights));
    await shot("_cgform");
    await evaluate("document.getElementById('cgCancel').click(); 0");
    await until("document.getElementById('colForm').hidden && colMoveShown && hwInDialog()", "취소하면 작업판 그림", 15000);
    // 4) 탭을 바꾸지 않고(2026-12-01 구성·위치 탭을 합침) 같은 그림에서 틀을 누르면 크기 점 셋, 모서리 점을 끌면 크기(바로 저장), '크기 원래대로'.
    //    상자를 누르면 그 상자의 도구줄이고 크기 점은 없다. 감싼 틀은 틀의 빈 곳을 눌러 고른다(상자 도구줄의 '틀 선택'은 같은 일이라
    //    2026-12-01 사용자 지시로 뺐다)
    await until("hwEditing() && hwInDialog() && !document.getElementById('colAutoAll').hidden", "틀 고치기(같은 화면)", 20000);
    const fid = "frame:" + gid;
    await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
    await tapHw(`group:${gid}/collector`, 0.5, 0.15, false, true);       // 그룹 안 상자 하나는 두 번 눌러 고른다(2026-12-04)
    // 집계 장치도 크기 점이 있다(2026-12-03 사용자 점검: 상위 시스템·집계 장치·PLC 크기를 바꿀 수 없었다)
    await until(miniHas("수량") + " && document.querySelectorAll('#hwSvg .zr').length === 4", "상자 도구줄");
    if (await evaluate("[...document.querySelectorAll('#hwMini button')].some((b) => /틀 선택|구역 선택/.test(b.textContent))")) throw new Error("상자 도구줄에 '틀 선택'이 남아 있습니다");
    // 붙일 곳이 없는 사람 입력 그룹에는 '틀 아래로'·'틀 안으로'가 없다(붙일 틀이 없다, 2026-12-01 사용자 지시)
    const lone = await evaluate("(S.collection.groups.find((g) => g.manual && !g.host) || {}).id || ''");
    if (lone && (await evaluate(`hwBoxActions('manual:${lone}').map((x) => x[0])`)).some((t) => t === "틀 아래로" || t === "틀 안으로"))
      throw new Error("붙일 곳이 없는 입력 그룹에 '틀 아래로'가 있습니다");
    await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
    await tapHw(fid, 0.5, 0.004);
    await until(`JSON.stringify(hwSel) === '["${fid}"]' && document.querySelectorAll('#hwSvg .zr').length === 4`, "틀 고르기와 크기 점");   // 상하좌우 네 점(2026-12-04 사용자 지시: 모서리 점 없음)
    if (await evaluate("[...document.querySelectorAll('#hwSvg .zr')].map((r) => r.dataset.zr).sort().join() !== 'e,n,s,w'")) throw new Error("크기 점이 상하좌우가 아닙니다");
    const w0 = await evaluate(`HW.boxes.find((b) => b.id === '${fid}').w`);
    const se = await center('#hwSvg .zr[data-zr="e"]');
    await dragMouse(se, [se[0] + 60, se[1]]);
    await until(`HW.boxes.find((b) => b.id === '${fid}').w > ${w0}`, "틀 크기 늘이기", 20000);
    try { await until(miniHas("크기 원래대로"), "크기 원래대로 단추"); } catch (e) { throw new Error(e.message + " " + await diag()); }
    await mini("크기 원래대로");
    await until(`HW.boxes.find((b) => b.id === '${fid}').w === ${w0}`, "크기 원래대로", 20000);
    // 설비 상자도 크기 점으로 늘인다(2026-12-01 사용자 요청: 태블릿 PC 같은 설비도 틀 크기 조정). 도구줄의 '크기 원래대로'로 되돌린다
    {
      const tid = `group:${gid}/target:0`;
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      await tapHw(tid, 0.5, 0.5, false, true);                     // 그룹 안 상자 하나(두 번 누르기)
      await until(`JSON.stringify(hwSel) === '["${tid}"]' && document.querySelectorAll('#hwSvg .zr').length === 4`, "설비 상자의 크기 점");
      const tw0 = await evaluate(`HW.boxes.find((b) => b.id === '${tid}').w`);
      const se2 = await center('#hwSvg .zr[data-zr="e"]');
      await dragMouse(se2, [se2[0] + 50, se2[1]]);
      await until(`HW.boxes.find((b) => b.id === '${tid}').w > ${tw0}`, "설비 상자 크기 늘이기", 20000);
      await until(miniHas("크기 원래대로"), "설비 상자 크기 원래대로 단추");
      await mini("크기 원래대로");
      await until(`HW.boxes.find((b) => b.id === '${tid}').w === ${tw0}`, "설비 상자 크기 원래대로", 20000);
    }
    // 5) 그룹이 둘 이상이면 끌어 고른 것들을 "틀로 묶기"(2026-12-04 사용자 지시: '모든 그룹 한 틀로' 없음), 묶음 틀을 눌러 풀기
    const gids = await evaluate("S.collection.groups.filter((g) => !g.manual && HW.boxes.some((b) => b.id === 'frame:' + g.id && !b.frame)).map((g) => g.id)");
    if (gids.length >= 2) {
      await tapHw("frame:" + gids[0], 0.5, 0.004);
      await until("!!document.getElementById('hwMini') || hwSel.length === 1", "틀 도구줄");
      if (await evaluate(miniHas("모든 그룹 한 틀로"))) throw new Error("'모든 그룹 한 틀로' 단추가 남아 있습니다");
      // 두 그룹 틀을 감싸게 범위로 끈다
      const band = await evaluate(`(() => { const bs = ['frame:${gids[0]}', 'frame:${gids[1]}'].map((id) => hwVis(HW.boxes.find((b) => b.id === id)));
        const sv = document.getElementById('hwSvg'), m = sv.getScreenCTM(), p = (x, y) => { const q = sv.createSVGPoint(); q.x = x; q.y = y; const r = q.matrixTransform(m); return [r.x, r.y]; };
        const x0 = Math.min(...bs.map((b) => b.x)) - 6, y0 = Math.min(...bs.map((b) => b.y)) - 6, x1 = Math.max(...bs.map((b) => b.x + b.w)) + 6, y1 = Math.max(...bs.map((b) => b.y + b.h)) + 6;
        return [p(x0, y0), p(x1, y1)]; })()`);
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      await dragMouse(band[0], band[1]);
      await until(miniHas("틀로 묶기"), "틀로 묶기 단추");
      await mini("틀로 묶기");
      await until("(S.collection.lines || []).some((ln) => ln.box) && HW.boxes.some((b) => b.id.startsWith('lframe:'))", "틀로 묶기", 20000);
      const lid = await evaluate("HW.boxes.find((b) => b.id.startsWith('lframe:')).id");
      await evaluate(`hwSel = ['${lid}']; drawHw(); hwZoneMini(); 0`);
      await until(miniHas("묶음 풀기"), "묶음 풀기 단추");
      await mini("묶음 풀기");
      await until("!(S.collection.lines || []).some((ln) => ln.box) && !HW.boxes.some((b) => b.id.startsWith('lframe:'))", "묶음 풀기", 20000);
    }
    // 6) '구역 추가' 단추는 없다(2026-12-01 사용자 지시). 전에 만든 구역(서버 조작으로 만든다)은 눌러 글 상자를 넣고 삭제한다
    await evaluate("hwSel = []; drawHw(); 0");
    if (await evaluate("!!document.getElementById('colZoneAdd')")) throw new Error("'구역 추가' 단추가 남아 있습니다");
    await evaluate(`hwRun({ op: "add_zone", host: "", fig: HW.mode || "group" }, ""); 0`);
    await until("(S.collection.zones || []).length === 1 && HW.boxes.some((b) => b.kind === 'zone')", "구역 추가", 20000);
    const zid = await evaluate("HW.boxes.find((b) => b.kind === 'zone').id");
    await tapHw(zid, 0.5, 0.5);
    await until(miniHas("글 상자 추가") + " && " + miniHas("기기 추가") + " && " + miniHas("목록 추가"), "구역 도구줄");
    await mini("글 상자 추가");
    await until("!!document.querySelector('#colDlg .hwPop textarea')", "글 상자 창");
    await evaluate("document.querySelector('.hwPop textarea').value = '작업자'; document.querySelector('.hwPop .foot .primary').click(); 0");
    await until("S.collection.zones[0].items.length === 1 && HW.boxes.some((b) => b.kind === 'ztext')", "글 상자 넣기", 20000);
    await tapHw(zid, 0.06, 0.5);                    // 구역 왼쪽 여백(크기 점·요소와 떨어진 곳)
    try { await until(miniHas("구역 삭제"), "구역 삭제 단추"); } catch (e) { throw new Error(e.message + " " + await diag()); }
    await mini("구역 삭제");
    await until("!S.collection.zones && !HW.boxes.some((b) => b.kind === 'zone')", "구역 빼기", 20000);
    const back = await evaluate("JSON.stringify(S.collection.groups)");
    if (back !== JSON.stringify(JSON.parse(saved0).groups)) throw new Error("끝난 뒤 구성이 처음과 다릅니다");
    } finally {                                      // 실패해도 창을 닫고 설치 위치도로 돌아간다(다음 점검이 이어지게)
      await evaluate("if (typeof hwClosePop === 'function') hwClosePop(); hwCloseMini(); if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); 0");
      await until("!document.getElementById('colDlg').open", "창 닫기");
      await evaluate(`document.querySelector('#drList li').click(); 0`);         // 다음 점검은 설치 위치도에서 시작한다
      await until("board === 'layout' && !document.getElementById('stage').hidden && document.getElementById('hwStage').hidden", "설치 위치도로 돌아가기");
    }
  });
  // 연결 기기를 그룹·공정 아래에 붙인다(2026-11-30 사용자 요청). 왼쪽 목록은 한 행에 하나(사진, 명칭, 붙일 곳, 빼기)이고,
  // 행을 누르면 붙일 곳을 고른다. 저장하면 collection.json 의 office_at 에 남고, '붙이지 않음'으로 떼면 지운다
  // 수정 전·후 비교(2026-12-02 사용자 결정, 방안 가): '수정 전'을 누르면 열었을 때의 그림을 지금 그림 왼쪽에 같은 배율로 두고(다시 누르면 끈다), '닫기'는 수정한 것이
  // 있으면 물은 뒤 열었을 때로 되돌린다. 수정한 것이 없으면 묻지 않고, '저장'은 수정 후로 닫는다
  await check("col_before_after", async () => {
    const board0 = await evaluate("board");             // 끝나면 이 작업판으로 돌아온다(앞뒤 점검의 상태를 바꾸지 않는다)
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    const open = async () => {
      await evaluate("openCollection(); 0");
      await until("document.getElementById('colDlg').open && hwInDialog() && !!colOpenSnap && !document.getElementById('colBeforeBtn').hidden && !document.getElementById('colBeforeBtn').disabled", "수정 창과 열었을 때 그림", 20000);
    };
    await evaluate("window.__asked = 0; window.__ka = window.ask; window.ask = async () => { window.__asked++; return true; }; 0");
    try {
      await open();
      await evaluate("document.getElementById('colClose').click(); 0");
      await until("!document.getElementById('colDlg').open", "고치지 않고 닫기", 20000);
      if (await evaluate("window.__asked")) throw new Error("고치지 않았는데 물었습니다");
      await open();
      const id = await evaluate("(HW.boxes.find((b) => ['upper', 'office', 'collector'].includes(b.kind)) || {}).id");
      if (!id) throw new Error("옮길 상자가 없습니다");
      // '수정'은 좌표 배치(2026-12-04): 옮긴 거리는 열었을 때 자리와의 차이로 본다. saveHw 는 지금보다 더 옮긴 양을 더한다
      const I = JSON.stringify(id), x0 = await evaluate(`HW.boxes.find((b) => b.id === ${I}).x`), moved = `Math.round(HW.boxes.find((b) => b.id === ${I}).x - ${x0})`;
      const nudge = (dx) => evaluate(`saveHw(Object.assign(hwOffsets(), { ${I}: { dx: ${dx}, dy: 0 } })); 0`);
      await nudge(37);
      await until(`${moved} === 37`, "상자 옮기기 저장", 20000);
      await evaluate("document.getElementById('colBeforeBtn').click(); 0");
      await until("!document.getElementById('colBeforeView').hidden && document.querySelector('#colBeforeView img').naturalWidth > 0 && document.getElementById('colBeforeBtn').getAttribute('aria-pressed') === 'true'", "수정 전 보기");
      const geo = async () => evaluate(`(() => { const a = document.getElementById('colBeforeView').getBoundingClientRect(), b = document.getElementById('hwImg').getBoundingClientRect();
        return [b.left - a.right, a.top - b.top, (a.width / colOpenSnap.size[HW.mode].w) / (b.width / HW.w), document.getElementById('hwStage').scrollWidth - document.getElementById('hwStage').clientWidth]; })()`);
      let g = await geo();   // 지금 그림 왼쪽, 위를 맞추고 같은 배율, 처음 배율(100%)에서 둘 다 칸에 들어간다
      if (g[0] < 0 || Math.abs(g[1]) > 2 || Math.abs(g[2] - 1) > 0.03 || g[3] > 2) throw new Error("수정 전 그림 자리·배율: " + JSON.stringify(g));
      await nudge(1);                                    // 켠 채로 고쳐도(다시 그려도) 그대로 보인다
      await until(`${moved} === 38`, "켠 채로 옮기기", 20000);
      g = await geo();
      if (await evaluate("document.getElementById('colBeforeView').hidden") || g[0] < 0 || Math.abs(g[2] - 1) > 0.03) throw new Error("다시 그린 뒤 수정 전 그림: " + JSON.stringify(g));
      await evaluate("document.getElementById('colBeforeBtn').click(); 0");
      await until("document.getElementById('colBeforeView').hidden && !document.getElementById('hwStage').classList.contains('cmp')", "다시 누르면 끈다");
      await evaluate("document.getElementById('colClose').click(); 0");
      await until(`!document.getElementById('colDlg').open && window.__asked === 1`, "닫기", 20000);
      await until(`${moved} === 0`, "닫기로 열었을 때로 되돌리기", 20000);
      await open();
      await nudge(37);
      await until(`${moved} === 37`, "상자 옮기기 저장 2", 20000);
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open", "저장으로 닫기", 20000);
      await sleep(600);
      if ((await evaluate(moved)) !== 37) throw new Error("저장했는데 옮긴 자리가 없습니다");
      await open();                                      // 시험 전으로
      await nudge(-37);
      await until(`${moved} === 0`, "시험 전 자리로", 20000);
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open", "시험 전 자리 저장", 20000);
    } finally {
      await evaluate("window.ask = window.__ka; if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); 0");
      if (board0 === "layout") { await evaluate(`document.querySelector('#drList li').click(); 0`); await until("board === 'layout'", "설치 위치도로 돌아가기"); }
    }
  });
  // 도면에서 추가하는 메모(2026-12-02 사용자 지시, docs/hw_notes.md): 메모 ▾ › 메모 추가 → 도면을 누르면 그 자리에 메모와 글 칸,
  // 고른 글자만 색, 형태의 모서리, 지시선 잇기(다음에 누른 상자), 그룹(그룹 안 상자를 누르면 전체)·그룹 해제, 메모 관리 창, 삭제
  await check("note_free_memo", async () => {
    const board0 = await evaluate("board");
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    await evaluate("openCollection(); 0");
    try {
      await until("document.getElementById('colDlg').open && hwInDialog() && !document.getElementById('colNoteMnu').hidden", "수정 창", 20000);
      const n0 = await evaluate("(S.collection.notes || []).length");
      await evaluate("document.getElementById('colNoteBtn').click(); 0");
      await until("!document.querySelector('#colNoteMnu .mpop').hidden", "메모 ▾");
      await evaluate("document.getElementById('colNoteAdd').click(); 0");
      await until("document.getElementById('hwStage').classList.contains('notePlace')", "메모 둘 자리 고르기");
      const lg = await evaluate("(() => { const r = document.querySelector('#hwSvg .hb[data-hw=\"legend\"]').getBoundingClientRect(); return [r.left - 160, r.bottom + 60]; })()");
      await mouse("mouseMoved", lg[0], lg[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", lg[0], lg[1]); await mouse("mouseReleased", lg[0], lg[1], { buttons: 0 });
      await until(`(S.collection.notes || []).length === ${n0 + 1} && !!document.querySelector('.noteRich')`, "메모 추가와 글 칸", 20000);
      const id = await evaluate("S.collection.notes.slice(-1)[0].id"), NK = "note:" + id, NT = `S.collection.notes.find((n) => n.id === ${JSON.stringify(id)})`;
      if (!(await evaluate(`!!${NT}.pos[HW.mode] && !document.getElementById('hwStage').classList.contains('notePlace')`))) throw new Error("메모 자리");
      // 고른 글자만 색(2026-12-02 사용자 결정): 둘째 줄 1~4번째 글자를 파랑으로. 손대지 않은 글자는 색 범위로 저장하지 않는다
      await evaluate(`(() => { const ed = document.querySelector('.noteRich'); ed.innerHTML = '<div>센서 서버</div><div>-CPU 8코어</div>';
        const t = ed.childNodes[1].firstChild, r = document.createRange(); r.setStart(t, 1); r.setEnd(t, 4);
        const s = document.getSelection(); s.removeAllRanges(); s.addRange(r); ed.dispatchEvent(new MouseEvent('mouseup', { bubbles: true })); return 0; })()`);
      await evaluate(`document.querySelector('.noteBar button.sw[data-c="#2e75b6"]').click(); 0`);
      // 다른 색은 HEX 칸(2026-12-02 사용자 지시: 색 고르기 칸의 파란 네모·형식 화살표를 뺀다)
      if (!(await evaluate("!document.querySelector('.noteBar input[type=color]') && !!document.querySelector('.noteBar input.hexIn')"))) throw new Error("글 수정의 HEX 칸");
      await evaluate(`document.querySelector('.noteRich').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true })); 0`);
      await until(`JSON.stringify(${NT}.lines) === '["센서 서버","-CPU 8코어"]'`, "글 저장", 20000);
      const sp = await evaluate(`JSON.stringify(${NT}.spans || [])`);
      if (sp !== JSON.stringify([{ l: 1, s: 1, e: 4, c: "#2e75b6" }])) throw new Error("고른 글자만 색: " + sp);
      // 형태의 모서리(둥글게)
      await evaluate(`(() => { hwSel = [${JSON.stringify(NK)}]; drawHw(); hwBoxActions(${JSON.stringify(NK)}).find((a) => a[0] === "형태")[2](document.querySelector('.hb[data-hw=${JSON.stringify(NK)}]').getBoundingClientRect()); return 0; })()`);
      await until(`!!document.querySelector('.hwPop .opt[data-v="round:1"]')`, "형태 창의 모서리");
      const corner = await evaluate(`[...document.querySelectorAll('.hwPop .opt[data-v^="round:"]')].map((b) => b.textContent + (b.classList.contains('on') ? '*' : '')).join()`);
      if (corner !== "각지게*,둥글게") throw new Error("모서리 선택지(각지게 기본): " + corner);   // 2026-12-02 사용자 지시
      await evaluate(`document.querySelector('.hwPop .opt[data-v="round:1"]').click(); 0`);
      await until(`${NT}.round === true`, "둥근 모서리 저장", 20000);
      // 글 수정 중 HEX 칸으로 색을 주고, 바깥(작업판 배경)을 누르면 저장하고 닫는다(2026-12-02 사용자 지시)
      await evaluate(`hwBoxActions(${JSON.stringify(NK)}).find((a) => a[0] === "글 수정")[2](); 0`);
      await until("!!document.querySelector('.noteRich') && !!document.querySelector('.noteBar input.hexIn')", "글 수정 다시 열기");
      await evaluate(`(() => { const ed = document.querySelector('.noteRich'), t = ed.childNodes[0].firstChild, r = document.createRange(); r.setStart(t, 0); r.setEnd(t, 2);
        const s = document.getSelection(); s.removeAllRanges(); s.addRange(r); ed.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
        const h = document.querySelector('.noteBar input.hexIn'); h.value = '7030a0'; h.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); return 0; })()`);
      const st = await evaluate("(() => { const r = document.getElementById('hwStage').getBoundingClientRect(); return [r.left + 6, r.top + 6]; })()");
      await mouse("mousePressed", st[0], st[1]); await mouse("mouseReleased", st[0], st[1], { buttons: 0 });
      await until(`!document.querySelector('.noteRich') && (${NT}.spans || []).some((s) => s.l === 0 && s.s === 0 && s.e === 2 && s.c === "#7030a0")`, "바깥을 눌러 글 수정 저장·닫기", 20000);
      // 지시선 잇기: 다음에 누른 상자(첫 상위 시스템)와 잇는다(틀을 넘어도 된다)
      await evaluate(`hwBoxActions(${JSON.stringify(NK)}).find((a) => a[0] === "지시선 잇기")[2](); 0`);
      await until("document.getElementById('hwStage').classList.contains('linkPick')", "지시선 이을 상자 고르기");
      const up = await evaluate("(() => { const r = document.querySelector('#hwSvg .hb[data-hw=\"upper:0\"]').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()");
      const upKey = await evaluate("HW.boxes.find((b) => b.id === 'upper:0').key");
      await mouse("mousePressed", up[0], up[1]); await mouse("mouseReleased", up[0], up[1], { buttons: 0 });
      await until(`(S.collection.inner_links || []).some((x) => x.from === ${JSON.stringify(NK)} && x.to === ${JSON.stringify(upKey)}) && !document.getElementById('hwStage').classList.contains('linkPick')`, "지시선 잇기", 20000);
      // 그룹: 메모와 상위 시스템을 골라 '그룹', 메모만 누르면 둘 다 골라지고 '그룹 해제'
      // 범위로 고르면 설비의 그림·명칭 조각, 선 표기 같은 열쇠 없는 상자가 함께 골라진다. 그래도 '그룹'이 뜨고 열쇠 있는 상자만 묶는다(2026-12-02 사용자 지적)
      // 함께 넣는 것: 선 표기·범례(열쇠 없음, 빼고 묶는다)와 고른 상자 자신의 조각(그 상자로 본다). 다른 상자의 조각은 그 상자까지 묶으므로 넣지 않는다
      const extra = await evaluate(`JSON.stringify(HW.boxes.filter((b) => !b.key && (['link', 'legend'].includes(b.kind) || (b.kind === 'part' && [${JSON.stringify(NK)}, "upper:0"].includes(b.id.split('#')[0])))).map((b) => b.id))`);
      if (JSON.parse(extra).length < 1) throw new Error("열쇠 없는 상자를 찾지 못했습니다");
      await evaluate(`hwSel = [${JSON.stringify(NK)}, "upper:0", ...${extra}]; drawHw(); hwMultiMini(); 0`);
      await until("[...document.querySelectorAll('#hwMini button')].some((b) => b.textContent === '그룹')", "그룹 단추(열쇠 없는 상자 포함)");
      await evaluate("[...document.querySelectorAll('#hwMini button')].find((b) => b.textContent === '그룹').click(); 0");
      await until(`(S.collection.obj_groups || []).some((g) => g.keys.includes(${JSON.stringify(NK)}) && g.keys.length === 2)`, "그룹 저장(열쇠 있는 두 상자만)", 20000);
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      const nb2 = await evaluate(`(() => { const r = document.querySelector('.hb[data-hw=${JSON.stringify(NK)}]').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
      await mouse("mousePressed", nb2[0], nb2[1]); await mouse("mouseReleased", nb2[0], nb2[1], { buttons: 0 });
      await until(`hwSel.length === 2 && hwSel.includes("upper:0") && [...document.querySelectorAll('#hwMini button')].some((b) => b.textContent === '그룹 해제')`, "그룹 전체 고르기", 20000);
      await evaluate("[...document.querySelectorAll('#hwMini button')].find((b) => b.textContent === '그룹 해제').click(); 0");
      await until(`!(S.collection.obj_groups || []).some((g) => g.keys.includes(${JSON.stringify(NK)}))`, "그룹 해제", 20000);
      // 메모 관리 창: 이 메모의 지시선(상위 시스템 이름)과 지우기
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); document.getElementById('colNoteMgr').click(); 0");
      await until("document.getElementById('noteMgrDlg').open && document.querySelectorAll('#noteMgrTbl tbody tr').length === S.collection.notes.length", "메모 관리 창");
      const row = await evaluate(`(() => { const i = S.collection.notes.findIndex((n) => n.id === ${JSON.stringify(id)}), tr = document.querySelectorAll('#noteMgrTbl tbody tr')[i];
        return [tr.cells[1].textContent, tr.cells[3].textContent, tr.cells[4].textContent]; })()`);
      if (!row[0].startsWith("센서 서버") || !row[1].includes("둥글게") || !row[1].includes("글 일부 색") || !row[2].includes(await evaluate("HW.boxes.find((b) => b.id === 'upper:0').label")))
        throw new Error("메모 관리 줄: " + JSON.stringify(row));
      await evaluate(`(() => { const i = S.collection.notes.findIndex((n) => n.id === ${JSON.stringify(id)}); document.querySelectorAll('#noteMgrTbl tbody tr')[i].cells[4].querySelector('.lk button').click(); return 0; })()`);
      await until(`!(S.collection.inner_links || []).some((x) => x.from === ${JSON.stringify(NK)} || x.to === ${JSON.stringify(NK)})`, "메모 관리의 지시선 지우기", 20000);
      await evaluate("document.getElementById('noteMgrClose').click(); 0");
      // 삭제
      await evaluate(`hwSel = [${JSON.stringify(NK)}]; drawHw(); hwBoxActions(${JSON.stringify(NK)}).find((a) => a[0] === "삭제")[2](); 0`);
      await until(`!(S.collection.notes || []).some((n) => n.id === ${JSON.stringify(id)}) && !HW.boxes.some((b) => b.id === ${JSON.stringify(NK)})`, "메모 삭제", 20000);
      // 틀(그룹 영역·공정 공간) 안을 눌러도 그 자리에 메모가 놓인다(2026-12-04 사용자 요청: 수집 그룹의 설치 위치를 없애고 실 이름은 메모로 적는다).
      // 저장한 구성을 서버에서 다시 읽어도 글과 자리가 그대로이고, 그림의 메모 상자가 그 틀 안에 있다. 끝에 지운다
      const inFr = await evaluate(`(() => { const st = document.getElementById("hwStage").getBoundingClientRect();
        for (const b of HW.boxes.filter((x) => x.kind === "frame" && !x.inner)) {
          const n = document.querySelector('#hwSvg .hb[data-hw=' + JSON.stringify(b.id) + ']'); if (!n) continue;
          const r = n.getBoundingClientRect(), x = Math.max(r.left, st.left) + 16, y = Math.max(r.top, st.top) + 16;
          if (x < Math.min(r.right, st.right) - 16 && y < Math.min(r.bottom, st.bottom) - 16) return [b.id, x, y];
        } return null; })()`);
      if (!inFr) throw new Error("화면에 보이는 틀이 없습니다");
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); document.getElementById('colNoteBtn').click(); 0");
      await until("!document.querySelector('#colNoteMnu .mpop').hidden", "메모 ▾(틀 안)");
      await evaluate("document.getElementById('colNoteAdd').click(); 0");
      await until("document.getElementById('hwStage').classList.contains('notePlace')", "메모 둘 자리 고르기(틀 안)");
      await mouse("mouseMoved", inFr[1], inFr[2], { button: "none", buttons: 0 });
      await mouse("mousePressed", inFr[1], inFr[2]); await mouse("mouseReleased", inFr[1], inFr[2], { buttons: 0 });
      await until(`(S.collection.notes || []).length === ${n0 + 1} && !!document.querySelector('.noteRich')`, "틀 안 메모 추가와 글 칸", 20000);
      const id2 = await evaluate("S.collection.notes.slice(-1)[0].id"), NK2 = "note:" + id2;
      await evaluate(`(() => { const ed = document.querySelector('.noteRich'); ed.innerHTML = '<div>입고실</div>';
        ed.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true })); return 0; })()`);
      await until(`JSON.stringify(S.collection.notes.find((n) => n.id === ${JSON.stringify(id2)}).lines) === '["입고실"]' && !document.querySelector('.noteRich')`, "틀 안 메모 글 저장", 20000);
      const kept = await evaluate(`(async () => { const d = await api("/api/state", undefined, true), nt = (d.collection.notes || []).find((n) => n.id === ${JSON.stringify(id2)});
        const f = HW.boxes.find((b) => b.id === ${JSON.stringify(inFr[0])}), m = HW.boxes.find((b) => b.id === ${JSON.stringify(NK2)});
        return [!!nt && JSON.stringify(nt.lines), !!nt && !!nt.pos[HW.mode], !!m && m.x >= f.x && m.y >= f.y && m.x < f.x + f.w && m.y < f.y + f.h]; })()`);
      if (JSON.stringify(kept) !== JSON.stringify(['["입고실"]', true, true])) throw new Error("틀 안 메모(다시 읽은 글, 자리, 틀 안): " + JSON.stringify(kept));
      await evaluate(`hwSel = [${JSON.stringify(NK2)}]; drawHw(); hwBoxActions(${JSON.stringify(NK2)}).find((a) => a[0] === "삭제")[2](); 0`);
      await until(`!(S.collection.notes || []).some((n) => n.id === ${JSON.stringify(id2)}) && !HW.boxes.some((b) => b.id === ${JSON.stringify(NK2)})`, "틀 안 메모 삭제", 20000);
    } finally {
      await evaluate("if (document.querySelector('.noteRich')) hwNoteRich.finish(false); if (document.getElementById('noteMgrDlg').open) document.getElementById('noteMgrDlg').close(); if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); 0");
      if (board0 === "layout") { await evaluate(`document.querySelector('#drList li').click(); 0`); await until("board === 'layout'", "설치 위치도로 돌아가기"); }
    }
  });
  // 고치기가 겹칠 때(2026-12-04 Edge 점검 note_free_memo 반복 실패의 원인): 앞 고치기가 그림을 다시 받는 동안 다음 고치기를 누르면,
  // 창의 구성(colEdit)이 아직 옛 값이라 colDirty 가 참이 되고 colSyncSaved 가 옛 구성을 저장해 방금 이은 지시선을 지웠다.
  // 그림 받기(loadHw)를 늦춰 그 틈을 늘린 뒤, 지시선을 잇고 그 값이 들어오자마자 '그룹'을 보낸다. 둘 다 남아야 한다
  await check("hw_run_overlap", async () => {
    const board0 = await evaluate("board");
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    await evaluate("openCollection(); 0");
    let keys = null;
    try {
      await until("document.getElementById('colDlg').open && hwInDialog()", "수정 창", 20000);
      keys = JSON.parse(await evaluate(`JSON.stringify(HW.boxes.filter((b) => b.key && /^(upper|office):/.test(b.id) && !b.id.includes("#")).slice(0, 2).map((b) => b.key))`));
      if (keys.length < 2) throw new Error("이을 상자가 둘 없습니다: " + JSON.stringify(keys));
      if (!(await evaluate("!colDirty()"))) throw new Error("시작할 때 창에 저장하지 않은 수정이 있습니다");
      const K = JSON.stringify(keys);
      await evaluate(`(() => { window.__lh = loadHw; loadHw = async (...a) => { await new Promise((r) => setTimeout(r, 1500)); return window.__lh(...a); };
        window.__r1 = hwRun({ op: "add_inner_link", fig: HW.mode, from: ${K}[0], to: ${K}[1] }, "지시선을 이었습니다"); return 0; })()`);
      await until(`(S.collection.inner_links || []).some((x) => x.from === ${K}[0] && x.to === ${K}[1])`, "지시선 값 받음", 20000);
      await evaluate(`window.__r2 = hwRun({ op: "add_obj_group", fig: HW.mode, keys: ${K} }, "그룹으로 묶었습니다"); 0`);
      if (!(await evaluate("Promise.all([window.__r1, window.__r2]).then((r) => r.every(Boolean))"))) throw new Error("고치기 실패");
      const got = await evaluate(`JSON.stringify([(S.collection.inner_links || []).some((x) => x.from === ${K}[0] && x.to === ${K}[1]),
        (S.collection.obj_groups || []).some((g) => ${K}.every((k) => g.keys.includes(k))), colDirty()])`);
      if (got !== "[true,true,false]") throw new Error("겹친 고치기 뒤 [지시선, 그룹, 창 수정 남음]: " + got);
      // 실행 취소도 같다(2026-12-04, 같은 틈이 실행 취소·다시 실행, 상위 시스템 고치기, 끌어 놓기 소속 변경, 여러 개 삭제에 있었다):
      // 그룹과 지시선을 차례로 되돌리는데, 지시선을 되돌리는 동안 '그룹'을 보내면 지운 지시선이 창의 옛 구성으로 되살아나면 안 된다
      await evaluate("hwUndo()");
      await evaluate("window.__r3 = hwUndo(); 0");
      await until(`!(S.collection.inner_links || []).some((x) => x.from === ${K}[0] && x.to === ${K}[1])`, "지시선 되돌림 값 받음", 20000);
      await evaluate(`window.__r4 = hwRun({ op: "add_obj_group", fig: HW.mode, keys: ${K} }, "그룹으로 묶었습니다"); 0`);
      if (!(await evaluate("Promise.all([window.__r3, window.__r4]).then((r) => r[1] === true)"))) throw new Error("실행 취소 뒤 고치기 실패");
      const got2 = await evaluate(`JSON.stringify([(S.collection.inner_links || []).some((x) => x.from === ${K}[0] && x.to === ${K}[1]),
        (S.collection.obj_groups || []).some((g) => ${K}.every((k) => g.keys.includes(k))), colDirty()])`);
      if (got2 !== "[false,true,false]") throw new Error("실행 취소와 겹친 고치기 뒤 [지시선, 그룹, 창 수정 남음]: " + got2);
    } finally {
      await evaluate("if (window.__lh) { loadHw = window.__lh; delete window.__lh; } 0");
      if (keys) {
        const K = JSON.stringify(keys);
        await evaluate(`(async () => {
          if ((S.collection.obj_groups || []).some((g) => g.keys.includes(${K}[0]))) await hwRun({ op: "remove_obj_group", fig: HW.mode, key: ${K}[0] }, "");
          const j = (S.collection.inner_links || []).findIndex((x) => x.from === ${K}[0] && x.to === ${K}[1]);
          if (j >= 0) await hwRun({ op: "remove_inner_link", index: j }, "");
          return 0; })()`);
      }
      await evaluate("if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); 0");
      if (board0 === "layout") { await evaluate(`document.querySelector('#drList li').click(); 0`); await until("board === 'layout'", "설치 위치도로 돌아가기"); }
    }
  });
  // HW 구성도 '수정'(예전 '수정2', 2026-12-02 사용자 결정, docs/hw_canvas_plan.md): 좌표 배치로 열고, 상자 하나를 옮겨도 다른 상자는 그대로, 실행 취소,
  // 좌우 대칭 맞춤, 정렬, '저장'하면 작업판도 좌표 배치. 위치 조정 방식의 '수정' 단추는 없다(2026-12-04 사용자 지시: '수정2'를 '수정'으로).
  // 여러 상자 한 번에 삭제(Delete, 실행 취소 한 번)
  await check("hw_canvas_edit", async () => {
    const board0 = await evaluate("board");
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    const fig = await evaluate("HW.mode");
    if (await evaluate("!!document.getElementById('colBtn2')")) throw new Error("'수정2' 단추가 남아 있습니다");
    // '한 줄 칸 수'는 없다(2026-12-04 사용자 지시: 사람이 직접 배치). 그룹 창의 데이터 항목은 집계 장치 바로 아래(같은 날: 그림에서 가까이 놓이는 것끼리)
    const form = await evaluate(`[!!document.getElementById('colPerRow'), (document.getElementById('cgCollector').closest('.cgrid > *').nextElementSibling || {}).htmlFor || '']`);
    if (form[0] || form[1] !== "cgData") throw new Error("수정 창 칸: " + JSON.stringify(form));
    await evaluate("document.getElementById('colBtn').click(); 0");
    try {
      await until("document.getElementById('colDlg').open && hwCanvasOn() && HW.fixed && !!HW.canvas && document.getElementById('colTitle').textContent === 'HW 구성도 수정' && !document.getElementById('colAlignMnu').hidden", "수정 창(좌표 배치)", 20000);
      const spots = "JSON.stringify(Object.fromEntries(HW.boxes.filter((b) => !['wire', 'ilink', 'link'].includes(b.kind)).map((b) => [b.id, [b.x, b.y, b.w, b.h]])))";
      const s0 = JSON.parse(await evaluate(spots));
      const oid = await evaluate("(HW.boxes.find((b) => /^office:\\d+$/.test(b.id)) || HW.boxes.find((b) => b.kind === 'target') || HW.boxes.find((b) => b.id === 'legend')).id");
      // 상자 하나를 옮기면(끌기와 같은 값) 그 상자와 그 조각만 움직인다
      await evaluate(`(() => { const o = hwOffsets(); o[${JSON.stringify(oid)}] = { dx: 60, dy: 300 }; saveHw(o); return 0; })()`);
      await until(`HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).y === ${s0[oid][1] + 300}`, "옮긴 상자", 20000);
      const s1 = JSON.parse(await evaluate(spots));
      const moved = Object.keys(s0).filter((k) => JSON.stringify(s0[k]) !== JSON.stringify(s1[k]) && k.split("#")[0] !== oid);
      if (moved.length) throw new Error("다른 상자가 움직였습니다: " + moved.join(", "));
      await evaluate("hwUndo(); 0");
      await until(`HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).y === ${s0[oid][1]}`, "실행 취소", 20000);
      // 좌우 대칭 맞춤: 든 틀(없으면 그림 세로축) 가운데 근처에서 멈추면 가운데에 맞추고 축 안내선을 긋는다. 가장자리 맞춤은 하지 않는다
      // 맞춤은 서버에 선을 곧게 하는 자리를 먼저 묻는다(이어진 선 우선). 이 단계들은 선이 없는 것으로 두고(hwCanvasPost 의 route 를 바꿔) 나머지 맞춤만 본다
      await evaluate("window.__cp = hwCanvasPost; hwCanvasPost = async (body, f) => (body.do === 'route' ? (window.__routes = (window.__routes || 0) + (body.tol ? 1 : 0), { ok: true, lines: [], straight: (body.tol && window.__st) ? ((s) => (window.__st = null, s))(window.__st) : { x: null, y: null } }) : window.__cp(body, f)); 0");
      const snap = await evaluate(`(async () => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(oid)}), host = HW.boxes.find((x) => x.id === b.frame && /^(frame|pframe):/.test(x.id));
        const ups = HW.boxes.filter((x) => /^upper:\\d+$/.test(x.id)), ax = host || (ups.length ? ups.reduce((a, c) => (c.y > a.y ? c : a)) : null);
        if (!ax) return [true, true, true];                // 상위 시스템도 틀도 없는 그림: 맞출 축이 없다
        const p = HW.boxes.find((x) => x.id === b.id + "#pic") || b, A = ax.x + ax.w / 2, off = A - (p.x + p.w / 2) + 5;
        const d = { type: "move", ids: [b.id], raw: [off, 0], dx: off, dy: 0, start: { x: 0, y: 0 } };
        hwDrag = d; await hwCanvasSnap(d, [b], SNAP_PX / document.getElementById('hwSvg').getScreenCTM().a);
        const got = p.x + p.w / 2 + d.dx, guide = !!document.getElementById('hwGuides');
        hwDrag = null; hwClearGuides(); drawHw(); return [Math.abs(got - A) < 0.01, guide, !!d.snapped]; })()`);
      if (snap.join() !== "true,true,true") throw new Error("좌우 대칭 맞춤: " + JSON.stringify(snap));
      // 가까운 상자 맞춤(2026-12-03 사용자 요청): 가장 가까운 상자의 위쪽과 거의 같은 높이에서 멈추면 그 위쪽에 맞춘다
      const edge = await evaluate(`(async () => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(oid)}), thr = SNAP_PX / document.getElementById('hwSvg').getScreenCTM().a;
        const s = hwNearBoxes({ x0: b.x, y0: b.y, x1: b.x + b.w, y1: b.y + b.h }, [b.id])[0]; if (!s) return [true, true, true];
        const dy = s.y - b.y + thr * 0.4, d = { type: "move", ids: [b.id], raw: [0, dy], dx: 0, dy, start: { x: 0, y: 0 } };
        hwDrag = d; await hwCanvasSnap(d, [b], thr);
        const y = b.y + d.dy, ok = !!d.snapped && [s.y, s.y + s.h / 2 - b.h / 2, s.y + s.h - b.h].some((v) => Math.abs(v - y) < 0.01) && !!document.getElementById('hwGuides');
        // 끄는 동안(PPT 처럼, 12-03): 더 움직여 멀어지면 떨어져 마우스를 따라간다
        d.raw = [0, dy + thr * 4]; hwCanvasLive(d);
        const off = Math.abs(b.y + d.dy - y) > thr * 2;     // 붙은 자리에 남지 않고 따라간다(그 자리에서 다른 기준에 붙을 수는 있다)
        hwDrag = null; hwClearGuides(); drawHw(); return [ok, Math.abs(y - (b.y + dy)) <= thr, off]; })()`);
      if (edge.join() !== "true,true,true") throw new Error("가까운 상자 맞춤: " + JSON.stringify(edge));
      // 이어진 선이 있으면 그것이 먼저다(2026-12-03 사용자 지시): 선을 곧게 하는 자리를 서버가 주면 가까운 상자·대칭보다 그 자리에 맞춘다
      const line = await evaluate(`(async () => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(oid)}), thr = SNAP_PX / document.getElementById('hwSvg').getScreenCTM().a;
        window.__st = { x: { d: thr * 1.5, at: 0 }, y: { d: -thr * 1.2, at: 0 } };   // 한 번만 준다(실제 서버는 맞춘 뒤 0 을 준다)
        const d = { type: "move", ids: [b.id], raw: [0, 0], dx: 0, dy: 0, start: { x: 0, y: 0 } };
        hwDrag = d; await hwCanvasSnap(d, [b], thr);
        const r = [Math.abs(d.dx - thr * 1.5) < 0.01, Math.abs(d.dy + thr * 1.2) < 0.01];
        hwDrag = null; hwClearGuides();
        // 선이 이어지지 않은 상자(범례, 글 상자, 선 없는 메모)는 선 맞춤을 묻지도 쓰지도 않는다(2026-12-03 사용자 지시)
        const lg = HW.boxes.find((x) => x.id === 'legend'), d2 = { type: "move", ids: ['legend'], raw: [0, 0], dx: 0, dy: 0, start: { x: 0, y: 0 } };
        window.__routes = 0; hwDrag = d2; await hwCanvasSnap(d2, [lg], thr);
        r.push(window.__routes === 0 && Math.abs(d2.dx - thr * 1.5) > 0.01);
        window.__st = null; hwDrag = null; hwClearGuides(); drawHw(); return r; })()`);
      await evaluate("hwCanvasPost = window.__cp; 0");
      if (line.join() !== "true,true,true") throw new Error("이어진 선 우선 맞춤: " + JSON.stringify(line));
      // 연결 설정 창: '수정2'는 놓은 자리가 붙일 곳을 정하므로 '붙일 곳'·'배치할 자리' 칸이 없다(선 붙는 쪽·수량만, 2026-12-03 사용자 결정)
      const oi = await evaluate("HW.boxes.some((b) => b.id === 'office:0') ? 0 : -1");
      if (oi === 0) {
        await evaluate(`(() => { hwBoxActions('office:0').find((a) => a[0] === "연결 설정")[2](document.querySelector('.hb[data-hw="office:0"]').getBoundingClientRect()); return 0; })()`);
        await until("!!document.querySelector('.hwPop select[data-k=\"side\"]')", "수정2 연결 설정 창");
        const ks = await evaluate("[...document.querySelectorAll('.hwPop select.place')].map((s) => s.dataset.k).join()");
        await evaluate("hwClosePop(); 0");
        if (ks !== "side,qty") throw new Error("수정2 연결 설정 칸: " + ks);
      }
      // 크기 맞춤(2026-12-03 사용자 요청): 크기를 바꾸다 가장 가까운 상자의 너비(또는 오른쪽 가장자리)와 거의 같은 채 멈추면 그 값에 맞춘다
      const size = await evaluate(`(() => { const f = HW.boxes.find((x) => x.kind === 'frame' && !x.inner) || HW.boxes.find((x) => x.id === ${JSON.stringify(oid)});
        const thr = SNAP_PX / document.getElementById('hwSvg').getScreenCTM().a, kids = HW.boxes.filter((x) => hwCarried(x.id, [f.id])).map((x) => x.id);
        const s = hwNearBoxes({ x0: f.x, y0: f.y, x1: f.x + f.w, y1: f.y + f.h }, [f.id].concat(kids))[0]; if (!s) return [true, true];
        const w = s.w + thr * 0.4, d = { type: "fsize", id: f.id, dir: "e", start: { x: 0, y: 0 }, w0: f.w, h0: f.h, w, h: f.h };
        hwDrag = d; hwCanvasSizeSnap(d);
        const ok = !!d.snapped && hwNearBoxes({ x0: f.x, y0: f.y, x1: f.x + w, y1: f.y + f.h }, [f.id].concat(kids)).some((o) => Math.abs(o.w - d.w) < 0.01 || Math.abs(o.x + o.w - f.x - d.w) < 0.01);
        const guide = !!document.getElementById('hwGuides');
        hwDrag = null; hwClearGuides(); drawHw(); return [ok, guide]; })()`);
      if (size.join() !== "true,true") throw new Error("크기 맞춤: " + JSON.stringify(size));
      // 정렬 ▾ > 위쪽: 고른 상자의 위쪽을 맞춘다
      const two = await evaluate("JSON.stringify(HW.boxes.filter((b) => /^upper:\\d+$/.test(b.id)).slice(0, 2).map((b) => b.id))");
      if (JSON.parse(two).length === 2) {
        await evaluate(`hwSel = ${two}; drawHw(); document.querySelector('#colAlignMnu [data-al="left"]').click(); 0`);
        await until(`(() => { const a = ${two}.map((i) => HW.boxes.find((b) => b.id === i)); return a[0].x === a[1].x; })()`, "정렬(왼쪽)", 20000);
        await evaluate("hwUndo(); hwSel = []; 0");
        await until(`(() => { const a = ${two}.map((i) => HW.boxes.find((b) => b.id === i)); return a[0].x === ${s0[JSON.parse(two)[0]][0]} && a[1].x === ${s0[JSON.parse(two)[1]][0]}; })()`, "정렬 실행 취소", 20000);
      }
      // 앞뒤 순서(2026-12-03 사용자 요청): 정렬 ▾ > 맨 앞으로. 그 상자의 순서 값이 생기고 화면에서도 가장 나중(위)에 온다. 실행 취소로 되돌린다
      await evaluate(`hwSel = [${JSON.stringify(oid)}]; drawHw(); document.querySelector('#colAlignMnu [data-al="front"]').click(); 0`);
      await until(`(() => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(oid)}), z = (HW.canvas.boxes[b.ckey] || {}).z;
        const ids = HW.boxes.filter((x) => x.kind !== 'part' && x.kind !== 'link' && x.kind !== 'wire' && x.kind !== 'ilink').map((x) => x.id); return z > 0 && ids[ids.length - 1] === ${JSON.stringify(oid)}; })()`, "맨 앞으로", 20000);
      await evaluate("hwUndo(); hwSel = []; 0");
      await until(`!(HW.canvas.boxes[HW.boxes.find((x) => x.id === ${JSON.stringify(oid)}).ckey] || {}).z`, "순서 실행 취소", 20000);
      // 원래 위치로(2026-12-04 사용자 요청: 모든 요소에. 옮겨 저장해 둔 통신 표기 띠·범례를 되돌릴 단추가 없었다).
      // 자리는 그림 맞춤이 민 거리를 뺀 값으로 견준다. 단추는 도구줄이 쓰는 목록(hwBackActs)의 '원래 위치로'와 그 풍선 도움말로 본다
      const at = (id) => `(() => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(id)}); return JSON.stringify([Math.round((b.x - HW.shift[0]) * 10) / 10, Math.round((b.y - HW.shift[1]) * 10) / 10]); })()`;
      const tips = (id) => `hwBackActs(${JSON.stringify(id)}).filter((a) => a[0] === "원래 위치로").map((a) => a[1]).join()`;
      const goBack = (id) => evaluate(`(() => { hwBackActs(${JSON.stringify(id)}).find((a) => a[0] === "원래 위치로")[2](); return 0; })()`);
      const nudge = (id, dx, dy) => evaluate(`(() => { const o = hwOffsets(), c = o[${JSON.stringify(id)}] || { dx: 0, dy: 0 }; o[${JSON.stringify(id)}] = { dx: c.dx + ${dx}, dy: c.dy + ${dy} }; saveHw(o); return 0; })()`);
      const TIP_SAVED = "최근 저장한 자리로 돌립니다", TIP_HOME = "자동 배치 자리로 돌립니다";
      // ① 창을 연 뒤 옮긴 상자는 전처럼 창을 열 때 자리로(2026-12-02 사용자 결정), Ctrl+Z 로 되돌린다
      const a0 = await evaluate(at(oid)), tip0 = await evaluate(tips(oid));
      await nudge(oid, 60, 300);
      await until(`${tips(oid)} === "${TIP_SAVED}"`, "연 뒤 옮긴 상자의 원래 위치로", 20000);
      await goBack(oid);
      await until(`${at(oid)} === ${JSON.stringify(a0)} && ${tips(oid)} === ${JSON.stringify(tip0)}`, "창을 열 때 자리로", 20000);
      await key("KeyZ", "z", 90, CTRL);
      await until(`${at(oid)} !== ${JSON.stringify(a0)} && ${tips(oid)} === "${TIP_SAVED}"`, "원래 위치로의 실행 취소(Ctrl+Z)", 20000);
      await evaluate("hwUndo(); 0");
      await until(`${at(oid)} === ${JSON.stringify(a0)}`, "옮기기 실행 취소", 20000);
      // ② 틀을 옮기면 안의 상자가 함께 옮겨진다. 함께 옮겨졌을 뿐인 안의 상자는 옮긴 것으로 보지 않고(단추가 달라지지 않는다),
      //    틀의 '원래 위치로'는 안의 상자도 함께 돌린다(틀만 돌아가 안의 상자가 밖에 남았다)
      const fr = await evaluate(`(() => { const kid = (b) => HW.boxes.find((k) => k.frame === b.id && k.ckey && k.id !== ${JSON.stringify(oid)});
        const f = HW.boxes.find((b) => (b.kind === 'frame' || b.kind === 'zone') && kid(b)); return f ? [f.id, kid(f).id] : null; })()`);
      if (fr) {
        const f0 = await evaluate(at(fr[0])), k0 = await evaluate(at(fr[1])), kt0 = await evaluate(tips(fr[1]));
        await nudge(fr[0], 70, 50);
        await until(`${at(fr[1])} !== ${JSON.stringify(k0)} && ${tips(fr[0])} === "${TIP_SAVED}"`, "틀과 함께 옮겨진 안의 상자", 20000);
        if ((await evaluate(tips(fr[1]))) !== kt0) throw new Error("틀과 함께 옮겨졌을 뿐인 상자의 단추가 달라졌습니다: " + await evaluate(tips(fr[1])));
        await goBack(fr[0]);
        await until(`${at(fr[0])} === ${JSON.stringify(f0)} && ${at(fr[1])} === ${JSON.stringify(k0)}`, "틀의 원래 위치로(안의 상자도 함께)", 20000);
        await evaluate("hwUndo(); 0");
        await until(`${at(fr[0])} !== ${JSON.stringify(f0)}`, "틀 원래 위치로의 실행 취소", 20000);
        await evaluate("hwUndo(); 0");
        await until(`${at(fr[0])} === ${JSON.stringify(f0)} && ${at(fr[1])} === ${JSON.stringify(k0)}`, "틀 옮기기 실행 취소", 20000);
      }
      // 저장: 작업판도 좌표 배치. 다시 '수정'을 열어도 좌표 배치다
      await evaluate(`(() => { const o = hwOffsets(); o[${JSON.stringify(oid)}] = { dx: 0, dy: 120 }; saveHw(o); return 0; })()`);
      await until(`HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).y === ${s0[oid][1] + 120}`, "저장 전 옮기기", 20000);
      // ③ 통신 표기 띠와 범례, 틀 안의 상자도 옮겨 함께 저장한다(다시 연 창에서 기본 자리로 돌린다)
      const lid = await evaluate(`(HW.boxes.find((b) => b.kind === 'link') || {}).id || ''`);
      const gid2 = oid !== "legend" && (await evaluate("HW.boxes.some((b) => b.id === 'legend')")) ? "legend" : "";
      for (const [id, dx, dy] of [[lid, -60, 30], [gid2, -40, 0], [fr ? fr[1] : "", 15, 10]]) {
        if (!id) continue;
        await nudge(id, dx, dy);
        await until(`${tips(id)} === "${TIP_SAVED}"`, "연 뒤 옮긴 " + id + "의 원래 위치로", 20000);
      }
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open && !hwCanvas && !document.getElementById('colSave').hasAttribute('aria-busy')", "수정 저장", 20000);
      await until(`!!HW && HW.fixed === true && HW.mode === ${JSON.stringify(fig)} && HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).y === ${s0[oid][1] + 120}`, "작업판의 좌표 배치", 20000);
      // 여러 상자 한 번에 삭제: 대상 설비 둘을 골라 Delete, 실행 취소 한 번으로 모두 되돌린다
      await evaluate("document.getElementById('colBtn').click(); 0");
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && !!HW && HW.fixed", "다시 연 수정 창(좌표 배치)", 20000);
      // ④ 원래 위치로: 예전에 옮겨 저장한 요소(창을 연 뒤에는 옮기지 않았다)는 기본 자리(자동 배치 자리)로 돌린다. 기본 자리에 있으면 단추가 없다
      // 창을 막 연 때의 HW 는 아직 작업판의 그림일 수 있다(HW.canvas 가 없어 단추도 없다). 창의 그림을 받은 뒤에 본다
      await until("!!hwCanvasSnapFig() && !!HW.canvas", "창을 열 때의 배치", 20000);
      const marks = await evaluate(`(() => { const one = (b) => hwBackActs(b.id).filter((a) => a[0] === "원래 위치로");
        const away = HW.boxes.filter((b) => b.home || (b.wkey && b.offset && (b.offset.dx || b.offset.dy))), rest = HW.boxes.filter((b) => (b.ckey || b.wkey) && !away.includes(b));
        const tip = (b) => (/^note:/.test(b.id) ? "처음 둔 자리로 돌립니다" : "${TIP_HOME}");   // 도면에서 추가한 메모는 자동 배치가 없다
        return [away.filter((b) => one(b).length !== 1 || one(b)[0][1] !== tip(b)).map((b) => b.id), rest.filter((b) => one(b).length).map((b) => b.id), away.map((b) => b.id)]; })()`);
      if (marks[0].length || marks[1].length || !marks[2].includes(oid)) throw new Error("저장해 둔 요소의 원래 위치로 단추: " + JSON.stringify(marks));
      const others = `JSON.stringify(HW.boxes.filter((b) => b.ckey).map((b) => [b.id, Math.round((b.x - HW.shift[0]) * 10) / 10, Math.round((b.y - HW.shift[1]) * 10) / 10, b.w, b.h]))`;
      for (const id of [lid, gid2]) {                      // 통신 표기 띠, 범례: 실제로 눌러 고르면 도구줄에 '원래 위치로'
        if (!id) continue;
        await imgSettled();
        await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
        const c = await center(`#hwSvg .hb[data-hw="${id}"]`);
        await mouse("mouseMoved", c[0], c[1], { button: "none", buttons: 0 });
        await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
        await until(`JSON.stringify(hwSel) === '["${id}"]' && [...document.querySelectorAll('#hwMini button')].some((b) => b.textContent === '원래 위치로' && b.title === "${TIP_HOME}")`, "저장해 둔 " + id + "의 원래 위치로 단추", 20000);
        const was = JSON.parse(await evaluate(at(id))), keep = JSON.parse(await evaluate(others)).filter((x) => x[0] !== id);
        const need = JSON.parse(await evaluate(`(() => { const b = HW.boxes.find((x) => x.id === "${id}"); return JSON.stringify(b.home || [-b.offset.dx, -b.offset.dy]); })()`));
        await shot("_back_" + id.replace(/\W/g, "_"));
        await evaluate(`[...document.querySelectorAll('#hwMini button')].find((b) => b.textContent === '원래 위치로').click(); 0`);
        // 돌린 뒤에는 '원래 위치로'가 없다. 범례는 방향 단추('세로 배치', 2026-12-07)가 있어 도구줄이 남고, 통신 표기 띠는 단추가 없어 도구줄이 닫힌다
        await until(`(() => { const b = HW.boxes.find((x) => x.id === "${id}"), t = [...document.querySelectorAll('#hwMini button')].map((x) => x.textContent).join();
          return !b.home && !(b.offset && (b.offset.dx || b.offset.dy)) && !hwBackActs("${id}").length && t === ${JSON.stringify(id === "legend" ? "세로 배치" : "")}; })()`, id + "을(를) 기본 자리로", 20000);
        const now = JSON.parse(await evaluate(at(id))), kept = JSON.parse(await evaluate(others)).filter((x) => x[0] !== id);
        if (Math.abs(now[0] - was[0] - need[0]) > 0.3 || Math.abs(now[1] - was[1] - need[1]) > 0.3) throw new Error(id + "의 기본 자리: " + JSON.stringify({ was, need, now }));
        if (JSON.stringify(kept) !== JSON.stringify(keep)) throw new Error(id + "을(를) 돌릴 때 다른 상자가 움직였습니다");
      }
      {                                                    // 옮겨 저장한 상자(연결 기기 등): 기본 자리로, Ctrl+Z 로 되돌리고 다시 돌린다
        const was = await evaluate(at(oid)), w0 = await evaluate(`HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).w`);
        await goBack(oid);
        await until(`!HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).home && ${tips(oid)} === "" && ${at(oid)} !== ${JSON.stringify(was)}`, "저장해 둔 상자를 기본 자리로", 20000);
        if ((await evaluate(`HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}).w`)) !== w0) throw new Error("원래 위치로가 크기를 바꿨습니다");
        const homeAt = await evaluate(at(oid));
        await key("KeyZ", "z", 90, CTRL);
        await until(`${at(oid)} === ${JSON.stringify(was)} && ${tips(oid)} === "${TIP_HOME}"`, "기본 자리로의 실행 취소(Ctrl+Z)", 20000);
        await goBack(oid);
        await until(`${at(oid)} === ${JSON.stringify(homeAt)} && ${tips(oid)} === ""`, "다시 기본 자리로", 20000);
      }
      if (fr) {                                            // 틀 안의 상자: 틀을 옮긴 뒤에도 (옮겨진) 틀 안의 기본 자리로 돌리고, 틀을 돌리면 함께 돌아온다
        const f1 = await evaluate(at(fr[0])), k1 = JSON.parse(await evaluate(at(fr[1])));
        const need = JSON.parse(await evaluate(`JSON.stringify(HW.boxes.find((b) => b.id === ${JSON.stringify(fr[1])}).home || null)`));
        if (!need) throw new Error("옮겨 저장한 틀 안의 상자에 기본 자리 표시가 없습니다");
        await nudge(fr[0], 70, 50);
        await until(`${at(fr[0])} !== ${JSON.stringify(f1)} && ${tips(fr[0])} === "${TIP_SAVED}" && ${tips(fr[1])} === "${TIP_HOME}"`, "틀을 옮겨도 안의 상자는 틀 안의 기본 자리 기준", 20000);
        await goBack(fr[1]);
        await until(`${tips(fr[1])} === ""`, "옮겨진 틀 안의 기본 자리로", 20000);
        const k2 = JSON.parse(await evaluate(at(fr[1])));
        if (Math.abs(k2[0] - (k1[0] + 70 + need[0])) > 0.3 || Math.abs(k2[1] - (k1[1] + 50 + need[1])) > 0.3) throw new Error("틀 안의 기본 자리: " + JSON.stringify({ k1, need, k2 }));
        await goBack(fr[0]);
        await until(`${at(fr[0])} === ${JSON.stringify(f1)} && ${tips(fr[0])} !== "${TIP_SAVED}"`, "틀을 창을 열 때 자리로", 20000);
        const k3 = JSON.parse(await evaluate(at(fr[1])));
        if (Math.abs(k3[0] - (k1[0] + need[0])) > 0.3 || Math.abs(k3[1] - (k1[1] + need[1])) > 0.3 || (await evaluate(tips(fr[1]))) !== "")
          throw new Error("틀과 함께 돌아온 안의 상자: " + JSON.stringify({ k1, need, k3, tip: await evaluate(tips(fr[1])) }));
      }
      {                                                    // 도면에서 추가한 메모: 자동 배치가 없으므로 처음 둔 자리로 돌린다. 처음 둔 자리에 있으면 단추가 없다
        const n0 = await evaluate("(S.collection.notes || []).length");
        await evaluate(`hwRun({ op: "add_note", fig: HW.mode, x: 40, y: 40, lines: ["원래 위치로 시험"] }, ""); 0`);
        await until(`(S.collection.notes || []).length === ${n0 + 1} && !!HW.canvas && HW.boxes.some((b) => b.id === 'note:' + S.collection.notes[${n0}].id)`, "시험 메모 추가", 20000);
        const nid = await evaluate(`'note:' + S.collection.notes[${n0}].id`), m0 = await evaluate(at(nid));
        if ((await evaluate(tips(nid))) !== "") throw new Error("처음 둔 자리의 메모에 원래 위치로가 있습니다: " + await evaluate(tips(nid)));
        await nudge(nid, 90, 40);
        await until(`${tips(nid)} === "처음 둔 자리로 돌립니다"`, "옮긴 메모의 원래 위치로", 20000);
        await goBack(nid);
        await until(`${at(nid)} === ${JSON.stringify(m0)} && ${tips(nid)} === ""`, "메모를 처음 둔 자리로", 20000);
        await evaluate(`hwRun({ op: "remove_note", id: ${JSON.stringify(nid.slice(5))} }, ""); 0`);
        await until(`(S.collection.notes || []).length === ${n0} && !!HW.canvas && !HW.boxes.some((b) => b.id === ${JSON.stringify(nid)})`, "시험 메모 삭제", 20000);
      }
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      const tg = await evaluate("JSON.stringify(HW.boxes.filter((b) => b.kind === 'target').slice(0, 2).map((b) => b.id))");
      if (JSON.parse(tg).length === 2) {
        const n0 = await evaluate("S.collection.groups.reduce((n, g) => n + g.targets.length, 0)");
        await evaluate(`hwSel = ${tg}; drawHw(); document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Delete', bubbles: true })); 0`);
        await until(`S.collection.groups.reduce((n, g) => n + g.targets.length, 0) === ${n0 - 2}`, "두 상자 삭제", 20000);
        await evaluate("hwUndo(); 0");
        await until(`S.collection.groups.reduce((n, g) => n + g.targets.length, 0) === ${n0}`, "삭제 실행 취소(한 번)", 20000);
      }
    } finally {
      await evaluate("if (window.__cp) { hwCanvasPost = window.__cp; window.__cp = null; } if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); hwCanvas = false; 0");
      if (board0 === "layout") { await evaluate(`document.querySelector('#drList li').click(); 0`); await until("board === 'layout'", "설치 위치도로 돌아가기"); }
    }
  });
  await check("office_attach", async () => {
    // 'HW 구성도 수정' 창은 HW 구성도 작업판의 '수정'으로 연다(2026-12-01: 설치 위치도 작업판에서 바로 열면 고친 뒤 그림을 다시 받지 않아
    // 메모·수량 확인이 그림에 나오지 않았다. 화면에서는 생기지 않는 상태)
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    await evaluate("openCollection(); 0");
    try {
      await until("document.getElementById('colDlg').open && !!document.querySelector('#colOfficeChips select')", "수정 창");
      if (!(await evaluate("document.querySelectorAll('#colOfficeChips .tag').length"))) {   // 연결 기기가 없으면 기준정보 설비 하나를 더한다
        await evaluate(`(() => { const s = document.querySelector("#colOfficeChips select"), o = [...s.options].find((x) => x.value.startsWith("eq:"));
          s.value = o.value; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
        await until("document.querySelectorAll('#colOfficeChips .tag').length > 0", "연결 기기 더하기");
      }
      if (!(await evaluate("colEdit.groups.some((g) => !g.manual)"))) throw new Error("수집 그룹이 없습니다(앞 점검이 만든 그룹을 씁니다)");
      const rows = await evaluate(`(() => { const t = [...document.querySelectorAll('#colOfficeChips .tag')], w = document.getElementById('colOfficeChips');
        return { one: new Set(t.map((e) => e.offsetTop)).size === t.length, fit: w.scrollWidth <= w.clientWidth + 1, where: t.every((e) => e.querySelector('.where')) }; })()`);
      if (!rows.one || !rows.fit || !rows.where) throw new Error("연결 기기 행: " + JSON.stringify(rows));
      const ref = await evaluate("readColForm().office[0]"), gid = await evaluate("colEdit.groups.find((g) => !g.manual).id");
      const c = await evaluate(`(() => { const r = document.querySelector('#colOfficeChips .tag').getBoundingClientRect(); return [r.x + 60, r.y + r.height / 2]; })()`);
      await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
      // '수정'은 좌표 배치(2026-12-04): 놓은 자리가 붙일 곳을 정하므로 연결 설정 창은 선 붙는 쪽·수량만(2026-12-03 사용자 결정)
      await until("!!document.querySelector('.hwPop select.place[data-k=\"side\"]')", "연결 설정 창");
      const secs = await evaluate("[...document.querySelectorAll('.hwPop .sec')].map((s) => s.textContent)");
      if (secs.includes("붙일 곳") || secs.includes("배치할 자리") || !secs.includes("선 붙는 쪽")) throw new Error("연결 설정 창 묶음: " + JSON.stringify(secs));
      const pairRow = await evaluate(`(() => { const s = [...document.querySelectorAll('.hwPop .pair select.place')]; return [s.map((x) => x.dataset.k).join(), new Set(s.map((x) => Math.round(x.getBoundingClientRect().top))).size]; })()`);
      if (pairRow[0] !== "side,qty" || pairRow[1] !== 1) throw new Error("연결 설정 줄: " + JSON.stringify(pairRow));
      await evaluate("hwClosePop(); 0");
      // 그룹에 붙인다(끌어 놓기와 같은 구성 고치기). 뒤의 '선으로 잇기'가 같은 틀의 두 상자를 쓴다
      if (!(await evaluate(`hwRun({ op: "set_office_at", index: readColForm().office.indexOf(${JSON.stringify(ref)}), host: ${JSON.stringify(gid)} }, "")`))) throw new Error("붙일 곳 저장");
      await until(`(S.collection.office_at || {})[${JSON.stringify(ref)}] && S.collection.office_at[${JSON.stringify(ref)}].host === ${JSON.stringify(gid)}
        && document.querySelector('#colOfficeChips .tag .where').textContent.includes('그룹 1')`, "붙인 곳 표시", 20000);
      // 저장하고 다시 연 창(작업판이 창 안에 있을 때) 붙인 기기의 도구줄을 본다(창 칸만 고친 직후는 저장 전 미리 보기라 도구줄이 다르다).
      await until("hwInDialog()", "창 안 작업판", 20000);
      // 붙인 기기의 도구줄: '연결 설정' 하나(2026-12-01 사용자 요청: '붙일 곳: 그룹 N' 이름을 바꾸고, 팝업과 겹치는 '틀 아래로'를 뺐다)
      const tb = await evaluate(`hwMiniButtons("office:" + readColForm().office.indexOf(${JSON.stringify(ref)})).map((b) => b[0])`);
      // 메모는 설비에 붙이지 않고 도면에서 추가한다(2026-12-02 사용자 지시, docs/hw_notes.md): 연결 기기 도구줄에 '메모 추가'가 없다
      if (!tb.includes("외곽선")) throw new Error("연결 기기 도구줄에 '외곽선'이 없습니다(2026-12-04): " + JSON.stringify(tb));
      if (!tb.includes("연결 설정") || tb.includes("메모 추가") || tb.some((t) => t.startsWith("붙일 곳") || t === "틀 아래로" || t === "틀 안으로")) throw new Error("연결 기기 도구줄: " + JSON.stringify(tb));
      // 연결 기기 수량(2026-12-01 사용자 요청: 기준정보 총 수량을 띄우지 말고 몇 대인지 적는다): 적지 않았으면 1대, 적으면 그 대수, 1로 되돌리면 지운다
      // 수량은 '연결 설정' 창의 한 칸이고 도구줄 단추는 없다(2026-12-02 사용자 지시: 도구줄 항목 4개 이하)
      if (tb.some((t) => t.startsWith("수량"))) throw new Error("연결 기기 도구줄에 수량 단추: " + JSON.stringify(tb));
      if (tb.includes("이미지 선택")) throw new Error("연결 기기 도구줄에 '이미지 선택'(2026-12-03 사용자 지시로 뺌): " + JSON.stringify(tb));
      const oi = await evaluate(`readColForm().office.indexOf(${JSON.stringify(ref)})`);
      if (!(await evaluate(`hwRun({ op: "set_office_count", index: ${oi}, n: 3 }, "")`))) throw new Error("연결 기기 수량 저장");   // 끝날 때까지 기다린다(다음 고치기와 겹치지 않게)
      await until(`(S.collection.office_counts || {})[${JSON.stringify(ref)}] === 3`, "연결 기기 수량 3대", 20000);
      if (!(await evaluate(`hwRun({ op: "set_office_count", index: ${oi}, n: 1 }, "")`)))   // 실패하면 까닭(상태 줄·창 안내·저장 전 차이)을 함께 남긴다
        throw new Error("연결 기기 수량 되돌리기 저장: " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, colDirty(), JSON.stringify(readColForm().office), JSON.stringify(S.collection.office)])"));
      await until(`!S.collection.office_counts`, "연결 기기 수량 되돌리기", 20000);
      // 수량은 기준정보 수량 중 놓지 않은 만큼만 고르고, 몇 대 중 몇 대 남았는지 보인다(2026-12-02 사용자 요청)
      const ql = await evaluate(`(() => { const e = S.equipment.find((x) => x.qty_new + x.qty_existing >= 4), r = e && e.id; if (!r) return null;
        const t = e.qty_new + e.qty_existing, q = hwQtyLeft(r, { office: [r], office_counts: { [r]: 2 }, groups: [{ collector: "x", targets: [r], counts: { ["t:" + r]: 1 }, inputs: [] }] });
        return [t, q.total, q.left]; })()`);
      if (ql && (ql[1] !== ql[0] || ql[2] !== ql[0] - 3)) throw new Error("남은 수량 계산: " + JSON.stringify(ql));
      const qp = await evaluate(`(() => { officePlacePick(${oi}, ${JSON.stringify(ref)}, document.querySelector('.hb[data-hw="office:${oi}"]').getBoundingClientRect());
        const q = hwQtyLeft(${JSON.stringify(ref)}, S.collection); return q ? [q.total, q.left] : null; })()`);
      await until(`!!document.querySelector('.hwPop select.place[data-k="qty"]')`, "연결 설정 창의 수량");
      const qv = await evaluate(`(() => { const s = document.querySelector('.hwPop select.place[data-k="qty"]'); return [s.options.length, s.value, (s.parentElement.querySelector('small') || {}).textContent || '']; })()`);
      await evaluate("hwClosePop(); 0");
      if ((qp ? qv[0] !== Math.max(1, 1 + qp[1]) || qv[2] !== "총 " + qp[0] + "대 중 " + qp[1] + "대 남음" : qv[0] !== 10) || qv[1] !== "qty:1") throw new Error("연결 설정 창의 수량: " + JSON.stringify([qp, qv]));
      // 이미지와 그 명칭은 함께 고르고 함께 옮긴다(2026-12-02 사용자 요청)
      const pg = await evaluate(`hwPartGroup("office:${oi}#pic")`);
      if (JSON.stringify(pg) !== JSON.stringify([`office:${oi}#pic`, `office:${oi}#name`])) throw new Error("이미지와 명칭 함께 고르기: " + JSON.stringify(pg));
      // 늘 붙어 있다(2026-12-03 사용자 결정): 명칭 하나만 고른 것(범위 고르기, Shift 누름)도 끌 때는 이미지와 함께
      const tp = await evaluate(`hwTieParts(["office:${oi}#name", "office:${oi}#text"])`);
      if (JSON.stringify([...tp].sort()) !== JSON.stringify([`office:${oi}#name`, `office:${oi}#pic`, `office:${oi}#text`])) throw new Error("이미지와 명칭 늘 함께: " + JSON.stringify(tp));
      // 상자의 '원복 ▾'(위치·크기)은 최근 저장본(창을 연 때)으로 돌린다(2026-12-02 사용자 결정). 그때와 같으면 단추가 없다
      const bid = `office:${oi}`, keyOf = `JSON.stringify(HW.canvas.boxes[HW.boxes.find((b) => b.id === "${bid}").ckey])`;
      const saved0 = await evaluate(`JSON.stringify(hwCanvasSnapFig().boxes[HW.boxes.find((b) => b.id === "${bid}").ckey])`);
      // 저장본과 같아도 기본 자리(자동 배치 자리)가 아니면 그 자리로 돌리는 '원래 위치로'가 있다(2026-12-04 사용자 요청: 모든 요소에).
      // 여기서는 최근 저장본으로 돌리는 단추만 본다(saved: 기본 자리로 돌리는 단추를 뺀 목록)
      const savedActs = `hwBackActs("${bid}").filter((a) => a[1] !== HW_BACK_TIP.home)`;
      if (await evaluate(`${savedActs}.length`) && (await evaluate(keyOf)) === saved0) throw new Error("저장본과 같은데 원복 단추가 있습니다");
      const homeBtn = await evaluate(`[!!HW.boxes.find((b) => b.id === "${bid}").home, hwBackActs("${bid}").filter((a) => a[1] === HW_BACK_TIP.home).map((a) => a[0]).join()]`);
      if (homeBtn[1] !== (homeBtn[0] ? "원래 위치로" : "")) throw new Error("기본 자리로 돌리는 단추: " + JSON.stringify(homeBtn));
      await evaluate(`(() => { const o = hwOffsets(); o["${bid}"] = { dx: 40, dy: 0 }; o["size:${bid}"] = { dx: 30, dy: 0 }; saveHw(o); return 0; })()`);
      await until(`hwBackActs("${bid}").map((a) => a[0]).join() === "원래 위치로,크기 원래대로" && ${savedActs}.length === 2`, "옮기고 늘인 뒤 원복 단추", 20000);
      await evaluate(`(() => { for (const a of ${savedActs}.filter((x) => x[0] === "원래 위치로")) a[2](); return 0; })()`);
      await until(`${savedActs}.map((a) => a[0]).join() === "크기 원래대로"`, "위치만 원복", 20000);
      await evaluate(`(() => { for (const a of ${savedActs}) a[2](); return 0; })()`);
      await until(`${keyOf} === ${JSON.stringify(saved0)} && !${savedActs}.length`, "최근 저장본으로 원복", 20000);
      // 공정 안 요소 잇기(2026-12-02 사용자 결정, docs/hw_inner_links.md): 같은 틀의 상자 두 개를 고르면 "선으로 잇기", 선 손잡이를 누르면
      // 화살표·방향 바꾸기·제외. 선은 요소의 뜻(열쇠)으로 저장한다
      const cid = await evaluate(`"group:" + ${JSON.stringify(gid)} + "/collector"`);
      const pairOk = await evaluate(`(() => { hwSel = [${JSON.stringify(cid)}, "${bid}"]; drawHw(); const p = hwLinkPair(); if (!p) return null; hwLinkMini();
        return [p.map((x) => x.key), [...document.querySelectorAll('#hwMini button')].map((x) => x.textContent)]; })()`);
      if (!pairOk || pairOk[1].join() !== "선으로 잇기") throw new Error("선으로 잇기 도구줄: " + JSON.stringify(pairOk));
      await evaluate(`document.querySelector('#hwMini button').click(); 0`);
      await until(`(S.collection.inner_links || []).length === 1 && S.collection.inner_links[0].from === ${JSON.stringify(pairOk[0][0])} && HW.boxes.some((b) => b.id === "ilink:0")`, "선으로 이음", 20000);
      // 선 가운데 사각형 손잡이 없이 선 어디를 눌러도 도구줄(2026-12-03 사용자 지시): 화면의 선은 polyline, 끝 가까운 곳을 눌러 고른다
      const at = await evaluate(`(() => { const n = document.querySelector('#hwSvg [data-hw="ilink:0"]'); if (!n || n.tagName !== "polyline") return null;
        n.scrollIntoView({ block: "center", inline: "center" }); const q = n.getPointAtLength(n.getTotalLength() * 0.15).matrixTransform(n.getScreenCTM());
        return [Math.round(q.x), Math.round(q.y), document.elementFromPoint(q.x, q.y) === n]; })()`);
      if (!at || !at[2]) throw new Error("지시선을 누를 자리가 없습니다: " + JSON.stringify(at));
      await mouse("mouseMoved", at[0], at[1], { button: "none", buttons: 0 }); await mouse("mousePressed", at[0], at[1]); await mouse("mouseReleased", at[0], at[1], { buttons: 0 });
      await until(`hwSel.join() === "ilink:0" && [...document.querySelectorAll('#hwMini button')].some((x) => x.textContent === "방향 바꾸기")`, "선 끝 쪽을 눌러 고름", 20000);
      const lk = await evaluate(`(() => { hwSel = ["ilink:0"]; drawHw(); hwDialogMini("ilink:0"); return hwMiniButtons("ilink:0").map((x) => x[0]); })()`);
      // 2026-12-07: '화살표 추가'·'화살표 삭제' 단추는 '형태' 창의 화살표 줄(없음·한쪽·양쪽)이 대신하고, 반대 방향 선을 더하는 '선 추가'가 생겼다
      if (lk.join() !== "형태,방향 바꾸기,선 추가,삭제") throw new Error("선 도구줄: " + JSON.stringify(lk));
      await evaluate(`hwMiniButtons("ilink:0")[0][2](document.querySelector('#hwSvg [data-hw="ilink:0"]').getBoundingClientRect()); 0`);
      await until(`!!document.querySelector('.hwPop .opt[data-v="arrow:end"]')`, "선 형태 창", 20000);
      await evaluate(`document.querySelector('.hwPop .opt[data-v="arrow:end"]').click(); 0`);
      await until(`S.collection.inner_links[0].arrow === true && !!document.querySelector('.hwPop .opt.on[data-v="arrow:end"]')`, "화살표(고른 뒤 창은 그대로)", 20000);
      await evaluate("hwClosePop(); 0");
      await evaluate(`hwMiniButtons("ilink:0")[1][2](); 0`);
      await until(`S.collection.inner_links[0].to === ${JSON.stringify(pairOk[0][0])}`, "방향 바꾸기", 20000);
      const other = await evaluate(`(() => { const f = (b) => b && b.frame; const far = HW.boxes.find((b) => b.key && hwLinkHome(b) && hwLinkHome(b) !== hwLinkHome(HW.boxes.find((x) => x.id === "${bid}")));
        if (!far) return "none"; hwSel = ["${bid}", far.id]; return hwLinkPair() ? "pair" : "no"; })()`);
      if (other === "pair") throw new Error("다른 틀의 상자끼리 이을 수 있습니다");
      await evaluate(`hwRemove("ilink:0"); 0`);
      // 2026-12-07: 상위 시스템 사이 기본 선(uline:<순번>)도 누르는 선(kind ilink)이므로 요소 잇는 선은 식별자로 가른다
      await until("!S.collection.inner_links && !HW.boxes.some((b) => /^ilink:/.test(b.id))", "선 지우기", 20000);
      await evaluate("hwSel = []; drawHw(); 0");
      // 왼쪽 행을 눌러도 미리 보기 도구줄과 같은 단추가 모두 있다(2026-12-01 사용자 요청: 왼쪽은 미리 보기에서 할 수 있는 것을 다 포함한다).
      // 연결 기기 행: 연결 팝업 끝 "수정"에 도구줄 단추('연결 설정'·'제외' 빼고), 상위 시스템 행: 같은 단추 팝업
      for (const [rowSel, boxId, skip] of [[`#colOfficeChips .tag`, `office:${oi}`, ["연결 설정", "제외"]], [`#colUpperChips .tag`, "upper:0", ["제외"]]]) {
        await until("hwInDialog()", "작업판 그림");
        const want = await evaluate(`hwBoxActions(${JSON.stringify(boxId)}).map((a) => a[0]).filter((t) => !${JSON.stringify(skip)}.includes(t))`);
        const rc = await evaluate(`(() => { const r = document.querySelector(${JSON.stringify(rowSel)}).getBoundingClientRect(); return [r.x + 60, r.y + r.height / 2]; })()`);
        await mouse("mousePressed", rc[0], rc[1]); await mouse("mouseReleased", rc[0], rc[1], { buttons: 0 });
        if (!want.length) {                              // 도구줄에 더 보일 단추가 없으면 '수정' 칸도 없다(2026-12-03 '이미지 선택'을 뺀 뒤의 연결 기기)
          // 상위 시스템 행은 띄울 단추가 없으면 바로 '상위 시스템' 창을 연다(2026-12-04: 왼쪽 패널과 겹치는 도구줄 단추를 뺐다)
          await until("!!document.querySelector('.hwPop') || document.getElementById('upDlg').open", "왼쪽 행 팝업 " + boxId);
          if (await evaluate("[...document.querySelectorAll('.hwPop .sec')].some((x) => x.textContent === '수정')")) throw new Error("빈 '수정' 칸 " + boxId);
          await evaluate("hwClosePop(); if (document.getElementById('upDlg').open) document.getElementById('upDlg').close(); 0");
          continue;
        }
        await until("[...document.querySelectorAll('.hwPop .sec')].some((x) => x.textContent === '수정')", "왼쪽 행 팝업의 수정 " + boxId);
        const got = await evaluate(`[...document.querySelectorAll('.hwPop .opt[data-v^="act:"]')].map((b) => b.dataset.full)`);
        // 크기·위치 되돌리기는 '원복 ▾' 하나로 묶고, 누르면 그 아래에 '크기'·'위치'가 펼쳐진다(2026-12-02 사용자 요청)
        const back = want.filter((t) => t === "크기 원래대로" || t === "원래 위치로");
        if (back.length) {
          const g = await evaluate(`(() => { const b = [...document.querySelectorAll('.hwPop .grpBtn')].find((x) => x.textContent.startsWith('원복')); if (!b) return null;
            const d = document.querySelector('.hwPop .opts.sub[data-grp="' + b.dataset.grp + '"]'), h0 = d.hidden; b.click();
            return [h0, d.hidden, [...d.querySelectorAll('.opt')].map((x) => x.textContent).join()]; })()`);
          const subs = back.map((t) => (t === "크기 원래대로" ? "크기" : "위치"));
          if (!g || !g[0] || g[1] || subs.some((t) => !g[2].split(",").includes(t))) throw new Error("원복 묶음 " + boxId + ": " + JSON.stringify([g, back]));
        }
        await evaluate("hwClosePop(); 0");
        if (!want.length || want.some((t) => !got.includes(t))) throw new Error("왼쪽 행 팝업 단추 " + boxId + ": " + JSON.stringify({ want, got }));
      }
      // 메모(2026-12-02 사용자 지시, docs/hw_notes.md): 도면에서 추가한 메모를 기기 옆에 두고 형태·빨간 글자 알림·글 수정·삭제
      const ob = await evaluate(`(() => { const b = HW.boxes.find((x) => x.id === "office:" + readColForm().office.indexOf(${JSON.stringify(ref)})); return [b.x + b.w + 40 - HW.shift[0], b.y - HW.shift[1]]; })()`);
      await evaluate(`hwRun({ op: "add_note", fig: HW.mode, x: ${ob[0]}, y: ${ob[1]}, lines: ["메모 시험"] }, ""); 0`);
      await until("(S.collection.notes || []).length === 1 && HW.boxes.some((b) => b.id === 'note:' + S.collection.notes[0].id)", "기기 옆 메모", 20000);
      const NID = await evaluate("'note:' + S.collection.notes[0].id"), N0 = "S.collection.notes[0]";
      const nb = await evaluate(`hwMiniButtons(${JSON.stringify(NID)}).map((b) => b[0])`);
      if (!["글 수정", "형태", "지시선 잇기", "삭제"].every((t) => nb.includes(t))) throw new Error("메모 도구줄: " + JSON.stringify(nb));
      if (!(await evaluate(`hwRun({ op: "set_note_shape", id: ${N0}.id, fill: "none", border: "dashed", edge: "#7f7f7f" }, "")`))) throw new Error("메모 모양 저장");
      await until(`${N0}.fill === 'none' && ${N0}.border === 'dashed' && ${N0}.edge === '#7f7f7f'`, "메모 모양", 20000);
      // 사용자가 직접 고른 빨간색은 막지 않고 저장하며, 메모 바로 옆에 작은 알림을 띄운다(2026-12-02 사용자 결정)
      await evaluate(`(() => { hwBoxActions(${JSON.stringify(NID)}).find((a) => a[0] === "형태")[2](document.querySelector('.hb[data-hw=${JSON.stringify(NID)}]').getBoundingClientRect()); return 0; })()`);
      await until("!!document.querySelector('#noteInkPick')", "메모 형태 창");
      await evaluate(`(() => { const p = document.querySelector('#noteInkPick'); p.value = '#e00000'; p.dispatchEvent(new Event('change')); return 0; })()`);
      await until(`${N0}.ink === '#e00000' && !!document.querySelector('.sideNote')`, "메모 빨간 글자 저장과 옆 알림", 20000);
      const side = await evaluate(`(() => { const n = document.querySelector('.sideNote').getBoundingClientRect(), b = document.querySelector('.hb[data-hw=${JSON.stringify(NID)}]').getBoundingClientRect();
        return [n.left - b.right, Math.abs(n.top - b.top), document.querySelector('.sideNote').textContent]; })()`);
      if (side[0] < 0 || side[0] > 20 || side[1] > 4 || !side[2].includes("빨간색")) throw new Error("메모 옆 알림 자리: " + JSON.stringify(side));
      // '글 수정'은 메모 위에서 바로 고친다. Ctrl+Enter 로 저장
      await evaluate(`hwBoxActions(${JSON.stringify(NID)}).find((a) => a[0] === "글 수정")[2](); 0`);
      await until("!!document.querySelector('.noteRich') && !document.querySelector('.hwPop')", "메모 위 글 칸");
      await evaluate(`(() => { const t = document.querySelector('.noteRich'); t.innerHTML = '<div>글 수정 시험</div>';
        t.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true })); return 0; })()`);
      await until(`!document.querySelector('.noteRich') && JSON.stringify(${N0}.lines) === '["글 수정 시험"]'`, "메모 글 수정", 20000);
      await evaluate(`hwRun({ op: "remove_note", id: ${N0}.id }, ""); 0`);
      await until(`!S.collection.notes && !HW.boxes.some((b) => b.id === ${JSON.stringify(NID)})`, "메모 삭제", 20000);
      const c2 = await evaluate(`(() => { const r = document.querySelector('#colOfficeChips .tag').getBoundingClientRect(); return [r.x + 60, r.y + r.height / 2]; })()`);
      await evaluate(`hwRun({ op: "set_office_at", index: readColForm().office.indexOf(${JSON.stringify(ref)}) }, ""); 0`);   // 떼기(뒤 점검이 오른쪽 열의 연결 기기를 쓴다)
      await until("!S.collection.office_at && !colEdit.office_at", "떼기", 20000);
      // 같은 메뉴에서 선이 붙는 쪽을 고르고(2026-11-30 사용자 요청) 자동으로 되돌린다
      await mouse("mousePressed", c2[0], c2[1]); await mouse("mouseReleased", c2[0], c2[1], { buttons: 0 });
      const pickSide = (v) => evaluate(`(() => { const s = document.querySelector('.hwPop select.place[data-k="side"]'); s.value = "side:${v}"; s.dispatchEvent(new Event("change")); return 0; })()`);
      await until(`!!document.querySelector('.hwPop select.place[data-k="side"]')`, "선 붙는 쪽 메뉴");
      await pickSide("top");
      await until(`(colEdit.office_side || {})[${JSON.stringify(ref)}] === "top"`, "선 붙는 쪽 위");
      await mouse("mousePressed", c2[0], c2[1]); await mouse("mouseReleased", c2[0], c2[1], { buttons: 0 });
      await until(`document.querySelector('.hwPop select.place[data-k="side"]')?.value === "side:top"`, "고른 쪽 표시");
      await pickSide("");
      await until("!colEdit.office_side", "선 붙는 쪽 자동");
      // 다음 줄 잇기(2026-12-02 사용자 요청): 그림마다 따로 고르고 저장할 때 보낸다. 왼쪽 여백(기본)은 적지 않는다
      const rl = await evaluate(`(() => { const s = document.getElementById('colRowLink'), k = byProcess() ? "process_row_link" : "row_link";
        s.value = "gap"; s.dispatchEvent(new Event("change", { bubbles: true })); const on = readColForm()[k];
        s.value = ""; s.dispatchEvent(new Event("change", { bubbles: true })); return [on, k in readColForm(), document.querySelector('label[for="colRowLink"]').textContent]; })()`);
      if (JSON.stringify(rl) !== '["gap",false,"다음 줄 잇기"]') throw new Error("다음 줄 잇기: " + JSON.stringify(rl));
      // 공정 순서 선(2026-12-02 사용자 요청): 공정별 그림에서만 보이고, 켜면 process_flow 를 보낸다
      const fl = await evaluate(`(() => { const s = document.getElementById('colFlow'); s.value = "on"; s.dispatchEvent(new Event("change", { bubbles: true }));
        const on = readColForm().process_flow; s.value = ""; s.dispatchEvent(new Event("change", { bubbles: true }));
        return [on, "process_flow" in readColForm()]; })()`);
      if (JSON.stringify(fl) !== '[true,false]') throw new Error("공정 순서 선: " + JSON.stringify(fl));
      // 창은 라인 묶음의 한 틀(box)·이름 띠(band) 값을 저장할 때 그대로 보낸다(구성 탭에서 묶은 것이 창 저장으로 없어지지 않게)
      const sent = await evaluate(`(() => { colEdit.lines = [{ name: "묶음 시험", groups: [colEdit.groups.find((g) => !g.manual).id], box: true, band: false }];
        const r = readColForm().lines.pop(); colEdit.lines = []; return [r.box, r.band]; })()`);
      if (JSON.stringify(sent) !== "[true,false]") throw new Error("창이 보내는 묶음 값: " + JSON.stringify(sent));
      await evaluate("document.getElementById('colSave').click(); 0");
      // 저장은 요청이 여럿이다(구성 저장, 다시 읽기, 좌표 배치 마무리). 기본 8초로는 바쁜 PC 의 Edge 에서 모자랐다(2026-12-04, 다른 '수정 저장'과 같이 20초)
      try { await until("!document.getElementById('colDlg').open && !S.collection.office_at", "뗀 것 저장", 20000); }
      catch (err) { throw new Error(err.message + ": " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, document.getElementById('colDlg').open, S.collection.office_at || null, document.getElementById('colForm').hidden])")); }
      // 틀만 그리는 사람 입력 그룹과 연결 기기(2026-12-04 사용자 요청: 사람이 입력하는 그룹은 집계 장치를 고르게 하지 않고 틀만 남겨,
      // 연결 기기를 끌어다 놓는다. 입고처럼 한 틀에 서로 다른 기기 둘도 나란히 둔다). 실제 마우스로 그룹 추가 → 공정·(없음)·사람이 입력 →
      // 적용 → 미리 보기를 눌러 저장 → 연결 기기 추가 → 끌어 빈 틀에 놓기 → 저장 → 다시 열기. 끝에 시험 전 구성으로 되돌린다
      const col0 = await evaluate("JSON.stringify(S.collection)");
      const press = async (sel) => { const p = await center(sel); await mouse("mouseMoved", p[0], p[1], { button: "none", buttons: 0 }); await mouse("mousePressed", p[0], p[1]); await mouse("mouseReleased", p[0], p[1], { buttons: 0 }); };
      const pick = (id, v) => evaluate(`(() => { const e = document.getElementById("${id}"); e.value = ${JSON.stringify(v)}; e.dispatchEvent(new Event("change", { bubbles: true })); return e.value; })()`);
      const spot = (id) => evaluate(`(() => { const b = HW.boxes.find((x) => x.id === ${JSON.stringify(id)}); return b ? [Math.round(b.x - HW.shift[0]), Math.round(b.y - HW.shift[1]), Math.round(b.w), Math.round(b.h), b.frame || ""] : null; })()`);
      const onScreen = (id, fx, fy) => evaluate(`(() => { const n = document.querySelector('#hwSvg .hb[data-hw=${JSON.stringify(id)}]'); if (!n) return null;
        const r = n.getBoundingClientRect(), s = document.getElementById('hwStage').getBoundingClientRect(), x = r.x + r.width * ${fx}, y = r.y + r.height * ${fy};
        return [x, y, x > s.left + 4 && x < s.right - 4 && y > s.top + 4 && y < s.bottom - 4]; })()`);
      await evaluate("openCollection(); 0");
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && HW.fixed && !!HW.canvas", "수정 창(틀만 그리는 그룹)", 20000);
      const fig0 = await evaluate("document.getElementById('colColumns').value");   // 공정별 그림에서 본다(공정 틀). 끝에 되돌린다
      if (fig0 !== "process") {
        await pick("colColumns", "process");
        await until("HW.mode === 'process' && S.collection.columns === 'process' && hwInDialog() && HW.fixed && !!HW.canvas", "공정별 그림으로", 20000);
      }
      await press("#colAdd");
      await until("document.getElementById('cgDlg').open", "그룹 창(틀만 그리는 그룹)");
      const proc = await evaluate(`(() => { const used = new Set(colEdit.groups.map((g) => g.process));
        return ([...document.getElementById("cgProcess").options].find((o) => o.value && !used.has(o.value)) || { value: "" }).value; })()`);
      if (!proc) throw new Error("수집 그룹이 없는 공정이 없습니다(빈 틀을 만들 공정)");
      if ((await pick("cgProcess", proc)) !== proc || (await pick("cgCollector", "")) !== "") throw new Error("그룹 창의 공정·집계 장치 (없음) 고르기");
      await press("#cgManual");
      const form = await evaluate(`[document.getElementById("cgManual").checked, document.getElementById("cgMsg").textContent, document.getElementById("cgManual").closest("label").title]`);
      if (form[0] !== true || form[1] || !form[2] || form[2].length > 30) throw new Error("사람이 입력·집계 장치 (없음): 알림 없이 받아야 합니다 " + JSON.stringify(form));
      await shot("_frame_only_form");
      await press("#cgApply");
      await until("!document.getElementById('cgDlg').open", "틀만 그리는 그룹 적용");
      const fg = await evaluate(`(colEdit.groups.find((g) => g.process === ${JSON.stringify(proc)} && g.manual && !g.collector) || { id: "" }).id`);
      if (!fg) throw new Error("적용한 그룹이 창에 없습니다: " + (await evaluate("JSON.stringify(colEdit.groups.map((g) => [g.id, g.process, g.collector, g.manual]))")));
      const FR = (await evaluate("byProcess()")) ? "pframe:" + proc : "frame:" + fg;
      // 적용하면 바로 저장하고 작업판 그림에서 고친다(2026-12-07 사용자 요청: 전에는 저장 전 미리 보기를 눌러야 저장했다)
      await until(`colMoveShown && hwInDialog() && S.collection.groups.some((g) => g.id === ${JSON.stringify(fg)}) && HW.boxes.some((b) => b.id === ${JSON.stringify(FR)})`, "틀만 그리는 그룹 저장", 20000);
      const inFrame = await evaluate(`HW.boxes.filter((b) => (b.frame === ${JSON.stringify(FR)} && b.kind !== "phead") || b.id === "manual:" + ${JSON.stringify(fg)} || b.id.startsWith("group:" + ${JSON.stringify(fg)} + "/")).map((b) => b.id)`);
      if (inFrame.length) throw new Error("틀만 그려야 하는데 안에 든 것이 있습니다: " + JSON.stringify(inFrame));
      const f0 = await spot(FR);
      if (f0[2] < 300 || f0[3] < 200) throw new Error("빈 틀이 연결 기기를 놓기에 작습니다: " + JSON.stringify(f0));
      await shot("_frame_only_saved");
      const dropped = [];
      for (const fx of [0.27, 0.73]) {                   // 서로 다른 연결 기기 둘을 차례로 더하고 끌어 같은 틀에 놓는다
        const ref2 = await evaluate(`(() => { const s = document.querySelector("#colOfficeChips select"), placed = readColForm().office.map(officeBase),
            o = [...s.options].find((x) => x.value.startsWith("eq:") && !x.disabled && !placed.includes(x.value.slice(3)));   // 아직 놓지 않은 기기(같은 기기를 또 놓는 것은 office_instances 가 본다)
          if (!o) return ""; s.value = o.value; s.dispatchEvent(new Event("change", { bubbles: true })); return o.value.slice(3); })()`);
        if (!ref2) throw new Error("연결 기기로 더할 설비가 없습니다");
        await until(`readColForm().office.includes(${JSON.stringify(ref2)})`, "연결 기기 추가 " + ref2);
        await until("!colMoveShown", "연결 기기를 더한 뒤 저장 전 미리 보기");
        await press("#colPrevBox");
        await until(`colMoveShown && hwInDialog() && S.collection.office.includes(${JSON.stringify(ref2)}) && HW.boxes.some((b) => b.id === "office:" + S.collection.office.indexOf(${JSON.stringify(ref2)}))`, "연결 기기 저장 " + ref2, 20000);
        const oid = "office:" + (await evaluate(`S.collection.office.indexOf(${JSON.stringify(ref2)})`));
        await evaluate("hwSel = []; drawHw(); hwCloseMini(); 0");
        // 끌 상자와 놓을 틀이 함께 보이게 화면을 옮기고, 그래도 다 보이지 않으면 축소한다(사용자가 휠로 축소하는 것과 같다)
        let from = null, to = null;
        for (let n = 0; n < 5 && !(from && to && from[2] && to[2]); n++) {
          if (n) await evaluate("setHwZoom(hwZoom / 1.3); 0");
          await evaluate(`(() => { const st = document.getElementById('hwStage'), s = st.getBoundingClientRect(), q = (id) => document.querySelector('#hwSvg .hb[data-hw=' + JSON.stringify(id) + ']').getBoundingClientRect();
            const a = q(${JSON.stringify(oid)}), b = q(${JSON.stringify(FR)});
            st.scrollLeft += (a.x + a.width / 2 + b.x + b.width * ${fx}) / 2 - (s.left + s.width / 2); st.scrollTop += (a.y + a.height / 2 + b.y + b.height * 0.6) / 2 - (s.top + s.height / 2); return 0; })()`);
          await sleep(200);
          from = await onScreen(oid, 0.5, 0.5); to = await onScreen(FR, fx, 0.6);
        }
        if (!from || !to || !from[2] || !to[2]) throw new Error("끌 상자나 놓을 틀이 화면 밖입니다: " + JSON.stringify([oid, from, to]));
        const before = await evaluate(`JSON.stringify(HW.boxes.filter((b) => !["wire", "ilink", "link", "part"].includes(b.kind) && b.id !== ${JSON.stringify(oid)}).map((b) => [b.id, Math.round(b.x - HW.shift[0]), Math.round(b.y - HW.shift[1]), Math.round(b.w), Math.round(b.h)]))`);
        await dragMouse(from, to, 12);
        await until(`((S.collection.office_at || {})[${JSON.stringify(ref2)}] || {}).${FR.startsWith("pframe:") ? "space" : "host"} === ${JSON.stringify(FR.startsWith("pframe:") ? proc : fg)}
          && (HW.boxes.find((b) => b.id === ${JSON.stringify(oid)}) || {}).frame === ${JSON.stringify(FR)}`, "빈 틀에 놓은 연결 기기가 그 틀에 붙음 " + ref2, 20000);
        const at = await spot(oid);
        const cx = at[0] + at[2] / 2, cy = at[1] + at[3] / 2;
        if (cx < f0[0] || cx > f0[0] + f0[2] || cy < f0[1] || cy > f0[1] + f0[3]) throw new Error("놓은 자리가 틀 안이 아닙니다: " + JSON.stringify([at, f0]));
        // 놓아도 틀과 다른 상자(먼저 놓은 기기 포함)는 움직이지 않는다
        const after = await evaluate(`JSON.stringify(HW.boxes.filter((b) => !["wire", "ilink", "link", "part"].includes(b.kind) && b.id !== ${JSON.stringify(oid)}).map((b) => [b.id, Math.round(b.x - HW.shift[0]), Math.round(b.y - HW.shift[1]), Math.round(b.w), Math.round(b.h)]))`);
        if (after !== before) throw new Error("연결 기기를 놓자 다른 상자가 움직였습니다: " + before + " → " + after);
        // 왼쪽 연결 기기 행에 붙인 곳이 보인다
        const where = await evaluate(`[...document.querySelectorAll('#colOfficeChips .tag .where')][readColForm().office.indexOf(${JSON.stringify(ref2)})].textContent`);
        if (FR.startsWith("pframe:") && !where.includes(proc)) throw new Error("왼쪽 행의 붙인 곳 표시: " + where);
        dropped.push([ref2, oid, at]);
      }
      const [a1, a2] = dropped.map((d) => d[2]);
      if (!(a1[0] + a1[2] <= a2[0] || a2[0] + a2[2] <= a1[0])) throw new Error("한 틀의 두 연결 기기가 겹칩니다: " + JSON.stringify([a1, a2]));
      await shot("_frame_only_two_devices");
      // 저장하고 다시 열어도 같은 자리, 문서에 넣는 그림(/img/hw)도 그린다
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open && !document.getElementById('colSave').hasAttribute('aria-busy')", "틀만 그리는 그룹 저장하고 닫기", 20000);
      const png = await evaluate(`(async () => { const r = await fetch("/img/hw?t=" + Date.now()); return [r.status, (await r.arrayBuffer()).byteLength]; })()`);
      if (png[0] !== 200 || png[1] < 1000) throw new Error("저장한 뒤 그림: " + JSON.stringify(png));
      await evaluate("openCollection(); 0");
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && HW.fixed && !!HW.canvas", "다시 연 창(틀만 그리는 그룹)", 20000);
      for (const [ref2, oid, at] of dropped) {
        const again = await spot(oid);
        if (JSON.stringify(again) !== JSON.stringify(at)) throw new Error("다시 열자 자리가 달라졌습니다 " + ref2 + ": " + JSON.stringify([at, again]));
      }
      if (JSON.stringify(await spot(FR)) !== JSON.stringify(f0)) throw new Error("다시 열자 틀이 달라졌습니다: " + JSON.stringify([f0, await spot(FR)]));
      await shot("_frame_only_reopen");
      // 시험 전 구성으로(뒤 점검이 처음 구성을 쓴다): 떼고, 연결 기기와 그룹을 지운 뒤 저장한다
      for (const [ref2] of dropped.slice().reverse()) {
        if (!(await evaluate(`hwRun({ op: "set_office_at", index: S.collection.office.indexOf(${JSON.stringify(ref2)}) }, "")`))) throw new Error("떼기 " + ref2 + ": " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, colDirty(), document.getElementById('colDlg').open])"));
        if (!(await evaluate(`hwRun({ op: "remove_office", index: S.collection.office.indexOf(${JSON.stringify(ref2)}) }, "")`))) throw new Error("연결 기기 지우기 " + ref2 + ": " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, colDirty(), document.getElementById('colDlg').open])"));
      }
      if (!(await evaluate(`hwRun({ op: "remove_group", id: ${JSON.stringify(fg)} }, "")`))) throw new Error("틀만 그리는 그룹 지우기" + ": " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, colDirty(), document.getElementById('colDlg').open])"));
      if (fig0 !== "process") await pick("colColumns", fig0);
      await until(`JSON.stringify(S.collection) === ${JSON.stringify(col0)}`, "시험 전 구성으로", 20000).catch(async (e) => { throw new Error(e.message + ": "
        + (await evaluate(`(() => { const a = S.collection, b = ${col0}; return JSON.stringify(Object.keys({ ...a, ...b }).filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k])).map((k) => [k, a[k], b[k]])); })()`))); });
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open && !document.getElementById('colSave').hasAttribute('aria-busy')", "시험 전 구성 저장", 20000);
    } finally {
      await evaluate("if (typeof hwClosePop === 'function') hwClosePop(); if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); 0");
      await evaluate(`document.querySelector('#drList li').click(); 0`);         // 다음 점검은 설치 위치도에서 시작한다
      await until("board === 'layout'", "설치 위치도로 돌아가기");
    }
  });
  // 같은 연결 기기를 여러 번 놓기(2026-12-04 사용자 요청: 태블릿 PC 를 둘 이상 놓으면 다시 하나로 합쳐졌다). 놓은 것마다 항목 단추와 상자가 따로이고,
  // 놓은 번호("~2")는 화면 어디에도 나오지 않는다. 같은 날 사용자 목표대로 놓은 것마다 외곽선을 두고, 그 안에 메모를 넣고, 둘을 그룹으로 묶어
  // 마우스로 옮긴다(실제 마우스 입력). 저장하고 다시 열어도 그대로이고, 하나를 빼도 다른 것의 외곽선·메모·그룹은 남는다
  await check("office_instances", async () => {
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판", 20000);
    const eq = await evaluate(`(() => { const e = S.equipment.find((x) => x.id === "tablet_pc") || S.equipment.find((x) => !x.nw && Object.keys(x.by_process.new).length);
      return e ? { id: e.id, name: e.name, q: e.by_process.new } : null; })()`);
    if (!eq) throw new Error("신규 수량이 있는 H/W 설비가 없습니다");
    const col0 = await evaluate("JSON.stringify(S.collection)"), FREE = "키오스크";
    const J = JSON.stringify, ID = J(eq.id);
    const setQty = (q) => evaluate(`postJson("/api/equipment/" + encodeURIComponent(${ID}), { qty_new: ${J(q)} }).then((r) => load(false).then(() => r.ok || errorText(r)))`);
    const snap = async (name) => { await imgSettled(); await sleep(400); await shot(name); };   // 그림을 다 받은 뒤에 찍는다
    let acts = 0;                                    // 사람이 누르거나 끄는 횟수(보고용)
    const click = async (x, y, extra = {}) => {
      acts++;
      await mouse("mouseMoved", x, y, { button: "none", buttons: 0, ...extra });
      await mouse("mousePressed", x, y, extra); await mouse("mouseReleased", x, y, { buttons: 0, ...extra });
    };
    const mid = (sel, what) => imgSettled().then(() => evaluate(`(() => { const e = ${sel}; if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.left, r.top, r.width, r.height]; })()`))
      .then((r) => { if (!r) throw new Error("화면에서 찾지 못했습니다: " + what); return r; });
    const hb = (id) => `document.querySelector('#hwSvg .hb[data-hw=${J(id)}]')`;
    const box = (id) => evaluate(`(() => { const b = HW.boxes.find((x) => x.id === ${J(id)}); return b ? [b.x, b.y, b.w, b.h] : null; })()`);
    const idOf = (key) => evaluate(`(HW.boxes.find((b) => b.key === ${J(key)}) || {}).id || null`);
    const miniBtn = async (label) => {
      const sel = `[...document.querySelectorAll('#hwMini button')].find((b) => b.textContent === ${J(label)})`;
      await until("!!" + sel, "도구줄의 '" + label + "'", 20000);
      const c = await mid(sel, label); await click(c[0], c[1]);
    };
    const popOpt = async (v) => {
      const sel = `document.querySelector('.hwPop .opt[data-v=${J(v)}]')`;
      await until("!!" + sel, "선택지 " + v, 20000);
      const c = await mid(sel, v); await click(c[0], c[1]);
    };
    const outside = async () => { const c = await mid("document.getElementById('hwStage')", "작업판"); await click(c[2] + 6, c[3] + 6); await until("!document.querySelector('.hwPop')", "선택 창 닫기"); };
    const noMark = async (where) => {               // 놓은 번호가 글·툴팁·선택지·상자 이름 어디에도 없다
      const bad = await evaluate(`(() => { const d = document.getElementById('colDlg'), out = [], re = /\\S*~\\d+/;
        if (re.test(d.innerText)) out.push(re.exec(d.innerText)[0]);
        for (const e of d.querySelectorAll('[title], option, svg title')) { const s = (e.getAttribute('title') || '') + ' ' + e.textContent; if (re.test(s) && !e.children.length) out.push(re.exec(s)[0]); }
        for (const e of document.querySelectorAll('.hwPop, #hwMini, #status, #colMsg')) if (re.test(e.innerText)) out.push(re.exec(e.innerText)[0]);
        for (const b of (HW && HW.boxes) || []) if (re.test(b.label || '')) out.push(b.label);
        return out; })()`);
      if (bad.length) throw new Error(where + ": 놓은 번호가 보입니다 " + J(bad));
    };
    const r0 = await setQty(Object.fromEntries(Object.entries(eq.q).map(([k, n], i) => [k, n + (i ? 0 : 3)])));   // 시험용 임시 업체의 수량을 3대 늘린다(끝에 되돌린다)
    if (r0 !== true) throw new Error("수량 늘리기: " + r0);
    await evaluate("openCollection(); 0");
    try {
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && !!document.querySelector('#colOfficeChips select')", "수정 창", 20000);
      const mine = `readColForm().office.filter((k) => masterRef(officeBase(k)) === ${ID})`;
      const n0 = await evaluate(mine + ".length"), chips0 = await evaluate("document.querySelectorAll('#colOfficeChips .tag').length");
      const opt = `[...document.querySelectorAll('#colOfficeChips select option')].find((o) => o.value === "eq:" + ${ID})`;
      const pick = (v) => evaluate(`(() => { const s = document.querySelector("#colOfficeChips select"); s.value = ${J(v)}; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
      // 1) 같은 기기를 남은 대수만큼 놓는다. 놓을 때마다 항목 단추가 하나씩 늘고, '추가…'에 남은 대수가 보인다
      await pick("eq:" + eq.id);
      await until(`document.querySelectorAll('#colOfficeChips .tag').length === ${chips0 + 1}`, "첫째 놓기");
      let left = await evaluate(`hwQtyLeft(${ID}, readColForm()).left`);
      if (left < 1) throw new Error("남은 수량이 모자랍니다: " + left);
      let lbl = await evaluate(opt + ".textContent");
      if (!lbl.endsWith("(" + left + "대 남음)")) throw new Error("남은 대수 표시: " + lbl);
      for (let n = left; n > 0; n--) {
        await pick("eq:" + eq.id);
        await until(`${mine}.length === ${n0 + 2 + left - n}`, "하나 더 놓기(전에는 다시 하나로 합쳐졌다)");
      }
      const full = await evaluate(`[${opt}.disabled, ${opt}.textContent, ${opt}.title, hwQtyLeft(${ID}, readColForm()).left]`);
      if (!full[0] || !full[1].endsWith("(남은 수량 없음)") || full[2] !== "기준정보 수량을 모두 놓았습니다" || full[3] !== 0) throw new Error("모두 놓은 뒤의 선택지: " + J(full));
      // 기준정보 밖 기기도 두 번 놓는다. 이름은 둘 다 그대로다
      await pick("free:" + FREE); await pick("free:" + FREE);
      await until(`readColForm().office.filter((k) => officeBase(k) === ${J(FREE)}).length === 2`, "기준정보 밖 기기 두 번");
      const names = await evaluate(`[...document.querySelectorAll('#colOfficeChips .tag')].map((t) => t.firstChild.textContent)`);
      if (names.filter((t) => t === FREE).length !== 2 || names.filter((t) => t.startsWith(eq.name)).length !== n0 + 1 + left) throw new Error("항목 단추 이름: " + J(names));
      await noMark("항목 단추");
      // × 는 그것 하나만 뺀다: 기준정보 밖 기기의 첫째 것, 그리고 같은 기기를 둘만 남긴다
      const dropChip = async (key) => {
        const c = await mid(`[...document.querySelectorAll('#colOfficeChips .tag')][readColForm().office.indexOf(${J(key)})].querySelector('button')`, "× " + key);
        const n = await evaluate("readColForm().office.length");
        await click(c[0], c[1]);
        await until(`readColForm().office.length === ${n - 1} && !readColForm().office.includes(${J(key)})`, "× 로 하나 빼기");
      };
      await dropChip(FREE);
      for (let k = (await evaluate(mine + ".length")); k > 2; k--) await dropChip(await evaluate(mine + ".slice(-1)[0]"));
      const [K1, K2] = await evaluate(mine);
      const office = await evaluate("readColForm().office");
      if (K1 === K2 || !office.includes(FREE + "~2") || office.includes(FREE)) throw new Error("남은 것: " + J(office));
      // 2) 저장 전 미리 보기를 누르면 저장하고 그림에서 고친다. 상자가 놓은 것마다 따로 있다
      const pv = await mid("document.getElementById('colPrevBox')", "미리 보기");
      await click(pv[0], pv[1]);
      await until(`colMoveShown && !colDirty() && JSON.stringify(S.collection.office) === ${J(J(office))} && HW.boxes.some((b) => b.key === ${J("office:" + K2)})`, "저장하고 그림으로", 30000);
      const made = await evaluate(`(() => { const f = (k) => HW.boxes.find((b) => b.key === "office:" + k) || {};
        return [${J(K1)}, ${J(K2)}, ${J(FREE + "~2")}].map((k) => [f(k).id || "", f(k).label || "", f(k).x, f(k).y]); })()`);
      if (made.some((m) => !m[0]) || made[0][1] !== made[1][1] || made[2][1] !== FREE || (made[0][2] === made[1][2] && made[0][3] === made[1][3]))
        throw new Error("놓은 것마다의 상자: " + J(made));
      await noMark("저장한 그림");
      await snap("_office_inst_added");
      // 3) 놓은 것 하나마다: 외곽선 → 아래로 늘이기 → 안에 메모 → 메모 형태(배경 없음) → 상자와 메모를 그룹 → 끌어 옮기기
      const makeBox = async (K, other, lines, spot, move) => {
        const key = "office:" + K, st = `((S.collection.office_style || {})[${J(K)}] || {})`;
        let id = await idOf(key), c = await mid(hb(id + "#pic"), "기기 이미지");
        // 오른쪽 열에서 끌어 빈 곳에 둔다(좌표 배치는 다른 상자를 밀지 않으므로, 외곽선을 늘이기 전에 자리를 잡는다). 같은 기기의 다른 것은 그대로다
        const m0 = await box(id), o0 = await box(await idOf("office:" + other)), k0 = (await mid(hb(id), "기기 상자"))[4] / m0[2];
        acts++; await dragMouse([c[0], c[1]], [c[0] + (spot[0] - m0[0]) * k0, c[1] + (spot[1] - m0[1]) * k0]);
        await until(`(() => { const b = HW.boxes.find((x) => x.key === ${J(key)}); return !!b && Math.abs(b.x - ${spot[0]}) < 60 && Math.abs(b.y - ${spot[1]}) < 60; })()`, "빈 곳으로 옮기기", 20000);
        id = await idOf(key);
        if (J(await box(await idOf("office:" + other))) !== J(o0) || (await evaluate(`!!(S.collection.office_at || {})[${J(K)}]`))) throw new Error("하나만 옮겼는데 같은 기기의 다른 것이 움직였거나 틀에 붙었습니다");
        await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
        c = await mid(hb(id + "#pic"), "기기 이미지");
        await sleep(500); await click(c[0], c[1]);                    // 상자를 누른다 → 도구줄
        await miniBtn("외곽선");
        await popOpt("border:dashed");
        await until(`${st}.border === "dashed" && (HW.boxes.find((b) => b.id === ${J(id)}) || {}).outline === true`, "외곽선 점선", 20000);
        await until("!!document.querySelector('.hwPop .opt[data-v=\"border:dashed\"].on')", "고른 외곽선 표시", 20000);
        await outside();
        // 아래 크기 점을 끌어 외곽선을 아래로 늘인다. 이미지·명칭은 제자리다
        c = await mid(hb(id + "#pic"), "기기 이미지");
        await sleep(500); await click(c[0], c[1]);
        await until("!!document.querySelector('#hwSvg .zr[data-zr=\"s\"]')", "크기 점");
        const b0 = await box(id), p0 = await box(id + "#pic"), h = await mid("document.querySelector('#hwSvg .zr[data-zr=\"s\"]')", "아래 크기 점");
        acts++; await dragMouse([h[0], h[1]], [h[0], h[1] + 70]);
        await until(`(HW.boxes.find((b) => b.id === ${J(id)}) || {}).h > ${b0[3] + 20}`, "외곽선 아래로 늘이기", 20000);
        const b1 = await box(id), p1 = await box(id + "#pic");
        if (J(p0) !== J(p1) || b1[0] !== b0[0] || b1[1] !== b0[1] || b1[2] !== b0[2]) throw new Error("늘인 뒤의 상자·이미지: " + J([b0, b1, p0, p1]));
        // 메모 ▾ › 메모 추가 → 외곽선 안(명칭 아래 빈 곳)을 누른다
        const n0 = await evaluate("(S.collection.notes || []).map((n) => n.id)");
        c = await mid("document.getElementById('colNoteBtn')", "메모 ▾"); await click(c[0], c[1]);
        await until("!document.querySelector('#colNoteMnu .mpop').hidden", "메모 ▾");
        c = await mid("document.getElementById('colNoteAdd')", "메모 추가"); await click(c[0], c[1]);
        await until("document.getElementById('hwStage').classList.contains('notePlace')", "메모 둘 자리 고르기");
        const r = await mid(hb(id), "기기 상자"), nm = await mid(hb(id + "#name"), "기기 명칭");
        const inY = (nm[3] + nm[5] + r[3] + r[5]) / 2;                  // 명칭 아래부터 외곽선 아래까지의 가운데
        await click(r[0], inY);
        await until(`(S.collection.notes || []).length === ${n0.length + 1} && !!document.querySelector('.noteRich')`, "메모 추가와 글 칸", 20000);
        const nid = await evaluate(`S.collection.notes.map((n) => n.id).find((i) => !${J(n0)}.includes(i))`), NK = "note:" + nid;
        const NT = `S.collection.notes.find((n) => n.id === ${J(nid)})`;
        acts++;                                                       // 글 적기(글자 수는 세지 않는다)
        await evaluate(`(() => { const ed = document.querySelector('.noteRich'); ed.innerHTML = ${J(lines.map((t) => "<div>" + t + "</div>").join(""))}; return 0; })()`);
        await outside();                                              // 바깥을 누르면 저장하고 닫는다
        await until(`!document.querySelector('.noteRich') && JSON.stringify(${NT}.lines) === ${J(J(lines))}`, "메모 글 저장", 20000);
        // 메모를 누르고 '형태' → 배경 없음(외곽선은 메모 기본이 없음이다)
        await sleep(300);
        c = await mid(hb(NK), "메모"); await click(c[0], c[1]);
        await miniBtn("형태");
        await popOpt("fill:none");
        await until(`${NT}.fill === "none"`, "메모 배경 없음", 20000);
        await until("!!document.querySelector('.hwPop .opt[data-v=\"fill:none\"].on')", "고른 배경 표시", 20000);
        const bd = await evaluate(`[...document.querySelectorAll('.hwPop .opt[data-v^="border:"]')].filter((b) => b.classList.contains('on')).map((b) => b.textContent).join()`);
        await outside();
        // 메모를 끌어 외곽선 안 가운데로 맞춘다(놓은 자리에 그대로 있고, 기기 상자에 가리지 않는다)
        id = await idOf(key);
        let nb = await box(NK), ob = await box(id), pn = await box(id + "#name");
        const k = (await mid(hb(id), "기기 상자"))[4] / ob[2];           // 화면 px / 그림 좌표
        const want = [ob[0] + ob[2] / 2 - nb[2] / 2, (pn[1] + pn[3] + ob[1] + ob[3]) / 2 - nb[3] / 2];
        if (Math.abs(want[0] - nb[0]) > 3 || Math.abs(want[1] - nb[1]) > 3) {
          c = await mid(hb(NK), "메모"); acts++;
          await sleep(500); await dragMouse([c[0], c[1]], [c[0] + (want[0] - nb[0]) * k, c[1] + (want[1] - nb[1]) * k]);
          await until(`(() => { const b = HW.boxes.find((x) => x.id === ${J(NK)}); return !!b && (b.x !== ${nb[0]} || b.y !== ${nb[1]}); })()`, "메모 옮기기", 20000);
          nb = await box(NK);
        }
        if (nb[0] < ob[0] - 2 || nb[0] + nb[2] > ob[0] + ob[2] + 2 || nb[1] < pn[1] + pn[3] - 12 || nb[1] + nb[3] > ob[1] + ob[3] + 2) throw new Error("메모가 외곽선 안에 있지 않습니다: " + J([nb, ob, pn]));
        await imgSettled();
        const top = await evaluate(`(() => { const r = ${hb(NK)}.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return e && (e.getAttribute('data-hw') || e.tagName + "#" + e.id); })()`);
        if (top !== NK) throw new Error("메모가 다른 상자에 가려 눌리지 않습니다: " + top);
        // 상자와 메모를 골라(Shift) '그룹'
        await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
        c = await mid(hb(id + "#pic"), "기기 이미지"); await sleep(500); await click(c[0], c[1]);
        c = await mid(hb(NK), "메모"); await click(c[0], c[1], { modifiers: SHIFT });
        await miniBtn("그룹");
        await until(`(S.collection.obj_groups || []).some((g) => g.fig === HW.mode && JSON.stringify(g.keys.slice().sort()) === ${J(J([key, NK].sort()))})`, "그룹 저장", 20000);
        // 그룹을 끌어 옮긴다: 외곽선·이미지·명칭·메모가 같은 거리만큼 함께 움직인다
        await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
        id = await idOf(key);
        const ids = [id, id + "#pic", id + "#name", NK], at0 = [];
        for (const i of ids) at0.push(await box(i));
        c = await mid(hb(id + "#pic"), "기기 이미지"); acts++;
        await sleep(500); await dragMouse([c[0], c[1]], [c[0] + move[0], c[1] + move[1]]);
        await until(`(() => { const b = HW.boxes.find((x) => x.id === ${J(id)}); return !!b && (b.x !== ${at0[0][0]} || b.y !== ${at0[0][1]}); })()`, "그룹 옮기기", 20000);
        await until("hwSel.length >= 2 && !document.querySelector('#hwStage.busy')", "옮긴 뒤 그룹 선택");
        const d = [];
        for (let i = 0; i < ids.length; i++) { const b = await box(ids[i]); d.push([Math.round(b[0] - at0[i][0]), Math.round(b[1] - at0[i][1]), b[2] === at0[i][2] && b[3] === at0[i][3]]); }
        if (d.some((x) => x[0] !== d[0][0] || x[1] !== d[0][1] || !x[2]) || (!d[0][0] && !d[0][1])) throw new Error("그룹이 함께 움직이지 않았습니다: " + J(d));
        if (await evaluate(`!!(S.collection.office_at || {})[${J(K)}]`)) throw new Error("그룹을 옮겼는데 틀에 붙었습니다");
        await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
        return { key, nid, NK, bd, spots: J([await box(id), await box(NK)]) };
      };
      const a0 = acts;
      // 빈 곳: 상위 시스템 왼쪽에 위아래로(화면에 보이는 곳)
      const free = await evaluate(`(() => { const y = Math.min(...HW.boxes.filter((b) => /^upper:[0-9]+$/.test(b.id)).map((b) => b.y)); return [[60, y], [60, y + 460]]; })()`);
      const A = await makeBox(K1, K2, ["작업자", "품목코드"], free[0], [12, 10]);
      const perBox = acts - a0;
      await noMark("첫째 상자");
      await snap("_office_inst_first");
      const B = await makeBox(K2, K1, ["작업자", "수량"], free[1], [14, 8]);
      await noMark("둘째 상자");
      await snap("_office_inst_both");
      // 4) 저장하고 다시 열어도 놓은 것마다 외곽선·메모·그룹·자리가 그대로다
      const kept = `(() => { const c = S.collection, g = (c.obj_groups || []).filter((x) => x.fig === HW.mode).map((x) => x.keys.slice().sort().join("|")).sort();
        const at = (k) => { const b = HW.boxes.find((x) => x.key === k); return b ? [b.x, b.y, b.w, b.h] : null; };
        return JSON.stringify({ office: c.office.filter((k) => masterRef(officeBase(k)) === ${ID}), style: c.office_style || null, groups: g,
          notes: (c.notes || []).map((n) => [n.id, n.lines.join("/"), n.fill || ""]), spots: [${J(A.key)}, ${J(A.NK)}, ${J(B.key)}, ${J(B.NK)}].map(at) }); })()`;
      const before = await evaluate(kept);
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open && !hwCanvas && !document.getElementById('colSave').hasAttribute('aria-busy')", "수정 저장", 30000);
      await until(`!!HW && HW.fixed === true && HW.boxes.some((b) => b.key === ${J(B.key)} && b.outline)`, "작업판의 그림", 20000);
      if ((await evaluate(kept)) !== before) throw new Error("저장한 뒤 작업판: " + (await evaluate(kept)) + " ≠ " + before);
      await snap("_office_inst_board");
      await evaluate("document.getElementById('colBtn').click(); 0");
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && !!HW && HW.fixed && !!document.querySelector('#colOfficeChips select')", "다시 연 수정 창", 20000);
      if ((await evaluate(kept)) !== before) throw new Error("다시 연 창: " + (await evaluate(kept)) + " ≠ " + before);
      const st = JSON.parse(before).style || {};
      if ((st[K1] || {}).border !== "dashed" || (st[K2] || {}).border !== "dashed" || JSON.parse(before).groups.filter((g) => g.includes(A.NK) || g.includes(B.NK)).length !== 2) throw new Error("놓은 것마다의 값: " + before);
      await noMark("다시 연 창");
      // 5) 그룹에 든 메모를 누르면 그 상자와 함께 골라진다(둘째 것). 첫째 것은 골라지지 않는다
      let c = await mid(hb(B.NK), "둘째 메모"); await click(c[0], c[1]);
      const i1 = await idOf(A.key), i2 = await idOf(B.key);
      await until(`hwSel.includes(${J(i2)}) && hwSel.includes(${J(B.NK)}) && !hwSel.includes(${J(i1)}) && !hwSel.includes(${J(A.NK)})`, "둘째 그룹만 고르기");
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      // 6) 첫째 것을 빼도(항목 단추의 ×, 미리 보기를 눌러 저장) 둘째 것의 외곽선·메모·그룹·자리는 그대로다
      const spot2 = await evaluate(`JSON.stringify([${J(B.key)}, ${J(B.NK)}].map((k) => { const b = HW.boxes.find((x) => x.key === k); return [b.x, b.y, b.w, b.h]; }))`);
      await dropChip(K1);
      await until("!document.getElementById('colPrevBox').hidden && !colMoveShown", "저장 전 미리 보기");
      c = await mid("document.getElementById('colPrevBox')", "미리 보기"); await click(c[0], c[1]);
      await until(`colMoveShown && !colDirty() && !S.collection.office.includes(${J(K1)}) && S.collection.office.includes(${J(K2)}) && !HW.boxes.some((b) => b.key === ${J(A.key)})
        && HW.boxes.some((b) => b.key === ${J(B.key)})`, "첫째 것 제외", 30000);
      const rest = await evaluate(`JSON.stringify([S.collection.office_style, (S.collection.obj_groups || []).filter((g) => g.keys.includes(${J(B.key)})).length,
        (S.collection.obj_groups || []).filter((g) => g.keys.includes(${J(A.key)})).length,
        [${J(B.key)}, ${J(B.NK)}].map((k) => { const b = HW.boxes.find((x) => x.key === k); return b && [b.x, b.y, b.w, b.h]; }), readColForm().office.includes(${J(K2)})])`);
      if (rest !== J([{ [K2]: { border: "dashed" } }, 1, 0, JSON.parse(spot2), true])) throw new Error("첫째 것을 뺀 뒤 둘째 것: " + rest + " / " + spot2);
      if ((await evaluate(`[...document.querySelectorAll('#colOfficeChips .tag')].filter((t) => t.firstChild.textContent.startsWith(${J(eq.name)})).length`)) !== n0 + 1) throw new Error("항목 단추가 하나만 빠지지 않았습니다");
      await noMark("하나 뺀 뒤");
      await snap("_office_inst_removed");
      return "상자 하나(외곽선 + 메모 + 그룹 + 옮기기)에 누르기·끌기 " + perBox + "번, 메모 외곽선 기본: " + A.bd;
    } catch (e) {
      await snap("_office_inst_fail");
      throw new Error(e.message + " / " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, document.getElementById('colPrevNote').textContent, hwSel, HW && [HW.w, HW.h]])"));
    } finally {
      // 뒤 점검을 위해 수집 구성과 수량을 처음대로 되돌린다
      await evaluate("if (document.querySelector('.noteRich')) hwNoteRich.finish(false); if (typeof hwClosePop === 'function') hwClosePop(); if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); hwCanvas = false; 0");
      const back = [await evaluate(`postJson("/api/collection", ${col0}).then((r) => r.ok || errorText(r))`), await setQty(eq.q)];
      if (back.some((r) => r !== true)) throw new Error("수집 구성·수량을 처음대로 되돌리지 못했습니다: " + J(back));
      await evaluate(`document.querySelector('#drList li').click(); 0`);         // 다음 점검은 설치 위치도에서 시작한다
      await until("board === 'layout'", "설치 위치도로 돌아가기");
    }
  });
  // 공정 틀 안에 연결 기기를 꾸며 놓기(2026-12-07 사용자 목표: "태블릿(연결 기기)은 외곽선 만들고 안에 메모장 넣고 적당히 마우스로 위치 맞춰서
  // 그룹짓고 배치"). 따로 만든 기능(같은 기기 여러 번, 틀만 있는 사람 입력 그룹, 외곽선, 메모, 그룹)을 합친 흐름 전체를 실제 마우스로 본다.
  // 길 (가): 공정 틀의 "연결 기기 추가"로 틀에 붙여 놓은 뒤 외곽선·메모·그룹. 길 (나): 왼쪽에서 더해 틀 밖에서 꾸민 뒤 그룹째 틀에 끌어 놓기.
  // 어느 길이든 같은 모양(외곽선·크기·이미지)이고, 틀을 옮기면 틀 안에 보이는 것(메모·기기)이 모두 함께 움직인다(끄는 동안에도, 실행 취소·원래 위치로도).
  // 전에는 붙인 기기에 외곽선이 듣지 않았고, 그룹째 끌면 틀에 붙지 않았고, 틀을 옮기면 메모가 제자리에 남았다
  await check("hw_frame_goal", async () => {
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판", 20000);
    const eq = await evaluate(`(() => { const e = S.equipment.find((x) => x.id === "tablet_pc") || S.equipment.find((x) => !x.nw && Object.keys(x.by_process.new).length);
      return e ? { id: e.id, name: e.name, q: e.by_process.new } : null; })()`);
    if (!eq) throw new Error("신규 수량이 있는 H/W 설비가 없습니다");
    const col0 = await evaluate("JSON.stringify(S.collection)"), FREE = "키오스크";
    const J = JSON.stringify, ID = J(eq.id);
    const setQty = (q) => evaluate(`postJson("/api/equipment/" + encodeURIComponent(${ID}), { qty_new: ${J(q)} }).then((r) => load(false).then(() => r.ok || errorText(r)))`);
    let acts = 0;                                    // 사람이 누르거나 끄는 횟수(보고용)
    const click = async (x, y, extra = {}) => {
      acts++;
      await mouse("mouseMoved", x, y, { button: "none", buttons: 0, ...extra });
      await mouse("mousePressed", x, y, extra); await mouse("mouseReleased", x, y, { buttons: 0, ...extra });
    };
    const mid = (sel, what) => imgSettled().then(() => evaluate(`(() => { const e = ${sel}; if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.left, r.top, r.width, r.height]; })()`))
      .then((r) => { if (!r) throw new Error("화면에서 찾지 못했습니다: " + what); return r; });
    const hb = (id) => `document.querySelector('#hwSvg .hb[data-hw=${J(id)}]')`;
    const box = (id) => evaluate(`(() => { const b = HW.boxes.find((x) => x.id === ${J(id)}); return b ? [b.x, b.y, b.w, b.h] : null; })()`);
    const idOf = (key) => evaluate(`(HW.boxes.find((b) => b.key === ${J(key)}) || {}).id || null`);
    const pt = (x, y) => evaluate(`(() => { const m = document.getElementById('hwSvg').getScreenCTM(); return [m.a * ${x} + m.e, m.d * ${y} + m.f, m.a]; })()`);
    const miniBtn = async (label) => {
      const sel = `[...document.querySelectorAll('#hwMini button')].find((b) => b.textContent === ${J(label)})`;
      await until("!!" + sel, "도구줄의 '" + label + "'", 20000);
      const c = await mid(sel, label); await click(c[0], c[1]);
    };
    const popOpt = async (v) => {
      const sel = `document.querySelector('.hwPop .opt[data-v=${J(v)}]')`;
      await until("!!" + sel, "선택지 " + v, 20000);
      const c = await mid(sel, v); await click(c[0], c[1]);
    };
    const outside = async () => { const c = await mid("document.getElementById('hwStage')", "작업판"); await click(c[2] + 6, c[3] + 6); await until("!document.querySelector('.hwPop')", "선택 창 닫기"); };
    const clear = () => evaluate("hwSel = []; hwCloseMini(); if (typeof hwClosePop === 'function') hwClosePop(); drawHw(); 0");
    // 고른 상자들이 미리 보기에 다 보이게 확대·이동한다(사용자의 휠 확대·끌어 이동과 같은 결과)
    const view = async (ids, room = 1.3) => {
      await imgSettled();
      await evaluate(`(() => { const st = document.getElementById('hwStage'), sv = document.getElementById('hwSvg'), bs = HW.boxes.filter((b) => ${J(ids)}.includes(b.id));
        if (!bs.length) return 0;
        const x0 = Math.min(...bs.map((b) => b.x)), y0 = Math.min(...bs.map((b) => b.y)), x1 = Math.max(...bs.map((b) => b.x + b.w)), y1 = Math.max(...bs.map((b) => b.y + b.h));
        setHwZoom(hwZoom * Math.min(st.clientWidth / ((x1 - x0) * ${room}), st.clientHeight / ((y1 - y0) * ${room})) / sv.getScreenCTM().a);
        const m = sv.getScreenCTM(), s = st.getBoundingClientRect();
        st.scrollLeft += m.a * (x0 + x1) / 2 + m.e - (s.left + st.clientWidth / 2); st.scrollTop += m.d * (y0 + y1) / 2 + m.f - (s.top + st.clientHeight / 2); return 0; })()`);
      await sleep(200);
    };
    const clickBox = async (id, extra = {}, fx = 0.5, fy = 0.5) => {
      const b = await box(id); if (!b) throw new Error("상자가 없습니다: " + id);
      const p = await pt(b[0] + b[2] * fx, b[1] + b[3] * fy);
      await sleep(480); await click(p[0], p[1], extra);              // 앞의 누름과 두 번 누르기로 읽히지 않게
    };
    // 틀 안의 빈 곳(다른 상자·선 손잡이가 덮지 않은 자리, 아래쪽부터 찾는다): 틀을 누르거나 끌 때 잡는 자리
    const frameSpot = async (fr) => {
      const q = await evaluate(`(() => { const f = HW.boxes.find((b) => b.id === ${J(fr)}), rest = HW.boxes.filter((b) => b.id !== f.id);
        for (const dy of [f.h - 7, f.h - 30, f.h - 60, 12, 40, f.h / 2]) for (const fx of [0.5, 0.12, 0.88, 0.3, 0.7]) {
          const x = f.x + f.w * fx, y = f.y + dy;
          if (!rest.some((b) => x >= b.x - 6 && x <= b.x + b.w + 6 && y >= b.y - 6 && y <= b.y + b.h + 6)) return [x, y];
        }
        return null; })()`);
      if (!q) throw new Error("틀 안에 누를 빈 곳이 없습니다: " + fr);
      return pt(q[0], q[1]);
    };
    const pickFrame = async (fr) => {                // 틀의 빈 곳을 눌러 틀을 고른다(틀 도구줄이 뜬다)
      await clear(); await view([fr]);
      const p = await frameSpot(fr);
      await sleep(480); await click(p[0], p[1]);
      await until(`hwSel.length === 1 && hwSel[0] === ${J(fr)} && !!document.getElementById('hwMini')`, "틀 선택 " + fr);
    };
    const snap = async (name) => { await imgSettled(); await sleep(300); await shot(name); };
    const r0 = await setQty(Object.fromEntries(Object.entries(eq.q).map(([k, n], i) => [k, n + (i ? 0 : 4)])));   // 시험용 임시 업체의 수량을 늘린다(끝에 되돌린다)
    if (r0 !== true) throw new Error("수량 늘리기: " + r0);
    await evaluate("openCollection(); 0");
    try {
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && HW.fixed && !!HW.canvas && !!document.querySelector('#colOfficeChips select')", "수정 창", 20000);
      const pickSel = (id, v) => evaluate(`(() => { const s = document.getElementById(${J(id)}); s.value = ${J(v)}; s.dispatchEvent(new Event("change")); return s.value; })()`);
      if ((await evaluate("document.getElementById('colColumns').value")) !== "process") {
        await pickSel("colColumns", "process");
        await until("HW.mode === 'process' && S.collection.columns === 'process' && hwInDialog() && HW.fixed && !!HW.canvas", "공정별 그림으로", 20000);
      }
      // 1) 집계 장치 없는 '사람이 입력' 그룹 둘 → 빈 공정 틀 둘
      const procs = [];
      for (let n = 0; n < 2; n++) {
        let c = await mid("document.getElementById('colAdd')", "그룹 추가"); await click(c[0], c[1]);
        await until("document.getElementById('cgDlg').open", "그룹 창");
        const proc = await evaluate(`(() => { const used = new Set(colEdit.groups.map((g) => g.process));
          return ([...document.getElementById("cgProcess").options].find((o) => o.value && !used.has(o.value)) || { value: "" }).value; })()`);
        if (!proc) throw new Error("수집 그룹이 없는 공정이 모자랍니다(빈 틀을 만들 공정 둘)");
        acts += 2;
        if ((await pickSel("cgProcess", proc)) !== proc || (await pickSel("cgCollector", "")) !== "") throw new Error("그룹 창의 공정·집계 장치 (없음) 고르기");
        if (!(await evaluate("document.getElementById('cgManual').checked"))) { c = await mid("document.getElementById('cgManual')", "사람이 입력"); await click(c[0], c[1]); }
        c = await mid("document.getElementById('cgApply')", "적용"); await click(c[0], c[1]);
        await until("!document.getElementById('cgDlg').open", "그룹 적용");
        // '그룹 적용'은 바로 저장하고 작업판 그림에 반영한다(2026-12-07 사용자 요청. 전에는 저장 전 미리 보기를 눌러야 저장했다)
        await until("!colSyncing && !colDirty() && colMoveShown && document.getElementById('colMsg').textContent === '그룹을 추가했습니다.'", "그룹 적용 바로 저장", 30000);
        procs.push(proc);
      }
      let c;
      const [FA, FB] = procs.map((p) => "pframe:" + p);
      await until(`colMoveShown && !colDirty() && hwInDialog() && [${J(FA)}, ${J(FB)}].every((f) => HW.boxes.some((b) => b.id === f))`, "빈 공정 틀 둘 저장", 30000);
      const made = acts;
      // 2) 길 (가): 틀을 누르고 "연결 기기 추가" → 그 틀에 붙어 그려진다
      const addInto = async (fr, label, proc) => {
        const n = await evaluate("S.collection.office.length");
        await pickFrame(fr);
        await miniBtn("연결 기기 추가");
        const li = `[...document.querySelectorAll('.hwPop li')].find((x) => x.querySelector('span').textContent === ${J(label)})`;
        await until("!!" + li, "기기 목록의 " + label, 20000);
        await evaluate(`${li}.scrollIntoView({ block: "center" }); 0`);
        const c = await mid(li, label); await click(c[0], c[1]);
        await until(`S.collection.office.length === ${n + 1} && ((S.collection.office_at || {})[S.collection.office[${n}]] || {}).space === ${J(proc)}
          && (HW.boxes.find((b) => b.id === "office:${n}") || {}).frame === ${J(fr)} && hwSel[0] === "office:${n}"`, "틀에 붙여 놓기 " + label, 20000);
        return evaluate(`S.collection.office[${n}]`);
      };
      const a0 = acts;
      const tip = await evaluate(`(async () => { hwSel = [${J(FA)}]; drawHw(); hwZoneMini(); const b = [...document.querySelectorAll('#hwMini button')].find((x) => x.textContent === "연결 기기 추가");
        return b ? b.title : null; })()`);
      if (!tip || tip.length > 30) throw new Error("공정 틀 도구줄의 '연결 기기 추가'(툴팁 30자 이내): " + J([tip, await evaluate("[...document.querySelectorAll('#hwMini button')].map((b) => b.textContent)")]));
      if (await evaluate("[...document.querySelectorAll('#hwMini button')].some((b) => /입력 장치/.test(b.textContent + (b.dataset.items || '')))")) throw new Error("'입력 장치 추가'가 남아 있습니다");
      const K1 = await addInto(FA, eq.name, procs[0]);
      const inFrame = async (key, fr) => { const b = await box(await idOf(key)), f = await box(fr); return b[0] >= f[0] - 1 && b[1] >= f[1] - 1 && b[0] + b[2] <= f[0] + f[2] + 1 && b[1] + b[3] <= f[1] + f[3] + 1; };
      if (!(await inFrame("office:" + K1, FA))) throw new Error("더한 기기가 틀 안에 있지 않습니다: " + J([await box(await idOf("office:" + K1)), await box(FA)]));
      // 틀에 붙인 기기의 기본 점선 상자는 외곽선 '없음'으로 끈다(2026-12-07 사용자 결정: "점선 상자 없음 가능"). 누른 횟수에는 넣지 않는다
      {
        const keep = acts, key = "office:" + K1, id = await idOf(key);
        await clear(); await view([id], 3);
        await clickBox(id + "#pic");
        await miniBtn("외곽선");
        await until("!!document.querySelector('.hwPop .opt[data-v=\"border:none\"]')", "붙인 기기의 외곽선 창");
        const opts = await evaluate(`[...document.querySelectorAll('.hwPop .opt')].filter((b) => /^border:/.test(b.dataset.v)).map((b) => b.textContent)`);
        if (J(opts) !== J(["기본", "없음", "점선", "실선"])) throw new Error("붙인 기기의 외곽선 선택지: " + J(opts));
        await popOpt("border:none");
        await until(`((S.collection.office_style || {})[${J(K1)}] || {}).border === "none" && (HW.boxes.find((b) => b.key === ${J(key)}) || {}).outline === true`, "붙인 기기의 점선 상자 없음", 20000);
        await outside();
        acts = keep;
      }
      // 꾸미기: 외곽선(점선) → 아래로 늘이기 → 안에 메모(처음부터 배경 없음) → 기기와 메모를 그룹
      const dress = async (K, lines) => {
        const key = "office:" + K;
        let id = await idOf(key);
        await clear(); await view([id], 3);
        await clickBox(id + "#pic");
        await miniBtn("외곽선");
        await popOpt("border:dashed");
        await until(`((S.collection.office_style || {})[${J(K)}] || {}).border === "dashed" && (HW.boxes.find((b) => b.key === ${J(key)}) || {}).outline === true`, "외곽선 점선(틀에 붙인 기기에도)", 20000);
        await outside();
        id = await idOf(key);
        await clickBox(id + "#pic");
        await until("!!document.querySelector('#hwSvg .zr[data-zr=\"s\"]')", "크기 점");
        const b0 = await box(id), p0 = await box(id + "#pic"), h = await mid("document.querySelector('#hwSvg .zr[data-zr=\"s\"]')", "아래 크기 점"), k = (await pt(0, 0))[2];
        acts++; await dragMouse([h[0], h[1]], [h[0], h[1] + 150 * k]);
        await until(`(HW.boxes.find((b) => b.id === ${J(id)}) || {}).h > ${b0[3] + 100}`, "외곽선 아래로 늘이기", 20000);
        const b1 = await box(id), p1 = await box(id + "#pic");
        if (J(p0) !== J(p1) || b1[0] !== b0[0] || b1[1] !== b0[1] || b1[2] !== b0[2]) throw new Error("늘인 뒤의 상자·이미지(이미지는 그대로여야 합니다): " + J([b0, b1, p0, p1]));
        const n0 = await evaluate("(S.collection.notes || []).map((n) => n.id)");
        let c = await mid("document.getElementById('colNoteBtn')", "메모 ▾"); await click(c[0], c[1]);
        await until("!document.querySelector('#colNoteMnu .mpop').hidden", "메모 ▾");
        c = await mid("document.getElementById('colNoteAdd')", "메모 추가"); await click(c[0], c[1]);
        await until("document.getElementById('hwStage').classList.contains('notePlace')", "메모 둘 자리 고르기");
        const nm = await box(id + "#name"), q = await pt(b1[0] + 20, nm[1] + nm[3] + 14);   // 명칭 아래 외곽선 안
        await click(q[0], q[1]);
        await until(`(S.collection.notes || []).length === ${n0.length + 1} && !!document.querySelector('.noteRich')`, "메모 추가와 글 칸", 20000);
        const nid = await evaluate(`S.collection.notes.map((n) => n.id).find((i) => !${J(n0)}.includes(i))`), NK = "note:" + nid;
        const NT = `S.collection.notes.find((n) => n.id === ${J(nid)})`;
        acts++;                                                       // 글 적기(글자 수는 세지 않는다)
        await evaluate(`(() => { const ed = document.querySelector('.noteRich'); ed.innerHTML = ${J(lines.map((t) => "<div>" + t + "</div>").join(""))}; return 0; })()`);
        await outside();
        await until(`!document.querySelector('.noteRich') && JSON.stringify(${NT}.lines) === ${J(J(lines))}`, "메모 글 저장", 20000);
        if ((await evaluate(`${NT}.fill || ""`)) !== "none") throw new Error("외곽선 안에 놓은 메모는 처음부터 배경 없음이어야 합니다: " + (await evaluate(`JSON.stringify(${NT})`)));
        await clear();
        id = await idOf(key);
        await clickBox(id + "#pic");
        await clickBox(NK, { modifiers: SHIFT });
        await miniBtn("그룹");
        await until(`(S.collection.obj_groups || []).some((g) => g.fig === HW.mode && JSON.stringify(g.keys.slice().sort()) === ${J(J([key, NK].sort()))})`, "그룹 저장", 20000);
        await clear();
        return NK;
      };
      // 기기 상자의 모양(자리와 관계없는 값): 외곽선, 크기, 이미지·명칭의 상자 안 자리, 메모의 상자 안 자리
      const shape = async (K, NK) => {
        const id = await idOf("office:" + K), b = await box(id), p = await box(id + "#pic"), n = await box(id + "#name"), m = await box(NK);
        const r = (q) => [q[0] - b[0], q[1] - b[1], q[2], q[3]].map((v) => Math.round(v * 10) / 10);
        return { outline: await evaluate(`(HW.boxes.find((x) => x.id === ${J(id)}) || {}).outline === true`), w: b[2], h: b[3], pic: r(p), name: r(n), memo: r(m) };
      };
      const topAt = async (NK) => {                    // 메모 가운데에서 눌리는 것(다른 상자에 가려지지 않았는가)
        await imgSettled();
        return evaluate(`(() => { const r = ${hb(NK)}.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return e && (e.getAttribute('data-hw') || e.tagName + "#" + e.id); })()`);
      };
      const N1 = await dress(K1, ["작업자", "품목코드", "입고 수량"]);
      const pathA = acts - a0;
      const sA = await shape(K1, N1);
      if (!sA.outline || (await topAt(N1)) !== N1) throw new Error("길 (가)의 상자: " + J([sA, await topAt(N1)]));
      await view([FA]); await snap("_frame_goal_a");
      // 3) 길 (나): 왼쪽 "추가…"로 같은 기기를 하나 더 놓고(오른쪽 열), 틀 밖에서 꾸민 뒤 그룹째 다른 틀에 끌어 놓는다
      const b0 = acts;
      acts++;
      const nOff = await evaluate("readColForm().office.length");
      await evaluate(`(() => { const s = document.querySelector("#colOfficeChips select"); s.value = ${J("eq:" + eq.id)}; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
      await until(`readColForm().office.length === ${nOff + 1}`, "같은 기기 하나 더(왼쪽 추가…)");
      await until("!colMoveShown", "저장 전 미리 보기");
      c = await mid("document.getElementById('colPrevBox')", "미리 보기"); await click(c[0], c[1]);
      await until(`colMoveShown && !colDirty() && S.collection.office.length === ${nOff + 1} && HW.boxes.some((b) => b.id === "office:${nOff}")`, "저장하고 그림으로", 30000);
      const K2 = await evaluate(`S.collection.office[${nOff}]`);
      if (K2 === K1 || (await evaluate(`officeBase(${J(K2)}) !== officeBase(${J(K1)})`))) throw new Error("같은 기기의 둘째 것: " + J([K1, K2]));
      const N2 = await dress(K2, ["작업자", "품목코드", "입고 수량"]);
      const sB0 = await shape(K2, N2);
      let id2 = await idOf("office:" + K2);
      await view([id2, FB], 1.15);
      const d0 = await box(id2), m0 = await box(N2), fb = await box(FB), from = await mid(hb(id2 + "#pic"), "기기 이미지"), kk = (await pt(0, 0))[2];
      acts++; await sleep(480);
      await dragMouse(from, [from[0] + (fb[0] + fb[2] / 2 - (d0[0] + d0[2] / 2)) * kk, from[1] + (fb[1] + fb[3] / 2 - (d0[1] + d0[3] / 2)) * kk], 12);
      await until(`((S.collection.office_at || {})[${J(K2)}] || {}).space === ${J(procs[1])} && (HW.boxes.find((b) => b.key === ${J("office:" + K2)}) || {}).frame === ${J(FB)}`,
        "그룹째 끌어 놓은 기기가 그 틀에 붙음(전에는 자리만 옮겨졌다)", 20000);
      const pathB = acts - b0;
      id2 = await idOf("office:" + K2);
      const d1 = await box(id2), m1 = await box(N2), sB = await shape(K2, N2);
      if (J(sB) !== J(sB0)) throw new Error("틀에 놓자 상자 모양이 달라졌습니다(외곽선·크기·이미지·메모 자리는 그대로여야 합니다): " + J([sB0, sB]));
      if (Math.abs((d1[0] - d0[0]) - (m1[0] - m0[0])) > 0.2 || Math.abs((d1[1] - d0[1]) - (m1[1] - m0[1])) > 0.2 || (d1[0] === d0[0] && d1[1] === d0[1])) throw new Error("기기와 메모가 같은 거리만큼 옮겨지지 않았습니다: " + J([d0, d1, m0, m1]));
      const cx = d1[0] + d1[2] / 2, cy = d1[1] + d1[3] / 2;
      if (cx < fb[0] || cx > fb[0] + fb[2] || cy < fb[1] || cy > fb[1] + fb[3]) throw new Error("놓은 자리가 틀 안이 아닙니다: " + J([d1, fb]));
      if ((await topAt(N2)) !== N2) throw new Error("틀에 놓은 뒤 메모가 가려졌습니다: " + (await topAt(N2)));
      // 두 길의 결과가 같은 모양이다(메모 자리는 사람이 누른 곳이라 빼고 본다)
      const same = (x) => J({ ...x, memo: 0 });
      if (same(sA) !== same(sB)) throw new Error("두 길의 상자 모양이 다릅니다: " + J([sA, sB]));
      if (J(await evaluate("S.collection.office_at")) !== J({ [K1]: { space: procs[0] }, [K2]: { space: procs[1] } })) throw new Error("붙인 곳: " + J(await evaluate("S.collection.office_at")));
      await snap("_frame_goal_b");
      // 4) 한 틀에 다른 기기도 함께(기준정보 밖 기기), 먼저 놓은 것과 겹치지 않는다. 같은 기기를 틀 도구줄로 한 번 더(새 열쇠)
      const K3 = await addInto(FA, FREE, procs[0]);
      const over = await evaluate(`(() => { const a = HW.boxes.find((b) => b.key === ${J("office:" + K1)}), c = HW.boxes.find((b) => b.key === ${J("office:" + K3)});
        return a.x < c.x + c.w - 2 && c.x < a.x + a.w - 2 && a.y < c.y + c.h - 2 && c.y < a.y + a.h - 2; })()`);
      if (over) throw new Error("한 틀에 더한 둘째 기기가 첫째와 겹칩니다");
      const K4 = await addInto(FB, eq.name, procs[1]);
      if (new Set([K1, K2, K4]).size !== 3 || (await evaluate(`officeBase(${J(K4)}) !== officeBase(${J(K1)})`))) throw new Error("같은 기기를 한 번 더: " + J([K1, K2, K4]));
      const left = await evaluate(`hwQtyLeft(${ID}, S.collection).left`);
      // 목록에는 남은 대수가 보인다(왼쪽 "추가…"와 같은 기준)
      await pickFrame(FB);
      await miniBtn("연결 기기 추가");
      await until("!!document.querySelector('.hwPop li')", "기기 목록");
      const row = await evaluate(`(() => { const li = [...document.querySelectorAll('.hwPop li')].find((x) => x.querySelector('span').textContent === ${J(eq.name)});
        return li ? [li.querySelector('small') ? li.querySelector('small').textContent : "", li.classList.contains('off')] : null; })()`);
      if (!row || row[0] !== (left ? left + "대 남음" : "남은 수량 없음") || row[1] !== !left) throw new Error("기기 목록의 남은 대수: " + J([row, left]));
      await outside();
      // 5) 복제: 꾸민 상자(그룹)를 고르고 "복제" → 외곽선·크기·메모·그룹이 같은 것이 하나 더, 고른 채로 생긴다
      await clear(); await view([FA]);
      const c0 = acts, nn = await evaluate("[S.collection.office.length, S.collection.notes.length]");
      await clickBox(N1);
      await until(`hwSel.length === 2 && hwSel.includes(${J(N1)})`, "그룹 전체 고르기");
      await miniBtn("복제");
      await until(`S.collection.office.length === ${nn[0] + 1} && S.collection.notes.length === ${nn[1] + 1} && hwSel.length === 2 && hwSel.includes("office:${nn[0]}")`, "복제", 20000);
      const copyActs = acts - c0;
      const K5 = await evaluate(`S.collection.office[${nn[0]}]`), N5 = "note:" + (await evaluate("S.collection.notes.slice(-1)[0].id"));
      const sC = await shape(K5, N5);
      if (J(sC) !== J(await shape(K1, N1))) throw new Error("복제한 상자의 모양: " + J([sC, await shape(K1, N1)]));
      const cp = await evaluate(`JSON.stringify([(S.collection.office_style || {})[${J(K5)}], (S.collection.office_at || {})[${J(K5)}], S.collection.notes.slice(-1)[0].fill,
        (S.collection.obj_groups || []).some((g) => g.keys.includes(${J("office:" + K5)}) && g.keys.includes(${J(N5)})), (HW.boxes.find((b) => b.key === ${J("office:" + K5)}) || {}).frame])`);
      if (cp !== J([{ border: "dashed" }, { space: procs[0] }, "none", true, FA])) throw new Error("복제한 것의 외곽선·붙인 곳·메모·그룹: " + cp);
      // 6) 틀 안 위쪽에 장소 이름 메모(설치 위치 대신 메모)
      await clear(); await view([FA]);
      const nP = await evaluate("(S.collection.notes || []).map((n) => n.id)");
      c = await mid("document.getElementById('colNoteBtn')", "메모 ▾"); await click(c[0], c[1]);
      await until("!document.querySelector('#colNoteMnu .mpop').hidden", "메모 ▾");
      c = await mid("document.getElementById('colNoteAdd')", "메모 추가"); await click(c[0], c[1]);
      await until("document.getElementById('hwStage').classList.contains('notePlace')", "메모 둘 자리 고르기");
      const lab = await evaluate(`(() => { const f = HW.boxes.find((b) => b.id === ${J(FA)}), hit = (x, y) => HW.boxes.some((b) => b.frame === f.id && b.kind !== "phead" && x >= b.x - 4 && x <= b.x + b.w + 4 && y >= b.y - 4 && y <= b.y + b.h + 4);
        for (const [x, y] of [[f.x + 24, f.y + 20], [f.x + f.w - 150, f.y + 20], [f.x + 24, f.y + f.h - 70]]) if (!hit(x, y) && !hit(x + 120, y + 50)) return [x, y];
        return [f.x + 24, f.y + 20]; })()`);
      const lp = await pt(lab[0], lab[1]); await click(lp[0], lp[1]);
      await until(`(S.collection.notes || []).length === ${nP.length + 1} && !!document.querySelector('.noteRich')`, "장소 이름 메모", 20000);
      const PN = "note:" + (await evaluate(`S.collection.notes.map((n) => n.id).find((i) => !${J(nP)}.includes(i))`));
      await evaluate(`(() => { document.querySelector('.noteRich').innerHTML = "<div>원재료실</div>"; return 0; })()`);
      await outside();
      await until(`!document.querySelector('.noteRich') && (HW.boxes.find((b) => b.id === ${J(PN)}) || {}).within === ${J(FA)}`, "장소 이름 메모가 그 틀에 놓임", 20000);
      await clear(); await view([FA, FB], 1.08); await snap("_frame_goal_dressed");
      // 7) 저장 → 문서에 넣는 그림 → 다시 열어도 같은 자리
      const watch = [FA, FB, "office:" + K1, "office:" + K2, "office:" + K3, "office:" + K4, "office:" + K5, N1, N2, N5, PN];
      const spots = `JSON.stringify(${J(watch)}.map((k) => { const b = HW.boxes.find((x) => x.id === k || x.key === k); return b ? [b.x - HW.shift[0], b.y - HW.shift[1], b.w, b.h].map((v) => Math.round(v * 10) / 10) : null; }))`;
      const kept = `JSON.stringify([S.collection.office_at, S.collection.office_style, (S.collection.obj_groups || []).length, (S.collection.notes || []).map((n) => [n.id, n.lines.join("/"), n.fill || ""])])`;
      const s0 = await evaluate(spots), k0 = await evaluate(kept);
      if (JSON.parse(s0).some((v) => !v)) throw new Error("꾸민 상자가 없습니다: " + s0);
      await evaluate("document.getElementById('colSave').click(); 0");
      await until("!document.getElementById('colDlg').open && !hwCanvas && !document.getElementById('colSave').hasAttribute('aria-busy')", "수정 저장", 30000);
      await until(`!!HW && HW.fixed === true && HW.boxes.some((b) => b.id === ${J(PN)})`, "작업판의 그림", 20000);
      if ((await evaluate(spots)) !== s0 || (await evaluate(kept)) !== k0) throw new Error("저장한 뒤 작업판: " + (await evaluate(spots)) + " ≠ " + s0);
      const png = await evaluate(`(async () => { const r = await fetch("/img/hw?t=" + Date.now()); return [r.status, (await r.arrayBuffer()).byteLength]; })()`);
      if (png[0] !== 200 || png[1] < 1000) throw new Error("문서에 넣는 그림: " + J(png));
      await evaluate("document.getElementById('colBtn').click(); 0");
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && !!HW && HW.fixed && !!HW.canvas && !!document.querySelector('#colOfficeChips select')", "다시 연 수정 창", 20000);
      if ((await evaluate(spots)) !== s0 || (await evaluate(kept)) !== k0) throw new Error("다시 연 창: " + (await evaluate(spots)) + " ≠ " + s0);
      // 8) 틀을 끈다: 끄는 동안 틀 안의 메모·기기 손잡이가 함께 움직이고, 놓으면 모두 같은 거리만큼 옮겨진다. 다른 틀과 그 안의 것은 그대로다
      const inA = ["office:" + K1, "office:" + K3, "office:" + K5, N1, N5, PN], inB = [FB, "office:" + K2, "office:" + K4, N2];
      const at = (keys) => evaluate(`JSON.stringify(${J(keys)}.map((k) => { const b = HW.boxes.find((x) => x.id === k || x.key === k); return [Math.round((b.x - HW.shift[0]) * 10) / 10, Math.round((b.y - HW.shift[1]) * 10) / 10]; }))`).then(JSON.parse);
      const dragFrame = async (dx, dy, during) => {
        await clear(); await view([FA], 1.7);
        const p = await frameSpot(FA);
        acts++; await sleep(480);
        await mouse("mouseMoved", p[0], p[1], { button: "none", buttons: 0 });
        await mouse("mousePressed", p[0], p[1]);
        for (let i = 1; i <= 10; i++) { await mouse("mouseMoved", p[0] + dx * p[2] * i / 10, p[1] + dy * p[2] * i / 10); await sleep(15); }
        if (during) await during();
        await mouse("mouseReleased", p[0] + dx * p[2], p[1] + dy * p[2], { buttons: 0 });
      };
      const f0 = (await at([FA]))[0], a0s = await at(inA), b0s = await at(inB);
      await dragFrame(70, 50, async () => {
        const tr = await evaluate(`JSON.stringify([${J(FA)}, ...${J(inA)}].map((k) => { const b = HW.boxes.find((x) => x.id === k || x.key === k), e = b && document.querySelector('#hwSvg .hb[data-hw=' + JSON.stringify(b.id) + ']');
          return e ? e.getAttribute('transform') || "" : null; }))`);
        const t = JSON.parse(tr);
        if (!t[0] || t.some((x) => x !== t[0])) throw new Error("끄는 동안 틀 안의 것이 함께 움직여 보이지 않습니다: " + tr);
      });
      const frameAt = (near) => `(() => { const b = HW.boxes.find((x) => x.id === ${J(FA)}), d = Math.hypot(b.x - HW.shift[0] - ${f0[0]}, b.y - HW.shift[1] - ${f0[1]});
        return (${near} ? d < 0.2 : d > 20) && !document.querySelector('#hwStage.busy'); })()`;
      await until(frameAt(false), "틀 옮기기", 20000);
      await imgSettled();
      const f1 = (await at([FA]))[0], d = [Math.round((f1[0] - f0[0]) * 10) / 10, Math.round((f1[1] - f0[1]) * 10) / 10];
      const moved = (await at(inA)).map((v, i) => [Math.round((v[0] - a0s[i][0]) * 10) / 10, Math.round((v[1] - a0s[i][1]) * 10) / 10]);
      if (moved.some((m) => m[0] !== d[0] || m[1] !== d[1])) throw new Error("틀을 옮기면 틀 안의 메모·기기가 같은 거리만큼 옮겨져야 합니다: " + J([d, moved]));
      if (J(await at(inB)) !== J(b0s)) throw new Error("다른 틀과 그 안의 것이 움직였습니다");
      // 틀에 실려 옮겨진 메모에는 '원래 위치로'가 생기지 않는다(제가 옮긴 것이 아니다). 틀에는 있다
      const backs = await evaluate(`JSON.stringify([hwCanvasBackActs(${J(PN)}).length, hwCanvasBackActs(${J(FA)}).map((a) => a[0])])`);
      if (backs !== J([0, ["원래 위치로"]])) throw new Error("틀을 옮긴 뒤의 '원래 위치로': " + backs);
      await snap("_frame_goal_moved");
      // 실행 취소: 틀과 안의 것이 모두 돌아온다
      await evaluate("document.activeElement && document.activeElement.blur(); 0");
      await ctrlKey("KeyZ", "z", 90);
      await until(frameAt(true), "틀 옮기기 실행 취소", 20000);
      if (J(await at(inA)) !== J(a0s)) throw new Error("실행 취소 뒤 틀 안의 것: " + J([a0s, await at(inA)]));
      // 다시 옮긴 뒤 틀의 '원래 위치로': 안의 것도 함께 돌아온다
      await dragFrame(-60, 40);
      await until(frameAt(false), "틀 다시 옮기기", 20000);
      await pickFrame(FA);
      await miniBtn("원래 위치로");
      await until(frameAt(true), "틀 원래 위치로", 20000);
      if (J(await at(inA)) !== J(a0s) || J(await at(inB)) !== J(b0s)) throw new Error("틀을 '원래 위치로' 돌린 뒤 안의 것: " + J([a0s, await at(inA)]));
      if ((await evaluate(`hwCanvasBackActs(${J(PN)}).length`)) !== 0) throw new Error("돌린 뒤 메모에 '원래 위치로'가 남았습니다");
      // 9) 그룹별 그림으로 바꿨다가 돌아와도 붙인 곳과 자리가 그대로다
      await clear();
      await pickSel("colColumns", "group");
      await until("HW.mode === 'group' && !S.collection.columns && hwInDialog() && HW.fixed && !!HW.canvas", "그룹별 그림으로", 20000)
        .catch(async (e) => { throw new Error(e.message + ": " + await evaluate("JSON.stringify([HW.mode, S.collection.columns || '', document.getElementById('colColumns').value, colDirty(), hwInDialog(), !!HW.fixed, !!HW.canvas, !!colSyncing, colMoveShown])")); });
      await pickSel("colColumns", "process");
      await until("HW.mode === 'process' && S.collection.columns === 'process' && hwInDialog() && HW.fixed && !!HW.canvas", "공정별 그림으로 돌아오기", 20000)
        .catch(async (e) => { throw new Error(e.message + ": " + await evaluate("JSON.stringify([HW.mode, S.collection.columns || '', document.getElementById('colColumns').value, colDirty(), hwInDialog(), !!HW.fixed, !!HW.canvas, !!colSyncing, colMoveShown])")); });
      await imgSettled();
      if ((await evaluate(spots)) !== s0 || (await evaluate(kept)) !== k0) throw new Error("그림을 바꿨다 돌아온 뒤: " + (await evaluate(spots)) + " ≠ " + s0);
      // 저장이 끝나기 전에 연달아 바꿔도 마지막에 고른 그림이 저장된다(2026-12-07: 둘째 바꾸기가 진행 중인 저장에 얹혀 저장되지 않았다)
      await evaluate(`(() => { const s = document.getElementById("colColumns"); for (const v of ["group", "process"]) { s.value = v; s.dispatchEvent(new Event("change")); } return 0; })()`);
      await until("!colSyncing && HW.mode === 'process' && S.collection.columns === 'process' && !colDirty() && hwInDialog() && HW.fixed && !!HW.canvas", "연달아 바꾼 그림의 저장", 20000)
        .catch(async (e) => { throw new Error(e.message + ": " + await evaluate("JSON.stringify([HW.mode, S.collection.columns || '', document.getElementById('colColumns').value, colDirty()])")); });
      await imgSettled();
      if ((await evaluate(spots)) !== s0 || (await evaluate(kept)) !== k0) throw new Error("그림을 연달아 바꾼 뒤: " + (await evaluate(spots)) + " ≠ " + s0);
      return "빈 틀 둘 " + made + "번, 길 (가) " + pathA + "번, 길 (나) " + pathB + "번, 복제 " + copyActs + "번(누르기·끌기)";
    } catch (e) {
      await snap("_frame_goal_fail");
      throw new Error(e.message + " / " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, hwSel, HW && [HW.w, HW.h]])"));
    } finally {
      // 뒤 점검을 위해 수집 구성과 수량을 처음대로 되돌린다
      await evaluate("if (document.querySelector('.noteRich')) hwNoteRich.finish(false); if (typeof hwClosePop === 'function') hwClosePop(); if (document.getElementById('cgDlg').open) document.getElementById('cgDlg').close(); if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); hwCanvas = false; 0");
      const back = [await evaluate(`postJson("/api/collection", ${col0}).then((r) => r.ok || errorText(r))`), await setQty(eq.q)];
      if (back.some((r) => r !== true)) throw new Error("수집 구성·수량을 처음대로 되돌리지 못했습니다: " + J(back));
      await evaluate(`document.querySelector('#drList li').click(); 0`);         // 다음 점검은 설치 위치도에서 시작한다
      await until("board === 'layout'", "설치 위치도로 돌아가기");
    }
  });
  // 선의 형태, 범례 방향, 메모의 이미지(2026-12-07 사용자 지시: Figma 풀잎라인 v5.0·담꽃 V3.1 의 2.1 에 있는 것은 모두 그릴 수 있게, docs/collection.md 2.1).
  // 실제 마우스로: 상위 시스템 사이 기본 선의 형태(실선·가늘게·집계 선 색·양쪽 화살표)와 숨기기·다시 보이기, 상위 시스템 둘을 Shift 로 골라 "선으로 잇기",
  // 그 선의 형태와 "선 추가"(반대 방향, 나란히), 범례 "세로 배치", 메모 형태 창의 이미지 업로드·삭제. 사용자가 고른 빨간색은 막지 않고 옆에 알린다
  await check("hw_line_looks", async () => {
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && !!HW", "HW 구성도 작업판", 20000);
    const col0 = await evaluate("JSON.stringify(S.collection)"), J = JSON.stringify;
    const snap = async (name) => { await imgSettled(); await sleep(400); await shot(name); };
    const click = async (x, y, extra = {}) => {
      await mouse("mouseMoved", x, y, { button: "none", buttons: 0, ...extra });
      await mouse("mousePressed", x, y, extra); await mouse("mouseReleased", x, y, { buttons: 0, ...extra });
    };
    const mid = (sel, what) => imgSettled().then(() => evaluate(`(() => { const e = ${sel}; if (!e) return null; e.scrollIntoView({ block: "nearest", inline: "nearest" }); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.left, r.top, r.width, r.height]; })()`))
      .then((r) => { if (!r) throw new Error("화면에서 찾지 못했습니다: " + what); return r; });
    const hb = (id) => `document.querySelector('#hwSvg .hb[data-hw=${J(id)}]')`;
    const miniBtn = async (label) => {
      const sel = `[...document.querySelectorAll('#hwMini button')].find((b) => b.textContent === ${J(label)})`;
      await until("!!" + sel, "도구줄의 '" + label + "'", 20000);
      const c = await mid(sel, label); await click(c[0], c[1]);
    };
    const popOpt = async (v, done, what) => {       // 형태 창의 선택지를 누른다. 저장되고 창이 다시 열려 그 선택지가 켜질 때까지 기다린다
      const sel = `document.querySelector('.hwPop .opt[data-v=${J(v)}]')`;
      await until("!!" + sel, "선택지 " + v, 20000);
      const c = await mid(sel, v); await click(c[0], c[1]);
      await until(`(${done}) && !!document.querySelector('.hwPop .opt.on[data-v=${J(v)}]')`, what, 20000);
    };
    const hexColor = async (hex, done, what) => {   // 형태 창의 HEX 칸에 색을 적고 Enter
      const c = await mid("document.querySelector('.hwPop input.hexIn')", "HEX 칸"); await click(c[0], c[1]);
      await evaluate("document.querySelector('.hwPop input.hexIn').select(); 0");
      await send("Input.insertText", { text: hex });
      await key("Enter", "Enter", 13);
      await until(`(${done}) && !!document.querySelector('.hwPop .clr.on')`, what, 20000);
    };
    const outside = async () => { const c = await mid("document.getElementById('hwStage')", "작업판"); await click(c[2] + 6, c[3] + 6); await until("!document.querySelector('.hwPop')", "선택 창 닫기"); };
    const lineAt = async (id, t = 0.5) => {         // 선 위의 한 점(화면 좌표). 선 어디를 눌러도 그 선이 골라진다
      await imgSettled();
      const at = await evaluate(`(() => { const n = document.querySelector('#hwSvg [data-hw=${J(id)}]'); if (!n || n.tagName !== "polyline") return null;
        n.scrollIntoView({ block: "center", inline: "center" }); const q = n.getPointAtLength(n.getTotalLength() * ${t}).matrixTransform(n.getScreenCTM());
        return [Math.round(q.x), Math.round(q.y), document.elementFromPoint(q.x, q.y) === n]; })()`);
      if (!at || !at[2]) throw new Error("선을 누를 자리가 없습니다(" + id + "): " + J(at));
      return at;
    };
    const pickLine = async (id, t) => {
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      const at = await lineAt(id, t); await click(at[0], at[1]);
      await until(`hwSel.join() === ${J(id)} && [...document.querySelectorAll('#hwMini button')].some((x) => x.textContent === "형태")`, "선을 눌러 고름: " + id, 20000);
    };
    let noteId = null;
    const ups0 = JSON.parse(col0).upper || [];
    if (ups0.length < 2) {                           // 상위 시스템이 둘 이상이어야 사이 선이 있다(시험용 임시 업체, 끝에 되돌린다)
      const more = J({ ...JSON.parse(col0), upper: [...ups0, ...["AI Server", "MES"].filter((n) => !ups0.includes(n))].slice(0, 2) });
      const r = await evaluate(`postJson("/api/collection", ${more}).then((r) => load(false).then(() => r.ok || errorText(r)))`);
      if (r !== true) throw new Error("상위 시스템 더하기: " + r);
    }
    await evaluate("openCollection(); 0");
    try {
      await until("document.getElementById('colDlg').open && hwCanvasOn() && hwInDialog() && (S.collection.upper || []).length >= 2 && HW.boxes.some((b) => b.id === 'uline:1')", "수정 창과 상위 시스템 사이 선", 30000);
      const mode = await evaluate("HW.mode"), ups = await evaluate("S.collection.upper");
      const UL = `((S.collection.upper_lines || []).find((x) => x.fig === ${J(mode)} && x.to === ${J(ups[1])}) || {})`;
      if (await evaluate(`!!(S.collection.upper_lines || []).length`)) throw new Error("처음부터 선 모양 값이 있습니다");
      // 1) 상위 시스템 사이 기본 선: 누르면 '형태'·'숨기기'. 형태 창에서 고르면 바로 반영되고 창은 그대로다
      await pickLine("uline:1");
      const ub = await evaluate(`hwMiniButtons("uline:1").map((x) => x[0]).join()`);
      if (ub !== "형태,숨기기") throw new Error("상위 시스템 사이 선 도구줄: " + ub);
      const tips = await evaluate(`[...hwMiniButtons("uline:1"), ...hwMiniButtons("legend")].map((x) => x[1]).filter((t) => t.length > 30)`);
      if (tips.length) throw new Error("툴팁이 30자를 넘습니다: " + J(tips));
      await miniBtn("형태");
      await until("!!document.querySelector('.hwPop .opt[data-v=\"line:solid\"]')", "선 형태 창", 20000);
      const on0 = await evaluate(`[...document.querySelectorAll('.hwPop .opt.on')].map((b) => b.dataset.v).join()`);
      if (on0 !== "line:dashed,w:thick,color:,arrow:") throw new Error("기본 선 형태(굵은 검은 점선, 화살표 없음): " + on0);
      await popOpt("line:solid", `${UL}.line === "solid"`, "실선");
      await popOpt("w:thin", `${UL}.w === "thin"`, "가늘게");
      await popOpt("color:trunk", `${UL}.color === "trunk"`, "집계 선 색");
      await popOpt("arrow:both", `${UL}.arrow === "both"`, "양쪽 화살표");
      // 사용자가 직접 고른 빨간색은 막지 않고 그 선 옆에 작게 알린다(도구가 빨간색을 고르지는 않는다)
      await hexColor("ff0000", `${UL}.color === "#ff0000"`, "HEX 칸의 색");
      await until(`[...document.querySelectorAll('.sideNote')].some((n) => n.textContent === RED_NOTE)`, "빨간색 알림", 8000);
      await popOpt("color:trunk", `${UL}.color === "trunk"`, "집계 선 색으로 되돌리기");
      const u1 = await evaluate(`JSON.stringify(${UL})`);
      if (u1 !== J({ fig: mode, to: ups[1], line: "solid", w: "thin", color: "trunk", arrow: "both" })) throw new Error("상위 시스템 사이 선의 형태: " + u1);
      await snap("_line_upper");
      await outside();
      // 2) 숨기기와 다시 보이기: 숨긴 선은 그 상위 시스템 상자의 도구줄('위 선 보이기'·'아래 선 보이기')로 되살린다. 형태는 남는다
      await pickLine("uline:1");
      await miniBtn("숨기기");
      await until(`${UL}.hide === true && !HW.boxes.some((b) => b.id === "uline:1")`, "선 숨기기", 20000);
      const shown = await evaluate(`[hwMiniButtons("upper:0").map((x) => x[0]).join(), hwMiniButtons("upper:1").map((x) => x[0]).join()]`);
      if (shown[0] !== "아래 선 보이기" || !shown[1].split(",").includes("위 선 보이기")) throw new Error("숨긴 선의 보이기 단추: " + J(shown));
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      let c = await mid(hb("upper:0"), "첫 상위 시스템"); await click(c[0], c[1]);
      await miniBtn("아래 선 보이기");
      await until(`!${UL}.hide && ${UL}.line === "solid" && HW.boxes.some((b) => b.id === "uline:1")`, "선 다시 보이기", 20000);
      await pickLine("uline:1");
      await key("Delete", "Delete", 46);             // Delete 키도 기본 선을 숨긴다(지울 수 있는 선이 아니다)
      await until(`${UL}.hide === true && !HW.boxes.some((b) => b.id === "uline:1")`, "Delete 키로 숨기기", 20000);
      // 3) 상위 시스템 둘을 Shift 로 골라 "선으로 잇기"(먼저 고른 쪽에서 나중 쪽으로). 그 선의 형태: 실선·굵게·색·화살표
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      const n0 = await evaluate("(S.collection.inner_links || []).length"), K = n0, IL = `(S.collection.inner_links || [])[${K}]`;
      // 위 상자를 먼저 고른다(고른 상자의 도구줄은 그 위에 뜬다. 아래 상자를 먼저 고르면 도구줄이 위 상자를 가린다)
      c = await mid(hb("upper:0"), "첫 상위 시스템"); await click(c[0], c[1]);
      c = await mid(hb("upper:1"), "둘째 상위 시스템"); await click(c[0], c[1], { modifiers: SHIFT });
      await miniBtn("선으로 잇기");
      await until(`(S.collection.inner_links || []).length === ${n0 + 1} && ${IL}.from === ${J("upper:" + ups[0])} && ${IL}.to === ${J("upper:" + ups[1])} && HW.boxes.some((b) => b.id === "ilink:${K}")`, "상위 시스템끼리 잇기", 20000);
      await pickLine("ilink:" + K);
      const lb = await evaluate(`hwMiniButtons("ilink:${K}").map((x) => x[0]).join()`);
      if (lb !== "형태,방향 바꾸기,선 추가,삭제") throw new Error("선 도구줄: " + lb);
      await miniBtn("형태");
      await until("!!document.querySelector('.hwPop .opt[data-v=\"arrow:both\"]')", "선 형태 창(이은 선)", 20000);
      const on1 = await evaluate(`[...document.querySelectorAll('.hwPop .opt.on')].map((b) => b.dataset.v).join()`);
      if (on1 !== "line:dashed,w:thin,color:,arrow:") throw new Error("이은 선의 기본 형태(가는 검은 점선, 화살표 없음): " + on1);
      await popOpt("line:solid", `${IL}.line === "solid"`, "이은 선 실선");
      await popOpt("w:thick", `${IL}.w === "thick"`, "이은 선 굵게");
      await until("!document.querySelector('.sideNote')", "앞에서 띄운 빨간색 알림이 사라짐(4초)", 8000);   // 빠른 PC 에서는 앞 알림이 남아 아래 확인이 틀렸다(2026-12-07)
      await hexColor("1b6b8a", `${IL}.color === "#1b6b8a"`, "이은 선 색");
      if (await evaluate("!!document.querySelector('.sideNote')")) throw new Error("빨간색이 아닌데 알림이 떴습니다");
      await popOpt("arrow:end", `${IL}.arrow === true`, "이은 선 화살표");
      await outside();
      // 4) "선 추가": 같은 모양의 반대 방향 선이 나란히 생긴다(둘까지). 둘이 되면 '선 추가'가 없다
      const one = await evaluate(`JSON.stringify(HW.boxes.find((b) => b.id === "ilink:${K}").pts)`);
      await pickLine("ilink:" + K);
      await miniBtn("선 추가");
      await until(`(S.collection.inner_links || []).length === ${n0 + 2} && HW.boxes.some((b) => b.id === "ilink:${K + 1}")`, "선 추가", 20000);
      const two = await evaluate(`JSON.stringify([S.collection.inner_links[${K}], S.collection.inner_links[${K + 1}]])`);
      const look = { arrow: true, line: "solid", w: "thick", color: "#1b6b8a" };
      if (two !== J([{ fig: mode, from: "upper:" + ups[0], to: "upper:" + ups[1], ...look }, { fig: mode, from: "upper:" + ups[1], to: "upper:" + ups[0], ...look }])) throw new Error("나란한 두 선의 값: " + two);
      const gap = await evaluate(`(() => { const p = (k) => HW.boxes.find((b) => b.id === "ilink:" + k).pts, a = p(${K}), b = p(${K + 1}), o = ${one};
        const d = (u, v) => Math.hypot(u[0] - v[0], u[1] - v[1]);
        return [Math.round(d(a[0], b[b.length - 1])), Math.round(d(a[0], o[0])), Math.round(d(b[b.length - 1], o[0]))]; })()`);
      if (gap[0] < 20 || gap[1] * 2 !== gap[0] || gap[2] * 2 !== gap[0]) throw new Error("두 선의 간격(처음 선의 양쪽으로 같은 거리): " + J(gap));
      const lb2 = await evaluate(`[hwMiniButtons("ilink:${K}"), hwMiniButtons("ilink:${K + 1}")].map((bs) => bs.map((x) => x[0]).join())`);
      if (lb2.some((t) => t !== "형태,방향 바꾸기,삭제")) throw new Error("둘이 된 뒤의 선 도구줄: " + J(lb2));
      await pickLine("ilink:" + (K + 1), 0.3);        // 나란한 선은 하나씩 따로 골라진다
      await snap("_line_pair");
      // 5) 범례: 누르면 "세로 배치". 항목이 위아래로 쌓여 높아지고 좁아진다. 다시 누르면 가로 한 줄
      const LK = mode === "group" ? "legend_dir" : "process_legend_dir";
      const lg0 = await evaluate(`(() => { const b = HW.boxes.find((x) => x.id === "legend"); return [b.w, b.h]; })()`);
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      c = await mid(hb("legend"), "범례"); await click(c[0], c[1]);
      await miniBtn("세로 배치");
      await until(`S.collection[${J(LK)}] === "vertical" && HW.boxes.find((x) => x.id === "legend").h > ${lg0[1]} + 20 && HW.boxes.find((x) => x.id === "legend").w < ${lg0[0]}`, "범례 세로 배치", 20000);
      await snap("_line_legend");
      c = await mid(hb("legend"), "범례"); await click(c[0], c[1]);
      await miniBtn("가로 배치");
      await until(`!S.collection[${J(LK)}] && HW.boxes.find((x) => x.id === "legend").h === ${lg0[1]} && HW.boxes.find((x) => x.id === "legend").w === ${lg0[0]}`, "범례 가로 배치", 20000);
      c = await mid(hb("legend"), "범례"); await click(c[0], c[1]);
      await miniBtn("세로 배치");
      await until(`S.collection[${J(LK)}] === "vertical"`, "범례 다시 세로", 20000);
      // 6) 메모의 이미지: 형태 창의 '이미지' 줄에서 업로드하면 글 왼쪽에 놓이고 상자가 넓어진다. 삭제하면 처음 너비로 돌아온다
      await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
      const lgb = await evaluate(`(() => { const b = HW.boxes.find((x) => x.id === "legend"); return [Math.round(b.x - HW.shift[0]), Math.round(b.y + b.h - HW.shift[1] + 40)]; })()`);
      if (!(await evaluate(`hwRun({ op: "add_note", fig: ${J(mode)}, x: ${lgb[0]}, y: ${lgb[1]}, lines: ["GPU 서버", "-RTX5090 32GB*2"] }, "")`))) throw new Error("메모 추가");
      noteId = await evaluate("S.collection.notes.slice(-1)[0].id");
      const NK = "note:" + noteId, NB = `HW.boxes.find((b) => b.id === ${J(NK)})`, PIC = `(S.collection.pictures || {})[${J(NK)}]`;
      await until("!!" + NB, "메모 상자", 20000);
      const w0 = await evaluate(NB + ".w");
      const openShape = async () => {
        await evaluate("hwSel = []; hwCloseMini(); drawHw(); 0");
        const q = await mid(hb(NK), "메모"); await click(q[0], q[1]);
        await miniBtn("형태");
        await until("!!document.querySelector('.hwPop .opt[data-v=\"pic:up\"]')", "메모 형태 창의 이미지 줄", 20000);
      };
      await openShape();
      const pics = await evaluate(`[...document.querySelectorAll('.hwPop .opt[data-v^="pic:"]')].map((b) => b.textContent + (b.title.length > 30 ? "!" : "")).join()`);
      if (pics !== "업로드,선택") throw new Error("이미지 줄(이미지가 없을 때): " + pics);
      const png = join(profile, "note_logo.png");
      writeFileSync(png, Buffer.from(await evaluate(`(() => { const cv = document.createElement("canvas"); cv.width = 96; cv.height = 96; const g = cv.getContext("2d");
        g.fillStyle = "#3e8e41"; g.fillRect(0, 0, 96, 96); g.fillStyle = "#ffffff"; g.fillRect(24, 24, 48, 48); return cv.toDataURL("image/png").split(",")[1]; })()`), "base64"));
      await send("Page.setInterceptFileChooserDialog", { enabled: true });   // 파일 고르기 창을 띄우지 않고 파일을 넣는다(단추는 실제로 누른다)
      try {
        c = await mid("document.querySelector('.hwPop .opt[data-v=\"pic:up\"]')", "업로드"); await click(c[0], c[1]);
        const { root } = await send("DOM.getDocument");
        const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#colPicFile" });
        await send("DOM.setFileInputFiles", { nodeId, files: [png] });
        await until(`!!${PIC} && !!${NB} && ${NB}.w > ${w0} + 40`, "메모 이미지 업로드(상자가 넓어짐)", 30000);
      } finally { await send("Page.setInterceptFileChooserDialog", { enabled: false }); }
      await snap("_line_note_pic");
      await openShape();
      const pics2 = await evaluate(`[[...document.querySelectorAll('.hwPop .opt[data-v^="pic:"]')].map((b) => b.textContent).join(), noteShapeText(S.collection.notes.find((n) => n.id === ${J(noteId)}))]`);
      if (pics2[0] !== "업로드,선택,삭제" || !pics2[1].split(" · ").includes("이미지")) throw new Error("이미지 줄(이미지가 있을 때)·메모 관리 표기: " + J(pics2));
      // '선택'은 설비 이미지 창의 라이브러리·아이콘 목록을 이 메모의 이름으로 연다
      c = await mid("document.querySelector('.hwPop .opt[data-v=\"pic:pick\"]')", "선택"); await click(c[0], c[1]);
      await until(`document.getElementById('picDlg').open && [...document.querySelectorAll('#colPics li')].some((li) => li.textContent.includes("GPU 서버"))`, "설비 이미지 창의 메모 줄", 20000);
      await evaluate("document.getElementById('picClose').click(); 0");
      await openShape();
      c = await mid("document.querySelector('.hwPop .opt[data-v=\"pic:del\"]')", "삭제"); await click(c[0], c[1]);
      await until(`!${PIC} && !!${NB} && ${NB}.w === ${w0}`, "메모 이미지 삭제(처음 너비)", 30000);
      return "상위 시스템 사이 선 형태·숨기기·보이기, 잇기와 나란한 두 선(간격 " + gap[0] + "), 범례 세로, 메모 이미지";
    } catch (e) {
      await snap("_line_fail");
      throw new Error(e.message + " / " + await evaluate("JSON.stringify([document.getElementById('status').textContent, document.getElementById('colMsg').textContent, hwSel, JSON.stringify(S.collection.upper_lines || null), JSON.stringify(S.collection.inner_links || null)])"));
    } finally {
      // 뒤 점검을 위해 수집 구성을 처음대로 되돌린다(메모 이미지는 구성과 따로 남으므로 먼저 지운다)
      await evaluate("if (document.querySelector('.noteRich')) hwNoteRich.finish(false); if (typeof hwClosePop === 'function') hwClosePop(); if (document.getElementById('picDlg').open) document.getElementById('picDlg').close(); if (document.getElementById('colDlg').open) document.getElementById('colDlg').close(); hwCanvas = false; 0");
      if (noteId) await evaluate(`postJson("/api/collection/picture/delete", { name: ${J("note:" + noteId)} }).then(() => 0)`);
      const back = await evaluate(`postJson("/api/collection", ${col0}).then((r) => load(false).then(() => r.ok || errorText(r)))`);
      if (back !== true) throw new Error("수집 구성을 처음대로 되돌리지 못했습니다: " + J(back));
      await evaluate(`document.querySelector('#drList li').click(); 0`);         // 다음 점검은 설치 위치도에서 시작한다
      await until("board === 'layout'", "설치 위치도로 돌아가기");
    }
  });
  await check("collect_tab_drag_undo_render", async () => {
    await evaluate(`S.layout.items = [{ eq: "data_collector", kind: "new", x: 584, y: 300 }, { eq: "texture_analyzer", kind: "new", x: 650, y: 300 }];
      selected = null; changed(); 0`);
    if (await evaluate("document.getElementById('drTabs').hidden || !document.getElementById('tabLayout').classList.contains('on')"))
      throw new Error("설치 위치도 탭: " + JSON.stringify(await evaluate(`[board, document.getElementById('drTabs').hidden, document.getElementById('tabLayout').className,
        document.getElementById('colDlg').open, !!document.querySelector('dialog[open]') && document.querySelector('dialog[open]').id]`)));
    await evaluate("document.getElementById('tabCollect').click(); 0");
    await until("board === 'collect' && HW && HW.boxes.some((b) => b.id === 'area:g1') && document.getElementById('hwImg').naturalWidth > 0", "데이터 집계 포인트 탭");
    if (!(await evaluate(`!document.getElementById('hwStage').hidden && document.getElementById('stage').hidden && document.getElementById('layTools').hidden
      && !document.getElementById('hwTools').hidden && document.getElementById('tabCollect').classList.contains('on') && !document.getElementById('drTabs').hidden
      && document.querySelector('#drList li.on') && document.getElementById('boardName').textContent === S.drawing_name`)))
      throw new Error("탭 전환 상태");
    if (!(await evaluate("HW.boxes.some((b) => b.id === 'upper') && !!document.querySelector('#hwSvg ellipse[data-hw=\"area:g1\"]')"))) throw new Error("상위 시스템·영역 손잡이");
    await shot("_collect");
    // 기본 작업판은 보기만 한다(2026-11-27 사용자 요청, HW 구성도와 같다): 영역을 끌어도 옮겨지지 않고 손잡이가 반응하지 않는다
    if (!(await evaluate(`hwReadOnly() && document.getElementById('hwStage').classList.contains('ro')
      && getComputedStyle(document.querySelector('#hwSvg ellipse[data-hw="area:g1"]')).pointerEvents === 'none'`))) throw new Error("보기 전용 집계 작업판");
    {
      const c0 = await center('#hwSvg ellipse[data-hw="area:g1"]');
      await dragMouse(c0, [c0[0] + 50, c0[1] + 30]);
      await sleep(300);
      if (await evaluate("!!HW.boxes.find((b) => b.id === 'area:g1').offset")) throw new Error("기본 작업판에서 영역이 옮겨졌습니다");
    }
    // 위치는 '데이터 집계 포인트 수정' 창에서 다듬는다(작업판 그림이 창 안으로 옮겨 온다. 2026-11-27 사용자 요청: 구성·위치 탭을 나누지 않는다)
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until(`document.getElementById('colDlg').open && hwInDialog() && !document.getElementById('colTabs') && !hwReadOnly()
      && !document.getElementById('hwStage').classList.contains('ro') && !document.getElementById('colZoneBox').hidden
      && document.getElementById('colTitle').textContent === '데이터 집계 포인트 수정'`, "데이터 집계 포인트 수정 창", 15000);
    await until("!!document.querySelector('#hwSvg ellipse[data-hw=\"area:g1\"]')", "창 안의 영역 손잡이");
    const c = await center('#hwSvg ellipse[data-hw="area:g1"]');
    await dragMouse(c, [c[0] + 50, c[1] + 30]);
    await until("(HW.boxes.find((b) => b.id === 'area:g1').offset || {}).dx > 0", "영역 옮기기 저장");
    const saved = await (await fetch(new URL("/api/collect", url))).json();
    if (!(saved.boxes.find((b) => b.id === "area:g1").offset.dy > 0)) throw new Error("저장된 위치 조정: " + JSON.stringify(saved.boxes));
    await ctrlKey("KeyZ", "z", 90);
    await until("!HW.boxes.find((b) => b.id === 'area:g1').offset", "실행 취소");
    await evaluate("document.getElementById('colDlg').close(); 0");
    await until("!document.getElementById('colDlg').open && !hwInDialog() && hwReadOnly()", "작업판으로 돌아오기");
    await evaluate("setHwZoom(1); 0");
    const r = await (await fetch(new URL("/api/render", url), { method: "POST" })).json();
    if (!r.ok || JSON.stringify(r.files) !== '["layout.png","collect.png"]') throw new Error("두 그림 생성: " + JSON.stringify(r));
    // 설치 위치도와 같은 화면 동작(2026-11-24 사용자 요청): 100% 는 그림 전체가 작업판에 들어가는 크기, 배율 50~800%, 그림 영역 점선
    const fit = await evaluate(`(() => { const b = document.getElementById("stageWrap"), c = document.getElementById("hwCanvas");
      return { cw: c.offsetWidth, ch: c.offsetHeight, bw: b.clientWidth, bh: b.clientHeight, framed: c.classList.contains("framed") }; })()`);
    if (!fit.framed || fit.cw > fit.bw || fit.ch > fit.bh || Math.max(fit.cw / fit.bw, fit.ch / fit.bh) < 0.97)
      throw new Error("100% 가 전체 맞춤이 아닙니다: " + JSON.stringify(fit));
    await evaluate("setHwZoom(20); 0");
    if (await evaluate("hwZoom") !== 8) throw new Error("최대 배율이 800% 가 아닙니다: " + await evaluate("hwZoom"));
    await evaluate("setHwZoom(1); 0");
    // 설치 위치도처럼 휠로 확대(가리킨 곳은 그 자리), 가운데 단추를 누른 채 끌면 화면 이동(2026-11-24 사용자 요청)
    const w0 = await evaluate("document.getElementById('hwCanvas').offsetWidth");
    const at = await center('#hwSvg ellipse[data-hw="area:g1"]');
    await mouse("mouseWheel", at[0], at[1], { button: "none", buttons: 0, deltaX: 0, deltaY: -600 });
    await sleep(100);
    if (!(await evaluate(`document.getElementById('hwCanvas').offsetWidth > ${w0} * 1.3 && hwZoom > 1.3`))) throw new Error("휠로 확대되지 않았습니다");
    const after = await center('#hwSvg ellipse[data-hw="area:g1"]');
    if (Math.abs(after[0] - at[0]) > 4 || Math.abs(after[1] - at[1]) > 4) throw new Error("휠 위치가 고정되지 않았습니다: " + at + " -> " + after);
    const scroll = () => evaluate("[document.getElementById('hwStage').scrollLeft, document.getElementById('hwStage').scrollTop]");
    const s0 = await scroll();
    await mouse("mouseMoved", at[0], at[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", at[0], at[1], { button: "middle", buttons: 4 });
    for (let i = 1; i <= 6; i++) { await mouse("mouseMoved", at[0] - 10 * i, at[1] - 6 * i, { button: "middle", buttons: 4 }); await sleep(15); }
    await mouse("mouseReleased", at[0] - 60, at[1] - 36, { button: "middle", buttons: 0 });
    const s1 = await scroll();
    if (!(s1[0] > s0[0] + 30 && s1[1] > s0[1] + 15)) throw new Error("가운데 단추로 화면이 옮겨지지 않았습니다: " + s0 + " -> " + s1);
    if (await evaluate("!!HW.boxes.find((b) => b.id === 'area:g1').offset")) throw new Error("화면 이동이 영역을 옮겼습니다");
    if (await evaluate("getComputedStyle(document.getElementById('stageWrap')).backgroundColor") !== "rgb(255, 255, 255)") throw new Error("그림 밖 배경색");
    await evaluate("setHwZoom(1); 0");
    await evaluate("document.getElementById('tabLayout').click(); 0");
    await until("board === 'layout' && !document.getElementById('stage').hidden && document.getElementById('hwStage').hidden", "설치 위치도 탭으로");
    await evaluate(`document.querySelector('#hwList li').click(); 0`);
    await until("board === 'hw' && document.getElementById('drTabs').hidden", "HW 구성도에서는 탭을 숨긴다");
    await evaluate(`document.querySelector('#drList li').click(); 0`);
    await until("board === 'layout'", "도면으로 돌아가기");
  });

  // 데이터 집계 포인트 탭에서도 설비를 옮긴다(2026-11-24 사용자 요청): 두 탭이 같은 배치(layout.json)를 쓰므로 여기서 옮기면
  // 설치 위치도에도 그대로 보이고, 실행 취소로 되돌아온다. 카드 방식이면 카드와 지시선 토막도 손잡이가 있다.
  await check("collect_tab_moves_equipment", async () => {
    const zoom0 = await evaluate("zoom");            // 설치 위치도 배율(이 탭에서 그림 밖으로 옮겨도 바뀌지 않아야 한다, 2026-11-24 회귀)
    await evaluate(`S.layout.items = [{ eq: "data_collector", kind: "new", x: 584, y: 300 }, { eq: "texture_analyzer", kind: "new", x: 650, y: 300 }];
      selected = null; changed(); 0`);
    await evaluate("document.getElementById('tabCollect').click(); 0");
    await until("board === 'collect' && HW && HW.map && document.querySelectorAll('#hwSvg .hi[data-part=\"item\"]').length === 2", "설비 손잡이");
    // 설비도 '수정' 창의 '위치' 탭에서 옮긴다(2026-11-27 사용자 요청: 기본 작업판은 보기만)
    await evaluate("flushSave().then(() => document.getElementById('colBtn').click()); 0");
    await until("document.getElementById('colDlg').open && hwInDialog() && document.querySelectorAll('#hwSvg .hi[data-part=\"item\"]').length === 2", "수정 창", 15000);
    const f = await evaluate("HW.map.f");
    const c = await center('#hwSvg .hi[data-item="0"]');
    const k = await evaluate("document.getElementById('hwSvg').getScreenCTM().a");      // 화면 픽셀 / 집계 그림 좌표
    await dragMouse(c, [c[0] + 40, c[1] + 20]);
    const want = [584 + Math.round(40 / k / f), 300 + Math.round(20 / k / f)];
    await until(`S.layout.items[0].x === ${want[0]} && S.layout.items[0].y === ${want[1]} && !unsaved`, "집계 탭에서 설비 옮기기");
    const saved = (await (await fetch(new URL("/api/state", url))).json()).layout.items[0];
    if (saved.x !== want[0] || saved.y !== want[1]) throw new Error("저장된 배치: " + JSON.stringify(saved) + " / " + want);
    const h = await evaluate(`(() => { const r = document.querySelector('#hwSvg .hi[data-item="0"]'); return [+r.getAttribute("cx"), +r.getAttribute("cy")]; })()`);
    if (Math.abs(h[0] - want[0]) > 1 || Math.abs(h[1] - want[1]) > 1) throw new Error("손잡이가 새 자리에 없습니다: " + h);   // 손잡이는 도면 좌표로 그린다
    // 설비 표시는 화면이 그린다(서버 그림은 설비 없이 받는다): 표시가 새 자리에 있다
    const vis = await evaluate(`document.querySelector('#hwSvg [data-cv="0:item"]').getAttribute("transform")`);
    if (vis !== "translate(" + want[0] + " " + want[1] + ")") throw new Error("설비 표시 자리: " + vis);
    if (!(await evaluate("document.getElementById('hwImg').src.includes('items=0')"))) throw new Error("서버 그림에서 설비를 빼지 않았습니다");
    await ctrlKey("KeyZ", "z", 90);
    await until("S.layout.items[0].x === 584 && S.layout.items[0].y === 300", "실행 취소");
    // 실행 취소는 배치를 저장하고 집계 그림을 다시 받은 뒤에야 손잡이를 다시 그린다(28_hw_view_edit.js hwStep). 그 전에 손잡이 자리를 읽으면
    // 옮겼던 자리(40,20 어긋난 곳)를 누르게 되고, 저장 응답이 누르기보다 먼저 오면 설비 대신 그 아래 집계 영역이 끌렸다
    // (2026-12-07: 앞에 HW 구성도 점검을 붙이면 늘 실패했다). 손잡이가 되돌린 자리에 다시 그려질 때까지 기다린다
    await until(`(() => { const r = document.querySelector('#hwSvg .hi[data-item="0"]'); return !!r && +r.getAttribute("cx") === 584 && +r.getAttribute("cy") === 300; })()`, "실행 취소 뒤 손잡이 다시 그리기");
    // 경계선: 처음에는 그림 영역과 같고, 설비를 그림 밖으로 끌면 끄는 동안 그만큼 넓어진다(2026-11-24 사용자 요청)
    await until("!!document.getElementById('cFrame')", "경계선");
    const frame = () => evaluate(`["x", "y", "width", "height"].map((k) => +document.getElementById("cFrame").getAttribute(k))`);
    const f0 = await frame();
    if (f0[0] !== 0 || f0[1] !== 0 || Math.abs(f0[2] - (await evaluate("HW.w"))) > 1) throw new Error("처음 경계선: " + f0);
    const ci = await center('#hwSvg .hi[data-item="0"]');
    const left = await evaluate("document.getElementById('hwCanvas').getBoundingClientRect().left");
    await mouse("mouseMoved", ci[0], ci[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", ci[0], ci[1]);
    for (let s = 1; s <= 8; s++) { await mouse("mouseMoved", ci[0] - (ci[0] - left + 40) * s / 8, ci[1]); await sleep(15); }
    const f1 = await frame();
    await mouse("mouseReleased", left - 40, ci[1], { buttons: 0 });
    if (!(f1[0] < 0 && f1[2] > f0[2])) throw new Error("끄는 동안 경계선이 넓어지지 않았습니다: " + f0 + " -> " + f1);
    await until("S.layout.items[0].x < 584 && !unsaved", "그림 밖으로 옮기기 저장");
    await ctrlKey("KeyZ", "z", 90);
    await until("S.layout.items[0].x === 584 && S.layout.items[0].y === 300 && !unsaved", "다시 되돌리기");
    // 카드 방식: 카드를 옮기면 설치 지점은 그대로이고 카드만 옮겨진다
    await evaluate(`S.layout.style = "card"; S.layout.items[0].cx = 584; S.layout.items[0].cy = 200; changed(); 0`);
    await evaluate("flushSave().then(() => loadHw()); 0");
    await until("document.querySelector('#hwSvg .hi[data-item=\"0\"][data-part=\"card\"]') && document.querySelector('#hwSvg .hi[data-item=\"0\"][data-part=\"anchor\"]') && document.querySelector('#hwSvg .hi[data-item=\"0\"][data-part=\"seg\"]')", "카드·설치 지점·지시선 손잡이");
    const cc = await center('#hwSvg .hi[data-item="0"][data-part="card"]');
    // 끄는 동안 지시선도 함께 움직인다(2026-11-24 사용자 요청): 손을 떼기 전에 지시선의 카드 쪽 끝이 옮겨져 있다
    const leaderX = () => evaluate(`Math.min(...[...document.querySelectorAll('#hwSvg [data-cv="0:seg"] line')].map((l) => Math.min(+l.getAttribute("x1"), +l.getAttribute("x2"))))`);
    const lx0 = await leaderX();
    await mouse("mouseMoved", cc[0], cc[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", cc[0], cc[1]);
    for (let s = 1; s <= 6; s++) { await mouse("mouseMoved", cc[0] - 5 * s, cc[1]); await sleep(15); }
    const lx1 = await leaderX();
    const cardTr = await evaluate(`document.querySelector('#hwSvg [data-cv="0:card"]').getAttribute("transform")`);
    await mouse("mouseReleased", cc[0] - 30, cc[1], { buttons: 0 });
    const cardX = +((/^translate\(([-\d.]+) /.exec(cardTr) || [])[1]);    // 창 안의 작은 그림에서도 왼쪽으로 옮겨진다(배율에 따라 거리는 다르다)
    if (!(lx1 < lx0) || !(cardX < 584 && cardX > 300)) throw new Error("끄는 동안 지시선·카드: " + [lx0, lx1, cardTr]);
    await until(`S.layout.items[0].cx < 584 && S.layout.items[0].x === 584 && S.layout.items[0].y === 300 && !unsaved`, "카드 옮기기");
    await evaluate(`S.layout.style = "dot"; delete S.layout.items[0].cx; delete S.layout.items[0].cy; delete S.layout.items[0].bends; changed(); 0`);
    // 이 탭에서 열면 2.7.1 칸만 보인다(2026-11-24 사용자 요청). 창 이름은 '데이터 집계 포인트 수정'(2026-11-27)
    await evaluate("flushSave(); 0");
    await until("document.getElementById('colDlg').open && hwInDialog() && !unsaved", "데이터 집계 포인트 수정 창");
    const mode = await evaluate(`[document.getElementById("colTitle").textContent, document.getElementById("cgType").closest(".cgrid > *").hidden,
      document.getElementById("colSecCols").hidden && document.getElementById("colSecOffice").hidden, document.getElementById("colUpperChips").hidden, !document.getElementById("hwBtn"),
      document.getElementById("cgStandard").closest(".cgrid > *").hidden, document.getElementById("cgLink").closest(".cgrid > *").hidden]`);
    if (mode[0] !== "데이터 집계 포인트 수정" || !mode[1] || !mode[2] || mode[3] || !mode[4]) throw new Error("집계 포인트 모양: " + JSON.stringify(mode));
    // 집계 원은 이 창에서 만든다(2026-11-26 사용자 요청): 이 모양에는 수집 그룹·사무실 기기 칸 대신 집계 원 목록이 있다
    const zoneMode = await evaluate(`[document.getElementById("colGroups").hidden, document.getElementById("colGroupRow").hidden, document.getElementById("colForm").hidden,
      document.getElementById("colZoneBox").hidden, document.getElementById("colSecOffice").hidden,
      document.getElementById("colOfficeChips").offsetParent === null]`);
    if (JSON.stringify(zoneMode) !== "[true,true,true,false,true,true]") throw new Error("집계 포인트 모양의 그룹 칸: " + JSON.stringify(zoneMode));
    await evaluate("document.getElementById('colDlg').close(); 0");
    await evaluate("flushSave(); document.getElementById('tabLayout').click(); 0");
    await until("board === 'layout' && !unsaved", "설치 위치도 탭으로");
    if (Math.abs((await evaluate("zoom")) - zoom0) > 1e-6) throw new Error("설치 위치도 배율이 바뀌었습니다: " + zoom0 + " -> " + await evaluate("zoom"));
  });

  // HW 구성도·데이터 집계 포인트 작업판은 좁은 설비 목록을 쓰고 그림 영역을 넓힌다(2026-11-26 사용자 요청: 간단하고 직관적으로).
  // 집계 원(2026-11-26 사용자 요청: 설비를 눌러 고르고 "원 만들기", 연결할 상위 시스템을 고르고, 크기는 테두리 점을 끌어 바꾼다.
  // 같은 날: 작업판에서 바로 하지 말고 '수정' 창에서). 처음 원을 만들면 수집 그룹의 자동 영역도 원으로 옮겨진다.
  // 창의 "저장"으로 배치(items[].area)와 원 목록을 함께 저장하고, 작업판의 실행 취소 한 번으로 함께 되돌린다.
  await check("collect_tab_zone_circle", async () => {
    const stage0 = await evaluate("document.getElementById('stageBox').offsetWidth");
    await evaluate(`S.layout.items = [{ eq: "data_collector", kind: "new", x: 584, y: 300 }, { eq: "texture_analyzer", kind: "new", x: 650, y: 300 }];
      selected = null; changed(); 0`);
    await evaluate("flushSave().then(() => document.getElementById('tabCollect').click()); 0");
    await until("board === 'collect' && HW && HW.item_group && document.querySelectorAll('#hwSvg .hi[data-part=\"item\"]').length === 2", "집계 포인트 탭");
    if (!(await evaluate("document.body.classList.contains('sbBoard') && !!document.querySelector('#eqList .eqTable.compact') && !document.querySelector('#eqList input.q')")))
      throw new Error("좁은 설비 목록");
    if (!((await evaluate("document.getElementById('stageBox').offsetWidth")) >= stage0)) throw new Error("작업판이 넓어지지 않았습니다");
    if (await evaluate("HW.zones !== null")) throw new Error("처음에는 원 목록이 없어야 합니다: " + JSON.stringify(await evaluate("HW.zones")));
    // 작업판에서 설비를 눌러도 아무 표시가 없다(같은 날 사용자 요청: '수정'을 눌러서 고친다. 2026-11-27: 기본 화면은 보기만)
    const c0 = await center('#hwSvg .hi[data-item="0"]');
    await mouse("mouseMoved", c0[0], c0[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", c0[0], c0[1]); await mouse("mouseReleased", c0[0], c0[1], { buttons: 0 });
    await sleep(200);
    if (await evaluate("cSel !== null || !!document.getElementById('hwMini') || !!document.querySelector('#hwSvg .hi.on')")) throw new Error("기본 작업판에서 설비가 골라졌습니다");
    await evaluate("document.querySelector('#eqList tbody tr').click(); 0");                // 설비 표의 행을 눌러도 고르지 않는다
    if (await evaluate("cSel !== null")) throw new Error("설비 표의 행이 작업판의 설비를 골랐습니다");
    // 도구 줄의 자동 정렬도 보이지 않는다(2026-11-30: 전에는 보기 전용 작업판에서 "모든 상자"로 위치 조정이 모두 지워졌다)
    if (await evaluate("!!document.getElementById('hwAutoAll')")) throw new Error("'자동 정렬' 메뉴가 남아 있습니다");
    // '데이터 집계 포인트 수정' 창(작업판 그림을 창 안으로 옮겨 온다)에서 설비 둘을 눌러 고르고 원을 만든다. 고치면 바로 저장된다
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until("document.getElementById('colDlg').open && hwInDialog() && !document.getElementById('colZoneBox').hidden && document.querySelectorAll('#hwSvg .hi[data-part=\"item\"]').length === 2", "수정 창의 설비 손잡이", 20000);
    const press = async (sel) => {
      await until(`!!document.querySelector('${sel}')`, sel, 20000);
      const c = await center(sel);
      await mouse("mouseMoved", c[0], c[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
    };
    // 끌어서 고르기(2026-12-04 사용자 요청): 빈 곳에서 두 설비를 감싸게 끌면 둘 다 고른다. 누르기로 고르기는 아래 '빼고 다시 넣기'에서 본다
    const band = await evaluate(`(() => {
      const rs = [...document.querySelectorAll('#hwSvg .hi[data-part="item"]')].map((e) => e.getBoundingClientRect());
      const x0 = Math.min(...rs.map((r) => r.left)), y0 = Math.min(...rs.map((r) => r.top)), x1 = Math.max(...rs.map((r) => r.right)), y1 = Math.max(...rs.map((r) => r.bottom));
      const sv = document.getElementById('hwSvg'), box = sv.getBoundingClientRect();
      const empty = (x, y) => { const e = document.elementFromPoint(x, y); return e && sv.contains(e) && !e.closest('[data-hw], [data-item], [data-rs]'); };
      for (let k = 20; k < 600; k += 10) {
        const a = [Math.max(box.left + 2, x0 - k), Math.max(box.top + 2, y0 - k)], b = [Math.min(box.right - 2, x1 + k), Math.min(box.bottom - 2, y1 + k)];
        if (empty(...a)) return [a, b];
      }
      return null; })()`);
    if (!band) throw new Error("끌기를 시작할 빈 곳이 없습니다");
    await dragMouse(band[0], band[1]);
    await until("cPick.length === 2 && !document.getElementById('colZoneMake').disabled && document.querySelectorAll('#hwSvg .hi.on').length === 2 && !hwSel.length", "끌어서 두 설비 고르기");
    await shot("_zonepick");
    // 새 포인트는 잇지 않는다(2026-12-04 사용자 요청: 만들자마자 선이 이어졌다). 목록의 연결 상자에서 고르면 그때 선을 긋는다
    if (await evaluate("!!document.getElementById('colZoneTo')")) throw new Error("만들기 옆의 연결 선택 상자가 남아 있습니다");
    await evaluate("document.getElementById('colZoneMake').click(); 0");
    await until("HW.zones && cZone && HW.zones.some((z) => z.id === cZone && z.to === '') && S.layout.items[0].area === '@' + cZone && S.layout.items[1].area === '@' + cZone && !unsaved", "원 만들기(바로 저장)", 20000);
    const zid = await evaluate("cZone");
    if (await evaluate("!!document.querySelector('#hwSvg rect[data-hw=\"wire:bus\"]') || !!(HW.zone_paths || {})[cZone]")) throw new Error("새 포인트에 선이 그려졌습니다");
    // 연결 상자: 맨 위 '연결 없음', 그 아래는 상위 시스템 목록만
    const opts = await evaluate(`[...document.querySelector('#colZones li.on select').options].map((o) => o.value)`);
    if (JSON.stringify(opts) !== JSON.stringify(["", ...(await evaluate("readColForm().upper"))])) throw new Error("연결 상자 항목: " + JSON.stringify(opts));
    await evaluate(`(() => { const s = document.querySelector('#colZones li.on select'); s.value = "Edge PC"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await until(`HW.zones.find((z) => z.id === '${zid}').to === 'Edge PC' && !unsaved`, "연결 고르기", 20000);
    // 선의 꺾이는 자리(2026-11-30 사용자 요청: 설치 위치도 지시선처럼): 집계 선을 아래로 끌면 높이만 바뀐다
    await until("!!document.querySelector('#hwSvg rect[data-hw=\"wire:bus\"]')", "집계 선 손잡이", 20000);
    const wb = await center('#hwSvg rect[data-hw="wire:bus"]');
    await dragMouse(wb, [wb[0] + 25, wb[1] + 30]);
    await until("(HW.boxes.find((b) => b.id === 'wire:bus').offset || {}).dy > 0 && !(HW.boxes.find((b) => b.id === 'wire:bus').offset || {}).dx && !unsaved", "집계 선 높이", 20000);
    await evaluate("document.querySelector('#colZones li > span').click(); 0");          // 선을 누르면 원 고르기가 풀린다. 목록에서 다시 고른다
    await until(`cZone === '${zid}'`, "원 다시 고르기");
    const api0 = await (await fetch(new URL("/api/collect", url))).json();
    if (!(api0.zones || []).some((x) => x.id === zid) || api0.item_group["0"] !== "@" + zid) throw new Error("저장된 원: " + JSON.stringify([api0.zones, api0.item_group]));
    // 고른 원에서 설비를 빼고 다시 넣는다. 처리 끝의 그림 다시 그리기(완료 문구)까지 기다린 뒤 다음을 누른다(2026-11-30: 저장만 보고
    // 바로 누르면 다시 그리는 도중의 도형을 눌러 누르기가 빠지고 '원에 넣기'가 가끔 시간을 넘겼다)
    await evaluate("document.getElementById('colMsg').textContent = ''; 0");
    // 포인트를 고른 채 안의 설비 점을 누르면 뺀다. 누를 때 2픽셀 흔들려도 옮기지 않고 누르기로 본다(2026-12-04 사용자 요청: 떨림이 옮기기로 쳐졌다)
    const xy1 = await evaluate("JSON.stringify([S.layout.items[1].x, S.layout.items[1].y])");
    {
      const c = await center('#hwSvg .hi[data-item="1"]');
      await mouse("mouseMoved", c[0], c[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", c[0], c[1]);
      await mouse("mouseMoved", c[0] + 2, c[1] + 1);
      await mouse("mouseReleased", c[0] + 2, c[1] + 1, { buttons: 0 });
    }
    await until(`S.layout.items[1].area === undefined && HW.zones.some((z) => z.id === '${zid}') && !unsaved && document.getElementById('colMsg').textContent !== ''`, "원에서 빼기(떨린 누르기)", 20000);
    if (await evaluate("JSON.stringify([S.layout.items[1].x, S.layout.items[1].y])") !== xy1) throw new Error("떨린 누르기로 설비가 옮겨졌습니다");
    await evaluate("document.getElementById('colMsg').textContent = ''; 0");
    await press('#hwSvg .hi[data-item="1"]');
    await until(`S.layout.items[1].area === '@${zid}' && !unsaved && document.getElementById('colMsg').textContent !== ''`, "원에 넣기", 20000);
    // 크기: 오른쪽 점을 끈다
    await until("!!document.querySelector('#hwSvg rect.rs.e')", "크기 점", 20000);
    // 크기 점은 상하좌우 네 개뿐이다(2026-11-30 사용자 요청: 대각선 점까지 다섯 개가 보였다)
    if (await evaluate("[...document.querySelectorAll('#hwSvg rect.rs')].map((r) => r.dataset.rs).sort().join()") !== "e,n,s,w") throw new Error("원 크기 점");
    const w0 = await evaluate(`HW.boxes.find((b) => b.id === 'area:@${zid}').w`);
    const e = await center("#hwSvg rect.rs.e");
    await dragMouse(e, [e[0] + 30, e[1]]);
    await until(`HW.zones.find((z) => z.id === '${zid}').rx > ${w0 / 2} && !unsaved`, "크기 바꾸기", 20000);
    await shot("_zonesize");
    // 연결: 목록의 선택 상자에서 연결하지 않음
    await evaluate(`(() => { const s = document.querySelector('#colZones li select'); s.value = ""; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await until(`HW.zones.find((z) => z.id === '${zid}').to === ''`, "연결 빼기", 20000);
    // 원 모양(2026-11-27 사용자 요청): 외곽선 점선, 투명도, 색. 빨간색은 받지 않는다
    await until("!document.getElementById('colZoneStyle').hidden", "원 모양 칸");
    // 모양 칸은 고른 포인트 행 안에 펼친다(2026-12-01 사용자 요청: 목록 맨 아래가 아니라 그 행 아래)
    if (!(await evaluate("document.getElementById('colZoneStyle').parentElement.matches('#colZones li.on')"))) throw new Error("모양 칸이 고른 포인트 행 안에 없습니다");
    // 작은 화면에서도 원을 고르면 모양 칸이 보이게 왼쪽 칸을 그 자리까지 내린다(2026-11-30: 1366x768 에서 창 아래로 밀려 보이지 않았다)
    await send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 600, deviceScaleFactor: 1, mobile: false });
    try {
      await evaluate(`(() => { let p = document.getElementById("colZoneStyle").parentElement;
        while (p && !/(auto|scroll)/.test(getComputedStyle(p).overflowY)) p = p.parentElement;
        if (p) p.scrollTop = 0; cZone = null; drawHw(); drawColZones(); return 0; })()`);
      await evaluate(`cZone = '${zid}'; cPick = []; drawHw(); drawColZones(); 0`);          // 목록의 원 이름을 누른 것과 같다
      await until(`(() => { const e = document.getElementById("colZoneStyle"); if (e.hidden) return false; let p = e.parentElement;
        while (p && !/(auto|scroll)/.test(getComputedStyle(p).overflowY)) p = p.parentElement;
        const r = e.getBoundingClientRect(), q = (p || document.documentElement).getBoundingClientRect();
        return r.bottom <= q.bottom + 1 && r.top >= q.top - 1; })()`, "고른 원의 모양 칸이 보입니다");
    } finally {
      await send("Emulation.clearDeviceMetricsOverride");
    }
    await until(`cZone === '${zid}' && !document.getElementById('colZoneStyle').hidden`, "원 다시 고르기");
    const setv = (id, v) => evaluate(`(() => { const e = document.getElementById("${id}"); e.value = ${JSON.stringify(v)}; e.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await setv("colZoneLine", "dash");
    await until(`HW.zones.find((z) => z.id === '${zid}').line === 'dash' && !unsaved`, "외곽선 점선", 20000);
    await setv("colZoneAlpha", "30");
    await until(`HW.zones.find((z) => z.id === '${zid}').alpha === 0.3 && !unsaved`, "투명도", 20000);
    await setv("colZoneColor", "#2e8b57");
    await until(`HW.zones.find((z) => z.id === '${zid}').color === '#2E8B57' && !unsaved`, "색", 20000);
    // 색 칸 옆 HEX 칸(2026-12-01 사용자 요청): 색 칸을 따라가고, #03C75A 처럼 적으면 그 색으로 저장한다. 틀린 값은 원래대로
    const hexBox = "document.querySelector('#colZoneColor + .hexIn')";
    if ((await evaluate(`${hexBox}.value`)) !== "#2E8B57") throw new Error("HEX 칸: " + (await evaluate(`${hexBox}.value`)));
    // HEX 칸은 색 칸과 같은 줄에 '자동' 단추까지 들어간다(2026-12-01: .cgrid input 의 폭 100% 에 늘어나 단추가 밀렸다)
    const rowFits = await evaluate(`(() => { const t = ${hexBox}, b = document.getElementById('colZoneColorAuto'), s = t.parentElement.getBoundingClientRect();
      return t.getBoundingClientRect().width < 120 && b.getBoundingClientRect().right <= s.right + 1 && Math.abs(b.getBoundingClientRect().top - t.getBoundingClientRect().top) < 8; })()`);
    if (!rowFits) throw new Error("HEX 칸이 늘어나 '자동' 단추가 밀렸습니다");
    const typeHex = (v) => evaluate(`(() => { const t = ${hexBox}; t.value = ${JSON.stringify(v)}; t.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await typeHex("#03c75a");
    await until(`HW.zones.find((z) => z.id === '${zid}').color === '#03C75A' && !unsaved && ${hexBox}.value === '#03C75A'`, "HEX 칸으로 색", 20000);
    // 색 창에서 끄는 동안(input)에는 칸이 저장된 색으로 되돌아가지 않는다(2026-12-01: 닫을 때 옛 색이 저장됐다). 저장은 change 때
    const dragging = await evaluate(`(() => { const c = document.getElementById('colZoneColor'); c.value = "#4472c4";
      c.dispatchEvent(new Event("input", { bubbles: true })); const r = [c.value, ${hexBox}.value]; c.value = "#03c75a"; return r; })()`);
    if (JSON.stringify(dragging) !== '["#4472c4","#4472C4"]') throw new Error("색 창에서 끄는 중 칸: " + JSON.stringify(dragging));
    await typeHex("03C7");
    if ((await evaluate(`${hexBox}.value + document.getElementById('colZoneColor').value`)) !== "#03C75A#03c75a") throw new Error("틀린 HEX 값을 받았습니다");
    // 사용자가 고른 빨간색은 막지 않고 저장하며, 색 칸 바로 옆에 작은 알림(2026-12-02 사용자 결정). 확인한 뒤 원래 색으로
    await setv("colZoneColor", "#ff0000");
    await until(`HW.zones.find((z) => z.id === '${zid}').color === '#FF0000' && !unsaved && !!document.querySelector('.sideNote')`, "집계 포인트 빨간색 저장과 옆 알림", 20000);
    await typeHex("#03c75a");
    await until(`HW.zones.find((z) => z.id === '${zid}').color === '#03C75A' && !unsaved`, "집계 포인트 색 되돌리기", 20000);
    await shot("_zonestyle");
    // 원 안쪽을 끌어 옮긴다. 든 설비 점이 원 밖으로 나가는 데서 멈춘다(2026-11-27 사용자 요청)
    const aid = "area:@" + zid;
    const ac = await center(`#hwSvg ellipse[data-hw="${aid}"]`);
    await dragMouse(ac, [ac[0] + 600, ac[1] + 400], 12);
    await until(`(HW.boxes.find((b) => b.id === '${aid}').offset || {}).dx > 0 && !unsaved`, "원 옮기기", 20000);
    const inside = await evaluate(`(() => { const b = HW.boxes.find((x) => x.id === '${aid}');
      return cInside(cZonePts('${zid}'), b.x + b.w / 2, b.y + b.h / 2, b.w / 2 + 1, b.h / 2 + 1); })()`);
    if (!inside) throw new Error("원을 옮긴 뒤 든 설비가 원 밖에 있습니다");
    // '기본으로'(2026-11-30 사용자 요청): 색·투명도·외곽선·크기·옮긴 거리를 지운다
    await until("!document.getElementById('colZoneReset').disabled", "기본으로 단추");
    await evaluate("document.getElementById('colZoneReset').click(); 0");
    await until(`(() => { const z = HW.zones.find((q) => q.id === '${zid}'), b = HW.boxes.find((q) => q.id === '${aid}');
      return z && !z.color && z.alpha == null && !z.line && !z.rx && !z.ry && b && !b.offset && !unsaved; })()`, "기본으로", 20000);
    await evaluate("document.getElementById('colDlg').close(); 0");
    await until("!document.getElementById('colDlg').open && !hwInDialog()", "수정 창 닫기");
    // 실행 취소 한 번이면 '기본으로' 전(옮긴 거리 포함)으로 돌아간다
    await evaluate("hwUndo()");
    await until(`(HW.boxes.find((q) => q.id === '${aid}').offset || {}).dx > 0 && HW.zones.find((q) => q.id === '${zid}').color === '#03C75A'`, "기본으로 되돌리기", 20000);
    // 나머지: 옮기기, 색 네 번(색 칸, HEX 칸, 빨간색, 되돌린 색. 2026-12-02부터 빨간색도 저장), 투명도, 외곽선, 연결 빼기, 크기, 넣기, 빼기, 선 높이,
    // 연결 고르기(2026-12-04: 새 포인트는 잇지 않아 목록에서 고른다), 원 만들기. 열네 번이면 자동 영역(원 목록 없음)으로 돌아간다
    for (let n = 0; n < 14; n++) { await evaluate("hwUndo()"); await sleep(150); }
    await until("HW.zones === null && S.layout.items[0].area === undefined && S.layout.items[1].area === undefined && !unsaved", "실행 취소", 20000);
    // 통신 표기: 기본 작업판에서는 눌러도 창이 뜨지 않고(보기 전용, 2026-11-27), '수정' 창의 위치 탭에서 누르면 고르는 창이 뜬다
    if (await evaluate("!!document.querySelector('#hwSvg rect[data-hw=\"link:upper\"]')")) {
      const press = async () => {
        const lk = await center('#hwSvg rect[data-hw="link:upper"]');
        await mouse("mouseMoved", lk[0], lk[1], { button: "none", buttons: 0 });
        await mouse("mousePressed", lk[0], lk[1]); await mouse("mouseReleased", lk[0], lk[1], { buttons: 0 });
      };
      await press();
      await sleep(300);
      if (await evaluate("!!document.querySelector('.hwPop')")) throw new Error("기본 작업판에서 표기 고치기 창이 떴습니다");
      await evaluate("document.getElementById('colBtn').click(); 0");
      await until("document.getElementById('colDlg').open && hwInDialog() && !!document.querySelector('#hwSvg rect[data-hw=\"link:upper\"]')", "수정 창의 표기", 15000);
      await press();
      await until("!!document.querySelector('.hwPop')", "표기 고치기 창");
      await key("Escape", "Escape", 27);
      await evaluate("hwClosePop(); document.getElementById('colDlg').close(); 0");
      await until("!document.getElementById('colDlg').open && !hwInDialog()", "수정 창 닫기");
    }
    await evaluate("document.getElementById('tabLayout').click(); 0");
    await until("board === 'layout' && !document.body.classList.contains('sbBoard') && !!document.querySelector('#eqList input.q')", "설치 위치도의 설비 표");
  });

  // 데이터 수집 구성 창: 그룹을 고치는 동안 미리 보기에서 바뀌는 상자를 강조하고, "그룹 반영"을 누르면 강조를 푼다(2026-11-26 사용자 요청)
  await check("collection_dialog_highlight", async () => {
    await evaluate("document.querySelector('#hwList li').click(); 0");
    await until("board === 'hw' && !!HW", "HW 구성도 작업판");
    // 연결 기기 순서(2026-11-27 사용자 요청: 작업판과 수정 창 미리 보기의 TCP-IP 기기 순서가 달랐다). 기준정보 밖 기기가 앞에 있어도
    // 창이 기준정보 설비를 앞으로 모으지 않고 저장된 순서 그대로 보이고 보낸다
    const office0 = await evaluate("JSON.stringify(S.collection.office)");
    const order = await evaluate(`(() => { const e = S.equipment.find((x) => !x.nw); S.collection.office = ["PC - 생산량", e.id, "Mobile"]; openCollection();
      return [JSON.stringify(readColForm().office), [...document.querySelectorAll('#colOfficeChips .tag')].map((t) => t.firstChild.textContent).join("|"), e.name]; })()`);
    await evaluate(`document.getElementById('colDlg').close(); S.collection.office = ${office0}; 0`);
    if (!order[0].startsWith('["PC - 생산량"') || !order[0].endsWith('"Mobile"]') || !order[1].startsWith("PC - 생산량|") || !order[1].endsWith("|Mobile"))
      throw new Error("연결 기기 순서: " + JSON.stringify(order));
    // 그룹 삭제는 먼저 묻는다(2026-11-27 사용자 요청): 취소하면 그대로, 확인하면 지우고 바로 저장한다(2026-12-07 사용자 요청: 그룹을 고치면 바로 적용).
    // 점검 뒤 원래 구성으로 다시 저장한다
    const del = await evaluate(`(async () => { openCollection(); const snap = JSON.stringify(S.collection);
      const n0 = colEdit.groups.length, idle = () => new Promise((r) => setTimeout(r, 100));
      window.__askReply = false; window.__asked = ""; document.querySelector('#colGroups .ga button.danger').click(); await idle();
      const n1 = colEdit.groups.length, asked = window.__asked; window.__askReply = undefined;
      document.querySelector('#colGroups .ga button.danger').click(); await idle();
      const n2 = colEdit.groups.length; while (colSyncing) await colSyncing; const saved = S.collection.groups.length;
      setColForm(JSON.parse(snap)); await colSyncSaved(); document.getElementById('colDlg').close(); return [n0, n1, n2, asked, saved, S.collection.groups.length]; })()`);
    if (!(del[0] > 0 && del[1] === del[0] && del[2] === del[0] - 1 && del[3].startsWith("그룹 1(") && del[4] === del[0] - 1 && del[5] === del[0]))
      throw new Error("그룹 삭제 확인: " + JSON.stringify(del));
    await evaluate("document.getElementById('colBtn').click(); 0");
    await until("document.getElementById('colDlg').open && document.querySelectorAll('#colGroups .ga button').length > 0", "수집 구성 창");
    // 집계 포인트 모양에서 연 뒤에도 HW 구성도 모양은 연결 기기를 항목 단추로 보인다(값 보관 칸은 숨김)
    if (!(await evaluate("document.getElementById('colOfficeChips').offsetParent !== null && document.getElementById('colOfficeFree').offsetParent === null && document.getElementById('colZoneBox').hidden")))
      throw new Error("HW 구성도 모양의 연결 기기 칸");
    await evaluate("document.querySelector('#colGroups .ga button').click(); 0");       // 첫 그룹 "수정"
    await until("!document.getElementById('colForm').hidden", "그룹 칸");
    await evaluate(`(() => { const c = [...document.querySelectorAll('#cgTargets input')].find((x) => !x.checked && x.value !== document.getElementById('cgCollector').value);
      c.click(); return 0; })()`);
    await until("document.querySelectorAll('#colPrevMark > rect:not(.ph), #colPrevMark > ellipse').length > 0 && document.getElementById('colPrevNote').textContent.includes('바뀌는 곳')", "바뀌는 곳 강조", 20000);
    await shot("_colmark");
    const snap = await evaluate("JSON.stringify(S.collection)");
    await evaluate("document.getElementById('cgApply').click(); 0");
    // 적용하면 바로 저장하고 작업판 그림으로(2026-12-07 사용자 요청). 저장 전 미리 보기와 강조가 남지 않는다
    await until("colMoveShown && document.getElementById('colPrevBox').hidden && document.getElementById('colMsg').textContent === '그룹 1을 수정했습니다.' && !colDirty()", "그룹 적용 바로 저장", 20000);
    await evaluate(`(async () => { setColForm(JSON.parse(${JSON.stringify(snap)})); await colSyncSaved(); return 0; })()`);   // 점검 전 구성으로 되돌린다
    await evaluate("document.getElementById('colDlg').close(); 0");
    await evaluate(`document.querySelector('#drList li').click(); 0`);
    await until("board === 'layout'", "도면으로 돌아가기");
  });

  // 고객사 등록 창의 사업명(2026-11-26 사용자 요청): NAS 사업 폴더(점검은 같은 구조의 임시 폴더, BPA_BIZ_DIR)에서 사업을 고르면
  // 사업명에 넣고 그 사업의 사업계획서 양식을 내려받을 수 있다. 등록은 하지 않고 닫는다
  await check("company_business_forms", async () => {
    await evaluate("document.getElementById('coAdd').click(); document.getElementById('addCo').click(); 0");   // 등록 → 고객사 등록(2026-11-30)
    await until("document.getElementById('coDlg').open", "고객사 등록 창");
    await evaluate("document.getElementById('coBizPick').click(); 0");
    await until("!document.getElementById('coBizBox').hidden && [...document.querySelectorAll('#coBizItems li:not(.yr)')].some((l) => l.textContent.startsWith('정부형 스마트공장 구축사업'))", "NAS 사업 목록", 15000);
    await evaluate("document.getElementById('coBizFind').value = '정부형'; document.getElementById('coBizFind').dispatchEvent(new Event('input')); 0");
    if ((await evaluate("document.querySelectorAll('#coBizItems li:not(.yr)').length")) !== 1) throw new Error("사업명 찾기");
    await evaluate("document.querySelector('#coBizItems li:not(.yr)').click(); 0");
    const st = await evaluate(`[document.getElementById('coBiz').value, document.getElementById('coBizBox').hidden, !document.getElementById('coForms').hidden,
      [...document.querySelectorAll('#coFormList a')].map((a) => a.textContent)]`);
    if (st[0] !== "2026 정부형 스마트공장 구축사업" || !st[1] || !st[2] || JSON.stringify(st[3]) !== '["다운로드(.hwpx)","다운로드(.hwp)"]') throw new Error("고른 사업과 양식: " + JSON.stringify(st));
    const got = await evaluate("fetch(document.querySelector('#coFormList a').href).then((r) => r.text())");
    if (got !== "hwpx") throw new Error("양식 내려받기: " + got);
    await evaluate("document.getElementById('coClose').click(); 0");
  });

  // 범례 창: 번호 순서를 바꾸면 고객사 전체의 번호(목록·도면·범례)가 바뀌고, 도면에 배치된 설비는 범례에서 뺄 수 없다.
  await check("legend_numbering_dialog", async () => {
    await evaluate("document.getElementById('lgBtn').click(); 0");
    await until("document.getElementById('legendDlg').open && document.getElementById('lgPreview').naturalWidth > 0", "범례 창과 미리 보기");
    const first = await evaluate("lgEdit.order.filter((id) => lgEdit.in_legend[id]).slice(0, 2)");
    // 첫 설비를 끌어 둘째 줄 아래쪽 절반에 놓으면 한 칸 뒤로 간다(▲▼ 대신 끌어 놓기, 2026-11-24 사용자 요청)
    if (await evaluate("document.querySelectorAll('#lgList li button').length") !== 0) throw new Error("▲▼ 단추가 남아 있습니다");
    // 실제 마우스로 손잡이를 끈다(2026-12-02 사용자 점검: 앱에 내장된 브라우저에서 끌리지 않았다. 포인터 이벤트로 바꿨다)
    const lp = await evaluate(`(() => { const li = document.querySelectorAll('#lgList li'); li[0].scrollIntoView({ block: "center" });
      const g = li[0].querySelector(".grip").getBoundingClientRect(), r = li[1].getBoundingClientRect();
      return [[g.left + g.width / 2, g.top + g.height / 2], [r.left + r.width / 2, r.bottom - 3]]; })()`);
    await dragMouse(lp[0], lp[1]);
    await until(`JSON.stringify(lgEdit.order.slice(0, 2)) === ${JSON.stringify(JSON.stringify([first[1], first[0]]))}`, "순서 바꾸기");
    await evaluate("document.getElementById('lgCols').value = '2'; document.getElementById('lgCols').dispatchEvent(new Event('input')); 0");
    if (fixtures) await until("document.getElementById('lgDoc').naturalWidth > 0 && !document.getElementById('lgTake').disabled", "문서 범례 보기");
    // 머리줄에 빨간색을 적어도 막지 않고 칸 바로 옆에 작은 알림(2026-12-02 사용자 결정). 바로 아래에서 다른 색으로 바꾼다
    const lgRed = await evaluate(`(() => { const t = document.querySelector('#lgHeader + .hexIn'); t.value = "#ff0000"; t.dispatchEvent(new Event("change", { bubbles: true }));
      return [lgEdit.legend.header, !!document.querySelector('#legendDlg .sideNote')]; })()`);
    if (JSON.stringify(lgRed) !== '["#FF0000",true]') throw new Error("범례 머리줄 빨간색: " + JSON.stringify(lgRed));
    // 색 칸 옆 HEX 칸(2026-12-01): 머리줄 색을 #03C75A 처럼 적는다. 번호 원 색이 신규·기존 색이면 HEX 칸도 쓸 수 없다
    const hx = await evaluate(`(() => { const t = document.querySelector('#lgHeader + .hexIn'), b = document.querySelector('#lgBadgeColor + .hexIn');
      t.value = "#03c75a"; t.dispatchEvent(new Event("change", { bubbles: true }));
      return [lgEdit.legend.header, t.value, document.getElementById('lgBadge').value === 'kind' ? b.disabled : true]; })()`);
    if (JSON.stringify(hx) !== '["#03C75A","#03C75A",true]') throw new Error("범례 HEX 칸: " + JSON.stringify(hx));
    // 가운데 문서의 범례, 오른쪽 미리 보기(2026-12-04 사용자 요청). 신규·기존 표시는 체크로 빼고, 빼면 미리 보기를 다시 그린다
    const lgPos = await evaluate("document.getElementById('lgDoc').getBoundingClientRect().left < document.getElementById('lgPreview').getBoundingClientRect().left");
    if (!lgPos) throw new Error("문서의 범례가 미리 보기 왼쪽(가운데)에 있지 않습니다");
    const pv0 = await evaluate("document.getElementById('lgPreview').src");
    const kind = await evaluate(`(() => { const c = document.getElementById('lgKind'); const was = c.checked; c.click(); return [was, lgEdit.legend.kind_mark]; })()`);
    if (JSON.stringify(kind) !== "[true,false]") throw new Error("신규·기존 표시 체크: " + JSON.stringify(kind));
    await until(`document.getElementById('lgPreview').src !== ${JSON.stringify(pv0)}`, "표시를 뺀 미리 보기");
    await shot("_legend");
    await evaluate("document.getElementById('lgSave').click(); 0");
    await until("!document.getElementById('legendDlg').open", "범례 저장");
    const st = await (await fetch(new URL("/api/state", url))).json();
    if (st.equipment[0].id !== first[1] || st.equipment[0].number !== 1 || st.legend_style.columns !== 2 || st.legend_style.header !== "#03C75A"
      || st.legend_style.kind_mark !== false) throw new Error("저장된 범례: " + JSON.stringify([st.equipment[0], st.legend_style]));
    if (await evaluate(`document.querySelector('#eqList .eq').dataset.eq`) !== first[1]) throw new Error("목록 순서가 번호를 따르지 않습니다");
    // 도면에 배치된 설비를 범례에서 빼면 거부한다
    const placed = await evaluate("S.layout.items[0].eq");
    await evaluate("document.getElementById('lgBtn').click(); 0");
    await until("document.getElementById('legendDlg').open", "범례 창");
    await evaluate(`document.querySelector('#lgList li[data-id="${placed}"] input').click(); document.getElementById('lgSave').click(); 0`);
    await until("document.getElementById('lgMsg').textContent.includes('도면에 배치된 설비')", "범례에서 빼기 거부");
    await evaluate("document.getElementById('lgClose').click(); 0");
  });

  // 왼쪽 목록 접고 펴기: 머리글을 누르면 목록을 접고 개수를 보이며, 머리글의 단추(등록·추가)를 누르면 다시 편다.
  await check("workspace_fold_sections", async () => {
    const head = (list) => `document.querySelector('#wsBox h2[data-fold="${list}"]')`;
    for (const list of ["coList", "planList", "drList"]) {             // 항목이 하나여도 접는다(2026-11-24). HW 구성도는 머리글 없는 한 줄이다(2026-11-26)
      await evaluate(`${head(list)}.querySelector(".fold").click(); 0`);
      const st = await evaluate(`[${head(list)}.classList.contains("folded"), document.getElementById("${list}").hidden,
        getComputedStyle(${head(list)}.querySelector(".cnt")).display, ${head(list)}.querySelector(".cnt").textContent]`);
      if (!st[0] || !st[1] || st[2] === "none" || !/^\(\d+\)$/.test(st[3])) throw new Error(list + " 접기: " + JSON.stringify(st));
    }
    if (JSON.stringify(await evaluate(`JSON.parse(localStorage.getItem("bpa.fold"))`)) !== '{"coList":true,"planList":true,"drList":true}') throw new Error("접은 상태를 기억하지 않습니다");
    if ((await evaluate(`document.querySelector('#drList').offsetHeight`)) !== 0) throw new Error("접은 도면 목록이 보입니다");
    await evaluate(`${head("planList")}.querySelector(".fold").click(); 0`);
    if (await evaluate(`document.getElementById("planList").hidden`)) throw new Error("사업계획서 펴기");
    await evaluate(`document.getElementById("coAdd").click(); 0`);                 // 단추를 누르면 접힌 목록을 편다
    // 등록은 창이 아니라 단추 바로 아래 펼침 메뉴(고객사·그룹, 2026-12-02 사용자 요청)
    await until(`!document.querySelector("#coAddMnu .mpop").hidden && !document.getElementById("addDlg")`, "등록 ▾ 펼침 메뉴");
    const am = await evaluate(`(() => { const b = document.getElementById("coAdd").getBoundingClientRect(), p = document.querySelector("#coAddMnu .mpop").getBoundingClientRect();
      return [[...document.querySelectorAll("#coAddMnu .mpop > button")].map((x) => x.textContent).join(), p.top - b.bottom, b.right - p.right]; })()`);
    if (am[0] !== "고객사,그룹" || am[1] < 0 || am[1] > 8 || Math.abs(am[2]) > 2) throw new Error("등록 메뉴: " + JSON.stringify(am));
    await evaluate(`closeMenus(); 0`);
    if (await evaluate(`document.getElementById("coList").hidden || ${head("coList")}.classList.contains("folded")`)) throw new Error("단추를 눌러도 펴지지 않습니다");
    await evaluate(`${head("drList")}.querySelector(".fold").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); 0`);
    if (await evaluate(`document.getElementById("drList").hidden`)) throw new Error("Enter 로 펴기");
  });

  // 도면 아래의 그림 두 개(2026-11-26 사용자 결정): "데이터 집계 포인트"를 누르면 그 작업판, "설치 위치도"를 누르면 돌아온다.
  // HW 구성도는 머리글 없는 한 줄이고 도면 뒤에 있다(순서: 사업계획서, 도면, HW 구성도, 2026-11-27 사용자 요청). 이름에 장 번호를 붙이지 않는다(2026-11-27)
  // 고객사 찾기와 그룹(2026-11-27 사용자 요청): 찾기 칸은 이름·사업명으로 거르고(띄어쓰기 무시), ⋯ 의 "그룹 지정"으로 묶으면 그룹 머리 줄
  // 아래에 들어간다. 그룹 머리 줄을 누르면 접고, ⋯ 의 "그룹 풀기"로 푼다. 끝에 그룹을 푼다
  await check("company_find_and_groups", async () => {
    const cid = await evaluate("WS.current"), name = await evaluate("WS.companies[0].name");
    const rows = () => evaluate(`[...document.querySelectorAll("#coList > li")].map((li) => li.dataset.co ? "co:" + li.dataset.co + (li.classList.contains("inGroup") ? "+" : "")
      : li.classList.contains("coGroup") ? "grp:" + li.dataset.group : li.classList.contains("empty") ? "empty" : "kids")`);
    const find = (v) => evaluate(`(() => { const i = document.getElementById("coFind"); i.value = ${JSON.stringify(v)}; i.dispatchEvent(new Event("input")); return 0; })()`);
    await find("없는 고객사");
    if (JSON.stringify(await rows()) !== '["empty"]') throw new Error("찾는 것이 없을 때: " + JSON.stringify(await rows()));
    await find(name.slice(1, 3).split("").join(" "));                       // 띄어쓰기를 무시한다
    if (!(await rows()).includes("co:" + cid)) throw new Error("이름 일부로 찾기: " + JSON.stringify(await rows()));
    // 찾은 글자는 노란 바탕(mark)으로 칠한다(2026-11-27 사용자 요청). 띄어쓰기를 섞어 넣어도 원래 이름의 그 글자를 칠한다
    const marked = await evaluate(`[...document.querySelectorAll('#coList > li[data-co="${cid}"] > b mark')].map((m) => m.textContent).join("|")`);
    if (marked !== name.slice(1, 3)) throw new Error("찾은 글자 칠하기: " + marked);
    await evaluate(`document.getElementById("coFind").dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })); 0`);
    if (await evaluate(`document.getElementById("coFind").value`)) throw new Error("Esc 로 찾기를 비우지 못했습니다");
    // 그룹 지정
    await evaluate(`document.querySelector('#coList > li[data-co="${cid}"] .acts button').click(); 0`);
    await until("document.getElementById('grpDlg').open", "그룹 지정 창");
    await evaluate(`document.getElementById("grpName").value = "시험 묶음"; document.getElementById("grpOk").click(); 0`);
    await until(`!document.getElementById('grpDlg').open && (WS.groups || []).length === 1`, "그룹 저장");
    const r1 = await rows();
    if (r1[0] !== "grp:시험 묶음" || r1[1] !== "co:" + cid + "+") throw new Error("그룹 아래 고객사: " + JSON.stringify(r1));
    await evaluate(`document.querySelector('#coList > li.coGroup[data-group="시험 묶음"]').click(); 0`);
    if ((await rows()).includes("co:" + cid + "+")) throw new Error("그룹을 접지 못했습니다");
    await evaluate(`document.querySelector('#coList > li.coGroup[data-group="시험 묶음"]').click(); 0`);
    // 그룹의 "고객사 고르기" 창: 체크 상자로 한 번에 넣고 뺀다(2026-11-27 사용자 요청). 모두 빼고 저장하면 그룹이 없어진다
    const groupMenu = (label) => evaluate(`[...document.querySelectorAll('#coList > li.coGroup[data-group="시험 묶음"] .acts button')].find((b) => b.textContent === ${JSON.stringify(label)}).click(), 0`);
    await groupMenu("고객사 선택");
    await until(`document.getElementById('memDlg').open && document.querySelector('#memList input[data-co="${cid}"]').checked`, "고객사 고르기 창");
    // 모두 빼고 저장해도 그룹은 남고(2026-11-30: 그룹을 먼저 만들 수 있으므로), 빈 그룹 안내 줄이 보인다. 지우는 것은 "그룹 풀기"
    await evaluate(`document.getElementById("memNone").click(); document.getElementById("memOk").click(); 0`);
    await until(`!document.getElementById('memDlg').open && (WS.groups || []).length === 1 && !WS.groups[0].companies.length
      && document.querySelector('#coList > li.empty.inGroup')`, "모두 빼고 저장");
    await groupMenu("그룹 풀기");
    await until("(WS.groups || []).length === 0 && !document.querySelector('#coList > li.coGroup')", "그룹 풀기");
    // 고객사 머리글의 등록 → 그룹 만들기: 이름과 체크 상자로 만든다(2026-11-30 사용자 요청: 그룹을 먼저 만들 수 있게)
    await evaluate("document.getElementById('coAdd').click(); 0");
    await until("!document.querySelector('#coAddMnu .mpop').hidden", "등록 ▾ 펼침 메뉴");
    await evaluate("document.getElementById('addGrp').click(); 0");
    await until("document.getElementById('memDlg').open && !document.getElementById('memNameRow').hidden && document.getElementById('memTitle').textContent === '그룹 만들기'", "그룹 만들기 창");
    await evaluate(`document.getElementById("memName").value = "먼저 만든 그룹"; document.querySelector('#memList input[data-co="${cid}"]').click(); document.getElementById("memOk").click(); 0`);
    await until(`!document.getElementById('memDlg').open && (WS.groups || []).length === 1 && WS.groups[0].name === "먼저 만든 그룹" && WS.groups[0].companies[0] === ${JSON.stringify(cid)}`, "그룹 만들기 저장");
    await evaluate(`[...document.querySelectorAll('#coList > li.coGroup[data-group="먼저 만든 그룹"] .acts button')].find((b) => b.textContent === "그룹 풀기").click(); 0`);
    await until("(WS.groups || []).length === 0 && !document.querySelector('#coList > li.coGroup')", "그룹 풀기");
  });
  // 자세히 창의 도면(2026-11-27 시연 회의): 도면을 누르면 그 자리에 위치를 더하고(이름 칸), 위치를 고른 뒤 누르면 자리를 옮기며, ×로 뺀다.
  // 자동 배치는 고른 자리의 방 안에 놓는다(Claude 로 읽지 않아도). 끝에 더한 위치와 자리, 배치를 되돌린다
  // 4.1 설비 행의 재원(2026-11-27 시연 회의, 2026-11-30 사용자 요청으로 비율 대신 금액): 반영 창 3단계에 지금 H/W 금액과 문서의 이전 값을
  // 보이고 금액(천원)을 적는다. 현금을 적으면 정부지원금에 나머지가 채워져 저장되고, 합이 틀리면 알리고 저장하지 않으며, 모두 비우면 지운다
  await check("sync_funding", async () => {
    await evaluate("document.getElementById('syncBtn').click(); 0");
    await until(`document.getElementById('syncDlg').open && !document.getElementById('fundBox').hidden && !!document.querySelector('#fundTbl tr[data-row="hw"]')`, "반영 창의 4.1 재원");
    const head = await evaluate("document.getElementById('fundHead').textContent");
    if (!/지금 H\/W 구입비 [\d,]+천원/.test(head)) throw new Error("지금 H/W 금액: " + head);
    const was = await evaluate(`[...document.querySelectorAll('#fundTbl tr[data-row="hw"] small')].map((s) => s.textContent)`);
    if (was.length !== 4 || !was.every((s) => s.startsWith("이전 "))) throw new Error("이전 값: " + JSON.stringify(was));
    const k = await evaluate("Math.round(fundInfo.hw_total / 1000)");
    if (!(k >= 1)) throw new Error("H/W 구입비가 없습니다: " + k);
    const typeIn = (f, v) => evaluate(`(() => { const i = document.querySelector('#fundTbl tr[data-row="hw"] input[data-k="${f}"]'); i.value = ${JSON.stringify(String(v))};
      i.dispatchEvent(new Event("input", { bubbles: true })); i.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    // 재원을 정하지 않았고 문서의 현금·현물 칸도 빈칸이면 전액이 정부지원금으로 들어간다고 반영 전에 알린다(2026-12-04 풀잎라인 테스트1 반영 점검).
    // 시험 문서(풀잎라인 v5.0)는 H/W 행의 현금 칸에 0 이 적혀 있어 알리지 않는다. 빈 양식은 4.1 칸이 모두 빈칸이다
    const fundMsg = () => evaluate("document.getElementById('fundMsg').textContent");
    if ((await fundMsg()).includes("모두 정부지원금")) throw new Error("현금 칸에 값이 있는 문서인데 알림: " + (await fundMsg()));
    await evaluate(`showFunding({ ...fundInfo, saved: {}, before: { hw: { gov: null, cash: null, kind: null, sum: null } } }); 0`);
    const allGov = await fundMsg();
    if (!allGov.includes("H/W 구입비 " + k.toLocaleString("ko-KR") + "천원이 모두 정부지원금으로 들어갑니다")) throw new Error("전액 정부지원금 알림: " + allGov);
    await typeIn("cash", 1);
    await until(`S.funding && S.funding.hw && S.funding.hw.cash === 1000 && S.funding.hw.gov === ${(k - 1) * 1000}`, "현금을 적으면 정부지원금에 나머지");
    await until("document.getElementById('fundMsg').textContent === '저장했습니다.'", "재원을 정하면 알림이 사라짐");
    await typeIn("gov", k + 5);
    await until("document.getElementById('fundMsg').textContent.includes('다릅니다')", "합이 틀린 금액");
    if ((await evaluate("S.funding.hw.gov")) !== (k - 1) * 1000) throw new Error("합이 틀린 금액이 저장되었습니다");
    for (const f of ["gov", "cash", "kind"]) await typeIn(f, "");
    await until("S.funding && !S.funding.hw", "모두 비우면 지움");
    await until("document.getElementById('fundMsg').textContent.includes('모두 정부지원금')", "비우면 다시 알림");
    await evaluate("document.getElementById('syncClose').click(); 0");
  });
  // 설비 표(자세히) 창의 도면: 놓인 설비를 점으로 보이고 '자동 배치'를 한다. 도면을 눌러 위치를 더하거나 자리를 옮기는 기능은
  // 2026-12-02 사용자 지시로 뺐다(쓸모가 없다): 눌러도 위치 이름 칸이 뜨지 않고 설치 위치가 늘지 않으며, 위치 칩·도면 위 이름표가 없다
  await check("equipment_full_map_locations", async () => {
    const cols0 = await evaluate("JSON.stringify(S.columns)"), items0 = await evaluate("JSON.stringify(S.layout.items)");
    await evaluate("openEqFull(); 0");
    await until("document.getElementById('eqFullDlg').open && document.getElementById('lpImg').naturalWidth > 0", "자세히 창의 도면");
    const p = await evaluate(`(() => { const r = document.getElementById("lpImg").getBoundingClientRect(); return [r.left + r.width * 0.3, r.top + r.height * 0.6]; })()`);
    await mouse("mousePressed", p[0], p[1]); await mouse("mouseReleased", p[0], p[1], { buttons: 0 });
    await sleep(300);
    const st = await evaluate(`[!!document.getElementById("lpAddBox"), !!document.getElementById("lpChips"), !!document.getElementById("lpSpots"),
      !!document.getElementById("lpHint"), document.querySelectorAll("#lpDots i").length, S.layout.items.length, JSON.stringify(S.columns)]`);
    if (st[0] || st[1] || st[2] || st[3]) throw new Error("도면을 눌러 위치를 넣는 기능이 남아 있습니다: " + JSON.stringify(st.slice(0, 4)));
    if (st[4] !== st[5]) throw new Error("놓인 설비 점: " + JSON.stringify(st.slice(4, 6)));
    if (st[6] !== cols0) throw new Error("도면을 눌러 설치 위치가 바뀌었습니다: " + st[6]);
    // 도면을 읽어 둔 방과 표의 설치 위치 열은 서로 강조한다(2026-12-02 사용자 요청): 방에 마우스를 대면 그 열의 칸을, 열에 대면 그 방을
    await until("document.querySelectorAll('#lpRooms .rg').length > 0", "도면의 방");
    const room = await evaluate(`(() => { const g = document.querySelector('#lpRooms .rg'), r = g.getBoundingClientRect(); return [g.dataset.loc, r.left + r.width / 2, r.top + r.height / 2]; })()`);
    const L = JSON.stringify(room[0]);
    await mouse("mouseMoved", room[1], room[2], { button: "none", buttons: 0 });
    await until(`!!document.querySelector('#lpRooms .rg.hot') && document.querySelector('#lpRooms .rg.hot').dataset.loc === ${L}
      && document.querySelectorAll('#eqFull [data-loc].colHot').length >= 3 && [...document.querySelectorAll('#eqFull .colHot')].every((c) => c.dataset.loc === ${L})`, "방에 대면 그 열 강조");
    await mouse("mouseMoved", 5, 5, { button: "none", buttons: 0 });
    await until("!document.querySelector('#lpRooms .rg.hot') && !document.querySelector('#eqFull .colHot')", "강조 풀림");
    const hc = await evaluate(`(() => { const c = document.querySelector('#eqFull thead th[data-loc="' + CSS.escape(${L}) + '"]'); c.scrollIntoView({ block: "nearest", inline: "center" });
      const r = c.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
    await mouse("mouseMoved", hc[0], hc[1], { button: "none", buttons: 0 });
    await until(`!!document.querySelector('#lpRooms .rg.hot') && document.querySelector('#lpRooms .rg.hot').dataset.loc === ${L}`, "열에 대면 그 방 강조");
    await shot("_eqfull_hot");
    await mouse("mouseMoved", 5, 5, { button: "none", buttons: 0 });
    await evaluate("document.getElementById('lpPlace').click(); 0");                 // 자동 배치는 그대로
    await until("document.getElementById('lpMsg').textContent.length > 0", "자동 배치");
    await evaluate("document.getElementById('eqFullClose').click(); 0");
    if ((await evaluate("JSON.stringify(S.layout.items)")) !== items0) {
      await evaluate("undo(); 0");
      await until(`JSON.stringify(S.layout.items) === ${JSON.stringify(items0)}`, "배치 되돌리기");
    }
    await until("!unsaved", "저장");
  });
  // 설비 표 창의 크기와 쪽 넘기기(2026-12-02 사용자 요청): 높이는 도면과 설비 표 중 긴 쪽(늘린 높이는 기억하지 않는다), 도면은 설비 15개 표의
  // 높이를 넘지 않는다. 설비가 한 쪽(EQ_PAGE, 시험에서는 2개로 줄인다)을 넘으면 쪽을 넘긴다. '자동 배치'는 아래 단추 줄의 '설비 추가' 왼쪽
  await check("equipment_full_size_paging", async () => {
    await evaluate(`(() => { const m = JSON.parse(localStorage.getItem("bpa.dlgSize") || "{}"); window.__dlgSize = localStorage.getItem("bpa.dlgSize");
      m.eqFullDlg = { w: 1500, h: 860 }; localStorage.setItem("bpa.dlgSize", JSON.stringify(m)); EQ_PAGE = 2; openEqFull(); return 0; })()`);
    try {
      await until("document.getElementById('eqFullDlg').open && document.getElementById('lpImg').naturalWidth > 0 && parseFloat(document.getElementById('lpImg').style.width) > 0", "설비 표 창");
      const st = await evaluate(`(() => { const d = document.getElementById("eqFullDlg"), b = document.getElementById("lpPlace");
        return [d.style.height, d.style.width, b.closest(".foot") ? 1 : 0, b.nextElementSibling && b.nextElementSibling.id, !!document.querySelector("#locPane #lpPlace")]; })()`);
      if (st[0] !== "" || st[1] !== "1500px") throw new Error("기억한 크기(높이는 쓰지 않고 너비만): " + JSON.stringify(st));
      if (!st[2] || st[3] !== "eqFullAdd" || st[4]) throw new Error("'자동 배치' 단추 자리: " + JSON.stringify(st));
      const n = await evaluate("eqFullRows().length"), pages = Math.ceil(n / 2);
      const pg = () => evaluate(`[eqFullRows().filter((r) => !r.hidden).map((r) => r.dataset.eq), document.getElementById("eqFullPager").hidden, document.getElementById("eqFullPageNo").textContent,
        document.getElementById("eqFullPrev").disabled, document.getElementById("eqFullNext").disabled]`);
      let p = await pg();
      if (p[0].length !== 2 || p[1] || p[2] !== "1 / " + pages + "쪽" || !p[3] || p[4]) throw new Error("첫 쪽: " + JSON.stringify(p));
      const ids = await evaluate("eqFullRows().map((r) => r.dataset.eq)");
      await evaluate("document.getElementById('eqFullNext').click(); 0");
      p = await pg();
      if (JSON.stringify(p[0]) !== JSON.stringify(ids.slice(2, 4)) || p[2] !== "2 / " + pages + "쪽" || p[3]) throw new Error("다음 쪽: " + JSON.stringify(p));
      // 둘째 쪽 마지막 설비의 합계 칸에서 아래 화살표를 누르면 셋째 쪽으로 넘어가 그 칸에 들어간다
      await evaluate(`document.querySelector('#eqFull tr.eq[data-eq="${ids[3]}"] input.q').focus(); 0`);
      await key("ArrowDown", "ArrowDown", 40);
      p = await pg();
      if (p[2] !== "3 / " + pages + "쪽" || (await evaluate("document.activeElement.closest('tr').dataset.eq")) !== ids[4]) throw new Error("화살표로 다음 쪽: " + JSON.stringify(p));
      // 도면은 한 쪽(설비 EQ_PAGE 개) 표 높이 안: 오른쪽(안내 + 표) 높이를 넘지 않는다
      const h = await evaluate(`[document.getElementById("lpMap").getBoundingClientRect().height, document.querySelector("#locPane .lpHead").offsetHeight,
        eqFullCap + document.querySelector("#eqFullRight .sub").offsetHeight]`);
      if (h[0] + h[1] > h[2] + 8) throw new Error("도면 높이가 설비 15개 높이를 넘습니다: " + JSON.stringify(h));
      await shot("_eqfull");
      return n + "개 " + pages + "쪽";
    } finally {
      await evaluate(`EQ_PAGE = 15; if (window.__dlgSize) localStorage.setItem("bpa.dlgSize", window.__dlgSize); else localStorage.removeItem("bpa.dlgSize");
        document.getElementById('eqFullDlg').open && document.getElementById('eqFullClose').click(); 0`);
    }
  });
  // 설비 정보 창의 도면(2026-12-02 사용자 요청: 설치 위치가 표로만 있어 도면의 어디인지 모호했다): 왼쪽에 도면, 읽어 둔 장소(test_ui 가
  // rooms.json 을 미리 넣는다)를 설치 위치 경계로 그린다. 줄에 커서를 두면 경계를, 수량을 넣으면 그 경계를 진하게, 경계를 누르면 그 줄의 칸으로 간다.
  // 경계는 방 모양 다각형이고 도면 위에 글씨(위치 이름, 마우스를 대면 뜨는 이름)를 띄우지 않는다(같은 날 사용자 지시)
  await check("equipment_dialog_location_map", async () => {
    const id = await evaluate("S.equipment.find((e) => !e.nw).id");
    try {
      await evaluate(`openEquipment(${JSON.stringify(id)}); 0`);
      await until(`document.getElementById('eqDlg').classList.contains('withMap') && !document.getElementById('eqMapBox').hidden
        && document.getElementById('eqMapImg').naturalWidth > 0 && !!document.querySelector('#eqMapSvg .rg')`, "설비 정보 창의 도면과 경계", 15000);
      await sleep(300);                                                   // 창을 여는 동안 경계를 한 번 더 그릴 수 있다
      const svg = await evaluate(`(() => { const r = document.querySelector('#eqMapSvg .rg');
        return [r && r.tagName, document.querySelectorAll('#eqMapSvg text, #eqMapSvg title').length, r && r.dataset.loc]; })()`);
      if (svg[0] !== "polygon" || svg[1] !== 0) throw new Error("경계(방 모양 다각형, 글씨 없음): " + JSON.stringify(svg));
      const loc = svg[2];
      const L = JSON.stringify(loc), rect = `[...document.querySelectorAll('#eqMapSvg .rg')].find((r) => r.dataset.loc === ${L})`;
      await evaluate(`(() => { const tr = [...document.querySelectorAll('#eqQty tbody tr')].find((t) => t.dataset.loc === ${L}); tr.dispatchEvent(new MouseEvent("mouseenter")); return 0; })()`);
      if (!(await evaluate(`${rect}.classList.contains('hot')`))) throw new Error("줄에 커서를 두어도 경계가 강조되지 않습니다");
      await evaluate(`(() => { const i = [...document.querySelectorAll('#eqQty input[data-kind="new"]')].find((x) => x.dataset.proc === ${L});
        i.value = "1"; i.dispatchEvent(new Event("input", { bubbles: true })); return 0; })()`);
      if (!(await evaluate(`${rect}.classList.contains('has')`))) throw new Error("수량이 있는 위치가 진하지 않습니다");
      // 이 설비의 자리(2026-12-03 사용자 요청): 위치에 수량을 넣으면 저장 전에도 그 방 안에 자동 배치 자리(점선 점, 신규 색)를 그리고,
      // 배치(S.layout)는 고치지 않는다. 줄에 커서를 두면 그 위치의 점도 강조한다. 점 위에도 글씨는 없다
      const n0 = await evaluate("JSON.stringify(S.layout.items)");
      await evaluate(`(() => { const i = [...document.querySelectorAll('#eqQty input[data-kind="new"]')].find((x) => x.dataset.proc === ${L});
        i.value = "5"; i.dispatchEvent(new Event("input", { bubbles: true })); return 0; })()`);
      const pts = `[...document.querySelectorAll('#eqMapSvg .pt')].filter((c) => c.dataset.loc === ${L} && c.getAttribute('fill') === S.new_color)`;
      await until(`${pts}.length === 5 && ${pts}.some((c) => c.classList.contains('plan')) && !document.getElementById('eqMapKey').hidden`, "이 설비의 자동 배치 자리", 15000);
      const pt = await evaluate(`(() => { const b = ${rect}.getBBox(), t = 20;
        return [${pts}.filter((c) => c.classList.contains('plan')).every((c) => { const x = +c.getAttribute('cx'), y = +c.getAttribute('cy');
          return x >= b.x - t && x <= b.x + b.width + t && y >= b.y - t && y <= b.y + b.height + t; }),
          ${pts}.every((c) => c.classList.contains('hot')), document.querySelectorAll('#eqMapSvg text, #eqMapSvg title').length,
          JSON.stringify(S.layout.items) === ${JSON.stringify(n0)}]; })()`);
      if (!pt[0] || !pt[1] || pt[2] !== 0 || !pt[3]) throw new Error("자동 배치 자리(방 안, 강조, 글씨 없음, 배치 그대로): " + JSON.stringify(pt));
      await shot("_eqmap");
      const c = await evaluate(`(() => { const r = ${rect}.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
      await mouse("mousePressed", c[0], c[1]); await mouse("mouseReleased", c[0], c[1], { buttons: 0 });
      if ((await evaluate("document.activeElement && document.activeElement.dataset.proc")) !== loc) throw new Error("경계를 눌러도 그 줄의 칸으로 가지 않습니다");
    } finally {
      await evaluate("document.getElementById('eqDlg').open && document.getElementById('eqClose').click(); 0");   // 저장하지 않고 닫는다
    }
  });
  // 위치 수량을 줄여 저장하면 도면의 넘치는 표시도 지운다(2026-12-03 사용자 점검: 식품 물성 측정기를 전처리실 2대로 늘려 저장한 뒤
  // 0으로 줄여 저장해도 도면에 2대가 남았다). 늘려 저장하면 그 방에 놓이고, 줄이면 설비 정보 창이 "저장하면 2개 삭제"를 보이고 그 점을
  // 그리지 않으며, 저장하면 두 개가 지워진다. 끝나면 배치를 처음대로 돌린다(수량도 처음 값으로 저장된다)
  await check("equipment_save_reduces_location", async () => {
    const id = await evaluate("S.equipment.find((e) => !e.nw).id"), I = JSON.stringify(id);
    const items0 = await evaluate("JSON.stringify(S.layout.items)");
    const mine = `S.layout.items.filter((it) => it.eq === ${I}).length`;
    const setQty = async (v) => {
      await evaluate(`openEquipment(${I}); 0`);
      await until(`document.getElementById('eqDlg').open && !!document.querySelector('#eqMapSvg .rg')`, "설비 정보 창의 경계", 15000);
      return evaluate(`(() => { const loc = document.querySelector('#eqMapSvg .rg').dataset.loc;
        const i = [...document.querySelectorAll('#eqQty input[data-kind="new"]')].find((x) => x.dataset.proc === loc);
        const v = ${JSON.stringify(v)}, old = +i.value; i.value = String(v === "+2" ? old + 2 : v); i.dispatchEvent(new Event("input", { bubbles: true })); return old; })()`);
    };
    try {
      const n0 = await evaluate(mine);
      const orig = await setQty("+2");
      await evaluate("document.getElementById('eqSave').click(); 0");
      await until(`!document.getElementById('eqDlg').open && ${mine} >= ${n0} + 2`, "늘린 수량 배치", 15000);
      const n1 = await evaluate(mine);
      await setQty(orig);
      try { await until(`document.getElementById('eqMapGone').textContent === '저장하면 2개 삭제'`, "줄이면 지울 수 안내", 15000); }
      catch (e) {                                    // 실패하면 원인을 볼 수 있게 상태를 붙인다
        throw new Error(e.message + " " + await evaluate(`JSON.stringify([document.getElementById('eqMapGone').textContent, eqMap.did, S.drawing_id,
          document.querySelectorAll('#eqMapSvg .pt').length, document.querySelectorAll('#eqMapSvg .pt.plan').length, ${n1}])`));
      }
      await evaluate("document.getElementById('eqSave').click(); 0");
      await until(`!document.getElementById('eqDlg').open && ${mine} === ${n1} - 2`, "줄인 수량만큼 도면에서 삭제", 15000);
    } finally {
      await evaluate(`document.getElementById('eqDlg').open && document.getElementById('eqClose').click();
        S.layout.items = JSON.parse(${JSON.stringify(items0)}); changed(); 0`);
    }
  });
  // 고친 뒤 HW 구성도 그림은 한 번만 받는다(2026-12-02 전사 점검: load() 가 부른 loadHw 를 기다리지 않고 hwRun 등이 곧바로 다시 불러
  // /api/hw 와 /img/hw 가 두 번 나갔다). hwRun 과 같은 순서(load(false) 다음 loadHw())로 불러 /api/hw 요청 수를 센다
  await check("hw_reload_once", async () => {
    await evaluate("document.querySelector('#hwList li').click(); 0");
    await until("board === 'hw' && HW && !document.getElementById('hwStage').hidden", "HW 구성도 작업판");
    const n = await evaluate(`(async () => { let k = 0; const f = window.fetch;
      window.fetch = (u, o) => { if (String(u).split("?")[0] === "/api/hw") k++; return f(u, o); };
      try { await load(false); await loadHw(); } finally { window.fetch = f; }
      return k; })()`);
    if (n !== 1) throw new Error("고친 뒤 HW 구성도 그림 요청 수: " + n);
    await evaluate("document.querySelector('#drList li').click(); 0");
    await until("board === 'layout' && !document.getElementById('stage').hidden", "설치 위치도로 돌아가기");
  });
  // 회귀(2026-12-02 점검): hwQtyLeft 의 주석이 구역을 세는 반복문을 삼켜, 연결 기기의 남은 대수를 돌려주지 못했다('연결 설정' 수량 칸이
  // 기준정보와 관계없이 1~10대). 상위 시스템 이름을 바꾸면 그 이름의 선·그룹 열쇠(upper:<이름>)도 바꾼다(바꾸지 않아 저장 때 사라졌다)
  await check("hw_qty_left_upper_rename", async () => {
    const r = await evaluate(`(() => { const e = S.equipment.find((x) => (x.qty_new || 0) + (x.qty_existing || 0) >= 2); if (!e) return null;
      const total = (e.qty_new || 0) + (e.qty_existing || 0), z = [{ id: "z1", items: [{ t: "eq", ref: e.id }] }];
      const a = hwQtyLeft(e.id, { office: [e.id], office_counts: {}, groups: [], zones: z });   // 연결 기기: 구역의 같은 기기는 세지 않는다
      const b = hwQtyLeft(e.id, { office: [], groups: [], zones: z });                         // 연결 기기가 아니면 구역의 기기를 센다
      const col = { inner_links: [{ fig: "group", from: "note:n1", to: "upper:MES" }], obj_groups: [{ fig: "group", keys: ["note:n1", "upper:MES"] }] };
      renameUpperKeys(col, "MES", "MES 서버");
      return { total, a, b, col }; })()`);
    if (!r) throw new Error("수량이 2대 이상인 설비가 없습니다");
    const want = JSON.stringify({ total: r.total, left: r.total - 1 });
    if (JSON.stringify(r.a) !== want || JSON.stringify(r.b) !== want) throw new Error("남은 대수: " + JSON.stringify(r));
    if (r.col.inner_links[0].to !== "upper:MES 서버" || r.col.obj_groups[0].keys[1] !== "upper:MES 서버") throw new Error("이름 바꾸기: " + JSON.stringify(r.col));
  });
  // 설치 위치도와 데이터 집계 포인트는 도면마다 한 작업판(2026-11-30 사용자 결정): 왼쪽 '결과물'(이전 이름 '작성 그림')은 도면마다 한 줄, 작업판의 단계 탭
  // ① 설치 위치 → ② 집계 포인트. 보기 필터: ① 에서 집계 원을 흐리게 겹쳐 보기(눌리지 않음), ② 에서 설비 표시 끄기. 미리 보기는 그림별로 나눈다
  await check("drawing_views_in_tree", async () => {
    const order = await evaluate(`(() => { const box = document.getElementById("coBox"), hw = document.getElementById("hwList"), dr = document.getElementById("drList");
      const plan = document.getElementById("planList"), after = (a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
      const sec = document.querySelectorAll("#coBox .coSec");
      // HW 구성도 줄에는 "⋯" 메뉴가 없다(2026-11-27 사용자 요청: '수정'뿐이고 작업판 도구 줄에 같은 단추가 있다)
      return [after(plan, dr) && after(dr, hw) && !hw.querySelector(".more, .acts"), !document.querySelector('#wsBox h2[data-fold="hwList"]'),
        document.querySelector("#hwList li b").textContent, [...document.querySelectorAll("#figList li[data-view]")].map((x) => x.querySelector("b").textContent),
        [...sec].map((x) => x.textContent), after(sec[0], plan) && after(dr, sec[1]) && after(sec[1], document.getElementById("figList")) && after(document.getElementById("figList"), hw),
        [document.getElementById("tabLayout").textContent, document.getElementById("tabCollect").textContent]]; })()`);
    // 입력 자료(사업계획서, 도면)와 결과물(설치 위치도·집계 포인트, HW 구성도)로 나눈다(2026-11-30 사용자 요청)
    if (!order[0] || !order[1] || order[2] !== "HW 구성도" || JSON.stringify(order[3]) !== '["설치 위치도·집계 포인트"]'
        || JSON.stringify(order[4]) !== '["입력 자료","결과물"]' || !order[5] || JSON.stringify(order[6]) !== '["① 설치 위치","② 집계 포인트"]') throw new Error("트리 구성: " + JSON.stringify(order));
    const cur = await evaluate("S.drawing_id"), fig = `#figList li[data-view="layout"][data-dr="${cur}"]`;
    // 두 단은 고객사마다 접고 편다(2026-11-30 사용자 요청): 결과물을 접으면 그 목록이 숨고, 다시 누르면 보인다
    await evaluate(`document.querySelector('#coBox .coSec[data-sec="out"]').click(); 0`);
    if (!(await evaluate(`document.querySelector('#coBox .secBody[data-sec="out"]').hidden && document.getElementById("figList").getClientRects().length === 0
      && document.querySelector('#coBox .coSec[data-sec="out"]').classList.contains("shut") && !document.querySelector('#coBox .secBody[data-sec="in"]').hidden`))) throw new Error("결과물 접기");
    await evaluate("renderWorkspace(); 0");                                      // 다시 그려도 접은 채
    if (!(await evaluate(`document.querySelector('#coBox .secBody[data-sec="out"]').hidden`))) throw new Error("다시 그린 뒤 접은 상태");
    await evaluate(`document.querySelector('#coBox .coSec[data-sec="out"]').click(); 0`);
    if (await evaluate(`document.querySelector('#coBox .secBody[data-sec="out"]').hidden`)) throw new Error("결과물 펴기");
    // ① 보기 필터: 집계 원 겹쳐 보기(받은 집계 그림의 원 수만큼, 눌리지 않는다). 끄면 없어진다
    await evaluate(`(() => { const c = document.getElementById("viewZones"); if (!c.checked) { c.checked = true; c.dispatchEvent(new Event("change")); } return 0; })()`);
    await until("OVL && ovlFor === S.drawing_id && document.querySelectorAll('#svg .ovl .ovlZone').length === OVL.boxes.filter((b) => b.kind === 'area').length", "집계 원 겹쳐 보기", 15000);
    if ((await evaluate("getComputedStyle(document.querySelector('#svg .ovl')).pointerEvents")) !== "none") throw new Error("겹쳐 본 집계 원이 눌립니다");
    await evaluate(`(() => { const c = document.getElementById("viewZones"); c.checked = false; c.dispatchEvent(new Event("change")); return 0; })()`);
    await until("!document.querySelector('#svg .ovl .ovlZone')", "집계 원 끄기");
    await evaluate(`(() => { const c = document.getElementById("viewZones"); c.checked = true; c.dispatchEvent(new Event("change")); return 0; })()`);
    // 미리 보기는 그림별: 설치 위치도·데이터 집계 포인트 두 단추
    if (!(await evaluate("!!document.getElementById('render') && !!document.getElementById('renderCol')"))) throw new Error("그림별 새 창 단추");
    // ② 집계 포인트 단계: 보기 필터는 숨기고 설비 표시는 늘 보인다(2026-11-30 사용자 요청: '설비 보기' 체크를 없앤다)
    await evaluate("document.getElementById('tabCollect').click(); 0");
    await until(`board === 'collect' && HW && document.querySelector('${fig}').classList.contains('on') && document.getElementById('viewOpts').hidden && !document.getElementById('viewItems')`, "② 집계 포인트", 15000);
    await until("!!document.querySelector('#hwSvg [data-item]')", "② 집계 포인트의 설비 표시", 15000);
    await evaluate(`document.querySelector('${fig}').click(); 0`);
    await until(`board === 'layout' && document.querySelector('${fig}').classList.contains('on')`, "① 설치 위치로 돌아가기");
  });

  // 파일 끌어 놓기: 왼쪽 목록에 놓으면 등록·추가 창이 그 파일을 고른 채로 열리고, 형식이 다르면 알린다.
  // 설비 정보 창에 그림을 놓으면 바로 올라가고, 놓을 수 없는 곳에 놓아도 브라우저가 파일을 열지 않는다.
  await check("file_drag_and_drop", async () => {
    await evaluate(`window.dropFile = (sel, name, body) => {
      const dt = new DataTransfer();
      dt.items.add(new File([body || "x"], name));
      const el = typeof sel === "string" ? document.querySelector(sel) : sel;
      el.dispatchEvent(new DragEvent("dragenter", { dataTransfer: dt, bubbles: true, cancelable: true }));
      const hot = el.closest(".dropping") !== null || el.classList.contains("dropping");
      const ev = new DragEvent("drop", { dataTransfer: dt, bubbles: true, cancelable: true });
      el.dispatchEvent(ev);
      return { hot, prevented: ev.defaultPrevented, left: !!document.querySelector(".dropping") };
    }; 0`);
    let r = await evaluate(`dropFile("#planList", "memo.txt")`);
    if (!r.hot || !r.prevented || r.left) throw new Error("사업계획서 목록 끌어 놓기 표시: " + JSON.stringify(r));
    if (await evaluate(`document.getElementById("planDlg").open`) || !(await evaluate(`document.getElementById("status").textContent`)).includes(".hwpx, .hwp 파일만"))
      throw new Error("다른 형식 파일을 알리지 않았습니다");
    await evaluate(`dropFile("#planList", "계획서.HWPX")`);
    if (!(await evaluate(`document.getElementById("planDlg").open && document.getElementById("planTitle").textContent === "사업계획서 등록" && document.getElementById("planFile").files[0].name === "계획서.HWPX"`)))
      throw new Error("사업계획서 등록 창에 파일이 고르지지 않았습니다");
    // 파일을 고르면 비어 있는 버전 칸에 파일 이름이 들어간다(2026-11-25). 버전을 비우면 파일을 보내기 전에 알린다
    if ((await evaluate(`document.getElementById("planVer").value`)) !== "계획서") throw new Error("버전 기본값: " + await evaluate(`document.getElementById("planVer").value`));
    await evaluate(`document.getElementById("planVer").value = ""; document.getElementById("planOk").click(); 0`);
    if ((await evaluate(`document.getElementById("planMsg").textContent`)) !== "버전을 입력하십시오." || !(await evaluate(`document.getElementById("planDlg").open`))) throw new Error("빈 버전 안내");
    await evaluate(`dropFile("#planDlg", "a.png")`);
    if (!(await evaluate(`document.getElementById("planMsg").textContent.includes("파일만") && document.getElementById("planFile").files[0].name === "계획서.HWPX"`))) throw new Error("창에 다른 형식을 놓았을 때");
    await evaluate(`document.getElementById("planDlg").close(); 0`);
    await evaluate(`dropFile('#wsBox h2[data-fold="drList"]', "2층.pdf")`);
    if (!(await evaluate(`document.getElementById("drDlg").open && document.getElementById("drFile").files[0].name === "2층.pdf" && !document.getElementById("drDropHint").hidden`)))
      throw new Error("도면 추가 창에 파일이 고르지지 않았습니다");
    await evaluate(`dropFile("#drDlg", "3층.jpg")`);
    if ((await evaluate(`document.getElementById("drFile").files[0].name`)) !== "3층.jpg") throw new Error("도면 추가 창에 놓은 파일");
    await evaluate(`document.getElementById("drDlg").close(); 0`);
    r = await evaluate(`dropFile("#tools", "a.png")`);                       // 놓을 수 없는 곳: 막기만 하고 아무것도 열지 않는다
    if (!r.prevented || r.hot || (await evaluate(`!!document.querySelector("dialog[open]")`))) throw new Error("놓을 수 없는 곳: " + JSON.stringify(r));
    const id = await evaluate("S.equipment[0].id");
    await evaluate(`openEquipment("${id}"); 0`);
    await evaluate(`(async () => { const c = document.createElement("canvas"); c.width = c.height = 2;
      const b = await new Promise((ok) => c.toBlob(ok, "image/png")); dropFile("#eqDlg", "끌어 놓은 그림.png", b); })()`);
    await until(`document.getElementById("eqMsg").textContent === "이미지를 바꿨습니다." && S.equipment.find((e) => e.id === "${id}").has_image`, "설비 그림 끌어 놓기");
    await evaluate(`document.getElementById("eqDlg").close(); 0`);
  });

  // 회귀(2026-11-20): 한도를 넘는 파일을 보내면 서버가 연결을 끊어 "서버에 연결하지 못했습니다"로만 보였다.
  // 화면이 보내기 전에 서버가 알려 준 한도(max_upload)로 확인해 크기를 알린다. 한도를 작게 바꿔 시험한다.
  await check("upload_size_limit", async () => {
    if ((await evaluate("S.max_upload")) !== 500 * 1024 * 1024) throw new Error("서버가 한도를 알려 주지 않습니다");
    const plans = await evaluate("S.plans.length");
    await evaluate(`(() => { S.max_upload = 10; openPlan(null);
      const dt = new DataTransfer(); dt.items.add(new File(["0123456789ABCDEFGHIJ"], "큰 문서.hwp")); document.getElementById("planFile").files = dt.files;
      document.getElementById("planVer").value = "한도 시험"; document.getElementById("planOk").click(); })(); 0`);
    await sleep(300);
    const msg = await evaluate(`document.getElementById("planMsg").textContent`);
    if (!msg.includes("파일이 너무 큽니다") || msg.includes("연결하지 못했습니다")) throw new Error("사업계획서 한도 안내: " + msg);
    if (!(await evaluate(`document.getElementById("planDlg").open`)) || (await evaluate("S.plans.length")) !== plans) throw new Error("한도를 넘는 파일을 보냈습니다");
    await evaluate(`document.getElementById("planDlg").close(); openDrawing(null);
      const dt = new DataTransfer(); dt.items.add(new File(["0123456789ABCDEFGHIJ"], "큰 도면.png")); document.getElementById("drFile").files = dt.files;
      document.getElementById("drOk").click(); 0`);
    await until(`document.getElementById("drMsg").textContent.includes("파일이 너무 큽니다")`, "도면 한도 안내");
    await evaluate(`document.getElementById("drDlg").close(); S.max_upload = ${500 * 1024 * 1024}; 0`);
  });

  // 설비 번호 고치기: 목록 카드의 번호를 눌러 새 번호를 넣으면 그 자리로 옮기고 나머지는 밀린다. 범위 밖 번호는 알리고, Esc 는 취소한다.
  await check("equipment_number_edit", async () => {
    const before = await evaluate(`S.equipment.filter((e) => e.number != null).map((e) => e.id)`);
    if (before.length < 3) throw new Error("번호 있는 설비가 3개보다 적습니다");
    const id = before[2];
    const type = (v, key) => evaluate(`(() => { const no = document.querySelector('#eqList .eq[data-eq="${id}"] .no');
      no.click(); const inp = no.querySelector("input"); if (!inp) return false;
      inp.value = ${JSON.stringify(v)}; inp.dispatchEvent(new KeyboardEvent("keydown", { key: "${key}", bubbles: true })); return true; })()`);
    if (await evaluate(`document.getElementById("eqDlg").open`)) throw new Error("번호를 누르면 설비 정보 창이 열리면 안 됩니다");
    if (!(await type("1", "Escape"))) throw new Error("번호 입력 칸이 열리지 않습니다");
    if (JSON.stringify(await evaluate(`S.equipment.filter((e) => e.number != null).map((e) => e.id)`)) !== JSON.stringify(before)) throw new Error("Esc 로 취소되지 않았습니다");
    await type(String(before.length + 5), "Enter");
    if (!(await evaluate(`document.getElementById("status").textContent`)).includes("1부터 " + before.length + "까지")) throw new Error("범위 밖 번호를 알리지 않았습니다");
    if (await evaluate(`document.getElementById("eqDlg").open`)) throw new Error("설비 정보 창이 열렸습니다");
    await type("1", "Enter");
    const want = [id, before[0], before[1], ...before.slice(3)];
    await until(`JSON.stringify(S.equipment.filter((e) => e.number != null).map((e) => e.id)) === ${JSON.stringify(JSON.stringify(want))}`, "번호 바꾸기");
    if ((await evaluate(`S.equipment[0].number`)) !== 1 || (await evaluate(`document.querySelector('#eqList .eq .no').textContent`)) !== "1") throw new Error("목록 맨 앞 번호");
    if (JSON.stringify(await evaluate(`S.legend_all.filter((x) => x.number != null).sort((a, b) => a.number - b.number).map((x) => x.id)`)) !== JSON.stringify(want)) throw new Error("범례 순서에 반영되지 않았습니다");
  });

  // 지시선 점선 무늬: 번호+사진 방식에서 같은 줄 위에 놓인 두 지시선 토막은 점선 무늬가 도면 좌표에 맞춰져 한 줄로 그려진다(2026-11-20).
  // 겹친 지시선을 한 줄로 옮기던 '지시선 병합' 단추는 2026-12-03 사용자 지시로 뺐다(단추가 없는지 본다). 오류 알림만 머리 줄에 보인다(2026-11-27)
  await check("leader_dash_on_one_line", async () => {
    const before = await evaluate(`JSON.stringify({ items: S.layout.items, style: S.layout.style || null })`);
    const pair = await evaluate(`(() => { const its = S.layout.items; for (let i = 0; i < its.length; i++) for (let j = i + 1; j < its.length; j++)
      if (its[i].kind === its[j].kind) return [i, j]; return null; })()`);
    if (!pair) throw new Error("같은 구분의 설비 둘이 없습니다");
    const [a, b] = pair;
    const setStyle = (v) => evaluate(`(() => { const s = document.getElementById("style"); s.value = "${v}"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await setStyle("card");
    await evaluate(`(() => { const [A, B] = [S.layout.items[${a}], S.layout.items[${b}]];
      Object.assign(A, { x: 300, y: 400, cx: 300, cy: 200 }); Object.assign(B, { x: 310, y: 420, cx: 310, cy: 150, bends: [[300, 150], [300, 420]] });
      delete A.bends; changed(); selectItems([${a}, ${b}]); })(); 0`);
    if (await evaluate(`[...document.querySelectorAll("#sel button")].some((x) => x.textContent === "지시선 병합")`)) throw new Error("'지시선 병합' 단추가 남아 있습니다");
    const lines = await evaluate(`[${a}, ${b}].flatMap((i) => [...itemNodes[i].line.querySelectorAll("line")].map((l) =>
      [l.x1.baseVal.value, l.y1.baseVal.value, l.x2.baseVal.value, l.y2.baseVal.value, Number(l.getAttribute("stroke-dashoffset")), 9 * itemNodes[i].u]))`);
    const vert = lines.filter(([x1, , x2]) => x1 === x2 && x1 === 300);
    if (vert.length !== 2) throw new Error("x 300 의 세로 토막: " + JSON.stringify(lines));
    for (const [, y1, , , off, P] of vert) if (Math.abs(off - (((y1 % P) + P) % P)) > 1e-6) throw new Error("점선 무늬가 좌표에 맞지 않습니다: " + JSON.stringify(vert));
    // 방금 한 작업의 알림은 머리 줄에 보이지 않고, 오류는 보인다(2026-11-27 사용자 요청)
    await evaluate(`setStatus("시험 오류", true); 0`);
    if ((await evaluate(`getComputedStyle(document.getElementById("status")).visibility`)) !== "visible") throw new Error("오류 알림이 보이지 않습니다");
    await evaluate(`setStatus("시험 작업 알림"); 0`);
    if ((await evaluate(`getComputedStyle(document.getElementById("status")).visibility`)) !== "hidden") throw new Error("작업 알림이 머리 줄에 보입니다");
    // 뒷정리: 처음 배치와 표시 방식으로 되돌린다
    await evaluate(`(() => { const o = JSON.parse(${JSON.stringify(before)}); S.layout.items = o.items; selected = null; changed(); })(); 0`);
    await setStyle(JSON.parse(before).style || "dot");
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "뒷정리 저장");
  });

  // 지시선 누르기: 번호+사진 방식에서 지시선(카드 밖, 점선 틈이나 선 옆 몇 픽셀 포함)을 누르면 카드를 누른 것과 같이 그 설비를 고르고,
  // Shift 로 더하며, 끌면 카드가 옮겨진다. 실제 마우스 입력으로 누를 자리를 확인한다.
  await check("leader_click_selects_item", async () => {
    const before = await evaluate(`JSON.stringify({ items: S.layout.items, style: S.layout.style || null })`);
    const setStyle = (v) => evaluate(`(() => { const s = document.getElementById("style"); s.value = "${v}"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await setStyle("card");
    await evaluate(`(() => { const [A, B] = [S.layout.items[0], S.layout.items[1]];
      Object.assign(A, { x: 300, y: 600, cx: 300, cy: 150 }); Object.assign(B, { x: 700, y: 600, cx: 700, cy: 150 });
      delete A.bends; delete B.bends; selected = null; changed(); })(); 0`);
    const scr = (x, y) => evaluate(`(() => { const q = svg.createSVGPoint(); q.x = ${x}; q.y = ${y}; const r = q.matrixTransform(svg.getScreenCTM()); return [r.x, r.y]; })()`);
    const press = async ([x, y], modifiers = 0) => { await mouse("mouseMoved", x, y, { button: "none", buttons: 0 }); await mouse("mousePressed", x, y, { modifiers });
      await mouse("mouseReleased", x, y, { buttons: 0, modifiers }); };
    const off = await evaluate("2 / svg.getScreenCTM().a");                 // 선 옆 화면 2픽셀(도면 좌표)
    await press(await scr(300 + off, 420));
    if (JSON.stringify(await evaluate("selItems()")) !== "[0]") throw new Error("지시선을 눌러 고르지 못했습니다: " + JSON.stringify(await evaluate("selItems()")));
    await press(await scr(700, 430), SHIFT);
    if (JSON.stringify(await evaluate("selItems()")) !== "[0,1]") throw new Error("Shift 로 지시선을 눌러 더하지 못했습니다");
    await key("Escape", "Escape", 27);
    const from = await scr(300, 420);
    await dragMouse(from, [from[0] + 40, from[1]]);
    const A = await item(0);
    if (!(A.cx > 300 && A.x === 300 && A.y === 600)) throw new Error("지시선을 끌어 카드를 옮기지 못했습니다: " + JSON.stringify(A));
    // 뒷정리: 처음 배치와 표시 방식으로 되돌린다
    await evaluate(`(() => { const o = JSON.parse(${JSON.stringify(before)}); S.layout.items = o.items; selected = null; changed(); })(); 0`);
    await setStyle(JSON.parse(before).style || "dot");
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "뒷정리 저장");
  });

  // 창 옮기기(2026-11-23 사용자 요청): 모든 창의 머리글을 실제 마우스로 끌면 창이 같은 거리만큼 움직이고, 머리글은 화면 밖으로
  // 나가지 않으며, 닫았다 다시 열면 가운데에 뜬다. 머리글이 아닌 곳을 끌면 움직이지 않는다.
  await check("dialog_drag_by_header", async () => {
    if (!(await evaluate(`[...document.querySelectorAll("dialog")].every((d) => d.querySelector(":scope > h2.dlgHead"))`)))
      throw new Error("머리글을 끌 수 없는 창이 있습니다");
    const rect = () => evaluate(`(() => { const r = document.getElementById("colorDlg").getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; })()`);
    await evaluate(`document.getElementById("colorBtn").click(); 0`);
    await until(`document.getElementById("colorDlg").open`, "설비 색상 창");
    const r0 = await rect();
    const h = await evaluate(`(() => { const r = document.querySelector("#colorDlg > h2").getBoundingClientRect(); return [r.left + 40, r.top + r.height / 2]; })()`);
    await dragMouse(h, [h[0] + 120, h[1] + 80]);
    const r1 = await rect();
    if (Math.abs(r1[0] - r0[0] - 120) > 1 || Math.abs(r1[1] - r0[1] - 80) > 1) throw new Error("창이 끈 만큼 움직이지 않았습니다: " + JSON.stringify([r0, r1]));
    const h1 = [h[0] + 120, h[1] + 80];
    await dragMouse(h1, [h1[0], -500]);
    if ((await rect())[1] !== 0) throw new Error("머리글이 화면 위로 나갔습니다: " + JSON.stringify(await rect()));
    const body = await evaluate(`(() => { const r = document.getElementById("colorDlg").getBoundingClientRect(); return [r.left + r.width / 2, r.bottom - 20]; })()`);
    const before = await rect();
    await dragMouse(body, [body[0] + 100, body[1] - 100]);
    if (JSON.stringify(await rect()) !== JSON.stringify(before)) throw new Error("머리글이 아닌 곳을 끌었는데 움직였습니다");
    await evaluate(`document.getElementById("colorClose").click(); 0`);
    await evaluate(`document.getElementById("colorBtn").click(); 0`);
    await until(`document.getElementById("colorDlg").open`, "설비 색상 창 다시 열기");
    if (JSON.stringify(await rect()) !== JSON.stringify(r0)) throw new Error("다시 열었을 때 가운데가 아닙니다: " + JSON.stringify([r0, await rect()]));
    await evaluate(`document.getElementById("colorClose").click(); 0`);
  });

  // 도면 가운데 두기(2026-11-23 사용자 요청): 작업판보다 작으면 가로·세로 가운데에 있고, 확대해 커지면 위·왼쪽이 잘리지 않고
  // 스크롤로 끝까지 볼 수 있다(전에는 세로가 늘 위에 붙어 있었다).
  await check("stage_centered", async () => {
    const zoom0 = await evaluate("zoom");
    const geo = () => evaluate(`(() => { const s = stage.getBoundingClientRect(), v = svg.getBoundingClientRect();
      return { dx: (v.left + v.width / 2) - (s.left + stage.clientWidth / 2), dy: (v.top + v.height / 2) - (s.top + stage.clientHeight / 2),
        left: v.left - s.left + stage.scrollLeft, top: v.top - s.top + stage.scrollTop, sw: stage.scrollWidth, sh: stage.scrollHeight,
        vw: v.width, vh: v.height }; })()`);
    for (const z of [0.5, 1]) {
      await evaluate(`setZoom(${z}); 0`);
      const g = await geo();
      if (Math.abs(g.dx) > 2 || Math.abs(g.dy) > 2) throw new Error(`배율 ${z}: 가운데가 아닙니다 ` + JSON.stringify(g));
    }
    await evaluate("setZoom(3); stage.scrollLeft = 0; stage.scrollTop = 0; 0");
    const big = await geo();
    // 확대해 커지면 둘레에 여백(작업판의 1/4)이 있어 그림 끝도 화면 안쪽으로 끌어 올 수 있다(2026-12-01 사용자 요청: 그림 끝까지만 이동되었다)
    const pad = await evaluate("[parseFloat(getComputedStyle(stage).paddingLeft), parseFloat(getComputedStyle(stage).paddingTop)]");
    if (pad[0] < 20 || pad[1] < 20) throw new Error("확대했을 때 둘레 여백이 없습니다: " + JSON.stringify(pad));
    if (Math.abs(big.left - pad[0]) > 1 || Math.abs(big.top - pad[1]) > 1) throw new Error("확대했을 때 위·왼쪽 여백: " + JSON.stringify([big, pad]));
    if (big.sw < big.vw + 2 * pad[0] - 2 || big.sh < big.vh + 2 * pad[1] - 2) throw new Error("확대했을 때 끝 여백까지 스크롤되지 않습니다: " + JSON.stringify([big, pad]));
    await evaluate(`setZoom(${zoom0}); 0`);
  });

  // 지시선 모양: 번호+사진 방식에서만 "지시선 점선/직선" 고르기가 보이고, 직선을 고르면 화면의 지시선이 끊김 없는 선이 되며
  // 저장되고 실행 취소로 되돌아간다.
  await check("leader_shape_select", async () => {
    const before = await evaluate(`JSON.stringify({ items: S.layout.items, style: S.layout.style || null, leader: S.layout.leader || null })`);
    const pick = (id, v) => evaluate(`(() => { const s = document.getElementById("${id}"); s.value = "${v}"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await pick("style", "dot");
    if (!(await evaluate(`document.getElementById("leader").hidden`))) throw new Error("번호 표시 방식에서 지시선 모양이 보입니다");
    await pick("style", "card");
    if (await evaluate(`document.getElementById("leader").hidden`)) throw new Error("번호+사진 방식에서 지시선 모양이 보이지 않습니다");
    const dash = () => evaluate(`(() => { const n = itemNodes.find((n) => n && n.line); return n ? n.line.getAttribute("stroke-dasharray") : null; })()`);
    if ((await dash()) === "none" || (await dash()) == null) throw new Error("기본 지시선이 점선이 아닙니다: " + await dash());
    await pick("leader", "solid");
    if ((await dash()) !== "none") throw new Error("직선을 골랐는데 점선입니다");
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "지시선 모양 저장");
    if ((await serverLayout()).leader !== "solid") throw new Error("지시선 모양이 저장되지 않았습니다");
    await evaluate("undo(); 0");
    if ((await dash()) === "none" || (await evaluate(`document.getElementById("leader").value`)) !== "dash") throw new Error("실행 취소로 점선이 되지 않았습니다");
    // 뒷정리
    await evaluate(`(() => { const o = JSON.parse(${JSON.stringify(before)}); S.layout.items = o.items; S.layout.leader = o.leader || undefined; selected = null; changed(); })(); 0`);
    await pick("style", JSON.parse(before).style || "dot");
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "뒷정리 저장");
  });

  // 맞춰 붙이기: 카드를 다른 카드 가까이(화면 6픽셀 어긋남) 끌어 0.5초 누르고 있으면 가운데가 정확히 맞고 안내선이 보인다.
  // 곧바로 놓으면 맞추지 않는다. 선 토막도 다른 지시선의 줄에 맞는다.
  await check("dwell_snap_align", async () => {
    const before = await evaluate(`JSON.stringify({ items: S.layout.items, style: S.layout.style || null })`);
    const setStyle = (v) => evaluate(`(() => { const s = document.getElementById("style"); s.value = "${v}"; s.dispatchEvent(new Event("change", { bubbles: true })); return 0; })()`);
    await setStyle("card");
    // 다른 설비가 기준이 되지 않도록 두 설비만 남긴다(끝에 되돌린다)
    const reset = () => evaluate(`(() => { S.layout.items = JSON.parse(${JSON.stringify(before)}).items.slice(0, 2); const [A, B] = S.layout.items;
      Object.assign(A, { x: 300, y: 650, cx: 300, cy: 150 }); Object.assign(B, { x: 760, y: 650, cx: 560, cy: 420 });
      delete A.bends; delete B.bends; selected = null; changed(); })(); 0`);
    await reset();
    const scr = (x, y) => evaluate(`(() => { const q = svg.createSVGPoint(); q.x = ${x}; q.y = ${y}; const r = q.matrixTransform(svg.getScreenCTM()); return [r.x, r.y]; })()`);
    const px = await evaluate("1 / svg.getScreenCTM().a");                  // 화면 1픽셀(도면 좌표)
    const hold = async (from, to, ms) => {
      await mouse("mouseMoved", from[0], from[1], { button: "none", buttons: 0 });
      await mouse("mousePressed", from[0], from[1]);
      for (let i = 1; i <= 8; i++) { await mouse("mouseMoved", from[0] + (to[0] - from[0]) * i / 8, from[1] + (to[1] - from[1]) * i / 8); await sleep(15); }
      await sleep(ms);
      const guides = await evaluate("guideLayer ? guideLayer.children.length : 0");
      await mouse("mouseReleased", to[0], to[1], { buttons: 0 });
      return guides;
    };
    // 카드 B 의 가운데를 A 의 세로줄(x 300)에서 6픽셀 옆으로 끈다. 곧바로 놓으면 그 자리, 0.5초 넘게 누르면 x 300 에 맞는다.
    const from = await scr(560, 420), to = await scr(300 + 6 * px, 420);
    await hold(from, to, 0);
    const quick = await item(1);
    if (Math.abs(quick.cx - (300 + 6 * px)) > px) throw new Error("곧바로 놓았는데 맞춰졌습니다: " + JSON.stringify(quick));
    await reset();
    const guides = await hold(from, to, 700);
    const B = await item(1);
    if (B.cx !== 300) throw new Error("0.5초 누르고 있어도 맞춰지지 않았습니다: " + JSON.stringify(B));
    if (guides < 1) throw new Error("맞춘 기준 안내선이 보이지 않았습니다");
    if (await evaluate("guideLayer !== null")) throw new Error("놓은 뒤에도 안내선이 남았습니다");
    // 끄는 카드의 가장자리는 다른 카드의 가운데에 맞추지 않는다(2026-11-30 사용자 요청: 카드끼리는 중심점끼리만).
    // B 의 위쪽 가장자리를 A 의 가운데 높이(y 150)에서 6픽셀 아래로 끌어 누르고 있어도 그 자리에 남는다
    await reset();
    const hc = await evaluate("cardSize() / 2"), edgeTo = await scr(700, 150 + hc + 6 * px);
    await hold(from, edgeTo, 700);
    const E = await item(1);
    if (Math.abs(E.cy - (150 + hc + 6 * px)) > px) throw new Error("가장자리가 옆 카드의 가운데에 맞춰졌습니다: " + JSON.stringify(E));
    // 선 토막: B 의 가로 토막을 A 의 위치점 높이(y 650)에서 6픽셀 위로 끌어 누르고 있으면 y 650 에 맞는다.
    await reset();
    await evaluate(`selectItems([1]); 0`);
    const seg = await evaluate(`(() => { const h = [...document.querySelectorAll("[data-seg]")].find((r) => r.getAttribute("style").includes("ns-resize"));
      const b = h.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })()`);
    const segY = await evaluate(`(() => { const p = routeOf(S.layout.items[1]); for (let k = 0; k + 1 < p.length; k++) if (p[k][1] === p[k + 1][1] && p[k][0] !== p[k + 1][0]) return p[k][1]; })()`);
    const target = await scr(0, 650 - 6 * px);
    await hold(seg, [seg[0], seg[1] + (target[1] - (await scr(0, segY))[1])], 700);
    const ys = await evaluate(`(() => { const p = routeOf(S.layout.items[1]); return p.filter((q, k) => k + 1 < p.length && q[1] === p[k + 1][1] && q[0] !== p[k + 1][0]).map((q) => q[1]); })()`);
    if (!ys.includes(650)) throw new Error("선 토막이 y 650 에 맞지 않았습니다: " + JSON.stringify(ys) + " (처음 " + segY + ")");
    // 뒷정리: 처음 배치와 표시 방식으로 되돌린다
    await evaluate(`(() => { const o = JSON.parse(${JSON.stringify(before)}); S.layout.items = o.items; selected = null; changed(); })(); 0`);
    await setStyle(JSON.parse(before).style || "dot");
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "뒷정리 저장");
  });

  // 왼쪽: 고객사 등록·전환, 사업계획서 버전 등록·수정·삭제·내려받기, 도면 추가·이름·순서·전환·삭제(수량은 모든 도면을 합친다).
  if (fixtures) await check("workspace_companies_plans_drawings", async () => {
    const click = (sel) => evaluate(`document.querySelector(${JSON.stringify(sel)}).click(); 0`);
    const setVal = (id, v) => evaluate(`document.getElementById("${id}").value = ${JSON.stringify(v)}; 0`);
    const setFile = async (sel, path) => {
      const { root } = await send("DOM.getDocument");
      const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: sel });
      await send("DOM.setFileInputFiles", { nodeId, files: [path] });
    };
    const btnIn = (rowSel, label) => evaluate(`[...document.querySelector(${JSON.stringify(rowSel)}).querySelectorAll(".acts button")].find((b) => b.textContent === "${label}").click(); 0`);
    const first = await evaluate("WS.current"), firstName = await evaluate("S.company"), firstEq = await evaluate("S.equipment.length");
    if ((await evaluate("WS.companies.length")) !== 1 || !(await evaluate(`document.querySelector('#coList li.on').textContent`)).includes(firstName)) throw new Error("고객사 목록");
    // 1) 사업계획서: 고객사 폴더의 .hwpx 가 버전으로 보이고, 새 버전을 등록·수정·내려받기·삭제할 수 있다.
    if (!(await evaluate("S.plans.map((p) => p.version).join(',')")).includes("plan_v5")) throw new Error("기존 문서가 버전으로 보이지 않습니다");
    await click("#planAdd");
    await setVal("planVer", "v6.0"); await setVal("planNote", "시험 등록");
    await setFile("#planFile", join(fixtures, "plan_v5.hwpx"));
    await click("#planOk");
    await until(`S.plans.some((p) => p.version === "v6.0" && p.status === "ready") && !document.getElementById("planDlg").open`, "사업계획서 등록");
    const pid = await evaluate(`S.plans.find((p) => p.version === "v6.0").id`);
    await btnIn(`#planList li[data-plan="${pid}"]`, "수정");
    await setVal("planVer", "v6.1");
    await click("#planOk");
    await until(`S.plans.some((p) => p.id === "${pid}" && p.version === "v6.1")`, "사업계획서 수정");
    const dl = await fetch(new URL("/plans/" + pid, url));
    const head = new Uint8Array(await dl.arrayBuffer()).slice(0, 2);
    if (!dl.ok || head[0] !== 0x50 || !(dl.headers.get("content-disposition") || "").includes("plan_v5.hwpx")) throw new Error("사업계획서 내려받기");
    await btnIn(`#planList li[data-plan="${pid}"]`, "삭제");
    await until(`!S.plans.some((p) => p.id === "${pid}")`, "사업계획서 삭제");
    // 2) 도면: "2층"을 추가하면 그 도면이 열리고, 거기 놓은 설비는 다른 도면의 배치 수에 합쳐진다.
    const d1 = await evaluate("S.drawing_id");
    // 도면이 하나면 순서 단추(▲ 앞으로·▼ 뒤로)가 없다(2026-12-01 사용자 지시: 쓸 수 없는 단추는 두지 않는다)
    if (await evaluate("[...document.querySelectorAll('#drList li .acts button')].some((b) => /앞으로|뒤로/.test(b.textContent))")) throw new Error("도면이 하나인데 순서 단추가 있습니다");
    await click("#drAdd");
    // 이름 기본값은 "도면n"이다(2026-12-02 사용자 요청. 11-27 에는 "도면 (n)")
    if ((await evaluate("document.getElementById('drName').value")) !== "도면" + ((await evaluate("S.drawings.length")) + 1)) throw new Error("도면 이름 기본값: " + await evaluate("document.getElementById('drName').value"));
    await setVal("drName", "2층");
    await setFile("#drFile", join(fixtures, "drawing2.png"));
    await click("#drOk");
    await until(`S.drawings.length === 2 && S.drawing_name === "2층" && S.layout.items.length === 0 && !!imgUrl.drawing`, "도면 추가");
    const eq = await evaluate("S.equipment[3].id");
    await evaluate(`S.layout.items.push({ eq: "${eq}", kind: "existing", x: 100, y: 100 }); changed(); 0`);
    await until("document.getElementById('status').textContent === '저장됨' && !unsaved", "2층 저장");
    await click(`#drList li[data-dr="${d1}"]`);
    await until(`S.drawing_id === "${d1}" && S.layout.items.length > 0`, "도면 1로 돌아가기");
    if ((await evaluate(`(S.placed_elsewhere["${eq}"] || {}).existing`)) !== 1) throw new Error("다른 도면의 배치 수가 합쳐지지 않았습니다");
    if (!(await evaluate(`document.querySelector('#eqList .eq[data-eq="${eq}"] .chip[data-kind="existing"]').textContent`)).startsWith("기존 1/")) throw new Error("목록의 배치 수에 다른 도면이 빠졌습니다");
    // 도면 여러 장을 한 화면에(2026-12-02 사용자 요청): 다른 도면은 미리 보기 틀로 보이고, 틀마다 왼쪽 위에 이름표가 있다. 틀을 끌면 자리를
    // 저장하고(drawings.json 의 pos), 틀을 누르면 그 도면을 편집한다(편집은 고른 도면 하나만, 사용자 결정)
    const d2 = await evaluate(`S.drawings.find((d) => d.name === "2층").id`);
    await until(`document.querySelectorAll('#svg .frBox').length === 1 && document.querySelectorAll('#svg .frLabel').length === 2
      && document.querySelector('#svg .frBox').getAttribute('data-frame') === "${d2}"`, "다른 도면 틀과 이름표");
    const view = await evaluate(`(() => { const im = document.querySelector('#svg [data-frame-g="${d2}"] image');
      return fetch(im.getAttribute('href')).then((r) => r.ok ? r.headers.get('content-type') : "실패 " + r.status); })()`);
    if (view !== "image/png") throw new Error("다른 도면 틀의 미리 보기: " + view);
    await sleep(500);                                // 미리 보기 그림이 그려진 뒤 찍는다
    await shot("_frames");
    const fb = await center(`#svg .frBox[data-frame="${d2}"]`);
    await dragMouse(fb, [fb[0] + 60, fb[1] + 30], 6);
    await until(`Array.isArray(S.drawings.find((d) => d.id === "${d2}").pos)`, "도면 틀 자리");
    const saved = await (await fetch(new URL("/api/state", url))).json();
    if (!Array.isArray(saved.drawings.find((d) => d.id === d2).pos)) throw new Error("도면 틀 자리를 저장하지 않았습니다");
    // 휠 클릭 끌기는 틀 위에서도 화면 이동이다(2026-12-02 점검: 틀이 옮겨지고, 끌지 않으면 그 도면으로 바뀌었다)
    const posBefore = await evaluate(`JSON.stringify(S.drawings.find((d) => d.id === "${d2}").pos)`);
    const fm = await center(`#svg .frBox[data-frame="${d2}"]`);
    await mouse("mousePressed", fm[0], fm[1], { button: "middle", buttons: 4 });
    for (let i = 1; i <= 6; i++) { await mouse("mouseMoved", fm[0] + 10 * i, fm[1] + 5 * i, { button: "middle", buttons: 4 }); await sleep(15); }
    await mouse("mouseReleased", fm[0] + 60, fm[1] + 30, { button: "middle", buttons: 0 });
    await mouse("mousePressed", fm[0], fm[1], { button: "middle", buttons: 4 }); await mouse("mouseReleased", fm[0], fm[1], { button: "middle", buttons: 0 });
    await sleep(600);
    const afterMid = await evaluate(`[JSON.stringify(S.drawings.find((d) => d.id === "${d2}").pos), S.drawing_id]`);
    if (afterMid[0] !== posBefore || afterMid[1] !== d1) throw new Error("휠 클릭 끌기가 틀을 옮기거나 도면을 바꿨습니다: " + JSON.stringify([posBefore, afterMid]));
    const fb2 = await center(`#svg .frBox[data-frame="${d2}"]`);
    await mouse("mousePressed", fb2[0], fb2[1]); await mouse("mouseReleased", fb2[0], fb2[1], { buttons: 0 });
    await until(`S.drawing_id === "${d2}" && document.querySelector('#svg .frBox').getAttribute('data-frame') === "${d1}"`, "틀을 눌러 그 도면 편집");
    // 이름 바꾸기, 순서 바꾸기, 지우기
    await click(`#drList li[data-dr="${d2}"]`);
    await until(`S.drawing_id === "${d2}"`, "2층 열기");
    const order = await evaluate(`[...document.querySelectorAll('#drList li[data-dr="${d2}"] .acts button')].map((b) => b.textContent).filter((t) => /앞으로|뒤로/.test(t)).join()`);
    if (order !== "▲ 앞으로") throw new Error("마지막 도면의 순서 단추: " + order);
    await btnIn(`#drList li[data-dr="${d2}"]`, "이름 수정");
    await setVal("drName", "2층 사무실");
    await click("#drOk");
    await until(`S.drawing_name === "2층 사무실"`, "도면 이름");
    await btnIn(`#drList li[data-dr="${d2}"]`, "▲ 앞으로");
    await until(`S.drawings[0].id === "${d2}"`, "도면 순서");
    await btnIn(`#drList li[data-dr="${d2}"]`, "▼ 뒤로");
    await until(`S.drawings[1].id === "${d2}"`, "도면 순서 되돌리기");
    await shot("_workspace");
    await btnIn(`#drList li[data-dr="${d2}"]`, "삭제");
    await until(`S.drawings.length === 1 && S.drawing_id === "${d1}" && !S.placed_elsewhere["${eq}"]`, "도면 삭제");
    // 3) 고객사 등록: 새 고객사가 열리고 설비·도면이 없다. 정보를 고치고, 원래 고객사로 돌아온다.
    await click("#coAdd"); await click("#addCo");                                   // 등록 → 고객사 등록(2026-11-30)
    if (await evaluate("!!document.getElementById('coProc')")) throw new Error("등록 창에 공정 칸이 남아 있습니다");   // 고객사명·사업명만(2026-11-26)
    await setVal("coName", "시험 고객사"); await setVal("coBiz", "시험 사업");
    await click("#coOk");
    await until(`WS.companies.length === 2 && S && S.company === "시험 고객사"`, "고객사 등록");
    if ((await evaluate("S.equipment.length")) !== 0 || (await evaluate("S.drawings.length")) !== 0 || JSON.stringify(await evaluate("S.processes")) !== '[]') throw new Error("새 고객사의 상태");
    // 공정은 HW 구성도 '수정' 창의 "공정 목록"으로 여는 "공정" 창에서 넣는다(2026-12-01 작업판의 "공정" 단추를 창으로 옮김)
    if (await evaluate("!!document.getElementById('procBtn')")) throw new Error("작업판에 '공정' 단추가 남아 있습니다");
    await evaluate("openCollection(); 0");
    await until("document.getElementById('colDlg').open && !document.getElementById('colProcEdit').hidden", "수정 창의 공정 목록 단추");
    await click("#colProcEdit");
    await until("document.getElementById('procDlg').open && document.querySelectorAll('#procList input').length === 1", "공정 창");
    await evaluate("document.querySelector('#procList input').value = '입고'; 0");
    await click("#procAdd");
    await evaluate("document.querySelectorAll('#procList input')[1].value = '포장'; 0");
    await click("#procSave");
    await until(`JSON.stringify(S.processes) === '["입고","포장"]' && !document.getElementById('procDlg').open`, "공정 저장");
    await click("#colClose");
    await until("!document.getElementById('colDlg').open", "수정 창 닫기");
    // 사업계획서가 없는 고객사의 반영 창: 안내가 남아 있고 실행 단추는 꺼져 있다(창을 연 직후의 상태 조회가 안내를 지웠다, 2026-11-25)
    await click("#syncBtn");
    await until("document.getElementById('syncDlg').open", "반영 창");
    await evaluate("pollSync().then(() => 0)");
    if (!(await evaluate("document.getElementById('syncMsg').textContent")).includes("등록한 사업계획서가 없습니다") || !(await evaluate("document.getElementById('syncRun').disabled")))
      throw new Error("사업계획서가 없는 반영 창의 안내: " + await evaluate("document.getElementById('syncMsg').textContent"));
    await click("#syncClose");
    await btnIn("#coList li.on", "정보 수정");
    await setVal("coBiz", "시험 사업(수정)");
    await click("#coOk");
    await until(`WS.companies.some((c) => c.business === "시험 사업(수정)")`, "고객사 정보 수정");
    // 고객사 삭제: 지울 고객사를 등록해 지우면 목록에서 빠지고 남은 첫 고객사가 열린다(폴더는 작업 폴더의 trash 로 옮긴다)
    await click("#coAdd"); await click("#addCo");
    await setVal("coName", "지울 고객사");
    await click("#coOk");
    await until(`WS.companies.length === 3 && S && S.company === "지울 고객사"`, "지울 고객사 등록");
    // 다른 고객사에서 복사(2026-12-03 사용자 결정, docs/company_copy.md): 빈 고객사에 원래 고객사의 설비·도면을 가져온다. 빈 고객사라 묻지 않는다
    await btnIn("#coList li.on", "다른 고객사에서 복사");
    await until("document.getElementById('cpDlg').open && document.getElementById('cpOk').disabled", "복사 창");
    // 원본 고객사는 선택 상자 대신 팝업에서 고른다(2026-12-03 사용자 요청). 그룹이 있으면 왼쪽 목록처럼 그룹별로 접혀 있고 머리를 누르면 편다.
    // 지금 고객사는 목록에 없다
    await click("#cpFromBtn");
    await until("!!document.querySelector('.hwPop.coPick .coTree')", "원본 고객사 팝업");
    const pk = await evaluate(`(() => { const t = document.querySelector('.hwPop.coPick .coTree'), groups = (WS.groups || []).length;
      return [groups, t.querySelectorAll('.grp').length, t.querySelectorAll('.grp:not(.shut)').length, !!t.querySelector('.co[data-co="' + view.company + '"]')]; })()`);
    if ((pk[0] && (!pk[1] || pk[2])) || (!pk[0] && pk[1]) || pk[3]) throw new Error("원본 고객사 팝업(그룹 수, 머리 수, 펼친 머리, 지금 고객사 보임): " + JSON.stringify(pk));
    await evaluate(`(() => { const g = (WS.groups || []).find((x) => x.companies.includes(${JSON.stringify(first)})), name = g ? g.name : "그룹 없음";
      const h = [...document.querySelectorAll('.hwPop.coPick .grp')].find((b) => b.querySelector("b").textContent === name);
      if (h && h.classList.contains("shut")) h.click(); return 0; })()`);
    await until(`!!document.querySelector('.hwPop.coPick .co[data-co=${JSON.stringify(first)}]')`, "그룹을 펴면 고객사");
    await evaluate(`document.querySelector('.hwPop.coPick .co[data-co=${JSON.stringify(first)}]').click(); 0`);
    await until(`document.getElementById("cpFrom").value === ${JSON.stringify(first)} && !document.querySelector(".hwPop")
      && document.getElementById("cpFromBtn").textContent.startsWith(WS.companies.find((c) => c.id === ${JSON.stringify(first)}).name)`, "팝업에서 원본 고르기");
    await until("document.querySelectorAll('#cpPlan li').length >= 3 && !document.getElementById('cpOk').disabled", "복사 미리 보기");
    await evaluate("window.__asked = ''; 0");
    await click("#cpOk");
    await until(`!document.getElementById('cpDlg').open && S.company === "지울 고객사" && S.equipment.length === ${firstEq} && S.layout.items.length > 0`, "다른 고객사에서 복사");
    if (await evaluate("window.__asked")) throw new Error("빈 고객사인데 물었습니다: " + await evaluate("window.__asked"));
    await btnIn("#coList li.on", "삭제");
    await until(`document.getElementById('status').textContent.startsWith("고객사를 삭제했습니다(trash")`, "고객사 삭제 안내");   // load 가 끝난 뒤
    if (!(await evaluate(`WS.companies.length === 2 && !WS.companies.some((c) => c.name === "지울 고객사") && WS.current === WS.companies[0].id && S.company !== "지울 고객사"`)))
      throw new Error("고객사 삭제: 목록 또는 연 고객사");
    await click(`#coList li[data-co="${first}"]`);
    await until(`WS.current === "${first}" && S.company === ${JSON.stringify(firstName)} && S.layout.items.length > 0 && !!imgUrl.drawing`, "원래 고객사로 돌아오기");
  });

  // 견적서 창(화면만으로 작업하기 1단계, docs/web_only.md): 위에서 화면으로 등록한 새 고객사에 견적서를 올리고, 바뀔 내용을 본 뒤
  // 기준정보를 다시 만들면 설비가 생긴다. 같은 이름을 다시 올리면 바꿔 쓸지 묻는다(확인 창은 '확인'으로 답한다).
  if (fixtures) await check("quote_upload_rebuild", async () => {
    const click = (sel) => evaluate(`document.querySelector(${JSON.stringify(sel)}).click(); 0`);
    const setFile = async (sel, path) => {
      const { root } = await send("DOM.getDocument");
      const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: sel });
      await send("DOM.setFileInputFiles", { nodeId, files: [path] });
      await evaluate(`document.querySelector(${JSON.stringify(sel)}).dispatchEvent(new Event("change")); 0`);
    };
    const first = await evaluate("WS.current");
    const other = await evaluate(`WS.companies.find((c) => c.name === "시험 고객사").id`);
    await click(`#coList li[data-co="${other}"]`);
    await until(`WS.current === ${JSON.stringify(other)} && S.equipment.length === 0`, "새 고객사 열기");
    // 트리(2026-11-26 사용자 요청): 지금 고객사 줄 바로 아래에 그 고객사의 사업계획서·도면·HW 구성도, 다른 고객사 아래에는 없다
    const tree = await evaluate(`(() => { const on = document.querySelector('#coList > li.on'), kids = on && on.nextElementSibling;
      return { on: on && on.dataset.co, kids: !!kids && kids.classList.contains('coKids') && ['planList', 'drList', 'hwList'].every((id) => kids.contains(document.getElementById(id))),
        n: document.querySelectorAll('#coList > li.coKids').length }; })()`);
    if (tree.on !== other || !tree.kids || tree.n !== 1) throw new Error("고객사 트리: " + JSON.stringify(tree));
    // 지금 고객사 줄을 누르면 아래 단계를 접고, 다시 누르면 편다(다른 고객사를 열지 않아도 된다)
    // 바꾼 고객사는 펼친 채로 열린다
    if (await evaluate(`document.querySelector('#coList > li.coKids').hidden`)) throw new Error("바꾼 고객사가 접혀 있습니다");
    await click(`#coList li[data-co="${other}"]`);
    if (!(await evaluate(`document.querySelector('#coList > li.coKids').hidden && WS.current === ${JSON.stringify(other)}`))) throw new Error("지금 고객사 접기");
    await click(`#coList li[data-co="${other}"]`);
    if (await evaluate(`document.querySelector('#coList > li.coKids').hidden`)) throw new Error("지금 고객사 펴기");
    await click("#qtBtn");
    await until("document.getElementById('quoteDlg').open && !!document.querySelector('#qtList li')", "견적서 창");
    if (!(await evaluate("document.getElementById('qtList').textContent")).includes("등록한 견적서가 없습니다")) throw new Error("빈 목록 안내");
    await setFile("#qtFile", join(fixtures, "quote_test.xlsx"));
    await until("document.getElementById('qtList').textContent.includes('quote_test.xlsx')", "견적서 올리기");
    const row = await evaluate("document.getElementById('qtList').textContent");
    if (!row.includes("시트 HW본견적") || !row.includes("품목 2개")) throw new Error("견적서 목록: " + row);   // 머리글 없는 표지 시트는 건너뛴다
    await click("#qtCheck");
    await until("!document.getElementById('qtPreview').hidden", "바뀔 내용", 20000);
    const preview = await evaluate("document.getElementById('qtPreview').textContent");
    if (!preview.includes("추가: 산업용 PDA (단가 500,000원, 견적 수량 1)") || !preview.includes("추가: 데이터 수집장치"))
      throw new Error("바뀔 내용: " + preview);
    if (await evaluate("S.equipment.length") !== 0) throw new Error("미리 보기에서 기준정보가 바뀌었습니다");
    await shot("_quote");
    await click("#qtApply");
    await until("S.equipment.length === 2", "기준정보 다시 만들기", 20000);
    const eq = await evaluate("S.equipment.map((e) => [e.name, e.model, e.unit_price, e.manual].join('|')).sort().join(',')");
    if (eq !== "데이터 수집장치|Q-1|1000|false,산업용 PDA||500000|false") throw new Error("다시 만든 기준정보: " + eq);
    if (!(await evaluate("document.getElementById('qtMsg').textContent")).includes("기준정보를 다시 만들었습니다")) throw new Error("완료 안내");
    // 같은 이름을 다시 올리면 바꿔 쓸지 묻고(확인), 목록은 한 줄 그대로다. 바뀐 것이 없으면 적용할 수 없다.
    await setFile("#qtFile", join(fixtures, "quote_test.xlsx"));
    await until("document.getElementById('qtMsg').textContent.startsWith('업로드했습니다')", "같은 이름 바꿔 쓰기");
    if (await evaluate("document.querySelectorAll('#qtList li').length") !== 1) throw new Error("바꿔 쓴 뒤 목록");
    await click("#qtCheck");
    await until("!document.getElementById('qtPreview').hidden", "다시 본 바뀔 내용", 20000);
    if (!(await evaluate("document.getElementById('qtApply').disabled && document.getElementById('qtPreview').textContent.includes('바뀌는 것이 없습니다')")))
      throw new Error("바뀐 것이 없을 때");
    await click("#qtClose");
    // 다른 고객사 줄을 누르면 묻지 않고 바로 연다(2026-12-07 사용자 요청: 묻는 창을 없앰. 2026-12-02 부터 물은 뒤 열었다)
    const asked = await evaluate(`(async () => { window.__asked = "";
      document.querySelector('#coList li[data-co="${first}"]').click(); await new Promise((r) => setTimeout(r, 300)); return window.__asked; })()`);
    if (asked) throw new Error("고객사를 열 때 물었습니다: " + asked);
    await until(`WS.current === "${first}" && view.company === "${first}"`, "누르면 바로 열기");
    await evaluate(`switchCompany("${other}"); 0`);
    await until(`WS.current === "${other}" && view.company === "${other}" && S.company === "시험 고객사"`, "원래 고객사로 돌아가기");
    // 찾기 칸의 Enter: 맞는 고객사가 하나면 묻지 않고 연다
    const firstName = await evaluate(`WS.companies.find((c) => c.id === "${first}").name`);
    await evaluate(`(() => { const f = document.getElementById('coFind'); f.value = ${JSON.stringify(firstName)}; f.dispatchEvent(new Event('input'));
      f.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); return 0; })()`);
    await until(`WS.current === "${first}" && view.company === "${first}" && !!imgUrl.drawing && !document.getElementById('coFind').value`,
      "찾아서 원래 고객사 열기");
    return eq;
  });

  // 사업계획서 값 가져오기(docs/doc_import.md 7장): 기준정보를 바꾸므로 맨 끝에 둔다. 시험 문서(원본 v5)에는 반영 표시가 없어
  // 비교 기준 없음으로 열리고, 아무것도 미리 고르지 않는다. 하나를 골라 가져오면 반영 창이 안내하고 알림을 다시 읽는다.
  await check("plan_import_dialog", async () => {
    const click = (sel) => evaluate(`document.querySelector(${JSON.stringify(sel)}).click(); 0`);
    await evaluate("document.getElementById('syncBtn').click(); 0");
    await until("document.getElementById('syncDlg').open", "사업계획서 반영 창");
    if (!(await evaluate("readyPlans().length"))) { await evaluate("document.getElementById('syncClose').click(); 0"); return "문서 없음: 건너뜀"; }
    await until("!document.getElementById('syncImport').hidden", "가져오기 알림");
    const note = await evaluate("document.getElementById('syncImportText').textContent");
    if (!note.includes("비교 기준이 없는 문서")) throw new Error("알림: " + note);
    await click("#syncImportBtn");
    await until("document.getElementById('impDlg').open && document.querySelectorAll('#impList li input').length > 0", "가져오기 창", 30000);
    const base = await evaluate("document.getElementById('impBase').textContent");
    if (!base.includes("비교 기준이 없어")) throw new Error("비교 기준 안내: " + base);
    if (await evaluate("document.querySelectorAll('#impList input:checked').length")) throw new Error("비교 기준이 없는데 미리 골랐습니다");
    await shot("_import");
    await click("#impAll");
    const all = await evaluate("[...document.querySelectorAll('#impList input')].every((c) => c.checked || c.disabled)");
    if (!all) throw new Error("모두 고르기");
    for (const c of await evaluate("[...document.querySelectorAll('#impList input')].map((c, i) => i)")) {
      await evaluate(`document.querySelectorAll('#impList input')[${c}].checked = false; 0`);
    }
    // 수량(0이 아닌 값) 후보를 먼저, 없으면 명칭 후보를 고른다(시험 고정본은 문서와 수량이 같고 표의 띄어쓰기만 다를 수 있다)
    const pick = await evaluate(`(() => { const ok = (x) => !x.blocked && x.eq;
      const it = impItems.find((x) => ok(x) && x.title.endsWith("수량") && x.doc !== "0") || impItems.find((x) => ok(x) && x.title === "명칭");
      if (!it) return null; document.querySelector('#impList input[value="' + it.key + '"]').checked = true; return it; })()`);
    if (!pick) throw new Error("수량·명칭 후보가 없습니다: " + JSON.stringify(await evaluate("impItems.map((x) => x.title)")));
    await click("#impOk");
    await until("!document.getElementById('impDlg').open || document.getElementById('impMsg').textContent !== ''", "가져오기", 30000);
    const err = await evaluate("document.getElementById('impMsg').textContent");
    if (err) throw new Error(err);
    await until("document.getElementById('syncMsg').textContent.includes('1건을 가져왔습니다')", "가져온 뒤 안내", 30000);
    const [proc, kind] = pick.title.split(" ");        // "침지 신규 수량"
    const got = await evaluate(`(() => { const e = S.equipment.find((x) => x.id === ${JSON.stringify(pick.eq)});
      if (!e) return null;
      return ${JSON.stringify(pick.title)} === "명칭" ? e.name : e.by_process[${JSON.stringify(kind === "신규" ? "new" : "existing")}][${JSON.stringify(proc)}]; })()`);
    if (String(got) !== pick.doc) throw new Error("가져온 값이 화면에 없습니다: " + got + " / " + pick.doc);
    await evaluate("document.getElementById('syncClose').click(); 0");
    return pick.label + " " + pick.title + " " + pick.master + " → " + pick.doc;
  });

  // 프로그램 끝내기(docs/local_exe.md 5.3절): 실행 중인 작업이 있으면 머리 줄에 이유를 보이고, 끝내면 화면 전체를 안내로 덮는다.
  // 시험 서버를 멈추지 않게 /api/shutdown 요청은 가로채 답한다(서버 쪽 거부·멈춤은 test_local_exe 가 본다)
  await check("program_exit", async () => {
    await evaluate(`(() => { window.__fetch = window.fetch; window.__ka = window.ask; window.__asked = "";
      window.ask = async (m) => { window.__asked = m; return true; };
      window.__reply = { ok: false, busy: ["가: 사업계획서 반영"], errors: ["실행 중인 작업이 있어 끝내지 않았습니다(가: 사업계획서 반영). 끝난 뒤 다시 누르십시오."] };
      window.fetch = (u, o) => String(u).includes("/api/shutdown") ? Promise.resolve(new Response(JSON.stringify(window.__reply))) : window.__fetch(u, o);
      return 0; })()`);
    try {
      await evaluate("document.getElementById('exitBtn').click(); 0");
      await until("document.getElementById('status').textContent.includes('끝내지 않았습니다')", "거부 이유 표시");
      if (!(await evaluate("document.getElementById('ended').hidden"))) throw new Error("거부했는데 끝냄 안내가 보입니다");
      await evaluate("window.__reply = { ok: true }; document.getElementById('exitBtn').click(); 0");
      await until("!document.getElementById('ended').hidden && programEnded", "끝냄 안내");
      const r = await evaluate(`[window.__asked, getComputedStyle(document.getElementById('ended')).position,
        document.elementFromPoint(innerWidth / 2, innerHeight / 2).id]`);
      if (!r[0].includes("끝내시겠습니까")) throw new Error("확인 문구: " + r[0]);
      if (r[1] !== "fixed" || r[2] !== "ended") throw new Error("안내가 화면을 덮지 않습니다: " + JSON.stringify(r));
      await shot("_program_exit");
      return r[0];
    } finally {      // 뒤 점검이 화면을 쓰므로 되돌린다
      await evaluate(`window.fetch = window.__fetch; window.ask = window.__ka; programEnded = false;
        document.getElementById('ended').hidden = true; setStatus(""); 0`);
    }
  });

  // Claude 로그인(2026-12-01, docs/local_exe.md 부록 A): Claude 기능을 누르면 로그인 상태를 묻고, 없거나 곧 끝나면 로그인 창을 띄운다.
  // 실제 claude 를 부르지 않게 /api/claude 와 /api/claude/login 은 가로채 답한다(서버 쪽은 test_review.TestClaudeLogin 이 본다)
  await check("claude_login", async () => {
    await evaluate(`(() => { window.__fetch = window.fetch; window.__logins = 0;
      const base = { ok: true, backend: "cli", installed: true, method: "claude.ai", warn_days: 7, install_cmd: "irm https://claude.ai/install.ps1 | iex" };
      window.__st = (o) => { window.__status = { ...base, ...o }; };
      window.__st({ logged_in: true, ends: "2027-01-01T00:00:00Z", days_left: 30 });
      window.fetch = (u, o) => { u = String(u);
        if (u.includes("/api/claude/login")) { window.__logins++; return Promise.resolve(new Response(JSON.stringify({ ok: true, running: false }))); }
        if (u.includes("/api/claude")) return Promise.resolve(new Response(JSON.stringify(window.__status)));
        return window.__fetch(u, o); };
      return 0; })()`);
    const dlg = "document.getElementById('claudeDlg')";
    try {
      // 로그인되어 있고 넉넉하면 창 없이 실행한다
      if (!(await evaluate("claudeReady()")) || await evaluate(dlg + ".open")) throw new Error("로그인되어 있는데 막았습니다");
      // 로그인이 없으면 창을 띄우고, 닫으면 실행하지 않는다
      await evaluate(`window.__st({ logged_in: false, ends: null, days_left: null }); window.__go = "대기"; claudeReady().then((g) => { window.__go = g; }); 0`);
      await until(dlg + ".open", "로그인 창");
      let r = await evaluate(`[document.getElementById('clText').textContent, document.getElementById('clRun').hidden, document.getElementById('clInstall').hidden]`);
      if (!r[0].includes("로그인되어 있지 않습니다") || !r[1] || !r[2]) throw new Error("로그인 없음 표시: " + JSON.stringify(r));
      await evaluate("document.getElementById('clClose').click(); 0");
      await until("window.__go === false", "닫으면 실행하지 않음");
      // 설치되어 있지 않으면 설치 명령을 보인다
      await evaluate(`window.__st({ installed: false, logged_in: false, ends: null, days_left: null }); claudeReady(); 0`);
      await until(dlg + ".open && !document.getElementById('clInstall').hidden", "설치 안내");
      r = await evaluate("document.getElementById('clCmd').textContent");
      if (!r.includes("install.ps1")) throw new Error("설치 명령: " + r);
      await shot("_claude_install");
      await evaluate("document.getElementById('clClose').click(); 0");
      // 곧 끝나면 남은 날을 보이고, 다시 로그인을 마치면 창이 닫히고 이어서 실행한다
      await evaluate(`window.__st({ logged_in: true, ends: "2026-12-04T03:00:00Z", days_left: 3.2 }); window.__go = "대기"; claudeReady().then((g) => { window.__go = g; }); 0`);
      await until(dlg + ".open", "곧 끝남 창");
      r = await evaluate(`[document.getElementById('clText').textContent, document.getElementById('clRun').hidden]`);
      if (!r[0].includes("3일 남음") || r[1]) throw new Error("곧 끝남 표시: " + JSON.stringify(r));
      await shot("_claude_login");
      await evaluate("document.getElementById('clLogin').click(); 0");
      await until("window.__logins === 1 && document.getElementById('clMsg').textContent.includes('로그인을 마치십시오')", "로그인 창 띄움");
      await evaluate(`window.__st({ logged_in: true, ends: "2027-01-01T00:00:00Z", days_left: 30 }); 0`);
      await until("window.__go === true && !" + dlg + ".open", "로그인 뒤 이어서 실행", 8000);
      return r[0];
    } finally {      // 뒤 점검이 화면을 쓰므로 되돌린다
      await evaluate(`window.fetch = window.__fetch; if (${dlg}.open) clClosed(false); 0`);
    }
  });

  // 창의 Esc·닫기 확인(2026-12-02 전사 점검 3단계). 표준연계 창은 저장한 적 없는(자동 구성) 고객사에서도 고친 내용이 있으면 닫기 전에 묻고,
  // 팝업에서 누른 Esc 는 팝업만 닫는다. 팝업이 닫혀 초점이 창 밖으로 나간 뒤 연달아 누른 Esc 도 묻는다(전에는 브라우저가 둘째 Esc 의
  // 창 닫기를 막지 못해 그냥 닫혔다). '수정' 창도 같다. 실제 Esc 와 마우스 누름(사용자 활성화)으로 시험한다
  await check("dialog_escape_close_confirm", async () => {
    const esc = async () => { await key("Escape", "Escape", 27); await sleep(150); };
    const press = async (sel) => { const p = await center(sel); await mouse("mousePressed", p[0], p[1]); await mouse("mouseReleased", p[0], p[1], { buttons: 0 }); await sleep(100); };
    const state = (id) => evaluate(`[document.getElementById('${id}').open, window.__asks.length, !!hwPopEl]`);
    const expect = async (id, want, what) => { const r = await state(id); if (JSON.stringify(r) !== JSON.stringify(want)) throw new Error(what + ": " + JSON.stringify(r)); };
    const popup = () => evaluate("hwPop(document.querySelector('dialog[open] h2').getBoundingClientRect(), (box) => { box.innerHTML = '<input>'; }); 0");
    await evaluate("window.__ka = window.ask; window.__asks = []; window.__answer = false; window.ask = async (m) => { window.__asks.push(m); return window.__answer; }; 0");
    const out = [];
    try {
      await evaluate("openStd(); 0");
      await until("document.getElementById('stdDlg').open && !!stdDraft", "표준연계 창");
      out.push(await evaluate("S.collection.std ? '저장한 표준연계' : '자동 구성'"));
      await evaluate("stdDraft.chain.unshift({ name: '시험 시스템', style: 'pic' }); drawStd(); 0");
      await evaluate("document.getElementById('stdClose').click(); 0");
      await expect("stdDlg", [true, 1, false], "표준연계 '닫기'(열림, 물은 수, 팝업)");
      await press("#stdDlg h2");
      await popup();
      await until("!!hwPopEl && document.activeElement === hwPopEl.querySelector('input')", "표준연계 창의 팝업");
      await esc();
      await expect("stdDlg", [true, 1, false], "팝업의 Esc");
      await press("#stdDlg h2");
      await esc(); await esc();
      await expect("stdDlg", [true, 3, false], "연달아 누른 Esc");
      await evaluate("window.__answer = true; 0");
      await esc();
      await until("!document.getElementById('stdDlg').open", "확인하면 닫힘");
      // '수정' 창: 왼쪽 칸을 고친 뒤 팝업 Esc, 이어서 Esc 두 번은 되돌리기를 묻고 창은 남는다
      await evaluate("window.__asks = []; window.__answer = false; document.getElementById('colBtn').click(); 0");
      await until("document.getElementById('colDlg').open && !!colOpenSnap", "수정 창", 15000);
      await evaluate("hwSel = []; { const u = document.getElementById('colUpper'); window.__upper = u.value; u.value = (u.value ? u.value + ', ' : '') + '시험 시스템'; u.dispatchEvent(new Event('input')); } 0");
      await press("#colTitle");
      await popup();
      await until("!!hwPopEl", "수정 창의 팝업");
      await esc();
      await expect("colDlg", [true, 0, false], "수정 창 팝업의 Esc");
      await press("#colTitle");
      await esc(); await esc();
      await until("window.__asks.length === 2", "수정 창 Esc 두 번의 물음");
      await expect("colDlg", [true, 2, false], "수정 창 Esc 두 번");
      out.push(await evaluate("window.__asks[0].slice(0, 20)"));
      return out.join(" / ");
    } finally {
      await evaluate(`window.ask = window.__ka; if (typeof hwClosePop === 'function') hwClosePop();
        if (document.getElementById('colDlg').open) { const u = document.getElementById('colUpper'); u.value = window.__upper ?? u.value; u.dispatchEvent(new Event('input')); document.getElementById('colDlg').close(); }
        if (document.getElementById('stdDlg').open) document.getElementById('stdDlg').close(); 0`);
    }
  });

  // 머리줄·작업 단추가 막히지 않는가(2026-12-02 전사 점검 3단계): 고객사가 없어도 '프로그램 끝내기'는 누를 수 있다. 견적서 '적용'이 실패하면
  // 다시 누를 수 있다. 반영을 실행하고 창을 닫아도 끝날 때까지 상태를 물어 끝나면 화면을 다시 읽고 알린다
  await check("buttons_after_empty_or_failure", async () => {
    const r = await evaluate(`(() => { const had = document.body.classList.contains('empty'); document.body.classList.add('empty');
      const pe = (id) => getComputedStyle(document.getElementById(id)).pointerEvents;
      const out = [pe('exitBtn'), pe('colorBtn')]; if (!had) document.body.classList.remove('empty'); return out; })()`);
    if (r[0] === "none" || r[1] !== "none") throw new Error("고객사가 없을 때 머리줄 단추(끝내기, 설비 색상): " + JSON.stringify(r));
    await evaluate(`(() => { window.__fetch = window.fetch; window.__sync = "running";
      window.fetch = (u, o) => { u = String(u);
        if (u.includes("/api/master/rebuild")) return Promise.resolve(new Response(JSON.stringify({ ok: false, errors: ["시험 실패"] })));
        if (/\\/api\\/sync$/.test(u)) return Promise.resolve(new Response(JSON.stringify({ ok: true, state: window.__sync, step: "시험", result: null, error: "시험" })));
        return window.__fetch(u, o); };
      return 0; })()`);
    try {
      await evaluate("document.getElementById('qtApply').disabled = false; document.getElementById('qtApply').click(); 0");
      await until("document.getElementById('qtMsg').textContent.includes('시험 실패')", "적용 실패 알림");
      if (await evaluate("document.getElementById('qtApply').disabled")) throw new Error("적용이 실패한 뒤 '적용'이 꺼져 있습니다");
      await evaluate("document.getElementById('syncDlg').open && document.getElementById('syncDlg').close(); setStatus(''); syncRan = true; pollSync(); 0");
      await sleep(400);
      await evaluate("window.__sync = 'error'; 0");
      await until("!syncRan && document.getElementById('status').textContent.includes('반영이 실패했습니다')", "창을 닫은 뒤 반영이 끝남", 5000);
      return "끝내기 " + r[0];
    } finally {
      await evaluate("window.fetch = window.__fetch; clearTimeout(syncTimer); syncRan = false; document.getElementById('qtApply').disabled = true; document.getElementById('qtMsg').textContent = ''; setStatus(''); 0");
    }
  });

}

let code = 0;
try { await main(); } catch (e) { results.__run = { ok: false, detail: e.message }; }
try { await send("Browser.close"); } catch (e) { child.kill(); }
await new Promise((r) => { child.on("exit", r); setTimeout(r, 5000); });
for (let i = 0; i < 10; i++) { try { rmSync(profile, { recursive: true, force: true }); break; } catch (e) { await sleep(300); } }
if (Object.values(results).some((r) => !r.ok)) code = 1;
console.log(JSON.stringify(results));
process.exit(code);
