"""화면(설치 위치도 배치 도구)에서 설비 마스터를 고치는 기능: 설비 추가·수정·삭제, 설비 그림 올리기,
견적서 등록과 견적서로 기준정보 다시 만들기.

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
import os
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from PIL import Image

from equipment import IT_SUBGROUPS, MANUAL_SOURCE, Equipment, Project, atomic_write, quote_dups, quote_label_key
from hwpx_doc import norm
from layout import load_layout, save_layout

IMAGE_DIR = "images"                # 올린 설비 그림을 두는 폴더(프로젝트 폴더 아래)
BACKUP_DIR = "backup"               # 마스터를 바꾸기 전 사본을 두는 폴더(프로젝트 폴더 아래)
# HW 구성도 좌표 배치(hw_canvas.json)와 2.7.1 그림 배치(collect_layout.json)도 넣는다(2026-12-03, 변경 기록에서 되돌릴 때 함께 돌아오게)
BACKUP_FILES = ("project.json", "overrides.json", "layout.json", "collection.json", "drawings.json", "hw_layout.json",
                "hw_canvas.json", "collect_layout.json")
WHO_FILE = "who.json"               # 사본 폴더 안: 사본을 남긴 사람·PC·창(history.actor). 되돌릴 때 복사하지 않는다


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


NO_PROCESS = "-"            # 공정에 속하지 않는 수량(사무실 PC·모바일 등, 2026-11-24 사용자 요청). N/W 항목의 수량 키와 같다
# 칸 하나(위치별 수량, 합계 칸)의 상한. 화면(03_equipment_table.js 의 MAX_QTY)과 같은 값이다(2026-12-04 기능 점검: 상한이 없어 큰 수를 넣자
# 자동 배치가 도면 밖까지 놓았고, 앞선 점검에서는 서버가 멈췄다)
MAX_QTY = 999


def _qty(raw, processes: list[str], label: str, what: str = "공정") -> dict[str, int]:
    """열(설치 위치 또는 공정)별 수량 입력을 확인한다. 0 인 열은 빼고 돌려준다. 공정 없음(NO_PROCESS)도 받는다."""
    out: dict[str, int] = {}
    for proc, n in (raw or {}).items():
        if proc not in processes and proc != NO_PROCESS:
            raise MasterError(f"{label} 수량: 없는 {what}입니다: {proc}")
        # 소수(2.5)는 버리지 않고 거절한다(2026-12-04 기능 점검: 화면마다 2·3·25 로 다르게 저장됐다)
        if isinstance(n, bool) or (isinstance(n, float) and n != int(n)):
            raise MasterError(f"{label} 수량은 0~{MAX_QTY} 사이의 정수여야 합니다: {proc}")
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise MasterError(f"{label} 수량은 0~{MAX_QTY} 사이의 정수여야 합니다: {proc}") from None
        if n < 0 or n > MAX_QTY:
            raise MasterError(f"{label} 수량은 0~{MAX_QTY} 사이의 정수여야 합니다: {proc}")
        if n:
            out[proc] = n
    return out


def _plan(raw) -> dict[str, int]:
    """합계 칸에 정한 수량({"new"|"existing": n})을 확인한다."""
    if not isinstance(raw, dict) or set(raw) - {"new", "existing"}:
        raise MasterError("합계 칸의 수량은 신규·기존마다 0 이상의 정수여야 합니다.")
    out = {}
    for kind, n in raw.items():
        if n is None:
            continue
        if isinstance(n, bool) or not isinstance(n, int) or n < 0 or n > MAX_QTY:
            raise MasterError(f"합계 칸의 수량은 신규·기존마다 0~{MAX_QTY} 사이의 정수여야 합니다.")
        out[kind] = n
    return out


def _ident(model: str, spec: str) -> str:
    """같은 명칭 설비를 가르는 값: 모델명, 없으면 규격(띄어쓰기 무시)."""
    return norm(model) or norm(spec)


def _name(prj: Project, e: Equipment, data: dict) -> str:
    """입력한 명칭을 확인해 돌려준다. 다른 설비의 명칭·견적서 명칭과 같으면(띄어쓰기 무시) 모델명(없으면 규격)이 달라야 받는다
    (2026-11-26 사용자 결정: 명칭이 같아도 규격·제조사·단가가 다른 설비를 여러 개 둔다. 문서 행은 equipment.RowKeys 로 짝짓는다)."""
    name = str(data.get("name", e.name)).strip()
    if not name:
        raise MasterError("설비 명칭을 입력하십시오.")
    same = [o for o in prj.equipment if o is not e and norm(name) in (norm(o.name), norm(o.quote_label))]
    if same:
        mine = _ident(str(data.get("model", e.model)), str(data.get("spec", e.spec)))
        if not mine or any(_ident(o.model, o.spec) == mine for o in same):
            raise MasterError(f"같은 명칭의 설비가 이미 있습니다: {name}. 같은 명칭으로 하나 더 두려면 모델명(없으면 규격)을 다르게 적으십시오.")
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
    what = "공정" if prj.locations is None else "설치 위치"
    if "qty_new" in data:
        e.qty_new = _qty(data["qty_new"], prj.columns, "신규", what)
    if "qty_existing" in data:
        e.qty_existing = _qty(data["qty_existing"], prj.columns, "기존", what)
    if "qty_plan" in data:
        e.qty_plan = _plan(data["qty_plan"])
    # 합계 칸에 정한 수량은 위치별 수량의 합이 그보다 많을 때만 남긴다(같거나 적어지면 넘친 것이 없다)
    e.qty_plan = {k: n for k, n in e.qty_plan.items() if n < (e.new_total if k == "new" else e.existing_total)}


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
    from history import actor
    (folder / WHO_FILE).write_text(json.dumps(actor(), ensure_ascii=False), encoding="utf-8")
    return folder


def list_backups(pdir: Path) -> list[dict]:
    """사본 목록(새것부터): [{"name": 폴더 이름, "time": "2026-11-17 09:30:12", "reason": 작업, "who": 남긴 사람(없으면 빈 값)}]."""
    root = pdir / BACKUP_DIR
    out = []
    for d in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True) if root.exists() else []:
        stamp, _, reason = d.name.partition("_")
        try:
            when = datetime.strptime(stamp[:15], "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        out.append({"name": d.name, "time": when, "reason": reason, "who": _who(d)})
    return out


def _who(folder: Path) -> str:
    from history import who
    try:
        return who(json.loads((folder / WHO_FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return ""


def restore_backup(pdir: Path, name: str) -> list[str]:
    """사본으로 되돌린다. 되돌리기 전의 현재 상태도 사본으로 남긴다. 되돌린 파일 이름을 돌려준다."""
    folder = pdir / BACKUP_DIR / name
    if not name or Path(name).name != name or not folder.is_dir():      # 사본 폴더 이름만 받는다(경로·빈 값 거부)
        raise MasterError(f"없는 사본입니다: {name}")
    before = backup_master(pdir, "사본 복원")
    done = []
    for src in sorted(p for p in folder.rglob("*.json")):
        f = src.relative_to(folder).as_posix()
        if f in BACKUP_FILES or f.startswith("layouts/"):
            (pdir / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, pdir / f)
            done.append(f)
    from history import record
    stamp, _, reason = name.partition("_")
    record(pdir, "사본 복원", f"{reason} 직전({_stamp_text(stamp)})으로 되돌림", backup=before)
    return done


def _stamp_text(stamp: str) -> str:
    try:
        return datetime.strptime(stamp[:15], "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return stamp


def save_master(pdir: Path, prj: Project, reason: str | None = None, edit=None) -> Path | None:
    """project.json 을 저장하고, 화면에서 정한 값(수량·그림·추가·색)을 overrides.json 에도 적는다.

    reason 을 주면 바꾸기 전에 사본을 남긴다(backup_master). edit(ov) 는 overrides.json 내용을 더 고칠 때 쓴다
    (삭제 기록 추가·제거). 남긴 사본 폴더를 돌려준다(없으면 None).
    """
    folder = backup_master(pdir, reason) if reason else None
    prj.save(pdir / "project.json")
    ov_path = pdir / "overrides.json"
    if not ov_path.exists():
        return folder
    ov = json.loads(ov_path.read_text(encoding="utf-8"))
    entries = ov.setdefault("equipment", {})
    by_key = {norm(k): v for k, v in entries.items()}
    dups = quote_dups(prj.hw_items)                  # 견적서의 명칭이 같은 설비가 여럿이면 모델명을 붙인 열쇠를 쓴다(2026-11-27)
    added = []
    for e in prj.hw_items:
        if is_manual(e):
            entry = {"id": e.id, "name": e.name, "group": e.group, "subgroup": e.subgroup, "model": e.model,
                     "spec": e.spec, "unit_price": e.unit_price, "maker": e.maker, "qty_new": e.qty_new,
                     "qty_existing": e.qty_existing, "image": e.image}
            if e.in_legend is not None:
                entry["in_legend"] = e.in_legend
            if e.qty_plan:
                entry["qty_plan"] = dict(e.qty_plan)
            added.append(entry)
            continue
        dup = norm(e.quote_label) in dups
        label = quote_label_key(e.quote_label, e.model, e.spec, dup)
        entry = by_key.get(norm(label))              # 항목의 키는 견적서의 명칭(같은 명칭이 여럿이면 모델명을 붙인 것)이다
        if entry is None:                            # 견적서의 명칭이 바뀌었으면(화면 표기로 고침) 이전 키의 항목을 옮긴다
            old = None if dup else next((k for k, v in entries.items() if v.get("name") and norm(v["name"]) == norm(e.name)), None)
            entry = entries.pop(old) if old else {"id": e.id}
            entries[label] = entry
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
        if e.qty_plan:
            entry["qty_plan"] = dict(e.qty_plan)
        else:
            entry.pop("qty_plan", None)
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
    for key, value in (("numbering", prj.numbering), ("legend", prj.legend), ("funding", prj.funding)):
        if value:
            ov[key] = value
        else:
            ov.pop(key, None)
    if prj.locations is None:                  # 설치 위치(2026-11-25): 정한 고객사만 적는다(빈 목록도 정한 것이다)
        ov.pop("locations", None)
    else:
        ov["locations"] = list(prj.locations)
    if edit:
        edit(ov)
    atomic_write(ov_path, json.dumps(ov, ensure_ascii=False, indent=2))
    return folder


LOCATION_MAX = 30          # 설치 위치 이름 글자 수


def set_locations(pdir: Path, names, renamed=None, unassigned: dict | None = None, moved_out: dict | None = None) -> Project:
    """설치 위치(2.2 설치 수량 열) 목록을 정한다(2026-11-25 사용자 결정, docs/location_table.md).

    names: 새 목록(순서가 2.2 열 순서). renamed: {이전 이름: 새 이름}. 이름을 바꾼 위치는 설비 수량의 키도 옮긴다.
    공정 목록을 쓰던 고객사는 처음 정할 때 그 이름들이 이전 이름이다.
    수량이 있는 위치를 목록에서 빼면 그 수량을 '미정'(키 "-")으로 돌린다. 설비별 신규·기존 수량(합계)은 그대로다(2026-11-26 사용자 요청:
    수량을 먼저 정하고 위치는 나중에 나눈다. 전에는 받지 않았다). unassigned 를 주면 {뺀 위치: 미정으로 돌린 대수}를 채운다.
    바꾼 이름이 목록에서 뺀 다른 위치의 이름과 같으면 그 위치에 남은 수량과 합쳐진다. moved_out 을 주면 수량을 옮긴 이름 바꾸기를
    {이전 이름: {"to": 새 이름, "qty": 옮긴 대수, "merged": 새 이름에 원래 있던 대수}}로 채운다(2026-12-02 사용자 점검: 이름을 바꾸면 수량이
    알림 없이 옮겨져 화장실 수량이 완제품 냉동실로 넘어갔다. 화면은 저장 전에 확인받고 저장 뒤 이 값으로 알린다).
    """
    prj = _load(pdir)
    if not isinstance(names, list):
        raise MasterError("설치 위치 목록이 올바르지 않습니다.")
    clean: list[str] = []
    for raw in names:
        name = " ".join(str(raw).split())
        if not name:
            raise MasterError("설치 위치 이름을 입력하십시오.")
        if name == NO_PROCESS or "," in name or len(name) > LOCATION_MAX:
            raise MasterError(f"설치 위치 이름은 쉼표 없이 {LOCATION_MAX}자 이내로 적으십시오: {name}")
        if norm(name) in {norm(x) for x in clean}:
            raise MasterError(f"같은 설치 위치가 두 번 있습니다(띄어쓰기는 구분하지 않습니다): {name}")
        clean.append(name)
    moves = {str(o): " ".join(str(n).split()) for o, n in (renamed or {}).items() if str(o) != " ".join(str(n).split())}
    for old, new in moves.items():
        if old not in prj.columns:
            raise MasterError(f"없는 설치 위치입니다: {old}")
        if new not in clean:
            raise MasterError(f"바꾼 이름이 목록에 없습니다: {new}")
    def total(key: str) -> int:
        return sum(q.get(key, 0) for e in prj.equipment for q in (e.qty_new, e.qty_existing))

    # 새 이름에 원래 있던 수량(그 이름도 다른 이름으로 바뀌면 비워지므로 0)
    report = {old: {"to": new, "qty": total(old), "merged": 0 if new in moves else total(new)} for old, new in moves.items()}
    for e in prj.equipment:
        for qty in (e.qty_new, e.qty_existing):
            taken = {old: qty.pop(old) for old in moves if old in qty}      # 먼저 모두 빼고 넣는다(두 이름을 맞바꿔도 섞이지 않는다)
            for old, n in taken.items():
                qty[moves[old]] = qty.get(moves[old], 0) + n
    if moved_out is not None:
        moved_out.update({old: r for old, r in report.items() if r["qty"]})
    moved: dict[str, int] = {}
    for e in prj.hw_items:
        for q in (e.qty_new, e.qty_existing):
            for k in [k for k in q if k != NO_PROCESS and k not in clean]:
                n = q.pop(k)
                if n:
                    q[NO_PROCESS] = q.get(NO_PROCESS, 0) + n
                    moved[k] = moved.get(k, 0) + n
    if unassigned is not None:
        unassigned.update(moved)
    prj.locations = clean
    folder = save_master(pdir, prj, "설치 위치")
    from history import record
    for old, r in report.items():                    # 이름을 바꿔 수량이 옮겨 간 것과 뺀 위치의 수량을 '미정'으로 돌린 것을 남긴다
        if r["qty"]:
            record(pdir, "설치 위치 이름 변경", f"{old} → {r['to']}(수량 {r['qty']}대 옮김)", r["qty"], folder)
    for k, n in moved.items():
        record(pdir, "설치 위치 삭제", f"{k}(수량 {n}대를 미정으로)", n, folder)
    return prj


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


def drop_zero_placements(pdir: Path, eq_id: str) -> int:
    """수량(신규·기존)이 모두 0 이 된 설비의 도면 표시를 모든 도면에서 지운다. 지운 표시 수를 돌려준다.

    수량이 0 인 설비는 범례(번호 목록)에서 빠지므로, 도면에 남은 표시는 없는 설비를 가리키게 되어 화면이 배치를 저장하지 못했다
    (설비 표에서 놓아 둔 설비의 수량을 0 으로 줄인 경우, 2026-11-26 화면 시연). 설비를 지울 때와 같이 표시를 뺀다. 지우기 전
    배치는 수량을 고칠 때 남긴 기준정보 사본(backup/)에 들어 있다."""
    prj = _load(pdir)
    e = next((x for x in prj.hw_items if x.id == eq_id), None)
    if e is None or e.new_total or e.existing_total:
        return 0
    changes, placed, _, _ = _removal(pdir, [e])            # 수량 0 은 지운 것이 아니므로 수집 구성은 그대로 둔다
    _drop_placements(pdir, changes)
    if placed[e.id]:
        from history import record
        last = list_backups(pdir)                           # 수량을 고칠 때 바로 앞에 남긴 사본(설비 수정)
        record(pdir, "도면 표시 삭제", f"{e.name}(수량 0, 표시 {placed[e.id]}개)", placed[e.id], last[0]["name"] if last else None)
    return placed[e.id]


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
    changes, placed, edit, col = _removal(pdir, [e])
    folder = save_master(pdir, prj, "설비 삭제", edit)   # 사본에는 지우기 전의 배치·수집 구성이 들어간다
    _drop_placements(pdir, changes)
    _save_collection(pdir, col)
    from history import record
    record(pdir, "설비 삭제", e.name + (f"(도면 표시 {placed[e.id]}개 함께 지움)" if placed[e.id] else ""), placed[e.id], folder)
    return placed[e.id]


def _save_collection(pdir: Path, col: dict | None) -> None:
    """지운 설비를 뺀 수집 구성을 저장한다(바뀐 것이 있을 때만, 2026-11-30)."""
    if col is not None:
        from collection import save_collection
        save_collection(pdir, col)


def placed_counts(pdir: Path) -> dict[str, int]:
    """설비 식별자 -> 모든 도면에 놓인 수."""
    from workspace import list_drawings
    out: dict[str, int] = {}
    for meta in list_drawings(pdir):
        for it in load_layout(pdir, meta["layout"]).get("items", []):
            out[it["eq"]] = out.get(it["eq"], 0) + 1
    return out


def _removal(pdir: Path, removed: list[Equipment]):
    """설비를 지울 때 함께 할 일: (지울 표시가 있는 도면 [(배치 파일, 배치, 남길 표시)], {식별자: 지운 표시 수},
    overrides.json 고치기 함수). 견적서 설비는 removed 에, 지운 값은 removed_detail 에 적어 되살릴 수 있게 한다."""
    from workspace import list_drawings
    ids = {e.id for e in removed}
    changes, placed = [], {e.id: 0 for e in removed}
    for meta in list_drawings(pdir):
        lay = load_layout(pdir, meta["layout"])
        kept = [it for it in lay.get("items", []) if it["eq"] not in ids]
        for it in lay.get("items", []):
            if it["eq"] in ids:
                placed[it["eq"]] += 1
        if len(kept) != len(lay.get("items", [])):
            changes.append((meta["layout"], lay, kept))
    stamp = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    dups = quote_dups(_load(pdir).hw_items) if (pdir / "project.json").exists() else set()   # 지우기 전 기준정보로 센다
    # 수집 구성(2.1 HW 구성도·2.8 표준연계)에서 지운 설비를 가리키는 곳도 뺀다(2026-11-30 결함: 2.1 에 식별자가 그대로 그려졌다).
    # 뺀 자리는 삭제 기록에 두어 되살릴 때 다시 넣는다(restore_equipment)
    from collection import load_collection, remove_refs
    col = load_collection(pdir) if (pdir / "collection.json").exists() else None
    col_recs, col_new = {}, col
    for e in removed:
        if col_new is not None:
            col_new, col_recs[e.id] = remove_refs(col_new, e.id)

    def edit(ov: dict) -> None:
        for e in removed:
            if not is_manual(e):                      # 견적서의 명칭(같은 명칭이 여럿이면 모델명을 붙인 열쇠)으로 적는다
                key = quote_label_key(e.quote_label, e.model, e.spec, norm(e.quote_label) in dups)
                ov["removed"] = sorted(set(ov.get("removed", [])) | {key})
            ov.setdefault("removed_detail", []).append(
                {"trash_id": f"{e.id}@{stamp}", "deleted_at": stamp, "placed": placed[e.id], "equipment": asdict(e),
                 **({"collection": col_recs[e.id]} if col_recs.get(e.id) else {})})
    return changes, placed, edit, (col_new if col_new != col else None)


def _drop_placements(pdir: Path, changes) -> None:
    for file, lay, kept in changes:
        lay["items"] = kept
        save_layout(pdir, lay, file)


def apply_edits(pdir: Path, edits: dict[str, dict], adds: list[dict], deletes: list[str], reason: str) -> dict:
    """여러 설비를 한 번에 고치고 사본 하나를 남긴다(사업계획서 값 가져오기, docs/doc_import.md 5장).

    edits: {설비 식별자: 설비 정보 창과 같은 입력(_apply)}, adds: 추가할 설비 입력 목록, deletes: 지울 설비 식별자.
    하나라도 받을 수 없으면 아무것도 저장하지 않고 MasterError. 돌려주는 값: {"added": [식별자], "placed_removed": 지운 표시 수}"""
    prj = _load(pdir)
    gone = [_find(prj, eq_id) for eq_id in deletes]
    for e in gone:                                   # 먼저 지운다(지운 설비의 명칭을 다른 설비가 받을 수 있게)
        prj.equipment.remove(e)
    for eq_id, data in edits.items():
        _apply(prj, _find(prj, eq_id), data, is_new=False)
    added = []
    for data in adds:
        e = Equipment(id=_next_id(prj), name="", source=MANUAL_SOURCE)
        _apply(prj, e, data, is_new=True)
        at = max((i for i, x in enumerate(prj.equipment) if x.cost_type == "HW"), default=-1) + 1
        prj.equipment.insert(at, e)
        added.append(e.id)
    changes, placed, edit, col = _removal(pdir, gone) if gone else ([], {}, None, None)
    save_master(pdir, prj, reason, edit)
    _drop_placements(pdir, changes)
    _save_collection(pdir, col)
    return {"added": added, "placed_removed": sum(placed.values())}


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
    known |= {norm(quote_label_key(d["equipment"].get("quote_name") or d["equipment"].get("name") or "", d["equipment"].get("model", ""),
                                   d["equipment"].get("spec", ""), True)) for d in ov.get("removed_detail", [])}
    out += [{"trash_id": "", "name": n, "deleted_at": "", "manual": False, "restorable": False}
            for n in ov.get("removed", []) if norm(n) not in known]
    return out


def restore_equipment(pdir: Path, trash_id: str) -> Equipment:
    """삭제한 설비를 마스터에 되살린다(H/W 항목의 끝). 도면에 놓았던 표시는 되살리지 않는다.
    지울 때 수집 구성에서 뺀 자리(삭제 기록의 collection)는 다시 넣는다(2026-11-30)."""
    ov_path = pdir / "overrides.json"
    ov = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
    hit = next((d for d in ov.get("removed_detail", []) if d["trash_id"] == trash_id), None)
    if hit is None:
        raise MasterError("되살릴 설비의 값이 남아 있지 않습니다.")
    prj = _load(pdir)
    e = Equipment(**hit["equipment"])
    if any({norm(o.name), norm(o.quote_label)} & {norm(e.name), norm(e.quote_label)} and _ident(o.model, o.spec) == _ident(e.model, e.spec)
           for o in prj.equipment):                          # 같은 명칭이라도 모델명(없으면 규격)이 다르면 되살린다(2026-11-26)
        raise MasterError(f"같은 명칭·모델명의 설비가 이미 있습니다: {e.name}")
    if any(o.id == e.id for o in prj.equipment):
        e.id = _next_id(prj)
    at = max((i for i, x in enumerate(prj.equipment) if x.cost_type == "HW"), default=-1) + 1
    prj.equipment.insert(at, e)

    def edit(o: dict) -> None:
        o["removed_detail"] = [d for d in o.get("removed_detail", []) if d["trash_id"] != trash_id]
        keys = (norm(e.name), norm(e.quote_label), norm(quote_label_key(e.quote_label, e.model, e.spec, True)))
        o["removed"] = [n for n in o.get("removed", []) if norm(n) not in keys]
        for key in ("removed_detail", "removed"):
            if not o[key]:
                o.pop(key)

    folder = save_master(pdir, prj, "설비 되살리기", edit)
    from history import record
    record(pdir, "설비 되살리기", e.name, backup=folder)
    if hit.get("collection") and (pdir / "collection.json").exists():
        from collection import load_collection, restore_refs, save_collection
        save_collection(pdir, restore_refs(load_collection(pdir), hit["collection"], e.id))
    return e


FUNDING_KEYS = ("gov", "cash", "kind")          # 정부지원금, 도입기업부담금(현금), 도입기업부담금(현물)


def funding_total(total: int) -> int:
    """재원(정부지원금·현금·현물)의 합으로 받는 금액(원): 합계를 천원 단위로 사사오입한다. 화면(Math.round)·반영(sync_41)과 같은 기준
    (2026-12-02 전사 점검: 저장은 은행가 반올림이라 끝자리가 500원인 합계는 화면이 요구하는 합을 서버가 거부했고, 반영은 천원 미만까지
    견주어 늘 '합이 다르다'고 알렸다)."""
    return (int(total) + 500) // 1000 * 1000


def set_funding(pdir: Path, data) -> Project:
    """4.1 설비 행(H/W 구입비·N/W 구축비)의 재원을 금액으로 정한다(2026-11-27 시연 회의, 2026-11-30 사용자 요청으로 비율 대신 금액).
    data: {"hw": {"gov", "cash", "kind"}, "nw": {...}}(원, 0 이상의 천원 단위 정수, 행은 하나만 있어도 된다) 또는 비움(None·{}:
    문서의 현금·현물을 그대로 두는 방식). 행마다 세 값의 합이 지금 기준정보의 그 합계(천원 단위)와 같아야 한다.
    바꾸기 전 사본을 남긴다("재원")."""
    from sync import FUNDING_ROWS
    prj = _load(pdir)
    if not data:
        prj.funding = {}
    else:
        if not isinstance(data, dict) or set(data) - set(FUNDING_ROWS):
            raise MasterError("재원은 H/W 구입비(hw)·N/W 구축비(nw) 행으로 넣으십시오.")
        out = {}
        for row, label, total in (("hw", "H/W 구입비", prj.hw_total), ("nw", "N/W 구축비", prj.nw_total)):
            vals = data.get(row)
            if not vals:
                continue
            if not isinstance(vals, dict) or set(vals) - set(FUNDING_KEYS):
                raise MasterError(f"{label} 재원은 정부지원금·현금·현물(원)로 넣으십시오.")
            got = {}
            for k in FUNDING_KEYS:
                v = vals.get(k, 0)
                if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or v < 0 or int(v) % 1000:
                    raise MasterError(f"{label} 재원은 0 이상의 천원 단위 금액으로 넣으십시오.")
                got[k] = int(v)
            want = funding_total(total)
            if sum(got.values()) != want:
                raise MasterError(f"{label}: 정부지원금·현금·현물의 합({sum(got.values()) // 1000:,}천원)이 "
                                  f"지금 {label}({want // 1000:,}천원)와 같아야 합니다.")
            out[row] = got
        prj.funding = out
    save_master(pdir, prj, "재원")
    return prj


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
        raise MasterError("번호 순서가 올바르지 않습니다(기준정보에 없는 설비나 겹친 설비가 있습니다).")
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
        raise MasterError("도면에 배치된 설비는 범례에서 제외할 수 없습니다(먼저 도면에서 삭제하십시오): " + ", ".join(busy))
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


def clear_equipment_image(pdir: Path, eq_id: str) -> bool:
    """설비의 이미지를 뺀다(마스터의 image 를 비운다, 2026-11-30 사용자 요청). 파일은 지우지 않는다. 뺀 것이 있으면 True."""
    prj = _load(pdir)
    e = _find(prj, eq_id, any_cost=True)
    if not e.image:
        return False
    backup_master(pdir, "이미지 삭제")
    e.image = ""
    save_master(pdir, prj)
    return True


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


# ---- 견적서와 기준정보 다시 만들기(화면만으로 작업하기 1단계, docs/web_only.md 4장)
# 견적서 목록은 overrides.json 의 quotes([{"file", "sheet"}])이고, 파일은 업체 폴더에 둔다. 다시 만들기는 명령(bpa.py master)과
# 같은 p1_build_master.build 를 쓴다. 설비규격(4.3 구분 분류표)을 읽지 못하면 다시 만들지 않는다(모든 설비가 "자동화 설비"로 바뀌므로).
CATALOG_FILE = r"\\RoemKY\기획팀\2. 라이브러리\설비규격.xlsx"     # 기본 위치(읽기만). 환경변수 BPA_CATALOG 로 바꾼다
QUOTE_EXT = {".xlsx", ".xlsm", ".pdf"}   # PDF: 엑셀 견적서를 PDF 로 저장한 것(2026-11-30 사용자 요청)


class QuoteExists(MasterError):
    """같은 이름의 견적서가 이미 있다(화면은 바꿔 쓸지 묻고 replace 로 다시 보낸다)."""


def catalog_file() -> Path:
    return Path(os.environ.get("BPA_CATALOG") or CATALOG_FILE)


def _overrides(pdir: Path) -> dict:
    ov_path = pdir / "overrides.json"
    if not ov_path.exists():
        raise MasterError("이 고객사에는 기준정보 보충 파일(overrides.json)이 없어 견적서를 등록할 수 없습니다.")
    return json.loads(ov_path.read_text(encoding="utf-8"))


def _save_quotes(pdir: Path, ov: dict, reason: str) -> None:
    backup_master(pdir, reason)
    atomic_write(pdir / "overrides.json", json.dumps(ov, ensure_ascii=False, indent=2))


def _quote(ov: dict, file: str) -> dict:
    q = next((q for q in ov.get("quotes", []) if q["file"] == file), None)
    if q is None:
        raise MasterError(f"등록하지 않은 견적서입니다: {file}")
    return q


def list_quotes(pdir: Path) -> list[dict]:
    """등록한 견적서 [{"file", "sheet", "sheets": [{"sheet", "items"}], "items", "modified", "error"}] (읽는 순서).
    뒤 견적서에 같은 설비가 또 나오면 뒤 값이 이긴다(p1_build_master)."""
    from equipment import quote_sheets
    out = []
    for q in _overrides(pdir).get("quotes", []):
        f = pdir / q["file"]
        row = {"file": q["file"], "sheet": q.get("sheet") or "", "sheets": [], "items": None, "modified": "", "error": ""}
        if not f.is_file():
            row["error"] = "파일이 없습니다"
        else:
            row["modified"] = f"{datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M}"
            try:
                row["sheets"] = quote_sheets(f)
            except Exception as e:             # 열 수 없는 파일(깨짐, 엑셀이 쓰는 중)도 목록에는 보인다
                row["error"] = f"읽지 못했습니다({type(e).__name__})"
            hit = next((s for s in row["sheets"] if s["sheet"] == row["sheet"] or not row["sheet"]), None)
            if hit is not None:
                row["items"] = hit["items"]
            elif not row["error"]:
                row["error"] = f"시트 '{row['sheet']}'에서 견적 머리글을 찾지 못했습니다"
        out.append(row)
    return out


def add_quote(pdir: Path, filename: str, body: bytes, replace: bool = False) -> dict:
    """견적서(엑셀 또는 PDF)를 업체 폴더에 저장하고 목록에 넣는다. 읽을 시트는 본견적 머리글이 있는 시트 중 이름에 '본견적'이 든 것,
    없으면 첫 시트를 고른다(화면에서 바꿀 수 있다). 같은 이름의 파일이 있으면 replace 일 때만 바꿔 쓰고, 이전 파일은 사본 폴더에 남긴다.
    기준정보는 바꾸지 않는다(다시 만들기는 rebuild_master). {"file", "sheet", "sheets"} 를 돌려준다."""
    from equipment import quote_sheets
    name = Path(filename.replace("\\", "/")).name
    if Path(name).suffix.lower() not in QUOTE_EXT or not body:
        raise MasterError("견적서는 엑셀 파일(.xlsx) 또는 PDF만 업로드할 수 있습니다.")
    ov = _overrides(pdir)
    target = pdir / name
    if target.exists() and not replace:
        raise QuoteExists(f"같은 이름의 견적서가 있습니다: {name}")
    tmp = pdir / f".upload_{name}"
    tmp.write_bytes(body)
    try:
        try:
            sheets = quote_sheets(tmp)
        except Exception:
            sheets = []
        if not sheets:
            hint = " 스캔한 그림 PDF는 읽지 못합니다. 엑셀 견적서를 PDF로 저장한 파일이나 엑셀 파일을 업로드하십시오."                 if Path(name).suffix.lower() == ".pdf" else ""
            raise MasterError(f"견적서 양식('모델명(품명)'·'단가' 머리글)을 찾지 못했습니다: {name}.{hint}")
        quotes = ov.setdefault("quotes", [])
        q = next((q for q in quotes if q["file"] == name), None)
        names = [s["sheet"] for s in sheets]
        sheet = q.get("sheet") if q is not None and q.get("sheet") in names else \
            next((s for s in names if "본견적" in s.replace(" ", "")), names[0])
        if q is None:
            quotes.append({"file": name, "sheet": sheet})
        else:
            q["sheet"] = sheet
        folder = backup_master(pdir, "견적서 교체" if target.exists() else "견적서 등록")
        if target.exists() and folder is not None:
            shutil.copy2(target, folder / name)          # 바꿔 쓰기 전 견적서도 사본에 남긴다
        tmp.replace(target)
        atomic_write(pdir / "overrides.json", json.dumps(ov, ensure_ascii=False, indent=2))
    finally:
        tmp.unlink(missing_ok=True)
    return {"file": name, "sheet": sheet, "sheets": sheets}


def set_quote_sheet(pdir: Path, file: str, sheet: str) -> None:
    from equipment import quote_sheets
    ov = _overrides(pdir)
    q = _quote(ov, file)
    if sheet not in [s["sheet"] for s in quote_sheets(pdir / file)]:
        raise MasterError(f"견적 머리글이 있는 시트가 아닙니다: {sheet}")
    q["sheet"] = sheet
    _save_quotes(pdir, ov, "견적서 시트 변경")


def remove_quote(pdir: Path, file: str) -> None:
    """목록에서 뺀다. 파일은 업체 폴더에 그대로 둔다. 기준정보는 다시 만들 때 바뀐다."""
    ov = _overrides(pdir)
    _quote(ov, file)
    ov["quotes"] = [q for q in ov["quotes"] if q["file"] != file]
    _save_quotes(pdir, ov, "견적서 제외")


def _won(n: int) -> str:
    return f"{n:,}원"


def master_diff(old: Project, new: Project) -> list[str]:
    """기준정보를 다시 만들 때 바뀌는 것(사람이 읽는 문장). 설비는 식별자, 없으면 명칭(띄어쓰기 무시)으로 맞춘다."""
    def one_line(text: str) -> str:
        return " / ".join(x.strip() for x in text.splitlines() if x.strip()) or "(없음)"

    new_by_id = {e.id: e for e in new.equipment}
    new_by_name = {norm(e.name): e for e in new.equipment}
    count: dict[str, int] = {}
    for e in [*old.equipment, *new.equipment]:
        count[norm(e.name)] = count.get(norm(e.name), 0)
    for e in new.equipment:
        count[norm(e.name)] += 1

    def label(e: Equipment) -> str:                  # 같은 명칭이 여럿이면 모델명(없으면 규격 첫 줄)을 붙여 가른다
        return quote_label_key(e.name, e.model, e.spec, count.get(norm(e.name), 0) > 1)

    out, matched = [], set()
    for o in old.equipment:
        n = new_by_id.get(o.id) or (new_by_name.get(norm(o.name)) if count.get(norm(o.name), 0) <= 1 else None)
        if n is None:
            out.append(f"빠짐: {label(o)}")
            continue
        matched.add(n.id)
        diffs = []
        if o.name != n.name:
            diffs.append(f"명칭 {o.name} → {n.name}")
        if o.quote_label != n.quote_label and n.source != MANUAL_SOURCE:
            diffs.append(f"견적서의 명칭 {o.quote_label} → {n.quote_label}")
        if (o.group, o.subgroup) != (n.group, n.subgroup):
            diffs.append(f"구분 {'/'.join(x for x in (o.group, o.subgroup) if x)} → {'/'.join(x for x in (n.group, n.subgroup) if x)}")
        if o.model != n.model:
            diffs.append(f"모델명 {o.model or '(없음)'} → {n.model or '(없음)'}")
        if o.unit_price != n.unit_price:
            diffs.append(f"단가 {_won(o.unit_price)} → {_won(n.unit_price)}")
        if None not in (o.quote_qty, n.quote_qty) and o.quote_qty != n.quote_qty:   # 이전 기준정보에 없던 값을 채우는 것은 알리지 않는다
            diffs.append(f"견적 수량 {o.quote_qty} → {n.quote_qty}")
        if norm(o.spec) != norm(n.spec):
            diffs.append(f"규격 {one_line(o.spec)} → {one_line(n.spec)}")
        if o.source != n.source and (o.source == MANUAL_SOURCE) != (n.source == MANUAL_SOURCE):
            diffs.append("화면에서 추가한 설비가 견적서 설비가 됩니다" if n.source != MANUAL_SOURCE else "견적서 설비가 화면 입력 설비가 됩니다")
        if diffs:
            out.append(f"바뀜: {label(n)}: " + ", ".join(diffs))
    for n in new.equipment:
        if n.id not in matched:
            qty = f", 견적 수량 {n.quote_qty}" if n.quote_qty is not None else ""
            out.append(f"추가: {label(n)} (단가 {_won(n.unit_price)}{qty})")
    return out


def rebuild_master(pdir: Path, apply: bool = False) -> dict:
    """등록한 견적서와 overrides.json(화면에서 한 수량·그림·추가·삭제)으로 기준정보를 다시 만든다(bpa.py master 와 같다).

    apply 가 거짓이면 바뀔 내용만 돌려준다(파일을 바꾸지 않는다). 참이면 사본을 남기고 저장하며, 다시 만든 기준정보에 없는 설비를
    도면에 놓은 표시는 지운다(삭제와 같다). {"changes": [문장], "notes": [합침·제외·주의], "dropped": 지울 표시 수, "applied": bool}"""
    from p1_build_master import build
    from workspace import list_drawings
    if not _overrides(pdir).get("quotes"):
        raise MasterError("등록한 견적서가 없습니다. 먼저 견적서를 올리십시오.")
    cat = catalog_file()
    if not cat.is_file():
        raise MasterError(f"설비규격 파일을 찾지 못해 기준정보를 다시 만들지 않았습니다({cat}). NAS 연결을 확인하십시오.")
    notes: list[str] = []
    try:
        new = build(pdir, str(cat), say=notes.append)
    except (OSError, ValueError, KeyError) as e:
        raise MasterError(f"견적서나 설비규격을 읽지 못했습니다: {e}") from None
    old = _load(pdir)
    new.base_dir = old.base_dir                      # 같은 업체 폴더(그림 경로의 기준). 파일에는 저장하지 않는 값이다
    changes = master_diff(old, new)
    if not changes and asdict(old) != asdict(new):
        changes = ["그 밖의 값(출처 등)이 바뀝니다"]
    keep = {e.id for e in new.equipment}
    drops = []                                       # (배치 파일, 배치, 남길 표시) — 지울 것이 있는 도면만
    for meta in list_drawings(pdir):
        lay = load_layout(pdir, meta["layout"])
        kept = [it for it in lay.get("items", []) if it["eq"] in keep]
        if len(kept) != len(lay.get("items", [])):
            drops.append((meta["layout"], lay, kept))
    dropped = sum(len(lay["items"]) - len(kept) for _, lay, kept in drops)
    if apply and changes:
        folder = save_master(pdir, new, "견적서로 다시 만들기")   # 사본에는 다시 만들기 전의 배치가 들어간다
        for file, lay, kept in drops:
            lay["items"] = kept
            save_layout(pdir, lay, file)
        from history import record
        gone = [e.name for e in old.equipment if e.id not in keep]
        detail = f"빠진 설비 {len(gone)}개: {', '.join(gone[:5])}{' 등' if len(gone) > 5 else ''}" if gone else f"바뀐 항목 {len(changes)}개"
        if dropped:
            detail += f", 도면 표시 {dropped}개 지움"
        record(pdir, "견적서로 다시 만들기", detail, len(gone) + dropped, folder)
    return {"changes": changes, "notes": notes, "dropped": dropped, "applied": bool(apply and changes)}
