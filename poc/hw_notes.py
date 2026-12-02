"""HW 구성도 메모의 자동 변환(2026-12-02 사용자 결정, docs/hw_notes.md 4장).

옛 메모(상위 시스템 옆 상자·노란 메모 upper_notes, 연결 기기 메모 office_notes)를 도면에서 추가하는 메모(notes)로 한 번 바꾼다.
- 두 그림(그룹별·공정별)을 지금 위치 조정으로 그려 옛 메모 상자의 자리를 얻어 그림별 자리(pos, 그림 맞춤 전 좌표)로 둔다.
- 모양(style·형태 값)은 그대로 옮긴다. 선으로 이어졌던 메모(형태를 정하지 않은 것)는 지시선(inner_links)으로 잇는다.
- 위치 조정 unote:i·onote:i 는 자리에 넣었으므로 지우고, 크기(size:unote:i 등)는 size:note:<id> 로 옮긴다.
- 바꾸기 전 사본(collection.json·hw_layout.json)을 backup/ 에 남긴다.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from collection import check_input, load_collection, save_input
from equipment import Project
from hw_diagram import HW_LAYOUT_FILE, NOTE_KEYS, layout_hw, load_offsets, save_offsets

FIGS = ("group", "process")


def needs_migration(col: dict) -> bool:
    return bool(col.get("upper_notes") or col.get("office_notes"))


def migrate_notes(pdir: str | Path, prj: Project) -> dict | None:
    """옛 메모가 있으면 새 메모로 바꾸고 바꾼 결과 {"notes": n, "links": n} 를 돌려준다. 없으면 None.
    바꾼 구성이 지금 검사에 걸리면 사본을 남기거나 저장하지 않고 CollectionError 를 낸다(요청마다 사본이 쌓이지 않게, 2026-12-02 점검)."""
    from master_edit import backup_master

    pdir = Path(pdir)
    col = load_collection(pdir)
    if not needs_migration(col):
        return None
    # 옛 메모의 그림별 자리(그림 맞춤 전 좌표)와 크기 조정
    rects: dict[str, dict] = {}
    offsets = {f: load_offsets(pdir, f) for f in FIGS}
    for f in FIGS:
        geo = layout_hw(prj, col, 1.0, offsets[f], False, f)
        sx, sy = geo.get("shift", [0.0, 0.0])
        for b in geo["boxes"]:
            if b["kind"] == "unote" and (b["id"].startswith("unote:") or b["id"].startswith("onote:")):
                rects.setdefault(b["id"], {})[f] = [round(b["x"] - sx, 1), round(b["y"] - sy, 1)]
    used = {n["id"] for n in col.get("notes") or []}

    def new_id() -> str:
        k = 1
        while f"n{k}" in used:
            k += 1
        used.add(f"n{k}")
        return f"n{k}"

    notes, links, renamed = list(col.get("notes") or []), list(col.get("inner_links") or []), {}
    olds = [(f"unote:{i}", nt, "upper:" + nt["upper"]) for i, nt in enumerate(col.get("upper_notes") or [])]
    olds += [(f"onote:{i}", nt, "office:" + nt["office"]) for i, nt in enumerate(col.get("office_notes") or [])]
    for old_id, nt, target in olds:
        pos = rects.get(old_id)
        if not pos:                                    # 그림에 나오지 않던 메모(상위 시스템·기기를 뺀 것)는 버린다
            continue
        nid = new_id()
        renamed[old_id] = f"note:{nid}"
        style = "memo" if old_id.startswith("onote:") or nt.get("style") == "memo" else "box"
        notes.append({"id": nid, "pos": pos, "lines": list(nt["lines"]), "style": style, **{k: nt[k] for k in NOTE_KEYS if k in nt}})
        if "fill" not in nt and "border" not in nt:     # 선으로 이어졌던 메모(형태를 정한 메모는 잇지 않았다)
            links += [{"fig": f, "from": f"note:{nid}", "to": target} for f in pos]
    data = {k: v for k, v in col.items() if k not in ("upper_notes", "office_notes")}
    data["notes"] = notes
    if links:
        data["inner_links"] = links
    check_input(data, prj)                             # 검사에 걸리면 여기서 멈춘다(사본·저장 없음)
    saved = backup_master(pdir, "메모 자동 변환")
    if saved is not None and (pdir / HW_LAYOUT_FILE).exists():
        shutil.copy2(pdir / HW_LAYOUT_FILE, Path(saved) / HW_LAYOUT_FILE)
    save_input(pdir, data, prj)
    for f in FIGS:                                    # 자리에 넣은 위치 조정은 지우고 크기 조정은 새 이름으로
        off = dict(offsets[f])
        changed = False
        for old_id, new in renamed.items():
            if off.pop(old_id, None) is not None:
                changed = True
            sz = off.pop("size:" + old_id, None)
            if sz is not None:
                off["size:" + new] = sz
                changed = True
        if changed:
            save_offsets(pdir, off, f)
    return {"notes": len(renamed), "links": len(links) - len(col.get("inner_links") or [])}


def main(argv: list[str]) -> int:                      # python hw_notes.py <업체 폴더>: 그 업체의 옛 메모를 바꾼다(시험·수작업용)
    pdir = Path(argv[0])
    print(json.dumps(migrate_notes(pdir, Project.load(pdir / "project.json")), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
