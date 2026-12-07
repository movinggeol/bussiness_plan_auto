"""그림 버전 관리: 설치 위치도(도면마다), 데이터 집계 포인트(도면마다), HW 구성도의 자료를 그림마다 따로 버전으로 남기고 되돌린다.

2026-11-26 사용자 요청과 결정(그림마다 따로, docs/ppt_roundtrip.md 5장).

- 저장 위치: 고객사 폴더 versions/<그림 키를 파일 이름으로 바꾼 것>/ 의 index.json([{v, time, source, note}])과 v<번호>/ 사본.
- 그림 키: "layout:<도면 id>"(그 도면의 배치 파일), "collect:<도면 id>"(collect_layout.json 의 그 도면 항목),
  "hw"(hw_layout.json 과 collection.json).
- 버전을 만드는 때: PPT 반영, 화면의 "지금 상태 저장", 그림 파일 업로드(2026-12-04). 이미 있는 버전과 내용이 같으면 새로 만들지 않는다.
- 올린 그림(figure_upload, 2026-12-04 사용자 요청: 업로드한 그림도 버전으로 불러온다): 그 그림에 올린 그림이 있으면 자료에
  "figure_upload": {name, sha} 를 적고 그림 파일은 v<번호>/upload.png 로 남긴다. 복원하면 그 그림을 다시 올린 그림으로 두고, 올린 그림이
  없던 버전으로 복원하면 올린 그림을 지운다(자동 그림).
  되돌리기는 버전을 만들지 않는다(2026-11-26 사용자 요청: 되돌리기를 누를 때마다 바뀐 것 없이 버전이 늘었다).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from equipment import atomic_write

VERSIONS_DIR = "versions"
INDEX = "index.json"
SOURCES = ("수동", "PPT 반영 전", "PPT 반영", "되돌리기 전", "되돌림", "이미지 올림")
UPLOAD_PNG = "upload.png"
NOTE_MAX = 200


class VersionError(ValueError):
    pass


def figure_label(pdir, key: str) -> str:
    """화면·알림에 보이는 그림 이름. 장 번호는 붙이지 않는다(양식마다 다르다, docs/ui_guide.md)."""
    from workspace import find_drawing
    kind, _, did = key.partition(":")
    if kind == "hw":
        return "HW 구성도"
    meta = find_drawing(Path(pdir), did)
    name = meta["name"] if meta else did
    return f"설치 위치도: {name}" if kind == "layout" else f"데이터 집계 포인트: {name}"


def _check_key(pdir, key: str) -> tuple[str, str]:
    from workspace import find_drawing
    kind, _, did = key.partition(":")
    if kind == "hw" and not did:
        return kind, ""
    if kind in ("layout", "collect") and did and find_drawing(Path(pdir), did):
        return kind, did
    raise VersionError(f"그림을 찾지 못했습니다: {key}")


def _folder(pdir, key: str) -> Path:
    return Path(pdir) / VERSIONS_DIR / re.sub(r"[^0-9A-Za-z_-]", "_", key)


def _data_state(pdir, key: str) -> dict:
    """그림의 지금 자료 {파일 이름: JSON 값}. 파일이 없으면 그 값은 None."""
    from collect_diagram import load_offsets, load_zones
    from workspace import find_drawing
    pdir = Path(pdir)
    kind, did = _check_key(pdir, key)
    if kind == "layout":
        rel = find_drawing(pdir, did)["layout"]
        p = pdir / rel
        return {"layout": json.loads(p.read_text(encoding="utf-8")) if p.exists() else None}
    if kind == "collect":
        zones = load_zones(pdir, did)                  # 집계 원은 만든 도면만 적는다(그 전 버전과 같은 상태로 보이게)
        return {"collect": {"boxes": load_offsets(pdir, did), **({"zones": zones} if zones is not None else {})}}
    out = {}
    for name in ("hw_layout.json", "collection.json"):
        p = pdir / name
        out[name] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    p = pdir / "hw_canvas.json"                       # 좌표 방식('수정2') 배치. 있을 때만 적는다(없던 때의 버전과 같은 내용이면 같게 보이게)
    if p.exists():
        out["hw_canvas.json"] = json.loads(p.read_text(encoding="utf-8"))
    return out


def current_state(pdir, key: str) -> dict:
    """그림의 지금 자료 {이름: JSON 값}: 그림 자료(_data_state)와 올린 그림이 있으면 "figure_upload": {name, sha}.
    올린 그림이 없으면 그 항목을 적지 않는다(전에 만든 버전과 같은 내용이면 같게 보이게)."""
    import figure_upload
    out = _data_state(pdir, key)
    up = figure_upload.state(pdir, key)
    if up:
        out["figure_upload"] = up
    return out


def _write_state(pdir, key: str, state: dict) -> None:
    from collect_diagram import save_offsets, save_zones
    from workspace import find_drawing
    pdir = Path(pdir)
    kind, did = _check_key(pdir, key)
    if kind == "layout":
        if state.get("layout") is not None:
            atomic_write(pdir / find_drawing(pdir, did)["layout"], json.dumps(state["layout"], ensure_ascii=False, indent=2))
        return
    if kind == "collect":
        c = state.get("collect") or {}
        save_offsets(pdir, did, c.get("boxes") or {})
        if "zones" in c:                              # 집계 원(2026-11-26). 그 전 버전에는 없으므로 지금 값을 둔다
            save_zones(pdir, did, c["zones"])
        return
    for name in ("hw_layout.json", "collection.json", "hw_canvas.json"):   # 좌표 방식 배치가 없던 버전으로 돌리면 그 배치도 없앤다
        p = pdir / name
        if state.get(name) is None:
            if p.exists() and name in ("hw_layout.json", "hw_canvas.json"):
                p.unlink()
        else:
            atomic_write(p, json.dumps(state[name], ensure_ascii=False, indent=2))


def list_versions(pdir, key: str) -> list[dict]:
    """버전 목록(새것이 앞) [{v, time, source, note}]."""
    _check_key(pdir, key)
    p = _folder(pdir, key) / INDEX
    if not p.exists():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    return sorted(items, key=lambda x: -x["v"])


def _load(pdir, key: str, v: int) -> dict:
    p = _folder(pdir, key) / f"v{v}" / "state.json"
    if not p.exists():
        raise VersionError(f"버전 {v} 을(를) 찾지 못했습니다")
    return json.loads(p.read_text(encoding="utf-8"))


def same_version(pdir, key: str, state: dict | None = None) -> dict | None:
    """지금 자료(또는 state)와 내용이 같은 버전(가장 새것) {v, time, source, note}. 없으면 None(저장하지 않은 변경이 있다)."""
    state = current_state(pdir, key) if state is None else state
    for it in list_versions(pdir, key):
        if _load(pdir, key, it["v"]) == state:
            return it
    return None


def save_version(pdir, key: str, source: str = "수동", note: str = "", state: dict | None = None) -> dict:
    """지금 자료(또는 state)를 새 버전으로 남긴다. 이미 있는 버전과 같으면 새로 만들지 않고 그 버전을 돌려준다(created=False).
    (2026-11-26: 전에는 마지막 버전과만 견줘, 되돌린 뒤 저장하면 같은 내용의 버전이 또 생겼다)"""
    if source not in SOURCES:
        raise VersionError(f"알 수 없는 출처입니다: {source}")
    note = str(note or "").strip()[:NOTE_MAX]
    state = current_state(pdir, key) if state is None else state
    items = list_versions(pdir, key)
    same = same_version(pdir, key, state)
    if same:
        return {**same, "created": False}
    v = (items[0]["v"] if items else 0) + 1
    folder = _folder(pdir, key)
    (folder / f"v{v}").mkdir(parents=True, exist_ok=True)
    if state.get("figure_upload"):                    # 올린 그림 파일도 남긴다(복원할 때 다시 올린 그림으로 둔다)
        import figure_upload
        png = figure_upload.png_bytes(pdir, key)
        if png is not None:
            (folder / f"v{v}" / UPLOAD_PNG).write_bytes(png)
    atomic_write(folder / f"v{v}" / "state.json", json.dumps(state, ensure_ascii=False, indent=2))
    entry = {"v": v, "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "source": source, "note": note}
    atomic_write(folder / INDEX, json.dumps(sorted([*items, entry], key=lambda x: x["v"]), ensure_ascii=False, indent=2))
    return {**entry, "created": True}


def restore_version(pdir, key: str, v: int) -> dict:
    """버전 v 의 자료를 지금 자료로 쓴다. 버전은 만들지 않는다(2026-11-26 사용자 요청: 버전은 "지금 상태 저장"으로만 만든다).
    저장하지 않은 지금 상태는 남지 않으므로 화면이 먼저 확인을 받는다(same_version 이 None 이면). 되돌린 버전 {v, …}을 돌려준다.
    "되돌리기 전"·"되돌림" 출처는 이전에 만든 버전을 읽으려고 SOURCES 에 남겨 둔다."""
    import figure_upload
    target = _load(pdir, key, int(v))
    up = target.get("figure_upload")
    png = _folder(pdir, key) / f"v{int(v)}" / UPLOAD_PNG
    if up and not png.is_file():
        raise VersionError(f"버전 {v} 의 올린 그림 파일을 찾지 못했습니다")
    _write_state(pdir, key, target)
    if up:                                            # 그 버전의 올린 그림을 다시 둔다
        figure_upload.put(pdir, key, up["name"], png.read_bytes(), up.get("use", True))
    else:                                             # 올린 그림이 없던 버전: 자동 그림으로
        figure_upload.remove(pdir, key)
    return next(it for it in list_versions(pdir, key) if it["v"] == int(v))
