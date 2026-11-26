// 시안 점검용 브라우저 조작(머리 없는 Chrome/Edge, CDP). 새 패키지 없이 Node 22 의 내장 WebSocket 을 쓴다(poc/ui_check.mjs 와 같은 방식).
// 이 스크립트가 띄운 브라우저(임시 프로필)만 닫는다.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function launch(browserPath, size = [1600, 900]) {
  const profile = mkdtempSync(join(tmpdir(), "bpa-proto-"));
  const child = spawn(browserPath, ["--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profile, "--no-first-run",
    "--no-default-browser-check", "--allow-file-access-from-files", `--window-size=${size[0]},${size[1]}`, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const port = await new Promise((resolve, reject) => {
    let buf = "";
    const timer = setTimeout(() => reject(new Error("browser did not start")), 30000);
    child.stderr.on("data", (d) => { buf += d; const m = buf.match(/DevTools listening on ws:\/\/[^:]+:(\d+)\//); if (m) { clearTimeout(timer); resolve(+m[1]); } });
    child.on("exit", () => reject(new Error("browser exited early")));
  });
  const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = () => reject(new Error("devtools connection failed")); });
  let nextId = 1;
  const waiting = new Map();
  const errors = [];
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && waiting.has(msg.id)) {
      const w = waiting.get(msg.id);
      waiting.delete(msg.id);
      if (msg.error) w.reject(new Error(w.method + ": " + msg.error.message)); else w.resolve(msg.result);
    } else if (msg.method === "Runtime.exceptionThrown") {
      errors.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
    } else if (msg.method === "Log.entryAdded" && msg.params.entry.level === "error") {
      errors.push(msg.params.entry.text);
    }
  };
  const send = (method, params = {}) => { const id = nextId++; ws.send(JSON.stringify({ id, method, params })); return new Promise((resolve, reject) => waiting.set(id, { resolve, reject, method })); };
  await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: size[0], height: size[1], deviceScaleFactor: 1, mobile: false });

  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error("page error: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  };
  const until = async (expression, what, ms = 6000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) { if (await evaluate(expression)) return; await sleep(40); }
    throw new Error("timeout: " + what);
  };
  const goto = async (url) => { await send("Page.navigate", { url }); await until('document.readyState === "complete" && typeof P !== "undefined" && !!P.svg', "page load " + url, 15000); await sleep(80); };
  const mouse = (type, x, y, extra = {}) => send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: 1, clickCount: 1, ...extra });
  const click = async (x, y) => { await mouse("mouseMoved", x, y, { button: "none", buttons: 0 }); await mouse("mousePressed", x, y); await mouse("mouseReleased", x, y, { buttons: 0 }); await sleep(40); };
  const dblclick = async (x, y) => { await click(x, y); await mouse("mousePressed", x, y, { clickCount: 2 }); await mouse("mouseReleased", x, y, { buttons: 0, clickCount: 2 }); await sleep(40); };
  const drag = async (from, to, steps = 10, hold = null) => {
    await mouse("mouseMoved", from[0], from[1], { button: "none", buttons: 0 });
    await mouse("mousePressed", from[0], from[1]);
    for (let i = 1; i <= steps; i++) { await mouse("mouseMoved", from[0] + (to[0] - from[0]) * i / steps, from[1] + (to[1] - from[1]) * i / steps); await sleep(12); }
    if (hold) await hold();
    await mouse("mouseReleased", to[0], to[1], { buttons: 0 });
    await sleep(60);
  };
  const key = async (code, keyName, vk, modifiers = 0) => {
    const base = { modifiers, code, key: keyName, windowsVirtualKeyCode: vk };
    await send("Input.dispatchKeyEvent", { type: "rawKeyDown", ...base });
    await send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
    await sleep(30);
  };
  const type = async (text) => { await send("Input.insertText", { text }); await sleep(30); };
  const shot = async (path) => writeFileSync(path, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
  /** 선택자에 맞는 요소의 가운데(화면 좌표). */
  const center = (selector) => evaluate(`(() => { const n = document.querySelector(${JSON.stringify(selector)}); if (!n) return null; const r = n.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
  const close = async () => {
    try { ws.close(); } catch { /* 이미 닫힘 */ }
    child.kill();
    await sleep(300);
    try { rmSync(profile, { recursive: true, force: true }); } catch { /* 브라우저가 아직 파일을 잡고 있으면 둔다 */ }
  };
  return { send, evaluate, until, goto, mouse, click, dblclick, drag, key, type, shot, center, close, errors };
}
