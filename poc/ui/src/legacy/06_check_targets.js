// 확인 필요 항목을 누르면 고칠 곳으로 간다(2026-11-27 사용자 요청). 서버의 문구 형식(layout.check_layout, collection.check_collection·
// missing_parts, equipment.zero_price_notes, App.state)에서 대상을 읽는다. 대상을 모르는 문구는 누를 수 없다.
function checkTarget(text) {
  const eq = (n) => S.equipment.find((e) => e.name === n) || S.equipment.find((e) => e.name.replace(/\s+/g, "") === n.replace(/\s+/g, ""));
  let m;
  if ((m = /^(.+)\((신규|기존)\): 설비 표는 \d+대인데 설치 위치도에는 \d+대입니다/.exec(text)) && eq(m[1])) return { go: "place", eq: eq(m[1]).id, kind: m[2] === "신규" ? "new" : "existing" };
  if ((m = /^기준정보: '(.+)' 단가가 0원/.exec(text)) && eq(m[1])) return { go: "equipment", eq: eq(m[1]).id };
  if (/^빠진 것: 집계 장치가 없습니다/.test(text)) return { go: "hw" };
  if (text.startsWith("빠진 것: ") || text.startsWith("데이터 수집 구성: ")) {
    // 그룹은 화면 번호("그룹 N", 수집 그룹 목록 순서)로 적는다(collection.check_collection·missing_parts, 2026-12-02)
    m = /^(?:빠진 것|데이터 수집 구성): 그룹 (\d+)[(:]/.exec(text);
    const g = m ? S.collection.groups[+m[1] - 1] : null;
    return { go: "collection", gid: g ? g.id : null };
  }
  if (/^도면이 없습니다/.test(text)) return { go: "drawAdd" };
  if (/^도면 그림이 없습니다/.test(text)) return { go: "drawImage" };
  return null;
}
async function goCheck(t) {
  const pop = $("checkPop");
  if (pop && !pop.hidden) $("checkClose").click();
  if (t.go === "place") {                          // 배치 수: 모자라면 그 설비를 놓을 준비, 많으면 놓인 표시를 고른다
    if (board !== "layout") setBoard("layout");
    const row = $("eqList").querySelector(`.eq[data-eq="${CSS.escape(t.eq)}"]`);
    if (row) row.scrollIntoView({ block: "nearest" });
    const e = S.equipment.find((x) => x.id === t.eq);
    if (remaining(t.eq, t.kind) > 0 && S.drawing && canPlace(t.eq, t.kind)) {
      setPlacing({ eq: t.eq, kind: t.kind });
      notice(e.name + " " + (t.kind === "new" ? "신규" : "기존") + "를 배치할 자리를 도면에서 누르십시오.");
    } else if (remaining(t.eq, t.kind) > 0) {
      notice(S.drawing ? "이 설비는 범례에서 제외되어 배치할 수 없습니다. '범례'에서 추가하십시오." : "도면 그림이 없어 배치할 수 없습니다. 도면 그림을 업로드하십시오.");
    } else {
      const idx = S.layout.items.map((it, i) => (it.eq === t.eq && it.kind === t.kind ? i : -1)).filter((i) => i >= 0);
      selected = idx.length ? { type: "item", items: idx } : null;
      draw();
      notice(idx.length ? "더 배치된 표시를 선택했습니다. 삭제할 표시만 남기고 Delete로 삭제하십시오." : "다른 도면에 더 배치되어 있습니다. 왼쪽에서 그 도면을 여십시오.");
    }
  } else if (t.go === "equipment") openEquipment(t.eq);
  else if (t.go === "hw") { if (board !== "hw") setBoard("hw"); }
  else if (t.go === "collection") {                // 데이터 수집 구성("수정") 창. 그룹을 알면 그 그룹의 입력 칸을 연다
    if (board !== "hw") setBoard("hw");              // 집계 포인트 탭에서 열면 그룹 칸이 없는 모양이 된다
    openCollection();
    const i = t.gid ? colEdit.groups.findIndex((g) => g.id === t.gid) : -1;
    if (i >= 0) openGroupForm(i);
  } else if (t.go === "drawAdd") openDrawing(null);
  else if (t.go === "drawImage") $("file").click();
}

