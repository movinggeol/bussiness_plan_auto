// 주 실행 단추(button.primary)의 처리 중 표시(2026-12-02 사용자 점검: 저장을 누른 뒤 1~2초 아무 변화가 없어 첫 클릭이 무시된 것처럼 보였고
// 두 번 눌렀다). 규칙은 docs/ui_guide.md 3장 '처리 중'.
// - 단추의 click 처리기가 비동기(Promise 를 돌려줌)면 그 처리가 끝날 때까지 단추를 막는다(aria-busy). 막힌 동안 다시 누름(Enter 포함)은 무시한다.
// - 0.2초가 넘으면 이름을 '저장 중…'('저장' 밖의 단추는 '처리 중…')으로 바꾸고, 끝나면 되돌린다(처리기가 이름을 바꿨으면 그 이름을 둔다).
// - 단추마다 따로 막지 않도록 단추의 addEventListener 에서 처리기를 감싼다. 그래서 기존 화면 스크립트(src/legacy)보다 먼저 읽는다(main.js).
// - 앱 안의 확인 창(#askDlg)의 단추는 막지 않는다(묻는 동안 원래 단추는 처리 중이고, 확인 창 단추를 눌러야 이어진다).
const WRAP = new WeakMap();                          // 원래 처리기 -> 감싼 처리기(removeEventListener 에서 찾는다)
const BUSY = new Map();                              // 처리 중인 단추 -> { n: 끝나지 않은 처리 수, timer, label, text }
const add0 = HTMLButtonElement.prototype.addEventListener;
const remove0 = HTMLButtonElement.prototype.removeEventListener;

function hold(b, done) {
  let s = BUSY.get(b);
  if (!s) {
    s = { n: 0 };
    BUSY.set(b, s);
    b.setAttribute("aria-busy", "true");
    s.timer = setTimeout(() => {
      s.label = b.textContent;
      s.text = b.textContent.trim() === "저장" ? "저장 중…" : "처리 중…";
      b.style.minWidth = b.offsetWidth + "px";
      b.textContent = s.text;
    }, 200);
  }
  s.n++;
  const end = () => {
    if (--s.n > 0) return;
    BUSY.delete(b);
    clearTimeout(s.timer);
    b.removeAttribute("aria-busy");
    if (s.label != null) {
      if (b.textContent === s.text) b.textContent = s.label;
      b.style.minWidth = "";
    }
  };
  // 처리기의 오류는 삼키지 않는다: 풀고 나서 다시 던져, 감싸기 전과 같이 처리되지 않은 오류(unhandledrejection)로 드러나게 한다
  Promise.resolve(done).then(end, (e) => { end(); throw e; });
}

function wrap(fn) {
  if (typeof fn !== "function") return fn;
  let w = WRAP.get(fn);
  if (!w) {
    w = function (ev) {
      const r = fn.call(this, ev);
      if (r && typeof r.then === "function" && this.classList.contains("primary") && !this.closest("#askDlg")) hold(this, r);
      return r;
    };
    WRAP.set(fn, w);
  }
  return w;
}

HTMLButtonElement.prototype.addEventListener = function (type, fn, opts) {
  return add0.call(this, type, type === "click" ? wrap(fn) : fn, opts);
};
HTMLButtonElement.prototype.removeEventListener = function (type, fn, opts) {
  return remove0.call(this, type, type === "click" && WRAP.has(fn) ? WRAP.get(fn) : fn, opts);
};

// 처리 중인 단추를 다시 누르면 처리기에 닿기 전에 막는다(마우스는 aria-busy 양식의 pointer-events 로도 막힌다)
document.addEventListener("click", (ev) => {
  const b = ev.target && ev.target.closest && ev.target.closest("button[aria-busy]");
  if (b && BUSY.has(b)) { ev.stopImmediatePropagation(); ev.preventDefault(); }
}, true);
