"""작업 폴더: 여러 업체와, 업체마다 여러 사업계획서 버전·여러 도면을 관리한다.

작업 폴더(예: c:\\bussiness_plan_auto\\workspace)
  <업체 폴더>/                     업체 하나. project.json 이 있는 하위 폴더를 업체로 본다(없는 폴더는 무시한다)
    project.json, overrides.json   설비 마스터와 보충 입력(기존과 같다)
    drawings.json                  도면 목록 [{"id", "name", "layout"}] (순서가 문서 그림 순서다)
    layout.json, drawing.png       첫 도면(이전 판과 같은 이름. 이전 자료를 그대로 읽는다)
    layouts/<id>.json              두 번째부터의 도면 배치
    drawings/<id>.png|jpg          두 번째부터의 도면 그림
    plans.json                     사업계획서 버전 목록 [{"id", "version", "file", "source", "uploaded", "note", "status", "error"}]
    plans/<id>.hwpx(.hwp)          화면에서 등록한 사업계획서
    trash/<시각>_<종류>_<이름>/     지운 도면·사업계획서(파일을 지우지 않고 옮겨 둔다)
  trash/<시각>_고객사_<업체명>/<업체 폴더>/   지운 업체(업체 폴더를 통째로 옮겨 둔다)
  company_groups.json            사용자가 정한 고객사 그룹 {"groups": [{"name", "companies": [업체 폴더 이름]}]} (순서가 화면 순서)

- drawings.json 이 없으면 layout.json 하나를 "도면 1"로 본다(파일은 바꾸지 않는다).
- plans.json 이 없으면 업체 폴더 바로 아래의 *.hwpx 를 버전으로 본다(이름 순, 파일은 옮기지 않는다).
- 설계는 docs/workspace.md 를 본다.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path

from equipment import Project, atomic_write
from hwpx_doc import norm

DRAWINGS_FILE = "drawings.json"
GROUPS_FILE = "company_groups.json"
PLANS_FILE = "plans.json"
TRASH_DIR = "trash"
FIRST_LAYOUT = "layout.json"
DRAWING_EXT = {".png", ".jpg", ".jpeg", ".pdf"}
PLAN_EXT = {".hwpx", ".hwp"}
NAME_MAX = 60
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class WorkspaceError(ValueError):
    """화면에 그대로 보여 줄 수 있는 입력 오류."""


def _now() -> str:
    return f"{datetime.now():%Y-%m-%d %H:%M:%S}"


def _read(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path: Path, data) -> None:
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))


def _name(value, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise WorkspaceError(f"{label}을(를) 입력하십시오.")
    if len(text) > NAME_MAX:
        raise WorkspaceError(f"{label}은(는) {NAME_MAX}자 이내로 입력하십시오.")
    return text


def _next_id(prefix: str, used: set[str]) -> str:
    n = 1
    while f"{prefix}{n}" in used:
        n += 1
    return f"{prefix}{n}"


def to_trash(pdir: Path, kind: str, label: str, files: list[Path]) -> Path:
    """파일을 지우지 않고 trash/<시각>_<종류>_<이름>/ 로 옮긴다. 옮긴 폴더를 돌려준다."""
    now = datetime.now()
    safe = _BAD_CHARS.sub("_", label).strip(" .") or kind
    folder = pdir / TRASH_DIR / f"{now:%Y%m%d-%H%M%S}-{now.microsecond // 1000:03d}_{kind}_{safe}"
    folder.mkdir(parents=True)
    try:
        for f in files:
            if f.exists():
                shutil.move(str(f), str(folder / f.name))
    except OSError:                      # 옮기지 못하면(파일이 열려 있는 등) 빈 trash 폴더를 남기지 않는다
        if not any(folder.iterdir()):
            folder.rmdir()
        raise
    return folder


# ---------- 업체 ----------
def companies(root: Path) -> list[dict]:
    """업체 목록(폴더 이름 순): [{"id": 폴더 이름, "name": 업체명, "business": 사업명}]."""
    out = []
    for d in sorted((p for p in Path(root).iterdir() if p.is_dir()), key=lambda p: p.name) if Path(root).exists() else []:
        if (d / "project.json").exists():
            try:
                prj = Project.load(d / "project.json")
                out.append({"id": d.name, "name": prj.company, "business": prj.business})
            except (ValueError, KeyError, TypeError):
                out.append({"id": d.name, "name": d.name, "business": "", "broken": True})
    return out


# ---------- 고객사 그룹(2026-11-27 사용자 요청: 고객사끼리 자율적으로 묶는다) ----------
def company_groups(root: Path) -> list[dict]:
    """그룹 목록 [{"name", "companies": [업체 폴더 이름]}]. 없는 업체는 뺀다(파일은 바꾸지 않는다). 고객사가 없는 그룹도 남는다
    (2026-11-30 사용자 요청: 그룹을 먼저 만들 수 있게. 지우는 것은 '그룹 풀기')."""
    ids = {c["id"] for c in companies(root)}
    out = []
    for g in _read(Path(root) / GROUPS_FILE, {}).get("groups", []):
        if g.get("name"):
            out.append({"name": g["name"], "companies": [c for c in g.get("companies", []) if c in ids]})
    return out


def _save_groups(root: Path, groups: list[dict]) -> None:
    _write(Path(root) / GROUPS_FILE, {"groups": groups})


def create_group(root: Path, name: str, cids: list[str] | None = None) -> None:
    """그룹을 새로 만든다(고객사 머리글의 등록 → 그룹 만들기, 2026-11-30 사용자 요청). 고른 고객사를 넣는다(다른 그룹에 있던 것은 옮긴다).
    고객사 없이도 만든다. 같은 이름(띄어쓰기 무시)의 그룹이 있으면 거부한다."""
    name = _name(name, "그룹 이름")
    if _group_of(company_groups(root), name) is not None:
        raise WorkspaceError(f"같은 이름의 그룹이 있습니다: {name}")
    set_group_members(root, name, list(cids or []))


def _group_of(groups: list[dict], name: str) -> dict | None:
    return next((g for g in groups if norm(g["name"]) == norm(name)), None)


def set_company_group(root: Path, cid: str, group: str) -> None:
    """업체를 그룹에 넣는다. group 이 비어 있으면 그룹에서 뺀다. 없는 그룹 이름이면 끝에 새로 만든다(띄어쓰기만 다른 이름은 같은 그룹)."""
    if cid not in {c["id"] for c in companies(root)}:
        raise WorkspaceError(f"없는 고객사입니다: {cid}")
    groups = company_groups(root)
    for g in groups:
        if cid in g["companies"]:
            g["companies"].remove(cid)
    if str(group or "").strip():
        name = _name(group, "그룹 이름")
        g = _group_of(groups, name)
        if g is None:
            g = {"name": name, "companies": []}
            groups.append(g)
        g["companies"].append(cid)
    _save_groups(root, groups)


def set_group_members(root: Path, name: str, cids: list[str]) -> None:
    """그룹에 든 고객사를 한 번에 정한다(2026-11-27 사용자 요청: 체크 상자로 넣고 빼기). 다른 그룹에 있던 고객사는 이 그룹으로 옮긴다.
    남는 고객사는 원래 순서, 새로 든 고객사는 준 순서로 뒤에 붙는다. 없는 그룹 이름이면 끝에 새로 만든다. 비워도 그룹은 남는다."""
    ids = {c["id"] for c in companies(root)}
    want = list(dict.fromkeys(str(c) for c in cids or []))
    bad = [c for c in want if c not in ids]
    if bad:
        raise WorkspaceError(f"없는 고객사입니다: {', '.join(bad)}")
    groups = company_groups(root)
    g = _group_of(groups, name)
    if g is None:
        g = {"name": _name(name, "그룹 이름"), "companies": []}
        groups.append(g)
    for other in groups:
        if other is not g:
            other["companies"] = [c for c in other["companies"] if c not in want]
    g["companies"] = [c for c in g["companies"] if c in want] + [c for c in want if c not in g["companies"]]
    _save_groups(root, groups)


def rename_company_group(root: Path, old: str, new: str) -> None:
    """그룹 이름을 바꾼다. 다른 그룹과 같은 이름이면 그 그룹에 합친다."""
    groups = company_groups(root)
    g = _group_of(groups, old)
    if g is None:
        raise WorkspaceError(f"없는 그룹입니다: {old}")
    name = _name(new, "그룹 이름")
    other = _group_of(groups, name)
    if other is not None and other is not g:
        other["companies"] += [c for c in g["companies"] if c not in other["companies"]]
        groups.remove(g)
    else:
        g["name"] = name
    _save_groups(root, groups)


def ungroup_companies(root: Path, name: str) -> None:
    """그룹을 푼다(업체는 그대로, 그룹에 들지 않은 것으로 돌아간다)."""
    groups = company_groups(root)
    g = _group_of(groups, name)
    if g is None:
        raise WorkspaceError(f"없는 그룹입니다: {name}")
    groups.remove(g)
    _save_groups(root, groups)


def folder_name(root: Path, name: str) -> str:
    """업체명으로 폴더 이름을 정한다. 쓸 수 없는 글자는 _ 로 바꾸고, 같은 이름이 있으면 _2, _3 … 을 붙인다.
    trash 는 지운 업체를 두는 폴더라 업체 폴더 이름으로 쓰지 않는다."""
    base = _BAD_CHARS.sub("_", name).strip(" .") or "업체"
    cand, n = base, 1
    while (Path(root) / cand).exists() or cand.lower() == TRASH_DIR:
        n += 1
        cand = f"{base}_{n}"
    return cand


def _processes(value) -> list[str]:
    items = value if isinstance(value, list) else re.split(r"[,\n]", str(value or ""))
    out = []
    for p in (str(x).strip() for x in items):
        if p and p not in out:
            out.append(p)
    # 비어도 된다: 등록 창은 고객사명·사업명만 받고 공정은 HW 구성도의 "공정" 창에서 넣는다(2026-11-26 사용자 요청)
    return out


def create_company(root: Path, data: dict) -> str:
    """업체를 등록한다: 업체 폴더와 빈 설비 마스터(project.json), 보충 입력(overrides.json)을 만든다. 폴더 이름을 돌려준다.

    같은 업체명(띄어쓰기 무시)이 이미 있으면 거부한다. 설비는 견적서로 마스터를 만들거나(bpa.py master) 화면의 "설비 추가"로 넣는다.
    """
    name, business = _name(data.get("name"), "고객사명"), str(data.get("business") or "").strip()
    processes = _processes(data.get("processes"))
    if any(norm(c["name"]) == norm(name) for c in companies(root)):
        raise WorkspaceError(f"같은 고객사가 이미 있습니다: {name}")
    cid = folder_name(root, name)
    pdir = Path(root) / cid
    pdir.mkdir(parents=True)
    Project(name, business, processes, []).save(pdir / "project.json")
    _save_drawings(pdir, [])                 # 새 업체는 도면 없이 시작한다("도면 추가"로 올린다)
    _write(pdir / "overrides.json", {"company": name, "business": business, "processes": processes, "quotes": [], "equipment": {}})
    return cid


def update_company(pdir: Path, data: dict) -> None:
    """업체명·사업명·공정을 고친다. 설비 수량에 쓰이고 있는 공정은 뺄 수 없다(이전 판의 공정 구역은 따지지 않는다).
    설치 위치를 정한 고객사(2026-11-25)는 수량의 키가 설치 위치라 공정을 자유롭게 고친다.
    renamed: {이전 공정: 새 공정}(공정 창에서 이름을 고친 줄). 수집 그룹의 공정과 HW 구성도 배치의 공정 틀 키도 함께 바꾼다
    (rename_processes, 2026-12-04 기능 점검: 입고 → 입고R 로 바꾸자 그 공정의 그룹이 그림에서 빠지고 편집기 '저장'이 막혔다).
    수집 그룹이 쓰는 공정은 뺄 수 없다(같은 점검: 지우면 같은 일이 났다)."""
    from master_edit import save_master
    prj = Project.load(pdir / "project.json")
    name = _name(data.get("name", prj.company), "고객사명")
    business = str(data.get("business", prj.business) or "").strip()
    processes = _processes(data.get("processes", prj.processes))
    raw = data.get("renamed") if isinstance(data.get("renamed"), dict) else {}
    renamed = {str(o).strip(): str(n).strip() for o, n in raw.items()
               if str(o).strip() in prj.processes and str(n).strip() in processes and str(o).strip() not in processes}
    removed = [p for p in prj.processes if p not in processes and p not in renamed]
    used = set()
    for e in prj.equipment:
        used |= {k for k, v in {**e.qty_new, **e.qty_existing}.items() if v}
    busy = [p for p in removed if p in used] if prj.locations is None else []
    if busy:
        raise WorkspaceError("설비 수량에 쓰이고 있어 제외할 수 없는 공정: " + ", ".join(busy))
    from collection import load_collection
    col = load_collection(pdir)
    held = [p for p in removed if any(g.get("process") == p for g in col.get("groups") or [])]
    if held:
        raise WorkspaceError("수집 그룹이 쓰고 있어 삭제할 수 없는 공정: " + ", ".join(held)
                             + ". HW 구성도 '수정'에서 그 그룹의 공정을 바꾸거나 그룹을 삭제한 뒤 하십시오.")
    prj.company, prj.business, prj.processes = name, business, processes

    def edit(ov: dict) -> None:
        ov["company"], ov["business"], ov["processes"] = name, business, processes

    save_master(pdir, prj, "고객사 정보 수정", edit)
    if renamed:
        rename_processes(pdir, renamed)


def _swap_process(s: str, renamed: dict[str, str]) -> str:
    """HW 구성도 상자 키의 공정 이름을 바꾼다: pframe:<공정>(뒤에 / # 이 붙을 수 있다).
    설치 장소 상자의 키(loc:<공정>|<위치>)는 2026-12-04 사용자 요청으로 없앴다(옛 파일에 남은 것은 그대로 두며 다음 저장 때 버려진다)."""
    for pre, ends in (("pframe:", "/#"),):
        if s.startswith(pre):
            for old, new in renamed.items():
                tag = pre + old
                if s == tag or (s.startswith(tag) and s[len(tag)] in ends):
                    return pre + new + s[len(tag):]
    return s


def _swap_tree(v, renamed: dict[str, str]):
    if isinstance(v, dict):
        return {_swap_process(k, renamed) if isinstance(k, str) else k: _swap_tree(x, renamed) for k, x in v.items()}
    if isinstance(v, list):
        return [_swap_tree(x, renamed) for x in v]
    return _swap_process(v, renamed) if isinstance(v, str) else v


def rename_processes(pdir: Path, renamed: dict[str, str]) -> None:
    """공정 이름을 바꿀 때 그 이름을 쓰는 곳을 함께 바꾼다(2026-12-04 기능 점검): 수집 그룹의 공정(collection.json 의 groups[].process),
    상자 키(collection.json·hw_canvas.json·hw_layout.json 의 pframe:<공정>)."""
    from collection import COLLECTION_FILE, load_collection, save_collection
    from hw_diagram import HW_CANVAS_FILE, HW_LAYOUT_FILE
    if (pdir / COLLECTION_FILE).exists():
        col = load_collection(pdir)
        for g in col.get("groups") or []:
            if g.get("process") in renamed:
                g["process"] = renamed[g["process"]]
        save_collection(pdir, _swap_tree(col, renamed))
    for fn in (HW_CANVAS_FILE, HW_LAYOUT_FILE):
        p = pdir / fn
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            new = _swap_tree(data, renamed)
            if new != data:
                atomic_write(p, json.dumps(new, ensure_ascii=False, indent=2))


def delete_company(root: Path, cid: str) -> Path:
    """업체를 지운다: 업체 폴더 전체를 작업 폴더의 trash/<시각>_고객사_<업체명>/ 로 옮긴다(파일은 지우지 않는다). 옮긴 폴더를 돌려준다.

    한글로 바꾸는 중인 사업계획서가 있으면 거부한다(변환이 끝나면 업체 폴더에 파일을 쓴다). 업체 폴더의 파일이 다른 프로그램에
    열려 있어 옮기지 못하면 아무것도 옮기지 않고 거부한다(같은 드라이브 안의 폴더 이동은 한 번에 된다)."""
    found = next((c for c in companies(root) if c["id"] == cid), None)
    if found is None:
        raise WorkspaceError(f"없는 고객사입니다: {cid}")
    pdir = Path(root) / cid
    if any(p["status"] == "converting" for p in list_plans(pdir)):
        raise WorkspaceError("한글로 바꾸는 중인 사업계획서가 있습니다. 끝난 뒤 다시 하십시오.")
    try:
        return to_trash(Path(root), "고객사", found["name"], [pdir])
    except OSError as e:
        raise WorkspaceError("고객사 폴더의 파일이 다른 프로그램(한글, 엑셀, 탐색기 등)에 열려 있어 옮기지 못했습니다. "
                             f"닫은 뒤 다시 하십시오. ({type(e).__name__}: {e})") from e


# ---------- 도면 ----------
def list_drawings(pdir: Path) -> list[dict]:
    """도면 목록 [{"id", "name", "layout"}]. drawings.json 이 없으면 layout.json 하나를 "도면 1"로 본다."""
    data = _read(Path(pdir) / DRAWINGS_FILE, None)
    if data is None:
        return [{"id": "d1", "name": "도면 1", "layout": FIRST_LAYOUT}]
    return data.get("drawings", [])


def _save_drawings(pdir: Path, items: list[dict]) -> None:
    _write(Path(pdir) / DRAWINGS_FILE, {"drawings": items})


def find_drawing(pdir: Path, did: str | None) -> dict | None:
    items = list_drawings(pdir)
    return next((d for d in items if d["id"] == did), items[0] if items and did is None else None)


def layouts(pdir: Path) -> list[tuple[dict, dict]]:
    """모든 도면의 (도면 정보, 배치) 목록(도면 순서)."""
    from layout import load_layout
    return [(d, load_layout(pdir, d["layout"])) for d in list_drawings(pdir)]


def drawing_image_name(meta: dict, ext: str) -> str:
    """도면 그림 파일 이름: 첫 도면(layout.json)은 drawing.<확장자>, 그 밖에는 drawings/<id>.<확장자>."""
    return ("drawing" if meta["layout"] == FIRST_LAYOUT else f"drawings/{meta['id']}") + ext


def save_drawing_image(pdir: Path, meta: dict, filename: str, body: bytes) -> str:
    """도면 그림을 저장한다(PNG·JPG, PDF 는 첫 쪽을 PNG 로). 저장한 파일 이름(업체 폴더 기준)을 돌려준다."""
    from PIL import Image
    ext = Path(filename).suffix.lower()
    if ext not in DRAWING_EXT:
        raise WorkspaceError("도면은 PNG, JPG, PDF 파일만 올릴 수 있습니다")
    name = drawing_image_name(meta, ".png" if ext == ".pdf" else ext)
    target = Path(pdir) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if ext == ".pdf":
        import pymupdf
        with pymupdf.open(stream=body, filetype="pdf") as pdf:
            pdf[0].get_pixmap(dpi=110).save(str(target))
    else:
        import io
        try:
            with Image.open(io.BytesIO(body)) as im:
                im.verify()
        except Exception:
            raise WorkspaceError("그림 파일을 읽지 못했습니다.") from None
        target.write_bytes(body)
    return name


def add_drawing(pdir: Path, name: str, filename: str, body: bytes) -> str:
    """도면을 추가한다(목록의 끝). 새 도면의 id 를 돌려준다."""
    from layout import save_layout
    pdir = Path(pdir)
    items = list_drawings(pdir)
    name = _name(name, "도면 이름")
    did = _next_id("d", {d["id"] for d in items})
    meta = {"id": did, "name": name, "layout": FIRST_LAYOUT if not items and not (pdir / FIRST_LAYOUT).exists()
            else f"layouts/{did}.json"}
    image = save_drawing_image(pdir, meta, filename, body)
    (pdir / meta["layout"]).parent.mkdir(parents=True, exist_ok=True)
    save_layout(pdir, {"drawing": image, "zones": [], "items": []}, meta["layout"])
    _save_drawings(pdir, items + [meta])
    return did


def rename_drawing(pdir: Path, did: str, name: str) -> None:
    items = list_drawings(pdir)
    meta = next((d for d in items if d["id"] == did), None)
    if meta is None:
        raise WorkspaceError(f"없는 도면입니다: {did}")
    meta["name"] = _name(name, "도면 이름")
    _save_drawings(pdir, items)


def set_drawing_pos(pdir: Path, did: str, x, y) -> None:
    """작업판에서 도면 틀의 자리(2026-12-02 사용자 요청: 도면이 여러 장이면 한 화면에 Figma 섹션처럼 띄우고 자리를 옮긴다).
    좌표는 도면마다 긴 변을 1000 으로 맞춘 공통 좌표(틀 왼쪽 위). 그림과 문서에는 쓰지 않고 작업판 보기에만 쓴다."""
    import math
    items = list_drawings(pdir)
    meta = next((d for d in items if d["id"] == did), None)
    if meta is None:
        raise WorkspaceError(f"없는 도면입니다: {did}")
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        raise WorkspaceError("도면 자리가 올바르지 않습니다.") from None
    if not (math.isfinite(x) and math.isfinite(y) and abs(x) < 1e6 and abs(y) < 1e6):
        raise WorkspaceError("도면 자리가 올바르지 않습니다.")
    meta["pos"] = [round(x, 1), round(y, 1)]
    _save_drawings(pdir, items)


def move_drawing(pdir: Path, did: str, delta: int) -> None:
    """도면 순서를 바꾼다(delta: -1 위로, 1 아래로). 순서가 문서 2.3·2.7.1 의 그림 순서다."""
    items = list_drawings(pdir)
    i = next((k for k, d in enumerate(items) if d["id"] == did), None)
    if i is None:
        raise WorkspaceError(f"없는 도면입니다: {did}")
    j = max(0, min(len(items) - 1, i + int(delta)))
    items.insert(j, items.pop(i))
    _save_drawings(pdir, items)


def delete_drawing(pdir: Path, did: str) -> Path:
    """도면을 목록에서 빼고 배치·그림 파일을 trash/ 로 옮긴다. 옮긴 폴더를 돌려준다."""
    from layout import load_layout
    pdir = Path(pdir)
    items = list_drawings(pdir)
    meta = next((d for d in items if d["id"] == did), None)
    if meta is None:
        raise WorkspaceError(f"없는 도면입니다: {did}")
    lay = load_layout(pdir, meta["layout"])
    files = [pdir / meta["layout"]] + ([pdir / lay["drawing"]] if lay.get("drawing") else [])
    _save_drawings(pdir, [d for d in items if d["id"] != did])
    return to_trash(pdir, "도면", meta["name"], files)


# ---------- 사업계획서 ----------
def list_plans(pdir: Path) -> list[dict]:
    """사업계획서 버전 목록(등록 순). plans.json 이 없으면 업체 폴더 바로 아래의 *.hwpx 를 이름 순으로 본다."""
    pdir = Path(pdir)
    data = _read(pdir / PLANS_FILE, None)
    if data is not None:
        return data.get("plans", [])
    out = []
    for k, f in enumerate(sorted(pdir.glob("*.hwpx")), start=1):
        out.append({"id": f"p{k}", "version": f.stem, "file": f.name, "source": f.name, "uploaded": "", "note": "",
                    "status": "ready", "error": ""})
    return out


def _save_plans(pdir: Path, items: list[dict]) -> None:
    _write(Path(pdir) / PLANS_FILE, {"plans": items})


def find_plan(pdir: Path, pid: str) -> dict | None:
    return next((p for p in list_plans(pdir) if p["id"] == pid), None)


def plan_hwpx(pdir: Path, pid: str) -> Path | None:
    """문서 반영에 쓸 .hwpx 경로(변환을 마친 버전만). 없으면 None."""
    p = find_plan(pdir, pid)
    if p is None or p.get("status") != "ready":
        return None
    f = Path(pdir) / p["file"]
    return f if f.suffix.lower() == ".hwpx" and f.is_file() else None


def add_plan(pdir: Path, version: str, filename: str, body: bytes, note: str = "") -> dict:
    """사업계획서 버전을 등록한다. .hwpx 는 바로 쓸 수 있고, .hwp 는 status 가 "converting"이다(convert_plan 으로 바꾼다).
    한글이 없는 PC(서버 등, 2026-12-03 사용자 결정)에서는 .hwp 를 받지 않는다(hwp_auto.has_hangul)."""
    pdir = Path(pdir)
    ext = Path(filename).suffix.lower()
    if ext not in PLAN_EXT:
        raise WorkspaceError("사업계획서는 .hwpx 또는 .hwp 파일만 등록할 수 있습니다.")
    if ext == ".hwp":
        from hwp_auto import NO_HANGUL_HWP, has_hangul
        if not has_hangul():
            raise WorkspaceError(NO_HANGUL_HWP)
    if ext == ".hwpx" and not body.startswith(b"PK"):
        raise WorkspaceError("올바른 .hwpx 파일이 아닙니다.")
    if ext == ".hwp" and not body.startswith(b"\xd0\xcf\x11\xe0"):
        raise WorkspaceError("올바른 .hwp 파일이 아닙니다.")
    items = list_plans(pdir)
    pid = _next_id("p", {p["id"] for p in items})
    (pdir / "plans").mkdir(exist_ok=True)
    (pdir / "plans" / f"{pid}{ext}").write_bytes(body)
    plan = {"id": pid, "version": _name(version, "버전"), "file": f"plans/{pid}{ext}", "source": Path(filename).name,
            "uploaded": _now(), "note": str(note or "").strip(), "status": "ready" if ext == ".hwpx" else "converting",
            "error": ""}
    _save_plans(pdir, items + [plan])
    return plan


def convert_plan(pdir: Path, pid: str, convert=None, lock=None) -> dict:
    """.hwp 로 등록한 버전을 한글로 .hwpx 로 바꾼다(1~2분). 결과를 plans.json 에 적고 그 버전을 돌려준다.

    convert(원본, 결과): 바꾸는 함수(시험에서 바꿔 끼운다). 기본은 hwp_auto.hwp_convert. 실패하면 status 를 "error"로 둔다.
    lock: plans.json 을 고치는 동안 잡을 잠금(서버의 요청 잠금). 바꾸는 동안에는 잡지 않는다.
    """
    import contextlib
    pdir = Path(pdir)
    plan = find_plan(pdir, pid)
    if plan is None:
        raise WorkspaceError(f"없는 사업계획서입니다: {pid}")
    src = pdir / plan["file"]
    dst = src.with_suffix(".hwpx")
    try:
        if convert is None:
            from hwp_auto import hwp_convert
            hwp_convert(src, dst, "HWPX")
        else:
            convert(src, dst)
        status = {"status": "ready", "file": dst.relative_to(pdir).as_posix(), "error": ""}
    except Exception as e:      # 한글이 없거나 자동화가 막힌 경우
        status = {"status": "error", "error": f"한글로 바꾸지 못했습니다: {type(e).__name__}: {e}"}
    with lock or contextlib.nullcontext():
        items = list_plans(pdir)             # 바꾸는 동안 다른 버전이 등록·삭제됐을 수 있어 다시 읽는다
        for p in items:
            if p["id"] == pid:
                p.update(status)
                plan = p
        _save_plans(pdir, items)
    return plan


def update_plan(pdir: Path, pid: str, data: dict) -> None:
    items = list_plans(pdir)
    plan = next((p for p in items if p["id"] == pid), None)
    if plan is None:
        raise WorkspaceError(f"없는 사업계획서입니다: {pid}")
    plan["version"] = _name(data.get("version", plan["version"]), "버전")
    plan["note"] = str(data.get("note", plan.get("note", "")) or "").strip()
    _save_plans(pdir, items)


def delete_plan(pdir: Path, pid: str) -> Path:
    """버전을 목록에서 빼고 파일(.hwpx, 등록한 .hwp)을 trash/ 로 옮긴다."""
    pdir = Path(pdir)
    items = list_plans(pdir)
    plan = next((p for p in items if p["id"] == pid), None)
    if plan is None:
        raise WorkspaceError(f"없는 사업계획서입니다: {pid}")
    f = pdir / plan["file"]
    files = [f] + ([f.with_suffix(".hwp")] if f.suffix.lower() == ".hwpx" and plan["file"].startswith("plans/") else [])
    files += sorted((pdir / "plans").glob(f"{pid}.legend.*"))      # 저장해 둔 범례(legend.store_plan_legend)
    _save_plans(pdir, [p for p in items if p["id"] != pid])
    return to_trash(pdir, "사업계획서", plan["version"], files)
