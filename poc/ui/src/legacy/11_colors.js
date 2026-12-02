// 설비 색상: 색 견본이나 색상 코드로 신규·기존 장비 색을 정한다. 빨간색 계열은 받지 않는다.
const HUES = [25, 38, 50, 62, 90, 130, 170, 195, 215, 240, 270, 300];                             // 색상(도). 빨강(0도 부근)은 넣지 않는다
const TONES = [[0.18, 1], [0.38, 1], [0.6, 1], [0.85, 0.96], [1, 0.8], [1, 0.62], [1, 0.42]];     // [채도, 명도]
const HEX_RE = /^#[0-9A-F]{6}$/;
let pick = null;           // {new, existing, target, bad}: 창에서 고르는 중인 값
function toHex(r, g, b) { return "#" + [r, g, b].map((x) => x.toString(16).padStart(2, "0")).join("").toUpperCase(); }
function rgbOf(hex) { return [1, 3, 5].map((i) => parseInt(hex.substr(i, 2), 16)); }
function hsvHex(h, s, v) {
  const f = (n) => { const k = (n + h / 60) % 6; return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))); };
  return toHex(f(5), f(3), f(1));
}
// 화면 요소 바로 옆의 작은 알림(잠깐 보이고 사라진다). 사용자가 직접 고른 빨간색은 막지 않고 이것으로만 알린다(2026-12-02 사용자 결정)
const RED_NOTE = "빨간색은 도면에 쓰지 않는 색입니다";
function sideNote(el, text) {
  for (const x of document.querySelectorAll(".sideNote")) x.remove();
  if (!el || !text) return;
  const r = el.getBoundingClientRect(), n = document.createElement("div");
  n.className = "sideNote"; n.textContent = text;
  Object.assign(n.style, { left: r.right + 6 + "px", top: r.top + "px" });
  (el.closest("dialog[open]") || document.querySelector("dialog[open]") || document.body).append(n);
  setTimeout(() => n.remove(), 4000);
}
// 여러 줄·칸으로 된 툴팁: el 에 마우스를 대거나 초점이 오면 build() 가 만든 요소를 el 아래(자리가 없으면 위)에 띄운다. build 가 null 이면
// 띄우지 않는다. 브라우저 기본 툴팁(title)은 칸을 맞출 수 없어 따로 둔다(2026-12-02 사용자 요청: 견적서·도면 수량 비교)
function richTip(el, build) {
  const show = () => {
    hideRichTip();
    const box = build();
    if (!box) return;
    box.classList.add("richTip");
    (el.closest("dialog[open]") || document.body).append(box);
    const r = el.getBoundingClientRect(), w = box.getBoundingClientRect();
    let top = r.bottom + 6;
    if (top + w.height > innerHeight - 8) top = Math.max(8, r.top - w.height - 6);
    Object.assign(box.style, { left: Math.max(8, Math.min(innerWidth - w.width - 8, r.left + r.width / 2 - w.width / 2)) + "px", top: top + "px" });
  };
  el.addEventListener("pointerenter", show); el.addEventListener("focus", show);
  el.addEventListener("pointerleave", hideRichTip); el.addEventListener("blur", hideRichTip);
}
function hideRichTip() { for (const x of document.querySelectorAll(".richTip")) x.remove(); }
function isRed(hex) {      // equipment.py 의 is_red 와 같은 기준
  const [r, g, b] = rgbOf(hex).map((x) => x / 255);
  const max = Math.max(r, g, b), d = max - Math.min(r, g, b);
  if (max === 0 || d === 0) return false;
  const h = 60 * (max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4);
  return (h <= 15 || h >= 345) && d / max >= 0.5 && max >= 0.3;
}
function buildColorDialog() {
  const box = $("swatches");
  if (box.firstChild) return;
  const add = (hex) => {
    const b = document.createElement("button");
    b.className = "sw"; b.dataset.hex = hex; b.title = hex; b.style.background = hex;
    b.addEventListener("click", () => setPick(hex));
    box.append(b);
  };
  for (const [s, v] of TONES) for (const h of HUES) add(hsvHex(h, s, v));
  for (let i = 0; i < 12; i++) add(hsvHex(0, 0, 0.88 * (1 - i / 11)));
  for (const name in S.presets) {
    const b = document.createElement("button");
    const sw = document.createElement("i");
    sw.style.background = S.presets[name];
    b.append(sw, name);
    b.title = S.presets[name];
    b.addEventListener("click", () => setPick(S.presets[name]));
    $("presets").append(b);
  }
}
function setPick(hex) {
  pick[pick.target] = hex;
  pick.bad = "";
  drawPick();
}
function pickError() {
  if (pick.bad) return pick.bad;
  if (pick.new === pick.existing) return "신규와 기존의 색이 같습니다.";
  return "";
}
function drawPick() {
  const set = (input, value) => { if (document.activeElement !== input) input.value = value; };   // 입력 중인 칸은 건드리지 않는다
  $("barExisting").style.background = pick.existing;
  $("barNew").style.background = pick.new;
  set($("hexExisting"), pick.existing);
  set($("hexNew"), pick.new);
  const cur = pick[pick.target];
  for (const r of document.querySelectorAll('input[name="ctarget"]')) r.checked = r.value === pick.target;
  for (const b of $("swatches").children) b.classList.toggle("on", b.dataset.hex === cur);
  const err = pickError();
  $("colorMsg").textContent = err;
  const hx = $(pick.target === "new" ? "hexNew" : "hexExisting");
  if (HEX_RE.test(cur) && isRed(cur)) sideNote(hx, RED_NOTE);
  else for (const x of $("colorDlg").querySelectorAll(".sideNote")) x.remove();
  $("colorApply").disabled = !!err;
}
$("colorBtn").addEventListener("click", () => {
  buildColorDialog();
  pick = { new: S.new_color, existing: S.existing_color, target: "new", bad: "" };
  drawPick();
  $("colorDlg").showModal();
});
for (const r of document.querySelectorAll('input[name="ctarget"]')) r.addEventListener("change", () => { pick.target = r.value; drawPick(); });
for (const [id, key] of [["hexExisting", "existing"], ["hexNew", "new"]]) {
  $(id).addEventListener("focus", () => { pick.target = key; drawPick(); });
  $(id).addEventListener("input", () => {
    let v = $(id).value.trim().toUpperCase();
    if (v && v[0] !== "#") v = "#" + v;
    pick.target = key;
    if (HEX_RE.test(v)) { pick[key] = v; pick.bad = ""; } else pick.bad = "색상 코드는 #RRGGBB 형식으로 입력하십시오.";
    drawPick();
  });
  $(id).addEventListener("blur", drawPick);
}
$("colorClose").addEventListener("click", () => $("colorDlg").close());
$("colorApply").addEventListener("click", async () => {
  const data = await api("/api/color", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ new: pick.new, existing: pick.existing }) }, true);
  if (!data.ok) { $("colorMsg").textContent = errorText(data); return; }
  S.new_color = data.new_color; S.existing_color = data.existing_color;
  $("colorDlg").close();
  draw();
  setStatus("색을 바꿨습니다");
});

