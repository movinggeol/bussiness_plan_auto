"""화면(설치 위치도 배치 도구)에서 설비 마스터를 고치는 기능: 설비 추가·수정·삭제, 설비 그림 올리기.

원칙
- 견적서에서 온 설비는 공정별 수량·그림·명칭(문서에 쓰는 표기)을 화면에서 바꾼다. 모델명·단가·규격은 견적서가 원천이므로
  견적서를 고친 뒤 마스터를 다시 만든다(화면의 견적서 창 rebuild_master, 또는 bpa.py master).
  명칭을 바꾸면 견적서의 명칭을 quote_name 에 남겨, 다시 만들기·삭제·견적서 대조가 같은 설비를 찾게 한다(2026-11-24).
- 화면에서 추가한 설비(source 가 MANUAL_SOURCE)는 모든 값을 화면에서 바꾼다.
- 바꾼 내용은 project.json 과 overrides.json 양쪽에 적는다. overrides.json 에 적어 두어야 마스터를 다시 만들어도
  화면에서 한 작업이 유지된다(added: 추가한 설비, removed: 삭제한 견적서 설비, equipment: 수량·그림·바꾼 명칭).
- 설비 명칭은 띄어쓰기를 무시하고 같은 것으로 본다(중복 확인).
- 마스터를 바꾸기 전에 project.json·overrides.json·layout.json·collection.json 사본을 backup/<시각>_<작업> 폴더에 남긴다.
- 삭제한 설비의 값은 overrides.json 의 removed_detail 에 두어 화면에서 되살릴 수 있게 한다.
- 화면에서 올린 그림은 images/ 아래에 두고 마스터에는 프로젝트 폴더 기준 상대 경로로 적는다.

설계 전체는 docs/layout_tool.md 를 본다.
"""
from __future__ import annotations

import io
import json
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from PIL import Image

from equipment import IT_SUBGROUPS, MANUAL_SOURCE, Equipment, Project, atomic_write
from hwpx_doc import norm
from layout import load_layout, save_layout

IMAGE_DIR = "images"                # 올린 설비 그림을 두는 폴더(프로젝트 폴더 아래)
BACKUP_DIR = "backup"               # 마스터를 바꾸기 전 사본을 두는 폴더(프로젝트 폴더 아래)
BACKUP_FILES = ("project.json", "overrides.json", "layout.json", "collection.json", "drawings.json", "hw_layout.json")


def backup_files(pdir: Path) -> list[str]:
    """사본에 넣는 파일(업체 폴더 기준): 마스터·보충 입력·수집 구성·도면 목록과 모든 도면의 배치(layouts/*.json)."""
    return [f for f in BACKUP_FILES if (pdir / f).exists()] + sorted(
        p.relative_to(pdir).as_posix() for p in (pdir / "layouts").glob("*.json"))
IMAGE_EXT = {".png", ".jpg", ".jpeg"}
IT_GROUP = "IT 시스템"
DEFAULT_GROUP = "자동화 설비"


class MasterError(ValueError):
    """화면에 그대로 보여 줄 수 있는 입력 오류."""


def is_manual(e: Equipment) -> bool:
    return e.source == MANUAL_SOURCE


def group_choices(prj: Project) -> list[list[str]]:
    """구분 선택 목록 [[1단, 2단], ...]: 자동화 설비, IT 시스템의 세부 구분, 마스터에 이미 있는 그 밖의 구분."""
    out = [[DEFAULT_GROUP, ""]] + [[IT_GROUP, s] for s in sorted(IT_SUBGROUPS)]
    for e in prj.hw_items:
        if [e.group, e.subgroup] not in out:
            out.append([e.group, e.subgroup])
    return out


def _load(pdir: Path) -> Project:
    return Project.load(pdir / "project.json")


def _find(prj: Project, eq_id: str, any_cost: bool = False) -> Equipment:
    """H/W 설비를 찾는다. any_cost 이면 N/W 항목도 찾는다(범례에 넣는 N/W 항목의 그림)."""
    e = next((e for e in (prj.equipment if any_cost else prj.hw_items) if e.id == eq_id), None)
    if e is None:
        raise MasterError(f"없는 설비입니다: {eq_id}")
    return e


def _qty(raw, processes: list[str], label: str) -> dict[str, int]:
    """공정별 수량 입력을 확인한다. 0 인 공정은 빼고 돌려준다."""
    out: dict[str, int] = {}
    for proc, n in (raw or {}).items():
        if proc not in processes:
            raise MasterError(f"{label} 수량: 없는 공정입니다: {proc}")
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise MasterError(f"{label} 수량은 0 이상의 정수여야 합니다: {proc}") from None
        if n < 0:
            raise MasterError(f"{label} 수량은 0 이상의 정수여야 합니다: {proc}")
        if n:
            out[proc] = n
    return out


def _name(prj: Project, e: Equipment, data: dict) -> str:
    """입력한 명칭을 확인해 돌려준다. 다른 설비의 명칭·견적서 명칭과 같으면(띄어쓰기 무시) 받지 않는다."""
    name = str(data.get("name", e.name)).strip()
    if not name:
        raise MasterError("설비 명칭을 입력하십시오.")
    if any(o is not e and norm(name) in (norm(o.name), norm(o.quote_label)) for o in prj.equipment):
        raise MasterError(f"같은 명칭의 설비가 이미 있습니다(띄어쓰기는 구분하지 않습니다): {name}")
    return name


def _apply(prj: Project, e: Equipment, data: dict, is_new: bool) -> None:
    """입력 값을 설비에 넣는다. 견적서에서 온 설비는 수량과 명칭(문서에 쓰는 표기)만 받는다."""
    if not is_new and not is_manual(e) and "name" in data:
        name, quoted = _name(prj, e, data), e.quote_label
        e.name, e.quote_name = name, ("" if name == quoted else quoted)   # 견적서 표기로 되돌리면 quote_name 을 비운다
    if is_new or is_manual(e):
        name = _name(prj, e, data)
        group = str(data.get("group", e.group)).strip() or DEFAULT_GROUP
        subgroup = str(data.get("subgroup", e.subgroup)).strip()
        if group == IT_GROUP and subgroup not in IT_SUBGROUPS:
            raise MasterError(f"IT 시스템의 세부 구분은 {sorted(IT_SUBGROUPS)} 중 하나여야 합니다.")
        try:
            price = int(data.get("unit_price", e.unit_price) or 0)
        except (TypeError, ValueError):
            raise MasterError("단가는 0 이상의 정수(원)여야 합니다.") from None
        if price < 0:
            raise MasterError("단가는 0 이상의 정수(원)여야 합니다.")
        e.name, e.group, e.subgroup, e.unit_price = name, group, subgroup, price
        e.model = str(data.get("model", e.model)).strip()
        e.spec = str(data.get("spec", e.spec)).replace("\r\n", "\n").strip()
        e.maker = str(data.get("maker", e.maker)).strip()
    if "qty_new" in data:
        e.qty_new = _qty(data["qty_new"], prj.processes, "신규")
    if "qty_existing" in data:
        e.qty_existing = _qty(data["qty_existing"], prj.processes, "기존")


def backup_master(pdir: Path, reason: str) -> Path | None:
    """마스터를 바꾸기 전 사본을 backup/<YYYYMMDD-HHMMSS-mmm>_<작업>/ 에 남긴다. 사본 폴더를 돌려준다.

    이름에 1/1000초까지 넣어, 같은 초에 만든 사본도 이름 순서가 시간 순서가 되게 한다.

    backup_files 의 파일(마스터, 보충 입력, 수집 구성, 도면 목록, 모든 도면의 배치)을 복사한다. 오래된 사본을 지우지는 않는다.
    """
    files = backup_files(pdir)
    if not files:
        return None
    now = datetime.now()
    base = f"{now:%Y%m%d-%H%M%S}-{now.microsecond // 1000:03d}_{reason}"
    folder, n = pdir / BACKUP_DIR / base, 1
    while folder.exists():                    # 같은 초에 두 번 바꾼 경우
        n += 1
        folder = pdir / BACKUP_DIR / f"{base}_{n}"
    folder.mkdir(parents=True)
    for f in files:
        (folder / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdir / f, folder / f)
    return folder


def list_backups(pdir: Path) -> list[dict]:
    """사본 목록(새것부터): [{"name": 폴더 이름, "time": "2026-11-17 09:30:12", "reason": 작업}]."""
    root = pdir / BACKUP_DIR
    out = []
    for d in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True) if root.exists() else []:
        stamp, _, reason = d.name.partition("_")
        try:
            when = datetime.strptime(stamp[:15], "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        out.append({"name": d.name, "time": when, "reason": reason})
    return out


def restore_backup(pdir: Path, name: str) -> list[str]:
    """사본으로 되돌린다. 되돌리기 전의 현재 상태도 사본으로 남긴다. 되돌린 파일 이름을 돌려준다."""
    folder = pdir / BACKUP_DIR / name
    if not name or Path(name).name != name or not folder.is_dir():      # 사본 폴더 이름만 받는다(경로·빈 값 거부)
        raise MasterError(f"없는 사본입니다: {name}")
    backup_master(pdir, "사본 복원")
    done = []
    for src in sorted(p for p in folder.rglob("*.json")):
        f = src.relative_to(folder).as_posix()
        if f in BACKUP_FILES or f.startswith("layouts/"):
            (pdir / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, pdir / f)
            done.append(f)
    return done


def save_master(pdir: Path, prj: Project, reason: str | None = None, edit=None) -> None:
    """project.json 을 저장하고, 화면에서 정한 값(수량·그림·추가·색)을 overrides.json 에도 적는다.

    reason 을 주면 바꾸기 전에 사본을 남긴다(backup_master). edit(ov) 는 overrides.json 내용을 더 고칠 때 쓴다
    (삭제 기록 추가·제거).
    """
    if reason:
        backup_master(pdir, reason)
    prj.save(pdir / "project.json")
    ov_path = pdir / "overrides.json"
    if not ov_path.exists():
        return
    ov = json.loads(ov_path.read_text(encoding="utf-8"))
    entries = ov.setdefault("equipment", {})
    by_key = {norm(k): v for k, v in entries.items()}
    added = []
    for e in prj.hw_items:
        if is_manual(e):
            entry = {"id": e.id, "name": e.name, "group": e.group, "subgroup": e.subgroup, "model": e.model,
                     "spec": e.spec, "unit_price": e.unit_price, "maker": e.maker, "qty_new": e.qty_new,
                     "qty_existing": e.qty_existing, "image": e.image}
            if e.in_legend is not None:
                entry["in_legend"] = e.in_legend
            added.append(entry)
            continue
        entry = by_key.get(norm(e.quote_label))      # 항목의 키는 견적서의 명칭이다
        if entry is None:                            # 견적서의 명칭이 바뀌었으면(화면 표기로 고침) 이전 키의 항목을 옮긴다
            old = next((k for k, v in entries.items() if v.get("name") and norm(v["name"]) == norm(e.name)), None)
            entry = entries.pop(old) if old else {"id": e.id}
            entries[e.quote_label] = entry
        if e.quote_name:
            entry["name"] = e.name
        else:
            entry.pop("name", None)
        entry["qty_new"] = dict(e.qty_new)
        if e.qty_existing:
            entry["qty_existing"] = dict(e.qty_existing)
        else:
            entry.pop("qty_existing", None)
        if e.image:
            entry["image"] = e.image
        if e.in_legend is None:
            entry.pop("in_legend", None)
        else:
            entry["in_legend"] = e.in_legend
    nw_items = prj.nw_items                  # N/W 항목: 범례 포함 여부와 그림만 화면에서 정한다(network 목록의 같은 순서)
    for i, nw in enumerate(ov.get("network", [])):
        e = next((x for x in nw_items if x.id == nw.get("id", f"nw{i + 1}")), None)
        if e is None:
            continue
        for key, value in (("in_legend", e.in_legend), ("image", e.image or None)):
            if value is None:
                nw.pop(key, None)
            else:
                nw[key] = value
    if added:
        ov["added"] = added
    else:
        ov.pop("added", None)
    ov["new_color"], ov["existing_color"] = prj.new_color, prj.existing_color
    for key, value in (("numbering", prj.numbering), ("legend", prj.legend)):
        if value:
            ov[key] = value
        else:
            ov.pop(key, None)
    if edit:
        edit(ov)
    atomic_write(ov_path, json.dumps(ov, ensure_ascii=False, indent=2))


def add_equipment(pdir: Path, data: dict) -> Equipment:
    """설비를 추가한다(H/W 구입비 항목). 식별자는 eq_1, eq_2 … 중 쓰지 않는 것을 붙인다."""
    prj = _load(pdir)
    e = Equipment(id=_next_id(prj), name="", source=MANUAL_SOURCE)
    _apply(prj, e, data, is_new=True)
    # N/W 항목(4.4) 앞, H/W 항목의 끝에 넣는다.
    at = max((i for i, x in enumerate(prj.equipment) if x.cost_type == "HW"), default=-1) + 1
    prj.equipment.insert(at, e)
    save_master(pdir, prj, "설비 추가")
    return e


def update_equipment(pdir: Path, eq_id: str, data: dict) -> Equipment:
    prj = _load(pdir)
    e = _find(prj, eq_id)
    _apply(prj, e, data, is_new=False)
    save_master(pdir, prj, "설비 수정")
    return e


def _next_id(prj: Project) -> str:
    used = {e.id for e in prj.equipment}
    n = 1
    while f"eq_{n}" in used:
        n += 1
    return f"eq_{n}"


def delete_equipment(pdir: Path, eq_id: str) -> int:
    """설비를 마스터에서 지우고, 모든 도면에 놓은 그 설비의 표시도 지운다. 지운 표시 수를 돌려준다.

    견적서에서 온 설비는 overrides.json 의 removed 에 명칭을 적어, 마스터를 다시 만들어도 빠지게 한다.
    지운 설비의 값은 removed_detail 에 두어 화면에서 되살릴 수 있다(restore_equipment). 그림 파일은 지우지 않는다.
    """
    prj = _load(pdir)
    e = _find(prj, eq_id)
    prj.equipment.remove(e)
    from workspace import list_drawings
    changes = []                                     # (배치 파일, 남길 표시) — 지울 것이 있는 도면만
    for meta in list_drawings(pdir):
        lay = load_layout(pdir, meta["layout"])
        kept = [it for it in lay.get("items", []) if it["eq"] != eq_id]
        if len(kept) != len(lay.get("items", [])):
            changes.append((meta["layout"], lay, kept))
    dropped = sum(len(lay["items"]) - len(kept) for _, lay, kept in changes)
    stamp = f"{datetime.now():%Y-%m-%d %H:%M:%S}"

    def edit(ov: dict) -> None:
        if not is_manual(e):
            ov["removed"] = sorted(set(ov.get("removed", [])) | {e.quote_label})   # 견적서의 명칭으로 적는다
        ov.setdefault("removed_detail", []).append(
            {"trash_id": f"{e.id}@{stamp}", "deleted_at": stamp, "placed": dropped, "equipment": asdict(e)})

    save_master(pdir, prj, "설비 삭제", edit)        # 사본에는 지우기 전의 배치가 들어간다
    for file, lay, kept in changes:
        lay["items"] = kept
        save_layout(pdir, lay, file)
    return dropped


def list_removed(pdir: Path) -> list[dict]:
    """삭제한 설비 목록(새것부터). restorable 이 False 인 것은 값이 남아 있지 않아 화면에서 되살릴 수 없다."""
    ov_path = pdir / "overrides.json"
    if not ov_path.exists():
        return []
    ov = json.loads(ov_path.read_text(encoding="utf-8"))
    out = [{"trash_id": d["trash_id"], "name": d["equipment"]["name"], "deleted_at": d["deleted_at"],
            "manual": d["equipment"].get("source") == MANUAL_SOURCE, "restorable": True}
           for d in reversed(ov.get("removed_detail", []))]
    known = {norm(d["equipment"].get(k) or "") for d in ov.get("removed_detail", []) for k in ("name", "quote_name")}
    out += [{"trash_id": "", "name": n, "deleted_at": "", "manual": False, "restorable": False}
            for n in ov.get("removed", []) if norm(n) not in known]
    return out


def restore_equipment(pdir: Path, trash_id: str) -> Equipment:
    """삭제한 설비를 마스터에 되살린다(H/W 항목의 끝). 도면에 놓았던 표시는 되살리지 않는다."""
    ov_path = pdir / "overrides.json"
    ov = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
    hit = next((d for d in ov.get("removed_detail", []) if d["trash_id"] == trash_id), None)
    if hit is None:
        raise MasterError("되살릴 설비의 값이 남아 있지 않습니다.")
    prj = _load(pdir)
    e = Equipment(**hit["equipment"])
    if any({norm(o.name), norm(o.quote_label)} & {norm(e.name), norm(e.quote_label)} for o in prj.equipment):
        raise MasterError(f"같은 명칭의 설비가 이미 있습니다: {e.name}")
    if any(o.id == e.id for o in prj.equipment):
        e.id = _next_id(prj)
    at = max((i for i, x in enumerate(prj.equipment) if x.cost_type == "HW"), default=-1) + 1
    prj.equipment.insert(at, e)

    def edit(o: dict) -> None:
        o["removed_detail"] = [d for d in o.get("removed_detail", []) if d["trash_id"] != trash_id]
        o["removed"] = [n for n in o.get("removed", []) if norm(n) not in (norm(e.name), norm(e.quote_label))]
        for key in ("removed_detail", "removed"):
            if not o[key]:
                o.pop(key)

    save_master(pdir, prj, "설비 되살리기", edit)
    return e


def set_legend(pdir: Path, data: dict) -> Project:
    """범례 설정을 저장한다: numbering(번호 순서, 설비 식별자 목록), in_legend({식별자: 넣는지}), legend(모양).

    도면에 놓인 설비는 범례에서 뺄 수 없다(번호가 없어진다). 바꾸기 전 사본을 남긴다("범례 설정").
    """
    from legend import default_in_legend, normalize_legend_style
    from workspace import layouts
    prj = _load(pdir)
    by_id = {e.id: e for e in prj.equipment}
    numbering = data.get("numbering", prj.numbering)
    if not isinstance(numbering, list) or any(x not in by_id for x in numbering) or len(set(numbering)) != len(numbering):
        raise MasterError("번호 순서가 올바르지 않습니다(마스터에 없는 설비나 겹친 설비가 있습니다).")
    flags = data.get("in_legend") or {}
    if not isinstance(flags, dict) or any(k not in by_id or not isinstance(v, bool) for k, v in flags.items()):
        raise MasterError("범례 포함 값이 올바르지 않습니다.")
    try:
        style = normalize_legend_style(data.get("legend", prj.legend))
    except ValueError as err:
        raise MasterError(str(err)) from None
    placed = {it["eq"] for _, lay in layouts(pdir) for it in lay.get("items", [])}
    busy = [by_id[k].name for k, v in flags.items() if not v and k in placed]
    if busy:
        raise MasterError("도면에 배치된 설비는 범례에서 뺄 수 없습니다(먼저 도면에서 지우십시오): " + ", ".join(busy))
    for k, v in flags.items():
        by_id[k].in_legend = None if v == default_in_legend(by_id[k]) else v
    prj.numbering, prj.legend = list(numbering), style
    save_master(pdir, prj, "범례 설정")
    return prj


def set_equipment_image(pdir: Path, eq_id: str, filename: str, body: bytes) -> Path:
    """설비 그림(PNG·JPG)을 프로젝트 폴더의 images/<식별자>.<확장자> 로 저장하고 마스터에 상대 경로를 적는다."""
    ext = Path(filename).suffix.lower()
    if ext not in IMAGE_EXT:
        raise MasterError("설비 그림은 PNG, JPG 파일만 올릴 수 있습니다.")
    try:
        with Image.open(io.BytesIO(body)) as im:
            im.verify()
    except Exception:
        raise MasterError("그림 파일을 읽지 못했습니다.") from None
    prj = _load(pdir)
    e = _find(prj, eq_id, any_cost=True)
    folder = pdir / IMAGE_DIR
    folder.mkdir(exist_ok=True)
    path = folder / f"{eq_id}{ext}"
    backup_master(pdir, "그림 올리기")
    path.write_bytes(body)
    e.image = f"{IMAGE_DIR}/{path.name}"          # 프로젝트 폴더 기준 상대 경로(폴더를 옮겨도 유지된다)
    save_master(pdir, prj)
    return path


def external_images(prj: Project) -> list[Equipment]:
    """그림이 프로젝트 폴더 밖(전체 경로)에 있는 설비."""
    return [e for e in prj.hw_items if e.image and Path(e.image).is_absolute()]


def collect_images(pdir: Path) -> dict:
    """프로젝트 폴더 밖의 설비 그림을 images/<식별자>.<확장자> 로 복사하고 마스터의 경로를 상대 경로로 바꾼다.

    원본은 그대로 둔다. {"copied": [설비 명칭], "missing": [원본을 찾지 못한 설비 명칭]} 을 돌려준다.
    """
    prj = _load(pdir)
    copied, missing = [], []
    for e in external_images(prj):
        src = Path(e.image)
        if not src.is_file():
            missing.append(e.name)
            continue
        folder = pdir / IMAGE_DIR
        folder.mkdir(exist_ok=True)
        dst = folder / f"{e.id}{src.suffix.lower()}"
        shutil.copyfile(src, dst)
        e.image = f"{IMAGE_DIR}/{dst.name}"
        copied.append(e.name)
    if copied:
        save_master(pdir, prj, "그림 모으기")
    return {"copied": copied, "missing": missing}
