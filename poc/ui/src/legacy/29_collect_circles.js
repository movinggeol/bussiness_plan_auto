// ---- 집계 원(2026-11-26 사용자 요청: 설비를 눌러 고른 원 + 연결할 상위 시스템 + 크기 조절, 신규·기존과 유선·무선은 고르지 않는다.
// 같은 날: 작업판에서 바로 고치지 말고 '수정'을 눌러 고친다. 2026-11-27: 구성·위치 탭을 나누지 않고 한 화면에서. 설계: docs/collect_point_plan.md 8장)
// '데이터 집계 포인트 수정' 창은 작업판 그림을 창 안으로 옮겨 와서(hwInDialog) 그 위에서 고친다. 위치를 옮기는 것과 같이 고치면 바로 저장되고
// Ctrl+Z 로 되돌린다. 설비를 누르면 고르고(다시 누르면 푼다) 왼쪽의 "포인트 만들기"로 원을 만든다. 원을 누르면 고르고, 그때 설비를 누르면
// 그 원에 넣거나 뺀다. 고른 원의 테두리 점을 끌어 크기를 바꾼다. 원·설비·상위 시스템은 끌어 옮긴다.
// 원 목록은 collect_layout.json 의 zones(HW.zones), 든 설비는 배치의 items[].area = "@<원 id>". 원을 만든 적이 없는 도면은 처음 고칠 때
// 서버가 수집 그룹에서 그린 자동 영역(HW.auto_zones)을 원 목록으로 옮긴다(그림이 그대로 이어진다).
const ZM = "@";
let cPick = [], cZone = null;                      // 원을 만들려고 고른 설비 표시, 고른 원 id
const cEditing = () => board === "collect" && hwInDialog();
function cZonesNow() { return HW && HW.zones ? clone(HW.zones) : ((HW && HW.auto_zones) || []).map((z) => ({ id: z.id, to: z.to })); }
function cMembers(zid) {
  if (!HW.zones) { const z = (HW.auto_zones || []).find((x) => x.id === zid); return z ? z.items.slice() : []; }
  return S.layout.items.map((it, i) => (it.area === ZM + zid ? i : -1)).filter((i) => i >= 0);
}
function cAreaId(zid) {
  if (HW.zones) return "area:" + ZM + zid;
  const z = (HW.auto_zones || []).find((x) => x.id === zid);
  return z ? z.key : null;
}
function cZoneOfBox(id) {
  if (id.startsWith("area:" + ZM)) return id.slice(5 + ZM.length);
  const z = (HW.auto_zones || []).find((x) => x.key === id);
  return z ? z.id : null;
}
// 연결 이름에 맞는 상위 시스템(띄어쓰기 무시, 서버 collect_diagram._upper_index 와 같은 기준). 없으면 ""
function cUpperOf(to, ups) { const k = (to || "").replace(/\s+/g, ""); return k ? ups.find((u) => u.replace(/\s+/g, "") === k) || "" : ""; }
function cZoneName(zid) { return "포인트 " + (cZonesNow().findIndex((z) => z.id === zid) + 1); }   // 화면 이름(2026-12-01 사용자 요청: '원' 대신 '포인트')
function cZoneObj(zid) { const n = cZoneName(zid); return n + ("2459".includes(n.slice(-1)) ? "를" : "을"); }   // 목적격 조사(숫자 읽기: 이·사·오·구는 "를")
// 원 목록과 배치를 함께 바꿔 바로 저장한다. mutate(items)가 든 설비를 고친다. 설비가 하나도 없는 원은 지운다. 실행 취소는 둘을 함께 되돌린다
async function cApply(zones, mutate, msg, dropOffset) {   // dropOffset: 함께 지울 위치 조정(원의 손잡이 id, '기본으로')
  if (!HW) return false;
  const before = { __items: clone(S.layout.items), __zones: HW.zones ? clone(HW.zones) : null, __b: "collect" };
  if (dropOffset) before.__off = hwOffsets();
  const items = S.layout.items;
  if (!HW.zones) for (const z of HW.auto_zones || []) for (const i of z.items) if (items[i]) items[i].area = ZM + z.id;   // 자동 영역을 원으로 옮긴다
  if (mutate) mutate(items);
  zones = zones.filter((z) => items.some((it) => it.area === ZM + z.id));
  for (const it of items) if (typeof it.area === "string" && it.area.startsWith(ZM) && !zones.some((z) => it.area === ZM + z.id)) delete it.area;
  changed();
  if (!(await flushSave())) { S.layout.items = before.__items; drawHw(); return false; }
  const r = await postJson("/api/collect/zones", { zones });
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); if (!r.offline) $("colMsg").textContent = errorText(r); await loadHw(); return false; }
  if (dropOffset) {                                // 원의 옮긴 거리도 지운다(원을 만든 뒤의 손잡이 id 로)
    const off = hwOffsets(), key = dropOffset.startsWith("area:" + ZM) ? dropOffset : null;
    for (const k of [dropOffset, key].filter(Boolean)) delete off[k];
    const s2 = await postJson(SB.collect.save, { boxes: off });
    if (!s2.ok) setStatus(s2.offline ? OFFLINE : errorText(s2), true);
  }
  hwUndoStack.push(before); hwRedoStack = [];
  if (cZone && !zones.some((z) => z.id === cZone)) cZone = null;
  await loadHw();
  $("colMsg").textContent = msg;
  return true;
}
// 누르기인가: 끈 거리(그림 좌표 dx·dy)가 화면 3픽셀 미만(2026-12-04, 설치 위치 탭의 hwEndDrag 와 같은 기준)
function cTap(d) { const a = ($("hwSvg").getScreenCTM() || { a: 1 }).a || 1; return Math.abs(d.dx || 0) * a < 3 && Math.abs(d.dy || 0) * a < 3; }
function cClickItem(i) {
  if (cZone) { cToggleMember(i); return; }
  cPick = cPick.includes(i) ? cPick.filter((x) => x !== i) : cPick.concat(i);
  drawHw(); drawColZones();
}
async function cToggleMember(i) {
  const it = S.layout.items[i], zid = cZone;
  if (!it) return;
  const inside = cMembers(zid).includes(i);
  await cApply(cZonesNow(), (items) => { if (inside) delete items[i].area; else items[i].area = ZM + zid; },
    cZoneName(zid) + (inside ? "에서 제외했습니다: " : "에 추가했습니다: ") + eqName(it.eq));
}
// 끌어서 고르기(2026-12-04 사용자 요청): 수정 창에서 빈 곳을 끌어 범위를 그리면 그 안에 설치 지점이 든 설비를 고른다(그림에 보이는 설비만).
// 고른 포인트가 있으면(Shift·Ctrl 을 누르고 끌 때) 그 포인트에 넣고, 없으면 '포인트 만들기'로 고른 설비에 더한다
async function cBandPick(d) {
  const x0 = Math.min(d.start.x, d.start.x + d.dx), x1 = Math.max(d.start.x, d.start.x + d.dx);
  const y0 = Math.min(d.start.y, d.start.y + d.dy), y1 = Math.max(d.start.y, d.start.y + d.dy);
  const shown = new Set([...$("hwSvg").querySelectorAll(".hi[data-item]")].map((e) => +e.getAttribute("data-item")));
  const hits = [...shown].filter((i) => {
    const it = S.layout.items[i];
    if (!it) return false;
    const [x, y] = cpt(it.x, it.y);
    return x >= x0 && x <= x1 && y >= y0 && y <= y1;
  }).sort((a, b) => a - b);
  if (cZone) {
    const zid = cZone, mem = cMembers(zid), add = hits.filter((i) => !mem.includes(i));
    if (add.length) { await cApply(cZonesNow(), (items) => { for (const i of add) items[i].area = ZM + zid; }, cZoneName(zid) + "에 " + add.length + "대를 추가했습니다"); return; }
  } else cPick = [...new Set(cPick.concat(hits))];
  drawHw(); drawColZones();
}
async function cMakeZone() {
  const pick = cPick.filter((i) => S.layout.items[i]);
  if (!pick.length) return;
  const zones = cZonesNow();                       // 새 포인트는 잇지 않는다(2026-12-04 사용자 요청: 만들자마자 선이 이어졌다. 목록의 연결 상자에서 고른다)
  let n = 1;
  while (zones.some((z) => z.id === "z" + n)) n++;
  const id = "z" + n;
  zones.push({ id, to: "" });
  cPick = []; cZone = id;
  if (!(await cApply(zones, (items) => { for (const i of pick) items[i].area = ZM + id; }, "집계 포인트를 만들었습니다(" + pick.length + "대)"))) cZone = null;
}
// 고른 원이 집계되는 선을 함께 강조한다(2026-11-30 사용자 요청: 원과 든 설비만 강조되어 어느 선으로 모이는지 알기 어려웠다).
// 선 자리는 서버가 준다(collect_diagram.geometry_for_screen 의 zone_paths: 원에서 상위 시스템까지)
function cZonePath(sv) {
  if (board !== "collect" || !cZone || !HW || !HW.zone_paths || !HW.zone_paths[cZone]) return;
  const s = hwFit() * hwZoom;
  el("polyline", { points: HW.zone_paths[cZone].map((p) => p.join(",")).join(" "), class: "zpath", fill: "none",
    stroke: "#2e75b6", "stroke-opacity": 0.55, "stroke-width": 7 / s, "stroke-linejoin": "round", "pointer-events": "none" }, sv);
}
function cResizeHandles(sv) {                      // 고른 원의 테두리 점(오른쪽·왼쪽·위·아래 네 개)
  if (!cEditing() || !cZone || !HW) return;
  const b = HW.boxes.find((x) => x.id === cAreaId(cZone));
  if (!b) return;
  const cx = b.x + b.w / 2, cy = b.y + b.h / 2, rx = b.w / 2, ry = b.h / 2, s = 16 / (hwFit() * hwZoom);
  // 상하좌우 네 점만(2026-11-30 사용자 요청: 원은 상하좌우로만 고친다. 이전에는 오른쪽 아래 대각선 점까지 다섯 개)
  const pts = { e: [cx + rx, cy], w: [cx - rx, cy], n: [cx, cy - ry], s: [cx, cy + ry] };
  for (const [k, [x, y]] of Object.entries(pts)) {
    const r = el("rect", { x: x - s / 2, y: y - s / 2, width: s, height: s, class: "rs " + k, "data-rs": k }, sv);
    const t = document.createElementNS(NS, "title");
    t.textContent = "끌어서 포인트 크기를 바꿉니다";
    r.append(t);
  }
}
async function cResizeEnd(d) {
  const zones = cZonesNow(), z = zones.find((x) => x.id === d.zid);
  if (!z || (!d.dx && !d.dy)) { drawHw(); return; }
  z.rx = Math.round(Math.min(6000, Math.max(20, d.rx))); z.ry = Math.round(Math.min(6000, Math.max(20, d.ry)));
  await cApply(zones, null, cZoneName(d.zid) + "의 크기를 바꿨습니다");
}
// 고른 원의 모양 칸을 마지막으로 보이게 한 원(2026-11-30: 작은 화면에서 그 칸이 창 아래로 밀려 원을 골라도 보이지 않았다)
let cStyleShown = null;
function drawColZones() {                          // 왼쪽 목록: 원마다 든 설비, 연결, 크기 자동, 삭제
  const ul = $("colZones");
  if (!ul || colMode !== "collect" || !HW || !S.layout) return;
  // 모양 칸(색·투명도·외곽선)은 고른 포인트 행 아래에 펼친다(2026-12-01 사용자 요청: 목록 맨 아래가 아니라 그 행 안에서 접고 편다).
  // 목록을 지우기 전에 제자리(목록 뒤)로 빼 두어 함께 지워지지 않게 한다
  const st = $("colZoneStyle");
  ul.after(st);
  ul.innerHTML = "";
  const ups = readColForm().upper, zones = cZonesNow();
  if (!zones.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "집계 포인트가 없습니다. 도면에서 설비를 눌러 선택한 뒤 '포인트 만들기'를 누릅니다.";
    ul.append(li);
  }
  for (const z of zones) {
    const li = document.createElement("li");
    li.classList.toggle("on", cZone === z.id);
    const names = {};
    for (const i of cMembers(z.id)) { const it = S.layout.items[i]; if (it) names[it.eq] = (names[it.eq] || 0) + 1; }
    const t = document.createElement("span");
    t.textContent = cZoneName(z.id) + " · " + Object.entries(names).map(([eq, n]) => eqName(eq) + (n > 1 ? " x" + n : "")).join(", ");
    t.title = "누르면 이 포인트를 선택합니다";
    t.style.cursor = "pointer";
    t.addEventListener("click", () => { cZone = cZone === z.id ? null : z.id; cPick = []; drawHw(); drawColZones(); });
    const sel = document.createElement("select");
    sel.title = "연결할 상위 시스템";
    // 맨 위는 '연결 없음', 그 아래는 상위 시스템 목록뿐이다(2026-12-04 사용자 요청: 목록에 없는 이름을 '(목록에 없음)'으로 두고 그림은
    // 마지막 상위 시스템에 이었다). 목록에 없는 이름은 서버도 잇지 않으므로 '연결 없음'으로 보인다
    sel.add(new Option("연결 없음", ""));
    for (const u of ups) sel.add(new Option("연결: " + u, u));
    sel.value = cUpperOf(z.to, ups);
    sel.addEventListener("change", (e) => {
      e.stopPropagation();
      const all = cZonesNow(), x = all.find((q) => q.id === z.id);
      x.to = sel.value;
      cApply(all, null, sel.value ? cZoneObj(z.id) + " " + sel.value + "에 연결했습니다" : cZoneName(z.id) + "의 연결을 해제했습니다");
    });
    li.append(t, sel);
    if (z.rx || z.ry) {
      const b = document.createElement("button");
      b.textContent = "크기 자동"; b.title = "설비에 맞춘 크기로 되돌립니다";
      b.addEventListener("click", () => {
        const all = cZonesNow(), x = all.find((q) => q.id === z.id);
        delete x.rx; delete x.ry;
        cApply(all, null, cZoneName(z.id) + "의 크기를 자동으로 되돌렸습니다");
      });
      li.append(b);
    }
    const del = document.createElement("button");
    del.textContent = "삭제"; del.title = "이 포인트를 삭제합니다"; del.className = "danger";
    del.addEventListener("click", () => {
      const name = cZoneObj(z.id);
      if (cZone === z.id) cZone = null;
      cApply(cZonesNow().filter((q) => q.id !== z.id), (items) => { for (const it of items) if (it.area === ZM + z.id) delete it.area; }, name + " 삭제했습니다");
    });
    li.append(del);
    if (cZone === z.id) li.append(st);
    ul.append(li);
  }
  const cur = cZone && zones.find((z) => z.id === cZone);   // 고른 원의 모양(2026-11-27 사용자 요청: 투명도·색·외곽선)
  $("colZoneStyle").hidden = !cur;
  if (cur && cStyleShown !== cZone) requestAnimationFrame(() => $("colZoneStyle").scrollIntoView({ block: "nearest" }));   // 고른 원이 바뀔 때만
  cStyleShown = cur ? cZone : null;
  if (cur) {
    const auto = !cur.color;
    $("colZoneColor").value = cur.color || cZoneAutoColor(cZone);
    $("colZoneColorAuto").disabled = auto;
    const a = Math.round((cur.alpha ?? 0.47) * 100);
    $("colZoneAlpha").value = a; $("colZoneAlphaV").textContent = (100 - a) + "% 투명" + (cur.alpha == null ? " (기본)" : "");
    $("colZoneLine").value = cur.line || "solid";
    const off = (HW.boxes.find((b) => b.id === cAreaId(cZone)) || {}).offset;
    $("colZoneReset").disabled = !(cur.color || cur.alpha != null || cur.line || cur.rx || cur.ry || (off && (off.dx || off.dy)));
  }
  $("colZoneMake").disabled = !cPick.length;
  $("colZoneMake").textContent = cPick.length ? "포인트 만들기(" + cPick.length + "대)" : "포인트 만들기";
  $("colZoneNote").textContent = cZone ? cZoneName(cZone) + " 선택: 설비를 누르면 추가하거나 제외합니다. 테두리의 점을 끌어 크기를 바꿉니다."
    : cPick.length ? "더 누르거나 '포인트 만들기'를 누릅니다." : "도면에서 설비를 누르거나 빈 곳을 끌어 선택합니다. 포인트와 설비는 끌어 옮깁니다.";
}
$("colZoneMake").addEventListener("click", cMakeZone);
function cZoneAutoColor(zid) {                     // 자동 색: 든 설비에 신규가 있으면 신규 색
  const anyNew = cMembers(zid).some((i) => (S.layout.items[i] || {}).kind === "new");
  return colorOf(anyNew ? "new" : "existing");
}
function cSetStyle(patch, msg) {                   // 고른 원의 모양을 바꿔 바로 저장한다(null 이면 그 값을 지워 기본으로)
  if (!cZone) return;
  const zones = cZonesNow(), z = zones.find((x) => x.id === cZone);
  if (!z) return;
  for (const [k, v] of Object.entries(patch)) { if (v == null) delete z[k]; else z[k] = v; }
  return cApply(zones, null, cZoneName(cZone) + msg);
}
// 색 창에서 끄는 동안의 input 은 창으로 올려 보내지 않는다(2026-12-01: 창의 input 이 drawColZones 로 칸을 저장된 색으로 되돌려
// 색 창을 닫을 때 change 가 옛 색을 읽었다. 투명도 칸과 같다). HEX 칸은 같은 칸의 input 을 받아 따라간다
$("colZoneColor").addEventListener("input", (e) => e.stopPropagation());
$("colZoneColor").addEventListener("change", (e) => {
  e.stopPropagation();
  const v = $("colZoneColor").value.toUpperCase();
  const red = isRed(v);
  Promise.resolve(cSetStyle({ color: v }, "의 색을 바꿨습니다")).then(() => { if (red) sideNote($("colZoneColor"), RED_NOTE); });
});
// '기본으로'(2026-11-30 사용자 요청): 고른 원의 색·투명도·외곽선·크기와 옮긴 거리를 지워 처음 모양으로 되돌린다(든 설비와 연결은 그대로)
$("colZoneReset").addEventListener("click", () => {
  if (!cZone) return;
  const zones = cZonesNow(), z = zones.find((x) => x.id === cZone);
  if (!z) return;
  for (const k of ["color", "alpha", "line", "rx", "ry"]) delete z[k];
  cApply(zones, null, cZoneObj(cZone) + " 기본 모양으로 되돌렸습니다", "area:" + ZM + cZone);
});
$("colZoneColorAuto").addEventListener("click", () => cSetStyle({ color: null }, "의 색을 신규·기존 색으로 되돌렸습니다"));
$("colZoneAlpha").addEventListener("input", (e) => { e.stopPropagation(); $("colZoneAlphaV").textContent = (100 - +$("colZoneAlpha").value) + "% 투명"; });
$("colZoneAlpha").addEventListener("change", (e) => { e.stopPropagation(); cSetStyle({ alpha: +$("colZoneAlpha").value / 100 }, "의 투명도를 바꿨습니다"); });
$("colZoneLine").addEventListener("change", (e) => { e.stopPropagation(); cSetStyle({ line: $("colZoneLine").value === "solid" ? null : $("colZoneLine").value }, "의 외곽선을 바꿨습니다"); });
// 색 칸 옆의 HEX 칸(2026-12-01 사용자 요청: 브라우저 색 창의 R·G·B 칸 대신 #03C75A 처럼 적는다).
// 색 칸의 값이 바뀌면(코드로 넣어도) HEX 칸이 따라가고, HEX 칸에 맞는 값을 적으면 색 칸을 바꿔 input·change 를 보낸다.
function hexInput(id) {
  const c = $(id), t = document.createElement("input");
  t.type = "text"; t.className = "hexIn"; t.maxLength = 7; t.spellcheck = false;
  t.placeholder = "#RRGGBB"; t.title = "HEX 색(예: #03C75A)"; t.setAttribute("aria-label", (c.labels[0] || {}).textContent || "색");
  c.after(t);
  const val = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  const dis = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "disabled");
  const show = () => { t.value = val.get.call(c).toUpperCase(); };
  Object.defineProperty(c, "value", { configurable: true, get() { return val.get.call(c); }, set(v) { val.set.call(c, v); show(); } });
  Object.defineProperty(c, "disabled", { configurable: true, get() { return dis.get.call(c); }, set(v) { dis.set.call(c, v); t.disabled = !!v; } });
  c.addEventListener("input", show);
  for (const ev of ["input", "change"]) t.addEventListener(ev, (e) => e.stopPropagation());   // 적는 중에는 미리 보기를 다시 그리지 않는다
  t.addEventListener("change", () => {
    let v = t.value.trim().toUpperCase().replace(/^#?/, "#");
    if (/^#[0-9A-F]{3}$/.test(v)) v = "#" + [...v.slice(1)].map((h) => h + h).join("");   // #0C5 → #00CC55
    if (!HEX_RE.test(v) || v.toLowerCase() === val.get.call(c)) { show(); return; }   // 틀린 값은 원래대로
    val.set.call(c, v.toLowerCase()); show();
    // input 은 색 칸에만(집계 포인트 수정 창은 창의 input 을 받으면 칸을 저장된 색으로 다시 채운다), change 는 올려 보낸다
    c.dispatchEvent(new Event("input"));
    c.dispatchEvent(new Event("change", { bubbles: true }));
  });
  t.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); t.blur(); } });
  show();
}
for (const id of ["colZoneColor", "lgHeader", "lgBadgeColor"]) hexInput(id);
// 원 옮기기·크기의 조건(2026-11-27 사용자 요청: 원에 든 설비 점이 모두 원 안에 있을 때만): 원 안의 점인지(그림 좌표)
function cInside(pts, cx, cy, rx, ry) { return pts.every(([x, y]) => ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0001); }
function cZonePts(zid) { return cMembers(zid).filter((i) => S.layout.items[i]).map((i) => cpt(S.layout.items[i].x, S.layout.items[i].y)); }
// 끈 거리(dx, dy) 중 점이 모두 원 안에 남는 데까지(처음부터 밖에 점이 있으면 제한하지 않는다). 안쪽 영역이 볼록하므로 비율을 반으로 나눠 찾는다
function cClampMove(g, dx, dy) {
  if (!g || cInside(g.pts, g.cx + dx, g.cy + dy, g.rx, g.ry)) return [dx, dy];
  let lo = 0, hi = 1;
  for (let n = 0; n < 20; n++) { const t = (lo + hi) / 2; if (cInside(g.pts, g.cx + dx * t, g.cy + dy * t, g.rx, g.ry)) lo = t; else hi = t; }
  return [dx * lo, dy * lo];
}
// 고른 상자 위의 작은 도구줄
function hwCloseMini() { const m = $("hwMini"); if (m) m.remove(); }
// '수정' 창 위치 탭에서 상자를 누르면 그 상자의 고치기 도구줄(2026-11-30 사용자 결정: 구성 탭의 고치기를 위치 탭으로 합친다. 구성 탭은
// 빈 자리를 비운 다른 배치라 문서 그림과 어긋났다). 고치면 바로 저장한다(hwRun). 옮긴 상자는 '원래 위치로'를 앞에 둔다
let hwMiniFor = null;
// 상자 하나의 고치기 단추 전체(미리 보기 도구줄). 왼쪽 연결 기기·상위 시스템 행을 누른 팝업도 같은 목록을 쓴다(2026-12-01 사용자 요청:
// 미리 보기에서 할 수 있는 것은 왼쪽 행에서도 모두 할 수 있어야 한다)
function hwBoxActions(id) {
  const btn = hwMiniButtons(id), b = HW && HW.boxes.find((x) => x.id === id);
  if (b) btn.unshift(...hwBackActs(id));
  // 감싼 틀·구역은 틀 안 빈 곳을 눌러 고른다('틀 선택'·'구역 선택' 단추는 같은 일이라 뺐다, 2026-12-01 사용자 지시)
  return btn;
}
// 왼쪽 행의 팝업에 미리 보기 도구줄과 같은 단추를 보이려면 저장한 구성의 작업판 그림이어야 한다(도구줄 단추는 바로 저장한다).
// 창에서 고친 것이 있으면 먼저 저장한다(미리 보기를 누를 때와 같다). 그룹 칸을 여는 중이면 저장하지 않고 false
async function colBoardReady() {
  if (colMode === "collect" || draftGroups()) return false;
  if (colDirty() && !(await colSyncSaved())) return false;
  if (!hwInDialog()) setColTab(colTab);
  return board === "hw" && hwInDialog() && !!HW;
}
// 팝업 끝의 "고치기" 묶음(hwBoxActions 의 단추). 고른 단추의 순번을 "act:<k>" 로 돌려준다
// 왼쪽 행 팝업의 '고치기': 미리 보기 도구줄과 같은 묶음(HW_GROUPS)으로 묶는다. 묶음 단추를 누르면 그 아래에 하위 단추가 펼쳐진다.
// 원복 묶음은 하나뿐이어도 묶는다(2026-12-02 사용자 요청: '크기 원래대로' 대신 묶음 단추, 누르면 '크기'·'위치'). 빨간 단추는 끝에 둔다
function colActsHtml(acts) {
  if (!acts.length) return "";
  const btn = (a, k, label) => "<button type=\"button\" class=\"opt" + (a[3] ? " danger" : "") + "\" data-v=\"act:" + k + "\" data-full=\"" + hwEsc(a[0])
    + "\" title=\"" + hwEsc(a[1] || "") + "\">" + hwEsc(label || a[0]) + "</button>";
  const main = [], danger = [], groups = HW_GROUPS.map(() => []);
  acts.forEach((a, k) => {
    const g = a[3] ? -1 : HW_GROUPS.findIndex(([, t]) => t(a[0]));
    if (a[3]) danger.push(btn(a, k)); else if (g >= 0) groups[g].push([a, k]); else main.push(btn(a, k));
  });
  let sub = "";
  groups.forEach((list, i) => {
    if (!list.length) return;
    if (list.length < 2 && !(HW_GROUPS[i][0] in HW_GROUP_ALWAYS)) { main.push(btn(list[0][0], list[0][1])); return; }
    main.push("<button type=\"button\" class=\"opt grpBtn\" data-grp=\"" + i + "\" aria-expanded=\"false\" title=\"" + hwEsc(list.map(([a]) => a[0]).join(", ")) + "\">"
      + hwEsc(HW_GROUPS[i][0]) + " ▾</button>");
    sub += "<div class=\"opts sub\" data-grp=\"" + i + "\" hidden>" + list.map(([a, k]) => btn(a, k, HW_GROUPS[i][2](a[0]))).join("") + "</div>";
  });
  return "<p class=\"sec\">수정</p><div class=\"opts\">" + main.concat(danger).join("") + "</div>" + sub;
}
const HW_GROUP_ALWAYS = { "원복": 1 };
function colActsWire(box, close) {                 // colActsHtml 의 단추: 묶음 단추는 하위 단추를 펼치고 접는다
  for (const b of box.querySelectorAll(".opt[data-v^=\"act:\"]")) b.addEventListener("click", () => close(b.dataset.v));
  for (const b of box.querySelectorAll(".grpBtn")) b.addEventListener("click", () => {
    const open = b.getAttribute("aria-expanded") !== "true";
    for (const x of box.querySelectorAll(".grpBtn")) x.setAttribute("aria-expanded", "false");
    for (const d of box.querySelectorAll(".opts.sub")) d.hidden = !open || d.dataset.grp !== b.dataset.grp;
    b.setAttribute("aria-expanded", String(open));
  });
}
// 메모 형태(2026-12-02 사용자 지시로 "모양"에서 이름을 바꿈. 2026-12-01 사용자 요청: 노란 메모뿐 아니라 '작업자'·데이터 목록 같은 상자도). 배경: 없음·기본(노란 메모는 노랑)·색(설비 색상 창과
// 같은 색 칸·HEX 칸), 외곽선: 없음·점선·실선·기본과 그 색. 크기는 메모를 고른 뒤 크기 점으로, 자리는 끌어서 바꾼다
// 메모 글을 그 자리에서 고친다(2026-12-01 사용자 요청: '글 수정'을 누르면 따로 입력창을 띄우지 말고 메모에서 바로). 메모 위에 같은 크기·글자의
// 칸을 겹쳐 두고, 한 줄에 하나씩 적는다. Ctrl+Enter 나 다른 곳을 누르면 저장, Esc 는 취소
function hwNoteInline(id, which, k, nt) {
  const node = $("hwSvg").querySelector('.hb[data-hw="' + id + '"]'), m = $("hwSvg").getScreenCTM();
  if (!node || !m) return;
  hwCloseMini();
  const r = node.getBoundingClientRect(), ta = document.createElement("textarea");
  ta.className = "noteEdit"; ta.value = nt.lines.join("\n"); ta.title = "한 줄에 하나씩, Ctrl+Enter 저장";
  const bg = nt.fill && nt.fill !== "none" ? nt.fill : nt.fill === "none" ? "#ffffff" : nt.style === "memo" || which === "office" ? "#fff200" : "#ffffff";
  Object.assign(ta.style, { left: r.left + "px", top: r.top + "px", width: Math.max(120, r.width) + "px", height: Math.max(48, r.height) + "px",
    fontSize: Math.max(11, (nt.size || 26) * m.a) + "px", color: nt.ink || "#262626", background: bg });
  (document.querySelector("dialog[open]") || document.body).append(ta);
  ta.focus(); ta.select();
  let done = false;
  // 바깥(작업판 배경 등)을 누르면 저장하고 닫는다(2026-12-02 사용자 지시. 작업판은 누름의 기본 동작을 막아 blur 가 오지 않았다)
  const outside = (e) => { if (e.target !== ta) finish(true); };
  document.addEventListener("pointerdown", outside, true);
  const finish = (save) => {
    if (done) return;
    done = true;
    document.removeEventListener("pointerdown", outside, true);
    const v = ta.value.split("\n").map((x) => x.trim()).filter(Boolean);
    ta.remove();
    if (save && v.length && v.join("\n") !== nt.lines.join("\n"))
      hwRun({ op: which === "office" ? "set_office_note" : "set_upper_note", note: k, lines: v }, "글을 수정했습니다");
  };
  ta.addEventListener("keydown", (e) => {
    e.stopPropagation();                             // 작업판의 방향키·Delete 등이 받지 않게
    if (e.key === "Escape") { e.preventDefault(); finish(false); }
    else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); finish(true); }
  });
  ta.addEventListener("blur", () => finish(true));
}
let hwNoteShapeSeq = 0;                              // 메모 형태 창을 고른 뒤 다시 열지 정하는 차례(다른 편집을 열면 바뀐다)
async function hwNoteShape(which, k, nt, rect) {   // which: upper | office(옛 메모, 순번 k) | note(도면에서 추가한 메모, id k) | obox(연결 기기 상자, 순번 k)
  const fill = nt.fill || "", border = nt.border || "", edge = nt.edge || "", ink = nt.ink || "", size = String(nt.size || "");
  const round = nt.round === true ? "1" : "0";        // 모서리는 각지게(기본)·둥글게 둘(2026-12-02 사용자 지시)
  const v = await hwPop(rect, (box, close) => {
    // 표처럼 줄을 맞춘다(2026-12-02 사용자 지적: 단추·색 칸이 흩어져 보였다). 왼쪽 열은 항목 이름, 가운데 열은 종류(붙은 단추),
    // 오른쪽 열은 색(색 칸·HEX 칸, 고친 색이면 '기본'으로 되돌리기). 배경 색을 고르면 그 색이 배경이다
    const seg = (key, items, cur) => "<div class=\"tabs\">" + items.map(([v, l]) => "<button type=\"button\" class=\"opt" + (cur === v ? " on" : "")
      + "\" data-v=\"" + key + ":" + hwEsc(v) + "\">" + hwEsc(l) + "</button>").join("") + "</div>";
    const clr = (id, val, on, reset, label) => "<div class=\"clr" + (on ? " on" : "") + "\"><input type=\"color\" id=\"" + id + "\" value=\"" + val + "\" aria-label=\"" + label + "\">"
      + (reset ? "<button type=\"button\" class=\"opt\" data-v=\"" + reset + ":\" title=\"기본 색으로 되돌립니다\">기본</button>" : "") + "</div>";
    // 연결 기기 상자(obox, 2026-12-04 사용자 요청: 관제 모니터처럼 이미지 바깥에 외곽선)는 외곽선 줄만. 메모 형태의 외곽선 줄과 같은 칸이고,
    // 기본은 외곽선 없음, 색을 정하지 않으면 신규·기존 색이다
    if (which === "obox") {
      box.innerHTML = "<h4>외곽선</h4><div class=\"shapeGrid\"><span></span><span class=\"hd\">종류</span><span class=\"hd\">색</span>"
        // 틀에 붙인 기기(nt.at)는 기본이 신규·기존 색 점선 상자다. '없음'으로 그 상자를 끈다(2026-12-07 사용자 결정: "점선 상자 없음 가능")
        + "<span class=\"lb\">외곽선</span>" + (nt.at ? seg("border", [["", "기본"], ["none", "없음"], ["dashed", "점선"], ["solid", "실선"]], border)
          : seg("border", [["", "없음"], ["dashed", "점선"], ["solid", "실선"]], border === "none" ? "" : border))
        + clr("noteEdgePick", edge || "#404040", !!edge, edge ? "edge" : "", "외곽선 색") + "</div>";
      box.classList.add("wide", "shape");
      for (const b of box.querySelectorAll("button.opt")) b.addEventListener("click", () => close(b.dataset.v));
      const ep = box.querySelector("#noteEdgePick");
      ep.addEventListener("change", () => close("edge:" + ep.value.toLowerCase()));
      setTimeout(() => { if (document.getElementById("noteEdgePick")) hexInput("noteEdgePick"); });
      return;
    }
    box.innerHTML = "<h4>메모 형태</h4><div class=\"shapeGrid\"><span></span><span class=\"hd\">종류</span><span class=\"hd\">색</span>"
      + "<span class=\"lb\">배경</span>" + seg("fill", [["", "기본"], ["none", "없음"]], /^#/.test(fill) ? "#" : fill)
      + clr("noteFillPick", /^#/.test(fill) ? fill : "#fff200", /^#/.test(fill), "", "배경 색")
      // 외곽선 색(2026-12-01 사용자 요청). 기본은 진회색(#404040)
      + "<span class=\"lb\">외곽선</span>" + seg("border", [["", "기본"], ["none", "없음"], ["dashed", "점선"], ["solid", "실선"]], border)
      + clr("noteEdgePick", edge || "#404040", !!edge, edge ? "edge" : "", "외곽선 색")
      // 글자 색·크기(2026-12-01 사용자 요청). 크기는 그림 좌표(기본 26)
      + "<span class=\"lb\">글자</span>" + seg("size", [["", "기본"], ["20", "20"], ["32", "32"], ["40", "40"], ["56", "56"]], size)
      + clr("noteInkPick", ink || "#262626", !!ink, ink ? "ink" : "", "글자 색")
      // 상위 시스템 메모의 자리(2026-12-02 사용자 지시: 도구줄 항목 4개 이하. 전에는 도구줄의 '왼쪽으로'·'오른쪽으로' 단추)
      + (which === "upper" ? "<span class=\"lb\">자리</span>" + seg("side", [["left", "왼쪽"], ["right", "오른쪽"]], nt.side === "right" ? "right" : "left") + "<span></span>" : "")
      // 상자 끝 각지게(기본)·둥글게(2026-12-02 사용자 지시). 도면에서 추가한 메모만
      + (which === "note" ? "<span class=\"lb\">모서리</span>" + seg("round", [["0", "각지게"], ["1", "둥글게"]], round) + "<span></span>" : "")
      // 메모의 이미지(2026-12-07 사용자 지시: 풀잎라인 v5.0 2.1 의 'GPU 서버' 상자처럼 로고를 넣는다). 글 왼쪽에 그린다. 설비 이미지와 같은 길로 올리고 고른다
      + (which === "note" ? "<span class=\"lb\">이미지</span><div class=\"tabs\"><button type=\"button\" class=\"opt\" data-v=\"pic:up\" title=\"PNG·JPG 이미지를 업로드합니다\">업로드</button>"
        + "<button type=\"button\" class=\"opt\" data-v=\"pic:pick\" title=\"라이브러리·아이콘에서 선택합니다\">선택</button>"
        + ((S.collection.pictures || {})["note:" + k] ? "<button type=\"button\" class=\"opt\" data-v=\"pic:del\" title=\"이 메모의 이미지를 삭제합니다\">삭제</button>" : "") + "</div><span></span>" : "")
      + "</div>";
    box.classList.add("wide", "shape");
    for (const b of box.querySelectorAll("button.opt")) b.addEventListener("click", () => close(b.dataset.v));
    const pick = box.querySelector("#noteFillPick");
    pick.addEventListener("change", () => close("fill:" + pick.value.toLowerCase()));
    const ep = box.querySelector("#noteEdgePick");
    ep.addEventListener("change", () => close("edge:" + ep.value.toLowerCase()));
    const ip = box.querySelector("#noteInkPick");
    ip.addEventListener("change", () => close("ink:" + ip.value.toLowerCase()));
    setTimeout(() => { for (const id of ["noteFillPick", "noteEdgePick", "noteInkPick"]) if (document.getElementById(id)) hexInput(id); });   // 창에 붙은 뒤 HEX 칸(설비 색상 창과 같은 규격)
  });
  if (v == null) return;
  const [key, val] = [v.slice(0, v.indexOf(":")), v.slice(v.indexOf(":") + 1)];
  if (key === "pic") {                              // 메모의 이미지: 업로드(파일 선택), 선택(설비 이미지 창의 라이브러리 목록), 삭제
    const name = "note:" + k;
    if (val === "up") { picName = name; $("colPicFile").click(); }
    else if (val === "pick") { $("colPicBtn").click(); colPicLibrary(name); }
    else {
      const r = await postJson("/api/collection/picture/delete", { name });
      if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
      await load(false);
      await loadHw();
      setStatus("메모의 이미지를 삭제했습니다");
    }
    return;
  }
  if (key === "side") {                             // 상위 시스템 메모의 자리
    if ((nt.side === "right" ? "right" : "left") !== val) hwRun({ op: "set_upper_note", note: k, side: val }, "자리를 바꿨습니다");
    return;
  }
  // 고르면 바로 반영하고 창은 그대로 둔다(2026-12-02 사용자 점검: 고를 때마다 닫혀 다시 열어야 했다). 바깥을 누르거나 Esc 로 닫는다
  // 저장이 끝나기 전에 다른 편집(글 수정 등)을 열었으면 다시 열지 않는다(다시 열면 초점을 빼앗아 글 칸이 닫혔다, 2026-12-02 Edge 점검)
  const mark = hwNoteShapeSeq = hwNoteShapeSeq + 1;
  const again = () => {
    if (hwNoteShapeSeq !== mark || hwPopEl || document.querySelector(".noteRich, .noteEdit") || !$("colDlg").open) return;
    const n2 = which === "note" ? (S.collection.notes || []).find((n) => n.id === k)
      : which === "obox" ? { ...((S.collection.office_style || {})[S.collection.office[k]] || {}), at: nt.at } : null;
    if (n2) hwNoteShape(which, k, n2, rect);
  };
  if ({ fill, border, edge, ink, size, round }[key] === val) { again(); return; }
  const ok = await hwRun(which === "note" ? { op: "set_note_shape", id: k, [key]: val } : which === "obox" ? { op: "set_office_style", index: k, [key]: val }
    : { op: "set_note_shape", which, note: k, [key]: val }, which === "obox" ? "외곽선을 바꿨습니다" : "메모 형태를 바꿨습니다");
  // 사용자가 직접 고른 빨간색은 막지 않고 메모 바로 옆에 작게 알린다(2026-12-02 사용자 결정. 도구가 스스로 빨간색을 쓰지는 않는다)
  if (ok && /^#/.test(val) && isRed(val)) hwSideNote((which === "note" ? "note:" : which === "office" ? "onote:" : which === "obox" ? "office:" : "unote:") + k, RED_NOTE);
  if (ok) again();
}
// 선 형태(2026-12-07 사용자 지시: Figma 풀잎라인·담꽃의 선을 그릴 수 있게). 요소 잇는 선·지시선(ilink, 순번 k)과 상위 시스템 사이 기본 선
// (uline, 선이 닿는 아래 상위 시스템의 순번 k)의 종류(점선·실선), 굵기, 색, 화살표. 메모 형태 창과 같은 칸·같은 동작(고르면 바로 반영, 창은 그대로)
async function hwLineShape(which, k, rect) {
  const col = S.collection, id = which + ":" + k;
  const st = which === "ilink" ? (col.inner_links || [])[k] : (col.upper_lines || []).find((x) => x.fig === HW.mode && x.to === (col.upper || [])[k]) || {};
  if (!st) return;
  const cur = { line: st.line === "solid" ? "solid" : "dashed", w: st.w || (which === "uline" ? "thick" : "thin"), color: st.color || "",
    arrow: which === "ilink" ? (st.arrow === "both" ? "both" : st.arrow ? "end" : "") : st.arrow || "" };
  const hex = /^#/.test(cur.color);
  const v = await hwPop(rect, (box, close) => {
    const seg = (key, items, on) => "<div class=\"tabs\">" + items.map(([v, l]) => "<button type=\"button\" class=\"opt" + (on === v ? " on" : "")
      + "\" data-v=\"" + key + ":" + hwEsc(v) + "\">" + hwEsc(l) + "</button>").join("") + "</div>";
    box.innerHTML = "<h4>선 형태</h4><div class=\"shapeGrid\"><span></span><span class=\"hd\">종류</span><span class=\"hd\">색</span>"
      + "<span class=\"lb\">선</span>" + seg("line", [["dashed", "점선"], ["solid", "실선"]], cur.line) + "<span></span>"
      + "<span class=\"lb\">굵기</span>" + seg("w", [["thin", "가늘게"], ["thick", "굵게"]], cur.w) + "<span></span>"
      // 색: 기본(검정), 집계 선(신규·기존 장비 색을 따른다), 직접 고른 색(색 칸·HEX 칸)
      + "<span class=\"lb\">색</span>" + seg("color", [["", "기본"], ["trunk", "집계 선"]], hex ? "#" : cur.color)
      + "<div class=\"clr" + (hex ? " on" : "") + "\"><input type=\"color\" id=\"lineColorPick\" value=\"" + (hex ? cur.color : "#1f1f1f") + "\" aria-label=\"선 색\"></div>"
      + "<span class=\"lb\">화살표</span>" + seg("arrow", which === "ilink" ? [["", "없음"], ["end", "한쪽"], ["both", "양쪽"]]
        : [["", "없음"], ["start", "위"], ["end", "아래"], ["both", "양쪽"]], cur.arrow) + "<span></span></div>";
    box.classList.add("wide", "shape");
    for (const b of box.querySelectorAll("button.opt")) b.addEventListener("click", () => close(b.dataset.v));
    const cp = box.querySelector("#lineColorPick");
    cp.addEventListener("change", () => close("color:" + cp.value.toLowerCase()));
    setTimeout(() => { if (document.getElementById("lineColorPick")) hexInput("lineColorPick"); });
  });
  if (v == null) return;
  const [key, val] = [v.slice(0, v.indexOf(":")), v.slice(v.indexOf(":") + 1)];
  const mark = hwNoteShapeSeq = hwNoteShapeSeq + 1;
  const again = () => { if (hwNoteShapeSeq === mark && !hwPopEl && $("colDlg").open && hwSel.join() === id) hwLineShape(which, k, rect); };
  if (cur[key] === val) { again(); return; }
  const send = key === "arrow" && which === "ilink" ? (val === "end" ? true : val === "both" ? "both" : false) : val;
  const ok = await hwRun(which === "ilink" ? { op: "set_inner_link", index: k, [key]: send } : { op: "set_upper_line", fig: HW.mode, index: k, [key]: send }, "선 형태를 바꿨습니다");
  // 사용자가 직접 고른 빨간색은 막지 않고 선 바로 옆에 작게 알린다(메모 형태와 같다, 2026-12-02 사용자 결정)
  if (ok && /^#/.test(val) && isRed(val)) hwSideNote(id, RED_NOTE);
  if (ok) again();
}
function hwSideNote(id, text) {                      // 그림 상자 바로 옆의 작은 알림
  const node = $("hwSvg").querySelector('.hb[data-hw="' + id + '"]');
  if (node) sideNote(node, text);
}
// 공정 안 요소 잇기(2026-12-02 사용자 결정, docs/hw_inner_links.md 4장 가): '수정' 창에서 Shift 로 상자 두 개를 고르면 "선으로 잇기".
// 두 상자 모두 이을 수 있는 요소(key)이고 같은 틀(그룹 틀·공정 공간) 안이어야 한다(다른 공정 사이는 공정 순서 선)
function hwLinkHome(b) {                             // 상자가 든 그룹 틀·공정 공간(구역·라인 틀은 거쳐 올라간다)
  if (b && /^upper:\d+$/.test(b.id)) return "upper";   // 상위 시스템끼리도 잇는다(2026-12-07: 기본 선을 숨기고 화살표 둘로 대신 그린다)
  let f = b && b.frame, n = 0;
  while (f && n++ < 5) {
    if (/^(pframe|frame):/.test(f)) return f;
    const p = HW.boxes.find((x) => x.id === f);
    f = p && p.frame;
  }
  return null;
}
function hwLinkPair() {
  if (!(board === "hw" && hwInDialog()) || hwSel.length !== 2) return null;
  const [a, b] = hwSel.map((id) => HW.boxes.find((x) => x.id === id));
  if (!a || !b || !a.key || !b.key || !hwLinkHome(a) || hwLinkHome(a) !== hwLinkHome(b)) return null;
  return [a, b];
}
function hwLinkMini() {
  const pair = hwLinkPair();
  if (!pair) return;
  const node = $("hwSvg").querySelector('.hb[data-hw="' + pair[1].id + '"]');
  const done = (S.collection.inner_links || []).some((x) => x.fig === HW.mode && [x.from, x.to].sort().join() === [pair[0].key, pair[1].key].sort().join());
  if (node && !done) hwMiniBar(node, [["선으로 잇기", "먼저 선택한 상자에서 나중 상자로 잇습니다",
    () => hwRun({ op: "add_inner_link", fig: HW.mode, from: pair[0].key, to: pair[1].key }, "선으로 이었습니다")]]);
}
// ---- 도면에서 추가하는 메모(2026-12-02 사용자 지시, docs/hw_notes.md) ----
let colNotePlace = false, hwLinkFrom = null, colNoteHint = null;
function colHint(text) {                             // 미리 보기 머리의 안내를 잠시 바꾸고(null 이면) 되돌린다
  if (text != null) { if (colNoteHint == null) colNoteHint = $("colPrevNote").textContent; $("colPrevNote").textContent = text; }
  else if (colNoteHint != null) { $("colPrevNote").textContent = colNoteHint; colNoteHint = null; }
}
function colNotePlaceSet(on) {
  colNotePlace = on;
  $("hwStage").classList.toggle("notePlace", on);
  colHint(on ? "메모를 둘 자리를 누르십시오(Esc로 그만둡니다)" : null);
}
function hwLinkStart(id) {
  hwLinkFrom = id; hwCloseMini();
  $("hwStage").classList.add("linkPick");
  colHint("지시선으로 이을 상자를 누르십시오(Esc로 그만둡니다)");
}
function hwLinkEnd() {
  hwLinkFrom = null;
  $("hwStage").classList.remove("linkPick");
  colHint(null);
}
$("colNoteAdd").addEventListener("click", () => {
  if (colRevertMode) colRevertSet(false);
  if (!colMoveShown) setColTab(colTab, true);       // 저장 전 미리 보기면 저장하고 작업판 그림으로
  hwSel = []; hwCloseMini(); drawHw();
  colNotePlaceSet(true);
});
// 그룹(2026-12-02 사용자 지시, 이름 '그룹 / 그룹 해제'): 그림별 obj_groups. 그룹에 든 상자를 누르면 그룹 전체를 고르고 함께 옮긴다
// 수집 그룹은 기본으로 그룹이다(2026-12-04 사용자 지시: 그룹으로 생성한 것은 기본으로 그룹 기능을 적용). 그 수집 그룹의 상자(틀, 집계 장치,
// 데이터 항목, PLC, 대상 설비, 입력 장치 등)를 함께 고르고 옮긴다. '그룹 해제'하면 obj_ungrouped 에 남는다. 사람이 묶은 그룹에 든 상자는 그쪽을 따른다.
// 그룹 안 상자 하나는 두 번 눌러 고른다(hwDown)
function hwGroupKeys(ids) {                         // 고른 상자 → 그룹 열쇠(그림·명칭 조각은 그 상자로, 열쇠 없는 선 표기·범례 등은 뺀다)
  return [...new Set(ids.map((id) => (HW.boxes.find((b) => b.id === id.split("#")[0]) || {}).key).filter(Boolean))];
}
function hwBoxGid(b) {                              // 상자가 속한 수집 그룹 id(없으면 "")
  const m = /^(?:group:([^/#]+)\/|frame:([^/#:]+)$|manual:([^/#]+)$)/.exec(b.id);
  return m ? m[1] || m[2] || m[3] : "";
}
function hwObjGroups() {                            // 지금 그림의 그룹 [{ids, keys, gid?}]: 사람이 묶은 그룹, 그다음 수집 그룹의 기본 그룹
  const col = S.collection, fig = HW.mode;
  const out = (col.obj_groups || []).filter((g) => g.fig === fig)
    .map((g) => ({ keys: g.keys, ids: HW.boxes.filter((b) => g.keys.includes(b.key)).map((b) => b.id) }));
  const used = new Set(out.flatMap((g) => g.ids));
  const off = new Set((col.obj_ungrouped || []).filter((x) => x.fig === fig).map((x) => x.gid));
  const by = {};
  for (const b of HW.boxes) {
    const gid = b.id.includes("#") || used.has(b.id) ? "" : hwBoxGid(b);
    if (gid && !off.has(gid)) (by[gid] = by[gid] || []).push(b);
  }
  for (const [gid, bs] of Object.entries(by)) if (bs.length >= 2) out.push({ gid, ids: bs.map((b) => b.id), keys: bs.map((b) => b.key).filter(Boolean) });
  return out;
}
function hwGroupExpand(ids) {
  const groups = hwObjGroups(), out = new Set(ids);
  for (const id of ids) {
    const g = groups.find((x) => x.ids.includes(id.split("#")[0]));
    // 수집 그룹의 틀은 틀만 고른다(틀 크기·한 틀로 묶기 도구. 틀을 옮기면 든 상자는 서버가 함께 옮긴다, hw_canvas.move)
    if (g && !(g.gid && hwIsFrame(id))) for (const x of g.ids) out.add(x);
  }
  return [...out];
}
function hwMultiMini() {                             // 둘 이상 고른 상자: 선으로 잇기(같은 틀의 두 상자), 그룹 또는 그룹 해제
  if (!(board === "hw" && hwInDialog()) || hwSel.length < 2 || colRevertMode) return;
  // 범위로 고르면 설비의 그림·명칭 조각과 선 표기(OPC-UA 등)가 함께 골라진다. 그것 때문에 '그룹'이 뜨지 않았다(2026-12-02 사용자 지적):
  // 조각은 그 상자로 보고, 묶을 수 없는 것은 빼고 묶을 수 있는 상자가 둘 이상이면 띄운다
  const keys = hwGroupKeys(hwSel), base = [...new Set(hwSel.map((id) => id.split("#")[0]))];
  const btn = [], pair = hwLinkPair();
  if (pair && !(S.collection.inner_links || []).some((x) => x.fig === HW.mode && [x.from, x.to].sort().join() === [pair[0].key, pair[1].key].sort().join()))
    btn.push(["선으로 잇기", "먼저 선택한 상자에서 나중 상자로 잇습니다", () => hwRun({ op: "add_inner_link", fig: HW.mode, from: pair[0].key, to: pair[1].key }, "선으로 이었습니다")]);
  const grp = hwObjGroups().find((g) => g.ids.length === base.length && g.ids.every((x) => base.includes(x)));
  // 해제한 수집 그룹의 상자만 골랐으면 '그룹'은 그 수집 그룹을 다시 기본 그룹으로 한다
  const gids = new Set(base.map((id) => hwBoxGid(HW.boxes.find((b) => b.id === id) || { id: "" })));
  const offGid = gids.size === 1 && [...gids][0] && (S.collection.obj_ungrouped || []).some((x) => x.fig === HW.mode && x.gid === [...gids][0]) ? [...gids][0] : "";
  if (grp) btn.push(["그룹 해제", "묶은 상자를 따로 선택하고 옮깁니다", () => hwRun(grp.gid ? { op: "remove_obj_group", fig: HW.mode, gid: grp.gid }
    : { op: "remove_obj_group", fig: HW.mode, key: grp.keys[0] }, "그룹을 해제했습니다")]);
  else if (offGid) btn.push(["그룹", "함께 선택하고 함께 옮깁니다", () => hwRun({ op: "add_obj_group", fig: HW.mode, gid: offGid }, "그룹으로 묶었습니다")]);
  else if (keys.length >= 2) btn.push(["그룹", "함께 선택하고 함께 옮깁니다", () => hwRun({ op: "add_obj_group", fig: HW.mode, keys }, "그룹으로 묶었습니다")]);
  // 끌어 고른 것에 수집 그룹이 둘 이상이면 "틀로 묶기"(2026-12-04 사용자 지시: '모든 그룹 한 틀로' 대신). 그룹별 그림의 라인 묶음(merge_groups)
  const many = [...new Set(base.map((id) => hwBoxGid(HW.boxes.find((b) => b.id === id) || { id: "" })))]
    .filter((g) => g && hwGroup(g) && !manualBox(hwGroup(g)));
  if (HW.mode !== "process" && many.length >= 2 && !hwSameBox(many))
    btn.push(["틀로 묶기", "고른 그룹들을 틀 하나로 묶습니다", () => hwRun({ op: "merge_groups", ids: many }, "틀로 묶었습니다")]);
  // 복제(2026-12-07): 연결 기기와 메모만 골랐으면(외곽선 + 메모를 묶은 그룹 등) 하나씩 더 만든다(33_hw_canvas.js)
  if (hwCanvasOn() && hwCopyKeys(hwSel)) btn.push(["복제", "고른 기기·메모를 하나씩 더 놓습니다", () => hwCanvasCopy(hwSel)]);
  const node = $("hwSvg").querySelector('.hb[data-hw="' + hwSel[hwSel.length - 1] + '"]');
  if (node && btn.length) hwMiniBar(node, btn);
}
// 메모 글 편집(2026-12-02 사용자 결정: 고른 글자만 색·굵게). 메모 위에 같은 크기의 편집 칸을 겹치고 그 위에 색 막대를 둔다.
// 줄마다 기본 색·굵기(옆 상자는 첫 줄 굵게, 다음 줄 파랑, 노란 메모는 굵게)와 다른 글자만 spans 로 저장한다. Ctrl+Enter·다른 곳 누르기 저장, Esc 취소
const NOTE_SWATCHES = [["#262626", "검정"], ["#2e75b6", "파랑"], ["#3e8e41", "초록"], ["#ed7d31", "주황"], ["#7030a0", "보라"]];
function noteBase(nt, j) {                           // 그 줄의 기본 글자 색·굵게(그림 hw_diagram 과 같다)
  const memo = nt.style !== "box", shaped = "fill" in nt || "border" in nt;
  return { c: (nt.ink || (j === 0 || memo ? "#262626" : "#2e75b6")).toLowerCase(), b: nt.size ? (memo && !shaped) : (!memo ? j === 0 : !shaped) };
}
const rgbHex = (s) => { const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(s || ""); return m ? "#" + [m[1], m[2], m[3]].map((v) => (+v).toString(16).padStart(2, "0")).join("") : ""; };
function noteRichHtml(nt) {
  return nt.lines.map((t, j) => {
    const base = noteBase(nt, j), sp = (nt.spans || []).filter((s) => s.l === j), cs = [...t].map(() => ({}));
    for (const s of sp) for (let i = s.s; i < Math.min(s.e, t.length); i++) { if (s.c) cs[i].c = s.c; if (s.b) cs[i].b = true; }
    let html = "", i = 0;
    while (i < t.length) {
      let k = i + 1;
      while (k < t.length && cs[k].c === cs[i].c && !!cs[k].b === !!cs[i].b) k++;
      const st = (cs[i].c ? "color:" + cs[i].c + ";" : "") + (cs[i].b ? "font-weight:700;" : "");
      html += st ? "<span style=\"" + st + "\">" + hwEsc(t.slice(i, k)) + "</span>" : hwEsc(t.slice(i, k));
      i = k;
    }
    return "<div style=\"color:" + base.c + ";font-weight:" + (base.b ? 700 : 400) + "\">" + (html || "<br>") + "</div>";
  }).join("");
}
function noteRichRead(ed, nt) {                      // 편집 칸 → {lines, spans}(앞뒤 빈칸을 뺀 줄 기준 위치)
  const raw = [];
  let cur = null;
  const visit = (n) => {
    if (n.nodeType === 3) {                          // 편집 칸은 pre-wrap 이라 Shift+Enter 가 줄바꿈 글자로 들어온다: 줄을 나눈다(2026-12-03)
      const cs = getComputedStyle(n.parentElement);
      n.nodeValue.split("\n").forEach((t, i) => {
        if (i) cur = null;
        if (!cur) { cur = []; raw.push(cur); }
        cur.push({ t, c: rgbHex(cs.color), b: +cs.fontWeight >= 600 });
      });
      return;
    }
    if (n.nodeName === "BR") { if (!cur) { cur = []; raw.push(cur); } cur = null; return; }
    const block = /^(DIV|P)$/.test(n.nodeName);
    if (block) cur = null;
    for (const c of n.childNodes) visit(c);
    if (block) cur = null;
  };
  for (const c of ed.childNodes) visit(c);
  const lines = [], spans = [];
  for (const runs of raw) {
    const text = runs.map((r) => r.t).join("").replace(/ /g, " "), lead = text.length - text.trimStart().length, line = text.trim();
    if (!line) continue;
    const j = lines.length, base = noteBase(nt, j);
    let pos = -lead;
    for (const r of runs) {
      const s = Math.max(0, pos), e = Math.min(line.length, pos + r.t.length);
      pos += r.t.length;
      if (e <= s) continue;
      const sp = { l: j, s, e };
      if (r.c && r.c !== base.c) sp.c = r.c;
      if (r.b && !base.b) sp.b = true;
      if (sp.c || sp.b) spans.push(sp);
    }
    lines.push(line);
  }
  return { lines, spans };
}
function hwNoteRich(id, nt) {
  const node = $("hwSvg").querySelector('.hb[data-hw="' + id + '"]'), m = $("hwSvg").getScreenCTM();
  if (!node || !m) return;
  hwCloseMini(); hwClosePop(); hwNoteShapeSeq++;   // 메모 형태 창은 고른 뒤에도 열려 있으므로 글 수정을 열 때 닫고, 다시 열리지 않게 한다
  const host = document.querySelector("dialog[open]") || document.body, r = node.getBoundingClientRect();
  const ed = document.createElement("div"), bar = document.createElement("div");
  ed.className = "noteRich"; ed.contentEditable = "true"; ed.spellcheck = false; ed.innerHTML = noteRichHtml(nt);
  ed.title = "글을 선택해 색·굵게, Ctrl+Enter 저장";
  const bg = nt.fill && nt.fill !== "none" ? nt.fill : nt.fill === "none" || nt.style === "box" ? "#ffffff" : "#fff200";
  Object.assign(ed.style, { left: r.left + "px", top: r.top + "px", width: Math.max(160, r.width) + "px", minHeight: Math.max(48, r.height) + "px",
    fontSize: Math.max(11, (nt.size || 26) * m.a) + "px", background: bg, borderRadius: nt.round === true ? "10px" : "0",
    color: noteBase(nt, 0).c });                     // 새로 적는 줄도 메모의 기본 글자색(색 범위로 저장하지 않게)
  bar.className = "noteBar";
  bar.innerHTML = "<span class=\"lbl\">선택한 글자</span>" + NOTE_SWATCHES.map(([c, l]) => "<button type=\"button\" class=\"sw\" data-c=\"" + c + "\" title=\"" + l + "\" style=\"background:" + c + "\"></button>").join("")
    + "<input type=\"text\" class=\"hexIn\" maxlength=\"7\" spellcheck=\"false\" placeholder=\"#RRGGBB\" title=\"다른 색(HEX, Enter)\" aria-label=\"다른 색\">"
    + "<button type=\"button\" data-c=\"\" title=\"줄의 기본 색으로\">기본</button>"
    + "<button type=\"button\" data-bold=\"1\" title=\"굵게(다시 누르면 풂)\"><b>굵게</b></button>";
  host.append(ed, bar);
  const placeBar = () => { const e = ed.getBoundingClientRect(), w = bar.getBoundingClientRect(); bar.style.left = Math.max(8, e.left) + "px"; bar.style.top = Math.max(8, e.top - w.height - 6) + "px"; };
  placeBar();
  ed.focus();
  document.getSelection().selectAllChildren(ed);
  let saved = null, done = false;
  const keep = () => { const s = document.getSelection(); if (s.rangeCount && ed.contains(s.anchorNode)) saved = s.getRangeAt(0).cloneRange(); };
  const restore = () => { ed.focus(); if (saved) { const s = document.getSelection(); s.removeAllRanges(); s.addRange(saved); } };
  const color = (c) => {
    restore();
    document.execCommand("styleWithCSS", false, true);
    if (c) document.execCommand("foreColor", false, c);
    else {                                           // 기본: 고른 글자의 색을 그 줄의 기본 색으로
      const s = document.getSelection(), div = s.anchorNode && (s.anchorNode.nodeType === 3 ? s.anchorNode.parentElement : s.anchorNode).closest(".noteRich > div");
      document.execCommand("foreColor", false, div ? rgbHex(getComputedStyle(div).color) : "#262626");
    }
    keep();
  };
  for (const b of bar.querySelectorAll("button")) {
    b.addEventListener("pointerdown", (e) => e.preventDefault());   // 편집 칸의 고른 글자를 지키게 누름으로 초점을 옮기지 않는다
    b.addEventListener("click", () => { if (b.dataset.bold) { restore(); document.execCommand("bold"); keep(); } else color(b.dataset.c); });
  }
  const hex = bar.querySelector("input.hexIn");
  hex.addEventListener("keydown", (e) => {          // HEX 를 적고 Enter(설비 색상 창의 HEX 칸과 같은 규칙, 틀린 값은 그대로 둔다)
    e.stopPropagation();
    if (e.key === "Escape") { e.preventDefault(); finish(false); return; }
    if (e.key !== "Enter") return;
    e.preventDefault();
    let v = hex.value.trim().toUpperCase().replace(/^#?/, "#");
    if (/^#[0-9A-F]{3}$/.test(v)) v = "#" + [...v.slice(1)].map((h) => h + h).join("");
    if (!HEX_RE.test(v)) { hex.select(); return; }
    hex.value = v;
    color(v.toLowerCase());
  });
  ed.addEventListener("keyup", keep);
  ed.addEventListener("mouseup", keep);
  ed.addEventListener("input", placeBar);
  const outside = (e) => { if (!ed.contains(e.target) && !bar.contains(e.target)) finish(true); };
  document.addEventListener("pointerdown", outside, true);
  const finish = (save) => {
    if (done) return;
    done = true;
    document.removeEventListener("pointerdown", outside, true);
    const v = noteRichRead(ed, nt);
    ed.remove(); bar.remove();
    if (save && v.lines.length && JSON.stringify(v) !== JSON.stringify({ lines: nt.lines, spans: nt.spans || [] }))
      hwRun({ op: "set_note", id: nt.id, lines: v.lines, spans: v.spans }, "글을 수정했습니다");
  };
  ed.addEventListener("keydown", (e) => {
    e.stopPropagation();                             // 작업판의 방향키·Delete 등이 받지 않게
    if (e.key === "Escape") { e.preventDefault(); finish(false); }
    else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); finish(true); }
  });
  ed.addEventListener("focusout", (e) => { if (!bar.contains(e.relatedTarget)) setTimeout(() => { if (!bar.contains(document.activeElement) && document.activeElement !== ed) finish(true); }, 0); });
  hwNoteRich.finish = finish;                        // 점검·다른 곳에서 마칠 때
}
// 메모 관리 창(2026-12-02 사용자 지시): 메모마다 글, 그림, 형태, 지시선(이은 상자, 지우기), 삭제
const NOTE_FIG = { group: "그룹별", process: "공정별" };
function noteShapeText(nt) {
  const r = nt.round === true ? "둥글게" : "각지게";
  const fill = nt.fill === "none" ? "배경 없음" : nt.fill ? "배경 " + nt.fill : "";
  const bd = { none: "외곽선 없음", dashed: "외곽선 점선", solid: "외곽선 실선" }[nt.border] || "";
  return [nt.style === "box" ? "옆 상자 모양" : "메모", r, fill, bd, nt.size ? "글자 " + nt.size : "", (nt.spans || []).length ? "글 일부 색" : "",
    (S.collection.pictures || {})["note:" + nt.id] ? "이미지" : ""].filter(Boolean).join(" · ");
}
function noteLinkLabel(key) {
  const b = HW && HW.boxes.find((x) => x.key === key);
  if (b) return b.label;
  const m = /^(upper|office):(.+)$/.exec(key);
  return m ? hwEqName(m[1] === "office" ? officeBase(m[2]) : m[2]) : key;
}
// 지우는 동안 목록을 막는다: 지운 줄은 바로 빼고, 서버 처리(저장·다시 읽기)가 끝나 목록을 다시 그릴 때까지 다른 줄을 누르지 못하게 한다
// (2026-12-03 사용자 점검: 늦게 다시 그려져 줄이 밀리고, 다음 누름이 다른 메모를 지우려 했다)
function noteMgrBusy(row) {
  row.remove();
  $("noteMgrTbl").inert = true;
}
function drawNoteMgr() {
  const tb = document.querySelector("#noteMgrTbl tbody"), notes = S.collection.notes || [];
  $("noteMgrTbl").inert = false;
  tb.innerHTML = "";
  $("noteMgrEmpty").hidden = notes.length > 0;
  $("noteMgrTbl").hidden = !notes.length;
  notes.forEach((nt, i) => {
    const tr = tb.insertRow(), key = "note:" + nt.id;
    tr.insertCell().textContent = i + 1;
    const td = tr.insertCell(); td.className = "txt";
    const sel = document.createElement("button");
    sel.type = "button"; sel.textContent = nt.lines[0] + (nt.lines.length > 1 ? " 외 " + (nt.lines.length - 1) + "줄" : ""); sel.title = nt.lines.join("\n");
    sel.addEventListener("click", () => {
      const fig = HW && HW.mode;
      if (!(nt.pos || {})[fig]) { $("noteMgrMsg").textContent = "이 메모는 " + Object.keys(nt.pos).map((f) => NOTE_FIG[f]).join("·") + " 그림에 있습니다."; return; }
      $("noteMgrDlg").close();
      hwSel = [key]; drawHw();
      const n = $("hwSvg").querySelector('.hb[data-hw="' + key + '"]');
      if (n) { n.scrollIntoView({ block: "center", inline: "center" }); hwDialogMini(key); }
    });
    td.append(sel);
    tr.insertCell().textContent = Object.keys(nt.pos).map((f) => NOTE_FIG[f]).join(", ");
    tr.insertCell().textContent = noteShapeText(nt);
    const lk = tr.insertCell();
    (S.collection.inner_links || []).forEach((x, k) => {
      if (x.from !== key && x.to !== key) return;
      const s = document.createElement("span"), del = document.createElement("button");
      s.className = "lk"; s.textContent = noteLinkLabel(x.from === key ? x.to : x.from) + (Object.keys(nt.pos).length > 1 ? "(" + NOTE_FIG[x.fig] + ")" : "");
      del.type = "button"; del.textContent = "×"; del.title = "이 지시선을 삭제합니다";
      del.addEventListener("click", async () => {
        // 창에 저장하지 않은 수정이 있으면 먼저 저장한다(그때 선 목록이 정리되어 순번이 바뀔 수 있다). 지울 선은 그 뒤 고치는 구성에서
        // 같은 끝과 그림으로 다시 찾는다(2026-12-02 점검: 순번으로 가리켜 다른 선이 지워질 수 있었다)
        if (board === "hw" && hwInDialog() && $("colDlg").open && colDirty() && !(await colSyncSaved())) return;
        const j = ((S.collection || {}).inner_links || []).findIndex((y) => y.from === x.from && y.to === x.to && y.fig === x.fig);
        if (j < 0) { drawNoteMgr(); return; }
        noteMgrBusy(s);
        await hwRun({ op: "remove_inner_link", index: j }, "지시선을 삭제했습니다");
        drawNoteMgr();
      });
      s.append(del); lk.append(s);
    });
    if (!lk.childNodes.length) lk.textContent = "없음";
    const act = tr.insertCell(), rm = document.createElement("button");
    rm.type = "button"; rm.className = "danger"; rm.textContent = "삭제"; rm.title = "이 메모를 삭제합니다";
    rm.addEventListener("click", async () => {
      if (!await ask("메모 '" + nt.lines.join(" ") + "'을(를) 삭제하시겠습니까? 이은 지시선도 함께 삭제됩니다.")) return;
      noteMgrBusy(tr);
      await hwRun({ op: "remove_note", id: nt.id }, "메모를 삭제했습니다");
      drawNoteMgr();
    });
    act.append(rm);
  });
}
$("colNoteMgr").addEventListener("click", () => { $("noteMgrMsg").textContent = ""; drawNoteMgr(); $("noteMgrDlg").showModal(); });
$("noteMgrClose").addEventListener("click", () => $("noteMgrDlg").close());
function hwDialogMini(id) {
  const node = $("hwSvg").querySelector('.hb[data-hw="' + id + '"]');
  if (!node || !HW) return;
  const btn = hwBoxActions(id);
  if (!btn.length) return;
  hwMiniFor = id;
  hwMiniBar(node, btn);
}
function hwShowMini() {
  hwCloseMini();
  if (colRevertMode) return;                       // 원복할 상자를 고르는 동안은 도구줄을 띄우지 않는다
  if (board === "collect") return;                 // 집계 원은 '수정' 창에서 고친다(2026-11-26 사용자 요청)
  if (board === "hw" && hwInDialog()) {            // 위치 탭: 누른 상자의 도구줄만 다시 띄운다(화면 이동·다시 그리기)
    if (hwZoneMiniFor && hwZoneMiniFor === hwSel.join()) { hwZoneMini(); return; }   // 고른 틀이 그대로면 틀 도구줄을 다시
    if (hwSel.length > 1 && !hwFramePick() && !hwMoving && !hwLinkFrom && !colNotePlace) { hwMultiMini(); return; }   // 여럿: 그룹·그룹 해제(다시 그려도 다시 띄운다)
    if (hwMiniFor && !hwMoving && hwSel.length === 1 && hwSel[0] === hwMiniFor) hwDialogMini(hwMiniFor);
    return;
  }
}
