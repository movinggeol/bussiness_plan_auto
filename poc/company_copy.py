"""다른 고객사에서 복사(docs/company_copy.md).

이미 만든 고객사(대상)에 같은 작업 폴더의 다른 고객사(원본)의 설비 기준정보를 가져오고, 고르면 도면(그림·배치)과
HW 구성도·수집 구성도 가져온다. 고른 것은 원본으로 바꾼다(설비 식별자가 고객사마다 따로 붙어 합치면 다른 설비를 가리킨다).
고객사명·사업명·공정·재원은 대상 것을 둔다. 원본은 읽기만 한다.
"""
from __future__ import annotations

import filecmp
import json
import shutil
from pathlib import Path

from equipment import Project, atomic_write

PARTS = ("drawings", "hw")                    # 설비 기준정보는 언제나 가져온다
HW_FILES = ("collection.json", "hw_layout.json", "hw_canvas.json")
COLLECT_LAYOUT = "collect_layout.json"        # 2.7.1 그림의 도면별 배치: 도면과 HW 구성도를 함께 가져올 때만 복사한다
ROOMS = "rooms.json"                          # 도면에서 읽은 장소(그림 지문별), 도면과 함께
KEEP_PROJECT = ("company", "business", "processes", "funding")   # 대상 것을 두는 기준정보 값
KEEP_OVERRIDES = ("company", "business", "processes")
OVERWRITTEN = "덮어쓴 파일"                   # 사본 폴더 안: 덮어쓰기 전 대상의 그림·견적서


class CopyError(ValueError):
    """화면에 그대로 보여 줄 수 있는 오류."""


def _json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _drawings(pdir: Path) -> list[dict]:
    from workspace import list_drawings
    return list_drawings(pdir)


def _layout_files(pdir: Path) -> list[str]:
    """도면 목록의 배치 파일과 도면 그림(업체 폴더 기준, 있는 것만)."""
    from layout import load_layout
    out = []
    for meta in _drawings(pdir):
        out.append(meta["layout"])
        pic = load_layout(pdir, meta["layout"]).get("drawing")
        if pic and not Path(pic).is_absolute():
            out.append(pic)
    return [f for f in dict.fromkeys(out) if (pdir / f).is_file()]


def _placed(pdir: Path) -> int:
    from layout import load_layout
    return sum(len(load_layout(pdir, m["layout"]).get("items", [])) for m in _drawings(pdir))


def _quote_files(ov: dict) -> list[str]:
    return [q["file"] for q in ov.get("quotes", []) if q.get("file")]


def _check(src: Path, dst: Path) -> None:
    if not (src / "project.json").is_file():
        raise CopyError("원본 고객사를 찾지 못했습니다. 목록을 새로 고치십시오.")
    if src.resolve() == dst.resolve():
        raise CopyError("지금 고객사와 같은 고객사입니다. 다른 고객사를 고르십시오.")


def plan(src: Path, dst: Path, parts) -> dict:
    """바뀔 내용(파일은 바꾸지 않는다): {"lines": [문장], "has_data": 대상에 지워질 자료가 있는지}."""
    src, dst = Path(src), Path(dst)
    _check(src, dst)
    parts = {p for p in parts or [] if p in PARTS}
    sp, dp = Project.load(src / "project.json"), Project.load(dst / "project.json")
    hw_src = _json(src / "collection.json", {}) or {}
    hw_dst = _json(dst / "collection.json", {}) or {}
    lines = [f"설비 {len(sp.equipment)}개(지금 {len(dp.equipment)}개)를 '{sp.company}'의 기준정보로 바꿉니다."
             " 고객사명·사업명·공정·재원은 그대로 둡니다."]
    if sp.locations is None and sp.processes:
        lines.append(f"원본은 설치 위치를 정하지 않아 공정을 열로 씁니다. 원본의 공정({', '.join(sp.processes)})을 이 고객사의 설치 위치로 둡니다.")
    placed = _placed(dst)
    if "drawings" in parts:
        lines.append(f"도면 {len(_drawings(src))}장(설비 표시 {_placed(src)}개)을 가져옵니다."
                     + (f" 지금 도면 {len(_drawings(dst))}장은 휴지통으로 옮깁니다." if _drawings(dst) else ""))
    elif placed:
        lines.append(f"지금 도면의 설비 표시 {placed}개를 지웁니다(도면 그림은 둡니다).")
    groups = len(hw_src.get("groups", []))
    if "hw" in parts:
        lines.append(f"HW 구성도·수집 구성(수집 그룹 {groups}개)을 가져옵니다.")
        # 공정은 대상 것을 둔다. 원본 그룹이 쓰는 공정이 대상에 없으면 그 그룹은 공정별 그림에 나오지 않으므로 미리 알린다
        # (2026-12-04 기능 점검: 테스트3 → 임시B 복사에서 그룹 12개가 모두 숨은 그룹이 되었다)
        miss = list(dict.fromkeys(g.get("process") for g in hw_src.get("groups", []) if g.get("process") and g.get("process") not in dp.processes))
        if miss:
            n = sum(1 for g in hw_src.get("groups", []) if g.get("process") in miss)
            lines.append(f"수집 그룹 {n}개가 이 고객사에 없는 공정({', '.join(miss)})을 써서 공정별 그림에 나오지 않습니다. "
                         "복사한 뒤 HW 구성도 '수정'의 '공정 목록'에 그 공정을 더하거나 그룹의 공정을 바꾸십시오.")
    elif any((dst / f).is_file() for f in HW_FILES + (COLLECT_LAYOUT,)):
        lines.append(f"지금 수집 구성(수집 그룹 {len(hw_dst.get('groups', []))}개)과 HW 구성도 배치를 지웁니다.")
    lines.append("바꾸기 전 상태는 사본으로 남깁니다(관리 창 '변경 기록'에서 되돌립니다).")
    has_data = bool(dp.equipment or placed or _drawings(dst) and "drawings" in parts or hw_dst.get("groups"))
    return {"lines": lines, "has_data": has_data}


def _copy(src: Path, dst: Path, rel: str, keep: Path) -> None:
    """src/rel 을 dst/rel 로 복사한다. 내용이 다른 대상 파일은 keep/rel 에 먼저 둔다."""
    a, b = src / rel, dst / rel
    if b.is_file():
        if filecmp.cmp(a, b, shallow=False):
            return
        (keep / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(b, keep / rel)
    b.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a, b)


def copy_company(src: Path, dst: Path, parts) -> dict:
    """복사한다. {"lines": 바뀐 내용, "backup": 사본 폴더 이름}."""
    from history import record
    from layout import load_layout, save_layout
    from master_edit import backup_master
    from workspace import _save_drawings, to_trash
    src, dst = Path(src), Path(dst)
    parts = {p for p in parts or [] if p in PARTS}
    lines = plan(src, dst, parts)["lines"][:-1]
    Project.load(src / "project.json")                     # 원본이 읽히는지 먼저 본다(못 읽으면 대상을 바꾸지 않는다)
    folder = backup_master(dst, "다른 고객사에서 복사")
    keep = folder / OVERWRITTEN

    # 설비 기준정보: project.json·overrides.json(대상의 고객사 값은 둔다), 설비 그림 폴더, 등록한 견적서
    sp, dp = _json(src / "project.json"), _json(dst / "project.json")
    new = {k: v for k, v in sp.items() if k not in KEEP_PROJECT}
    new.update({k: dp[k] for k in KEEP_PROJECT if k in dp})
    if sp.get("locations") is None and sp.get("processes"):
        new["locations"] = list(sp["processes"])
    so, do = _json(src / "overrides.json", {}) or {}, _json(dst / "overrides.json", {}) or {}
    ov = {**so, **{k: do[k] for k in KEEP_OVERRIDES if k in do}}
    if sp.get("locations") is None and sp.get("processes"):
        ov["locations"] = list(sp["processes"])
    images = src / "images"
    for f in sorted(images.rglob("*")) if images.is_dir() else []:
        if f.is_file():
            _copy(src, dst, f.relative_to(src).as_posix(), keep)
    for q in _quote_files(so):
        if (src / q).is_file():
            _copy(src, dst, q, keep)
    atomic_write(dst / "project.json", json.dumps(new, ensure_ascii=False, indent=2))
    if (dst / "overrides.json").exists() or so:
        atomic_write(dst / "overrides.json", json.dumps(ov, ensure_ascii=False, indent=2))

    # 도면: 지금 도면의 배치·그림 파일은 휴지통으로, 원본의 도면 목록·배치·그림을 같은 상대 경로로
    if "drawings" in parts:
        old = _layout_files(dst)
        if old:
            to_trash(dst, "도면", "복사 전 도면", [dst / f for f in old])
        for f in _layout_files(src):
            (dst / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / f, dst / f)
        _save_drawings(dst, _drawings(src))                # 원본이 이전 판(drawings.json 없음)이어도 목록을 적는다
        if (src / ROOMS).is_file():
            _copy(src, dst, ROOMS, keep)
    else:                                                   # 식별자가 다른 설비를 가리킬 수 있어 표시를 모두 지운다
        for meta in _drawings(dst):
            lay = load_layout(dst, meta["layout"])
            if lay.get("items"):
                lay["items"] = []
                save_layout(dst, lay, meta["layout"])

    # HW 구성도·수집 구성
    hw_files = HW_FILES + ((COLLECT_LAYOUT,) if "drawings" in parts else ())
    for f in HW_FILES + (COLLECT_LAYOUT,):
        if "hw" in parts and f in hw_files and (src / f).is_file():
            shutil.copy2(src / f, dst / f)
        elif (dst / f).is_file():                           # 가져오지 않으면 지운다(사본에 있다)
            (dst / f).unlink()
    record(dst, "다른 고객사에서 복사", f"{sp.get('company', src.name)}: " + ", ".join(
        ["설비"] + (["도면"] if "drawings" in parts else []) + (["HW 구성도"] if "hw" in parts else [])), backup=folder)
    return {"lines": lines, "backup": folder.name}
