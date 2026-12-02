// 도면 올리기: 크기가 다른 도면으로 바뀌면 배치를 새 크기에 맞춰 옮길지 묻는다.
let fit = null;            // {sx, sy}: 이전 도면에 대한 새 도면의 가로·세로 배율
$("file").addEventListener("change", async () => {
  const f = $("file").files[0];
  if (!f) return;
  if (tooBig(f)) { setStatus(tooBig(f), true); $("file").value = ""; return; }
  if (!(await flushSave())) { $("file").value = ""; return; }
  const data = await api("/api/drawing", { method: "POST", headers: { "X-Filename": encodeURIComponent(f.name) }, body: f });
  $("file").value = "";
  if (!data.ok) return;
  await load(true);
  setStatus("도면을 바꿨습니다");
  autoReadRooms();                                 // 장소를 읽어 둔다(2026-12-02 사용자 결정, 15_locations.js)
  const o = data.old, n = data.new;
  if (!o || (o.w === n.w && o.h === n.h) || S.layout.items.length + S.layout.zones.length === 0) return;
  fit = { sx: n.w / o.w, sy: n.h / o.h };
  $("fitText").textContent = "도면 크기가 " + o.w + "×" + o.h + " 에서 " + n.w + "×" + n.h + " (으)로 바뀌었습니다. " +
    "같은 도면을 다른 크기로 업로드했다면 설비와 요소의 위치를 새 크기에 맞춰 옮길 수 있습니다.";
  $("fitWarn").textContent = Math.abs(fit.sx / fit.sy - 1) > 0.02 ? "가로세로 비율이 달라, 옮겨도 위치가 정확히 맞지 않을 수 있습니다." : "";
  $("fitDlg").showModal();
});
$("fitKeep").addEventListener("click", () => $("fitDlg").close());
$("fitOk").addEventListener("click", () => {
  $("fitDlg").close();
  const { sx, sy } = fit;
  for (const z of S.layout.zones) { z.x = Math.round(z.x * sx); z.y = Math.round(z.y * sy); z.w = Math.max(1, Math.round(z.w * sx)); z.h = Math.max(1, Math.round(z.h * sy)); }
  for (const it of S.layout.items) {
    it.x = Math.round(it.x * sx); it.y = Math.round(it.y * sy);
    if (it.cx != null) { it.cx = Math.round(it.cx * sx); it.cy = Math.round(it.cy * sy); }
    if (it.bends) it.bends = it.bends.map(([x, y]) => [Math.round(x * sx), Math.round(y * sy)]);
  }
  if (S.layout.card) S.layout.card = Math.min(400, Math.max(20, Math.round(S.layout.card * sx)));
  for (const e of S.layout.elements) {              // 꾸밈 요소와 여백도 같은 배율로 옮긴다
    e.x = Math.round(e.x * sx); e.y = Math.round(e.y * sy);
    e.size = Math.min(300, Math.max(6, Math.round(e.size * sx * 10) / 10));
    if (e.w) e.w = Math.round(e.w * sx);
  }
  const m = margin();
  S.layout.margin = { top: Math.round(m.top * sy), bottom: Math.round(m.bottom * sy), left: Math.round(m.left * sx), right: Math.round(m.right * sx) };
  syncViewControls();
  changedElement();
  setZoom(zoom);
  setStatus("배치를 새 도면 크기에 맞췄습니다");
});

