// 설비 전체(설치 위치, 카드, 꺾이는 점)를 옮긴다.
function moveItem(it, dx, dy) {
  it.x += dx; it.y += dy;
  if (it.cx != null) { it.cx += dx; it.cy += dy; }
  if (it.bends) it.bends = it.bends.map(([x, y]) => [x + dx, y + dy]);
}
// 끝점(카드 또는 설치 지점)을 옮길 때 이웃한 꺾이는 점도 같은 축으로 따라가게 해 선이 직각을 유지하게 한다.
function followBend(it, end, ox, oy, dx, dy) {
  if (!it.bends || !it.bends.length) return;
  const b = it.bends[end === "card" ? 0 : it.bends.length - 1];
  if (b[0] === ox) b[0] += dx; else if (b[1] === oy) b[1] += dy;
}
// 곧은 지시선(꺾이는 점을 정했는데 비었거나 한 줄 위에만 있는 선, 자동 배치가 `bends: []`로 남긴다)의 끝을 옮기면 선이 비스듬해졌다
// (2026-11-26 사용자 발견: 꺾이는 점이 하나도 없는 선은 카드를 옮겨도 꼭짓점이 생기지 않았다). 옮기기 전 선의 방향을 보고 옮긴 뒤 꺾이는 점을
// 새로 만든다: 가로 선은 가로-세로-가로, 세로 선은 세로-가로-세로. 옮긴 뒤에도 한 줄 위면 곧은 선으로 둔다. 자동 선(bends 없음)은 그대로 둔다.
function straightAxis(it) {
  if (!it.bends) return null;
  const pts = routeOf(it);
  if (pts.every((p) => p[0] === pts[0][0])) return "v";
  if (pts.every((p) => p[1] === pts[0][1])) return "h";
  return null;
}
function rebend(it, axis) {
  const c = cardPos(it);
  if (c.x === it.x || c.y === it.y) { it.bends = []; return; }
  if (axis === "h") { const m = Math.round((c.x + it.x) / 2); it.bends = [[m, c.y], [m, it.y]]; }
  else { const m = Math.round((c.y + it.y) / 2); it.bends = [[c.x, m], [it.x, m]]; }
}
// 지시선은 가로·세로 토막만 쓴다(2026-11-27 사용자 요청: 자동 배치가 남긴 비스듬한 선의 카드를 끌면 꺾이지 않고 비스듬한 채로
// 따라왔다. 꺾이는 점이 비었는데 카드와 지점이 한 줄 위에 있지 않은 선이었다). 끝을 옮긴 뒤 비스듬한 토막이 있으면 꺾이는 점을 새로 만든다.
function orthoRoute(it) {
  const p = routeOf(it);
  return p.every((a, k) => k === 0 || a[0] === p[k - 1][0] || a[1] === p[k - 1][1]);
}
// 새로 꺾을 방향: 카드가 도면 위·아래 밖이면 세로로, 왼쪽·오른쪽 밖이면 가로로 나간다. 도면 안이면 더 먼 쪽으로 나간다.
function leaderAxis(it) {
  const c = cardPos(it), d = S && S.drawing, W = d ? d.w : Infinity, H = d ? d.h : Infinity;
  if (c.y < 0 || c.y > H) return "v";
  if (c.x < 0 || c.x > W) return "h";
  return Math.abs(c.y - it.y) >= Math.abs(c.x - it.x) ? "v" : "h";
}
function keepOrtho(it) { if (it.bends && !orthoRoute(it)) rebend(it, leaderAxis(it)); }
function moveCard(it, dx, dy) {
  const ax = straightAxis(it), [ox, oy] = [it.cx, it.cy];
  it.cx += dx; it.cy += dy;
  if (ax) rebend(it, ax); else { followBend(it, "card", ox, oy, dx, dy); keepOrtho(it); }
}
function moveAnchor(it, dx, dy) {
  const ax = straightAxis(it), [ox, oy] = [it.x, it.y];
  it.x += dx; it.y += dy;
  if (ax) rebend(it, ax); else { followBend(it, "anchor", ox, oy, dx, dy); keepOrtho(it); }
}
// 화면에 대표로 보이는 것을 옮긴다: 카드 방식에서 카드를 뗀 설비는 카드만, 그 밖에는 설비 전체.
function moveShown(it, dx, dy) { if (isCard() && it.cx != null) moveCard(it, dx, dy); else moveItem(it, dx, dy); }
// 선의 k 번째 토막을 직각 방향으로 옮긴다. 카드나 설치 지점에 붙은 토막이면 꺾이는 점을 하나 더 넣어 끝을 붙여 둔다.
function moveSegment(it, k, dx, dy) {
  const pts = routeOf(it);
  const [a, b] = [pts[k], pts[k + 1]];
  const horiz = Math.abs(b[0] - a[0]) >= Math.abs(b[1] - a[1]);
  if (k === 0) { pts.splice(1, 0, [a[0], a[1]]); k += 1; }
  if (k + 1 === pts.length - 1) pts.splice(pts.length - 1, 0, [pts[pts.length - 1][0], pts[pts.length - 1][1]]);
  for (const j of [k, k + 1]) { if (horiz) pts[j][1] += dy; else pts[j][0] += dx; }
  it.bends = pts.slice(1, -1);
  keepOrtho(it);                                  // 비스듬한 토막(이전 자료)을 끌었으면 직각으로 다시 꺾는다
}
// 꺾이는 점 정리: 겹친 점과 한 줄 위에 있는 가운데 점을 지운다(끝점은 지우지 않는다).
function tidyBends(it) {
  if (!it.bends) return;
  let pts = routeOf(it), changedAny = true;
  while (changedAny) {
    changedAny = false;
    for (let j = 1; j < pts.length - 1; j++) {
      const [p, q, r] = [pts[j - 1], pts[j], pts[j + 1]];
      const same = (q[0] === p[0] && q[1] === p[1]) || (q[0] === r[0] && q[1] === r[1]);
      if (same || (p[0] === q[0] && q[0] === r[0]) || (p[1] === q[1] && q[1] === r[1])) { pts.splice(j, 1); changedAny = true; break; }
    }
  }
  it.bends = pts.slice(1, -1);
}
// 지시선 병합(2026-11-20 사용자 요청): 고른 설비들의 지시선에서 같은 방향·같은 색이고 길이 방향으로 겹치며 서로 카드 한 변
// 이내로 가까운 토막을 묶어 한 줄(묶음의 가운데 값) 위로 옮긴다. 카드는 그대로 둔다. 같은 줄의 토막은 drawLeader 가 한 줄로 그린다.
function leaderSegments(list) {
  const out = [];
  for (const it of list) {
    const pts = routeOf(it);
    for (let k = 0; k + 1 < pts.length; k++) {
      const [a, b] = [pts[k], pts[k + 1]];
      const h = a[1] === b[1] && a[0] !== b[0], v = a[0] === b[0] && a[1] !== b[1];
      if (!h && !v) continue;                       // 길이가 없거나 비스듬한 토막(이전 자료)은 묶지 않는다
      const [p, q] = h ? [a[0], b[0]] : [a[1], b[1]];
      out.push({ it, k, h, c: h ? a[1] : a[0], lo: Math.min(p, q), hi: Math.max(p, q) });
    }
  }
  return out;
}
function mergeLeaders() {
  const list = selItems().map((i) => S.layout.items[i]).filter((it) => it.cx != null);
  const segs = leaderSegments(list), tol = cardSize();
  const root = segs.map((_, i) => i);
  const find = (i) => (root[i] === i ? i : (root[i] = find(root[i])));
  for (let i = 0; i < segs.length; i++) for (let j = i + 1; j < segs.length; j++) {
    const [p, q] = [segs[i], segs[j]];
    if (p.it === q.it || p.h !== q.h || p.it.kind !== q.it.kind) continue;     // 다른 색(신규·기존)은 합치지 않는다
    if (Math.abs(p.c - q.c) <= tol && Math.min(p.hi, q.hi) - Math.max(p.lo, q.lo) > 0) root[find(i)] = find(j);
  }
  const groups = new Map();
  segs.forEach((s, i) => { const r = find(i); if (!groups.has(r)) groups.set(r, []); groups.get(r).push(s); });
  const moves = new Map();                          // 설비 -> [{k, h, d}]
  let merged = 0;
  for (const g of groups.values()) {
    if (g.length < 2) continue;
    merged++;
    const cs = g.map((s) => s.c).sort((a, b) => a - b), target = cs[(cs.length - 1) >> 1];
    for (const s of g) if (s.c !== target) { if (!moves.has(s.it)) moves.set(s.it, []); moves.get(s.it).push({ k: s.k, h: s.h, d: target - s.c }); }
  }
  if (!merged) { setStatus("겹친 지시선이 없습니다. 같은 색 지시선이 나란히 겹친 설비를 선택하십시오", true); return; }
  for (const [it, ms] of moves) {
    ms.sort((a, b) => b.k - a.k);                   // 뒤 토막부터 옮긴다(앞 토막을 옮기며 꺾이는 점이 늘어도 번호가 어긋나지 않게)
    for (const m of ms) moveSegment(it, m.k, m.h ? 0 : m.d, m.h ? m.d : 0);
    tidyBends(it);
  }
  changed();
  setStatus("지시선 " + merged + "곳을 한 줄로 병합했습니다");
}
function alignItems(axis) {
  const list = selItems().map((i) => S.layout.items[i]);
  const target = Math.min(...list.map((it) => shown(it)[axis]));
  for (const it of list) { const d = target - shown(it)[axis]; moveShown(it, axis === "x" ? d : 0, axis === "y" ? d : 0); }
  changed();
}
function spreadItems(axis) {
  const list = selItems().map((i) => S.layout.items[i]).sort((a, b) => shown(a)[axis] - shown(b)[axis]);
  if (list.length < 3) { setStatus("간격 맞춤은 설비를 3개 이상 선택해야 합니다", "guide"); return; }
  const first = shown(list[0])[axis], step = (shown(list[list.length - 1])[axis] - first) / (list.length - 1);
  list.forEach((it, k) => { const d = Math.round(first + step * k) - shown(it)[axis]; moveShown(it, axis === "x" ? d : 0, axis === "y" ? d : 0); });
  changed();
}
function copySelected() {
  const picked = selItems();
  if (!picked.length) return;
  clipboard = picked.map((i) => JSON.parse(JSON.stringify(S.layout.items[i])));
  pasteCount = 0;
  setStatus("설비 " + clipboard.length + "개를 복사했습니다");
}
function pasteItems() {
  if (!clipboard.length || !S.drawing) return;
  pasteCount += 1;
  const d = Math.round(cardSize() / 2) * pasteCount;       // 붙여 넣을 때마다 조금씩 비켜 배치하는다
  const known = new Set(S.equipment.map((e) => e.id));
  const added = [];
  let skipped = 0;
  for (const src of clipboard) {
    if (!known.has(src.eq)) continue;                       // 복사한 뒤 삭제된 설비
    if (remaining(src.eq, src.kind) <= 0) { skipped += 1; continue; }   // 수량이 찬 설비는 붙여 넣지 않는다
    const it = JSON.parse(JSON.stringify(src));
    moveItem(it, d, d);
    S.layout.items.push(it);
    added.push(S.layout.items.length - 1);
  }
  if (skipped) notice("수량이 다 찬 설비 " + skipped + "개는 붙이지 않았습니다.");
  if (!added.length) return;
  selected = { type: "item", items: added };
  changed();
}
function showChecks(list, isError) {
  const ul = $("checks");
  ul.innerHTML = "";
  if (!list || list.length === 0) {
    const li = document.createElement("li");
    li.className = "ok"; li.textContent = "배치 수량이 기준정보와 일치합니다.";
    ul.append(li);
    return;
  }
  for (const m of list) {
    const li = document.createElement("li");
    li.className = "err"; li.textContent = m;
    const t = !isError && S ? checkTarget(m) : null;
    if (t) { li.classList.add("go"); li.title = "눌러서 수정할 곳으로 갑니다"; li.addEventListener("click", () => goCheck(t)); }
    ul.append(li);
  }
  if (isError) setStatus("처리하지 못했습니다", true);
}
