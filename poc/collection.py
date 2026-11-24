"""데이터 수집 구성(collection.json): 어느 장치가 어느 설비의 어떤 데이터를 모으는지.

2.1 HW 구성도 그림을 이 자료로 만들고(diagrams.py), 2.7.3 표·1.4 표·2.8 표준연계와
게이트웨이 규칙을 이 자료와 대조한다. 설계는 docs/collection.md 를 본다.

collection.json (프로젝트 폴더에 둔다)
{
  "upper": ["AI Server", "MES", "Edge PC"],     상위 시스템(위에서 아래 순서). 마지막이 수집 장치가 붙는 집계 서버
  "upper_link": "OPC-UA",                         집계 서버와 수집 장치 사이 선의 표기
  "office_link": "TCP-IP",                        상위 시스템과 사무실 기기 사이 선의 표기
  "office": ["control_monitor", "PC - 생산량"],   사무실 기기(HW 구성도 오른쪽 열). 마스터 설비 식별자·명칭 또는 자유 글자
  "lines": [{"name": "두부라인_제조실", "groups": ["g1", "g2"]}],   라인 묶음(HW 구성도의 머리 띠). 그룹 순서가 열 순서다
  "columns": "group",                             HW 구성도의 열 기준: group(수집 그룹마다, 기본) | process(공정마다, 담꽃 v3.1 2.1)
  "groups": [{                                    수집 그룹: 집계 장치 1대와 그 장치가 모으는 설비·데이터
     "id": "g1",                                  배치 자료(layout.json)의 items[].group 이 가리키는 식별자
     "collector": "data_collector",               집계 장치(마스터 H/W 설비 식별자)
     "kind": "new",                               집계 장치의 신규(new)·기존(existing)
     "link": "유선",                              유선 | 무선
     "process": "침지",                           공정(마스터 공정 목록 중 하나. 비워도 된다)
     "location": "침지실",                        설치 위치(선택, 실 이름. 쉼표로 여럿). 공정별 열의 HW 구성도에 적는다
     "targets": ["bean_feeder", "침지조"],        데이터를 내는 설비. 마스터 설비 식별자·명칭 또는 자유 글자
     "plc": true, "port": "RS485",                PLC 를 거치는지, 집계 장치와 PLC 사이 통신 방식
     "port_down": "RS232C",                       PLC 와 대상 설비 사이 통신 방식
     "inputs": [{"ref": "POP", "data": ["출하실적"]}, {"ref": "바코드 프린터"}],   열 아래 입력 장치(첫째는 데이터 목록을 함께 쓴다)
     "standard": "",                              "OPC-UA" 이면 2.8 표준연계 대상
     "manual": false,                             사람이 입력하는 그룹(태블릿 등). HW 구성도 아래 칸에 그린다
     "data": ["가동 시간"], "data_type": "수치 계측값", "cycle": "1분"
  }],
  "pictures": {"침지조": "images/침지조.png"},      자유 글자 설비의 그림(선택). 마스터 설비는 마스터의 그림을 쓴다
  "headings": {"plan_table": "AI 제조데이터 수집"}, 문서에서 장을 찾는 글자(선택). 양식 설정(form.json, form_config) 위에 덮어쓴다
  "renamed": {"침지기": "침지조"}                   표기 통일(선택): 문서의 이전 표기 -> 통일한 표기. 2.1 을 다시 그리면
                                                  변경 내역에 알리고, 본문에 이전 표기가 남아 있으면 알린다(고치지 않는다)
}
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from equipment import Equipment, Project, atomic_write
from form_config import DEFAULT_FORM, form_of
from hwpx_doc import HP, HwpxDoc, Table, norm, para_text

COLLECTION_FILE = "collection.json"
KINDS = ("new", "existing")
LINKS = ("유선", "무선")
STANDARDS = ("", "OPC-UA")
DEFAULT_UPPER = ["AI Server", "MES", "Edge PC"]
DEFAULT_UPPER_LINK = "OPC-UA"
DEFAULT_OFFICE_LINK = "TCP-IP"
GATEWAY_OPC = "cMT-G02X"         # OPC-UA 가점이 있을 때의 게이트웨이(기획팀 작성법)
GATEWAY_BASIC = "cMT-SVR-200"    # 가점이 없을 때의 게이트웨이
ID_RE = re.compile(r"[A-Za-z0-9_\-]{1,20}")
TEXT_MAX, LIST_MAX, GROUPS_MAX, UPPER_MAX = 60, 40, 30, 6
COLLECT_VALUES = ("자동", "반자동", "수동")     # 1.4 표의 데이터 수집 값
COLUMNS = ("group", "process")                 # HW 구성도의 열 기준: 수집 그룹마다 | 공정마다

# 문서에서 장을 찾는 글자(띄어쓰기 무시). 기본값과 사업별 값은 양식 설정(form_config)에 있고,
# 고객사의 collection.json 의 headings 가 있으면 그 위에 덮어쓴다(이전 방식 유지).
HEADING_KEYS = ("hw", "collect", "plan_table", "goal_table", "standard")
DEFAULT_HEADINGS = {k: DEFAULT_FORM["headings"][k] for k in HEADING_KEYS}


class CollectionError(ValueError):
    """화면에 그대로 보여 줄 수 있는 입력 오류."""


def empty_collection() -> dict:
    return {"upper": list(DEFAULT_UPPER), "upper_link": DEFAULT_UPPER_LINK, "office_link": DEFAULT_OFFICE_LINK,
            "office": [], "groups": []}


def headings(col: dict, doc=None) -> dict[str, str]:
    """수집 관련 절 제목: 문서의 양식 설정(doc 이 없으면 기본값) 위에 collection.json 의 headings.
    양식 설정의 제목이 목록이면(같은 사업 양식인데 문서마다 제목이 다른 경우) 문서에 있는 첫 제목을, 없으면 목록의 첫째를 쓴다."""
    def one(v):
        if not isinstance(v, list):
            return v
        if doc is not None:
            for h in v:
                if doc.find_paragraph(h)[1] is not None:
                    return h
        return v[0]
    base = {k: one(form_of(doc)["headings"][k]) for k in HEADING_KEYS}
    return {**base, **(col.get("headings") or {})}


def load_collection(project_dir: str | Path) -> dict:
    """collection.json 을 읽는다. 없으면 빈 구성(그룹 없음)을 돌려준다."""
    p = Path(project_dir) / COLLECTION_FILE
    if not p.exists():
        return empty_collection()
    return normalize(json.loads(p.read_text(encoding="utf-8")))


def save_collection(project_dir: str | Path, col: dict) -> None:
    atomic_write(Path(project_dir) / COLLECTION_FILE, json.dumps(col, ensure_ascii=False, indent=2))


def _text(v, default: str = "") -> str:
    return default if v is None else str(v).strip()


def _texts(v) -> list[str]:
    """글자 목록. 쉼표로 이은 한 줄도 받는다. 빈 항목은 뺀다."""
    if isinstance(v, str):
        v = v.split(",")
    return [s for s in (_text(x) for x in (v or [])) if s]


def _lines(v) -> list[str]:
    """여러 줄 글자 또는 목록."""
    if isinstance(v, str):
        return [s.strip() for s in v.splitlines() if s.strip()]
    return _texts(v)


def normalize(col: dict) -> dict:
    """빠진 값을 기본값으로 채우고 글자 앞뒤 공백을 지운다(형식 확인은 validate 가 한다)."""
    out = empty_collection()
    out["upper"] = _texts(col.get("upper")) or list(DEFAULT_UPPER)
    out["upper_link"] = _text(col.get("upper_link"), DEFAULT_UPPER_LINK)
    out["office_link"] = _text(col.get("office_link"), DEFAULT_OFFICE_LINK)
    out["office"] = _texts(col.get("office"))
    out["lines"] = [{"name": _text(ln.get("name")), "groups": _texts(ln.get("groups"))}
                    for ln in col.get("lines") or [] if isinstance(ln, dict) and _text(ln.get("name"))]
    if _text(col.get("columns")) == "process":    # 기본(수집 그룹마다)은 적지 않는다(이전 파일과 같게)
        out["columns"] = "process"
    groups = []
    for g in col.get("groups") or []:
        if not isinstance(g, dict):
            continue
        groups.append({
            "id": _text(g.get("id")), "collector": _text(g.get("collector")), "kind": _text(g.get("kind"), "new"),
            "link": _text(g.get("link"), "유선"), "process": _text(g.get("process")), "location": _text(g.get("location")),
            "targets": _texts(g.get("targets")),
            "plc": bool(g.get("plc")), "port": _text(g.get("port")), "port_down": _text(g.get("port_down")),
            "inputs": [{"ref": _text(x), "data": []} if isinstance(x, str) else
                       {"ref": _text(x.get("ref")), "data": _lines(x.get("data"))}
                       for x in g.get("inputs") or [] if (isinstance(x, str) and _text(x)) or (isinstance(x, dict) and _text(x.get("ref")))],
            "standard": _text(g.get("standard")),
            "manual": bool(g.get("manual")), "data": _texts(g.get("data")) if not isinstance(g.get("data"), str)
            else [s.strip() for s in g["data"].splitlines() if s.strip()],
            "data_type": _text(g.get("data_type")), "cycle": _text(g.get("cycle")),
        })
    out["groups"] = groups
    if isinstance(col.get("pictures"), dict):      # 자유 글자 설비의 그림 {명칭: 경로(프로젝트 폴더 기준 상대 경로)}
        out["pictures"] = {_text(k): _text(v) for k, v in col["pictures"].items() if _text(k) and _text(v)}
    if col.get("headings"):
        out["headings"] = {k: _text(v) for k, v in col["headings"].items() if k in DEFAULT_HEADINGS and _text(v)}
    if isinstance(col.get("renamed"), dict):       # 표기 통일 {문서의 이전 표기: 통일한 표기}
        out["renamed"] = {_text(k): _text(v) for k, v in col["renamed"].items()
                          if _text(k) and _text(v) and norm(_text(k)) != norm(_text(v))}
    return out


def validate(col: dict, prj: Project) -> list[str]:
    """형식 오류 목록(없으면 빈 목록). 화면에서 받은 구성을 저장하기 전에 확인한다."""
    errs = []
    hw = {e.id for e in prj.hw_items}
    if not 1 <= len(col["upper"]) <= UPPER_MAX:
        errs.append(f"상위 시스템은 1개 이상 {UPPER_MAX}개 이하여야 합니다")
    texts = col["upper"] + col["office"] + [col["upper_link"], col["office_link"]]
    if any(len(t) > TEXT_MAX for t in texts):
        errs.append(f"상위 시스템·사무실 기기·선 표기는 {TEXT_MAX}자 이내여야 합니다")
    if len(col["office"]) > LIST_MAX:
        errs.append(f"사무실 기기는 {LIST_MAX}개까지 둘 수 있습니다")
    if len(col["groups"]) > GROUPS_MAX:
        errs.append(f"수집 그룹은 {GROUPS_MAX}개까지 둘 수 있습니다")
    renamed = col.get("renamed") or {}
    if len(renamed) > LIST_MAX or any(len(t) > TEXT_MAX for pair in renamed.items() for t in pair):
        errs.append(f"표기 통일은 {LIST_MAX}개, 표기마다 {TEXT_MAX}자 이내여야 합니다")
    gids = {g["id"] for g in col["groups"]}
    placed = set()
    for ln in col.get("lines", []):
        if len(ln["name"]) > TEXT_MAX:
            errs.append(f"라인 이름은 {TEXT_MAX}자 이내여야 합니다")
        for gid in ln["groups"]:
            if gid not in gids:
                errs.append(f"라인 '{ln['name']}': 없는 수집 그룹입니다({gid})")
            elif gid in placed:
                errs.append(f"라인 '{ln['name']}': 수집 그룹 {gid} 가 두 라인에 들어 있습니다")
            placed.add(gid)
    seen = set()
    for i, g in enumerate(col["groups"], start=1):
        tag = f"수집 그룹 {i}"
        if not ID_RE.fullmatch(g["id"]):
            errs.append(f"{tag}: 식별자는 영문·숫자·_·- 로 20자 이내여야 합니다")
        elif g["id"] in seen:
            errs.append(f"{tag}: 식별자가 겹칩니다({g['id']})")
        seen.add(g["id"])
        if g["collector"] not in hw:
            errs.append(f"{tag}: 집계 장치는 설비 마스터의 H/W 설비여야 합니다({g['collector'] or '비어 있음'})")
        if g["kind"] not in KINDS:
            errs.append(f"{tag}: 구분은 new 또는 existing 이어야 합니다")
        if g["link"] not in LINKS:
            errs.append(f"{tag}: 연결은 유선 또는 무선이어야 합니다")
        if g["process"] and g["process"] not in prj.processes:
            errs.append(f"{tag}: 공정 '{g['process']}'이(가) 공정 목록에 없습니다")
        if g["standard"] not in STANDARDS:
            errs.append(f"{tag}: 표준은 비우거나 OPC-UA 여야 합니다")
        if len(g["targets"]) > LIST_MAX or len(g["data"]) > LIST_MAX:
            errs.append(f"{tag}: 대상 설비와 데이터 항목은 각각 {LIST_MAX}개까지 둘 수 있습니다")
        if len(g["inputs"]) > 6 or any(len(x["data"]) > LIST_MAX for x in g["inputs"]):
            errs.append(f"{tag}: 입력 장치는 6개, 데이터 항목은 {LIST_MAX}개까지 둘 수 있습니다")
        if any(len(t) > TEXT_MAX for t in g["targets"] + g["data"] + [g["port"], g["port_down"], g["data_type"], g["cycle"], g["location"]]
               + [x["ref"] for x in g["inputs"]] + [d for x in g["inputs"] for d in x["data"]]):
            errs.append(f"{tag}: 글자는 항목마다 {TEXT_MAX}자 이내여야 합니다")
    return errs


def check_input(col: dict, prj: Project) -> dict:
    """화면에서 받은 구성을 정리하고 확인한다. 오류가 있으면 CollectionError."""
    col = normalize(col)
    errs = validate(col, prj)
    if errs:
        raise CollectionError(" / ".join(errs))
    return col


def save_input(project_dir: str | Path, data: dict, prj: Project) -> dict:
    """화면에서 받은 구성을 확인해 저장한다. 바꾸기 전에 사본을 남긴다(master_edit.backup_master).

    화면이 보내지 않는 값(pictures, headings, renamed)은 파일의 값을 그대로 둔다. 오류가 있으면 CollectionError.
    """
    from master_edit import backup_master

    cur = load_collection(project_dir)
    data = dict(data)
    for key in ("pictures", "headings", "renamed"):
        if key not in data and key in cur:
            data[key] = cur[key]
    col = check_input(data, prj)
    backup_master(Path(project_dir), "수집 구성 변경")
    save_collection(project_dir, col)
    return col


def set_picture(project_dir: str | Path, name: str, filename: str, body: bytes) -> str:
    """자유 글자 설비(침지조 등)의 그림을 images/ 에 저장하고 collection.json 의 pictures 에 상대 경로를 적는다."""
    import hashlib
    import io

    from PIL import Image

    from master_edit import IMAGE_DIR, IMAGE_EXT, backup_master

    name = _text(name)
    if not name or len(name) > TEXT_MAX:
        raise CollectionError("그림을 붙일 설비 명칭이 없습니다.")
    ext = Path(filename).suffix.lower()
    if ext not in IMAGE_EXT:
        raise CollectionError("그림은 PNG, JPG 파일만 올릴 수 있습니다.")
    try:
        with Image.open(io.BytesIO(body)) as im:
            im.verify()
    except Exception:
        raise CollectionError("그림 파일을 읽지 못했습니다.") from None
    pdir = Path(project_dir)
    col = load_collection(pdir)
    folder = pdir / IMAGE_DIR
    folder.mkdir(exist_ok=True)
    path = folder / f"c_{hashlib.md5(name.encode('utf-8')).hexdigest()[:10]}{ext}"   # 한글 명칭 대신 요약 값으로 파일 이름을 짓는다
    backup_master(pdir, "그림 올리기")
    path.write_bytes(body)
    col.setdefault("pictures", {})[name] = f"{IMAGE_DIR}/{path.name}"
    save_collection(pdir, col)
    return col["pictures"][name]


def free_names(prj: Project, col: dict) -> list[str]:
    """수집 구성에 나오는 자유 글자 설비(마스터에 없는 대상·사무실 기기) 명칭. 그림을 붙일 수 있다."""
    refs = list(col["office"]) + list(col.get("upper") or [])
    for g in col["groups"]:
        if not g["manual"]:
            refs += g["targets"]
        refs += [x["ref"] for x in g.get("inputs", [])]
    if any(g["plc"] for g in col["groups"]):
        refs.append("PLC")
    known = {norm(e.name) for e in prj.equipment} | {e.id for e in prj.equipment}
    return list(dict.fromkeys(r for r in refs if resolve(prj, r) is None and r not in known and norm(r) not in known))


# ---------- 이름 풀이 ----------
def resolve(prj: Project, ref: str) -> Equipment | None:
    """마스터 H/W 설비: 식별자가 같거나 명칭이 같은(띄어쓰기 무시) 설비. 없으면 None(자유 글자)."""
    for e in prj.hw_items:
        if e.id == ref:
            return e
    key = norm(ref)
    return next((e for e in prj.hw_items if norm(e.name) == key), None)


def display_name(prj: Project, ref: str) -> str:
    e = resolve(prj, ref)
    return e.name if e else ref


def kind_of(prj: Project, ref: str) -> str:
    """대상 설비의 신규·기존 표시: 마스터 설비는 신규 수량이 있으면 신규, 자유 글자는 기존 설비로 본다."""
    e = resolve(prj, ref)
    return "new" if e is not None and e.new_total else "existing"


def group_label(prj: Project, g: dict) -> str:
    """화면과 점검 결과에 쓰는 그룹 이름: '침지 · 콩 자동 투입기 ← 데이터 수집장치(신규)'."""
    targets = ", ".join(display_name(prj, t) for t in g["targets"]) or "대상 없음"
    head = f"{g['process']} · " if g["process"] else ""
    return f"{head}{targets} ← {display_name(prj, g['collector'])}({'신규' if g['kind'] == 'new' else '기존'})"


def mentioned_ids(prj: Project, col: dict) -> set[str]:
    """수집 구성 어딘가(집계 장치, 대상 설비, 사무실 기기)에 나오는 마스터 설비 식별자."""
    refs = list(col["office"])
    for g in col["groups"]:
        refs += [g["collector"]] + g["targets"] + [x["ref"] for x in g.get("inputs", [])]
    return {e.id for e in (resolve(prj, r) for r in refs) if e is not None}


# ---------- 구성 점검 ----------
def _gateway_text(e: Equipment) -> str:
    return norm(e.model + e.spec).upper()


def gateway_findings(prj: Project, col: dict) -> list[str]:
    """게이트웨이 규칙(기획팀 작성법): OPC-UA 가점이 있으면 cMT-G02X, 없으면 cMT-SVR-200."""
    out = []
    opc = [g for g in col["groups"] if g["standard"] == "OPC-UA"]
    if opc:
        for cid in dict.fromkeys(g["collector"] for g in opc):
            e = resolve(prj, cid)
            if e is not None and norm(GATEWAY_OPC).upper() not in _gateway_text(e):
                out.append(f"OPC-UA 표준연계 그룹의 집계 장치 '{e.name}' 규격에 게이트웨이 {GATEWAY_OPC} 가 없습니다")
    else:
        for cid in dict.fromkeys(g["collector"] for g in col["groups"]):
            e = resolve(prj, cid)
            if e is not None and norm(GATEWAY_OPC).upper() in _gateway_text(e):
                out.append(f"OPC-UA 표준연계 그룹이 없는데 '{e.name}' 규격의 게이트웨이가 {GATEWAY_OPC} 입니다"
                           f"(가점이 없으면 {GATEWAY_BASIC})")
    return out


def check_collection(prj: Project, col: dict) -> list[str]:
    """수집 구성과 마스터의 어긋남. 그룹이 없으면 점검하지 않는다(빈 목록)."""
    groups = col["groups"]
    if not groups:
        return []
    out = []
    for g in groups:
        if resolve(prj, g["collector"]) is None:
            out.append(f"수집 그룹 {g['id']}: 집계 장치({g['collector']})가 설비 마스터에 없습니다")
        if g["process"] and g["process"] not in prj.processes:
            out.append(f"수집 그룹 {g['id']}: 공정 '{g['process']}'이(가) 공정 목록에 없습니다")
    # 집계 장치 대수: 그룹 하나가 장치 1대다. 마스터의 신규·기존 수량과 맞아야 한다.
    for cid in dict.fromkeys(g["collector"] for g in groups):
        e = resolve(prj, cid)
        if e is None:
            continue
        for kind, label, have in (("new", "신규", e.new_total), ("existing", "기존", e.existing_total)):
            n = sum(1 for g in groups if g["collector"] == cid and g["kind"] == kind)
            if n > have:
                out.append(f"{e.name} {label}: 수집 그룹 {n}개 / 마스터 {have}대(그룹이 장치보다 많습니다)")
            elif have > n and any(g["collector"] == cid for g in groups):
                out.append(f"{e.name} {label} {have - n}대가 어느 수집 그룹에도 들어 있지 않습니다")
    # 2.2 의 신규 도입 장비는 2.1 HW 구성도에 나와야 한다(작성법: 2.2 와 2.1 일치)
    used = mentioned_ids(prj, col)
    for e in prj.hw_items:
        if e.new_total and e.id not in used:
            out.append(f"'{e.name}'이(가) 수집 구성(집계 장치, 대상 설비, 사무실 기기)에 없어 HW 구성도에 나오지 않습니다")
    out += gateway_findings(prj, col)
    return out



# ---------- 문서 대조(2.7.3 표, 1.4 표, 2.8 표준연계) ----------
def _filled_grid(t: Table) -> list[list[str]]:
    """병합 셀의 글자를 덮는 칸 모두에 채운 격자(세로 병합된 공정·설비 칸을 행마다 읽기 위해)."""
    g = [["" for _ in range(t.cols)] for _ in range(t.rows)]
    for c in t.cells():
        for r in range(c.row, min(c.row + c.rowspan, t.rows)):
            for k in range(c.col, min(c.col + c.colspan, t.cols)):
                g[r][k] = c.text
    return g


def _plan_table_findings(doc: HwpxDoc, prj: Project, col: dict, key: str) -> list[str]:
    """2.7.3 표: 수집 그룹마다 '설비 = 대상, 디바이스 = 집계 장치' 행이 있어야 한다. 표에만 있는 마스터 설비도 알린다.

    열 머리글은 양식 설정의 plan_columns 를 따른다. 대상 설비 열이 없는 양식(정부일반형 2.5: '장비' 열이 수집 장치)은
    집계 장치 행만 본다."""
    t = doc.table_after(key)
    if t is None:
        return [f"[2.7.3] '{key}' 다음의 표를 찾지 못했습니다"]
    pc = form_of(doc)["plan_columns"]
    eq_h, dev_h = norm(pc["equipment"]), norm(pc["device"])
    need = {h for h in (eq_h, dev_h) if h}
    grid = _filled_grid(t)
    head = next((i for i, row in enumerate(grid) if need <= {norm(c) for c in row}), None)
    if head is None:
        return [f"[2.7.3] 표에서 '" + "'·'".join(h for h in (pc["equipment"], pc["device"]) if h) + "' 머리글을 찾지 못했습니다"]
    cols = {norm(c): k for k, c in enumerate(grid[head])}
    rows = [(norm(r[cols[eq_h]]) if eq_h else "", norm(r[cols[dev_h]]) if dev_h else "") for r in grid[head + 1:]]
    out = []
    for g in col["groups"]:
        dev_name = display_name(prj, g["collector"])
        dev = norm(dev_name)
        targets = [] if g["manual"] or not eq_h else [display_name(prj, t) for t in g["targets"]]
        if not targets and not any(d == dev for _, d in rows):
            out.append(f"[2.7.3] 수집 그룹 '{group_label(prj, g)}'에 해당하는 행(디바이스 '{dev_name}')이 없습니다")
        for name in targets:
            if not any(d == dev and s == norm(name) for s, d in rows):
                out.append(f"[2.7.3] 수집 그룹 '{group_label(prj, g)}'에 해당하는 행(설비 '{name}', 디바이스 '{dev_name}')이 없습니다")
    ids = mentioned_ids(prj, col)
    used = {norm(e.name) for e in prj.hw_items if e.id in ids}
    master = {norm(e.name): e.name for e in prj.hw_items}
    for s, d in rows:
        for cell in (s, d):
            if cell in master and cell not in used:
                out.append(f"[2.7.3] 표에 있는 '{master[cell]}'이(가) 수집 구성에 없습니다")
    return list(dict.fromkeys(out))


def _goal_table_findings(doc: HwpxDoc, prj: Project, col: dict, key: str) -> list[str]:
    """1.4 표의 데이터 수집(자동·반자동·수동) 값과 수집 구성이 맞는지 본다.

    판단 규칙(확실한 경우만 알린다): 그 공정에 자동 수집 그룹(사람 입력이 아닌 그룹)이 있는데 '수동'이면,
    자동 수집 그룹이 없는데 '자동'이면 알린다. '반자동'은 판단하지 않는다.
    """
    t = doc.table_after(key)
    if t is None:
        return []
    grid = _filled_grid(t)
    out = []
    for r, row in enumerate(grid):
        value = next((c.strip() for c in row[1:] if c.strip()), "")
        if value not in COLLECT_VALUES:
            continue
        proc_text = row[0]
        matched = [p for p in prj.processes if norm(p) and norm(p) in norm(proc_text)]
        if not matched:
            continue
        auto = [g for g in col["groups"] if g["process"] in matched and not g["manual"]]
        name = proc_text.replace("\n", " ").strip()
        if value == "수동" and auto:
            out.append(f"[1.4] {name}: 데이터 수집이 '수동'인데 이 공정에 자동 수집 그룹이 있습니다({group_label(prj, auto[0])})")
        elif value == "자동" and not auto:
            out.append(f"[1.4] {name}: 데이터 수집이 '자동'인데 이 공정({', '.join(matched)})에 자동 수집 그룹이 없습니다")
    return out


def _standard_findings(doc: HwpxDoc, prj: Project, col: dict, key: str) -> list[str]:
    """2.8 표준연계: OPC-UA 그룹이 있을 때만 절을 두고(작성법), 본문에 대상 설비가 나와야 한다."""
    opc = [g for g in col["groups"] if g["standard"] == "OPC-UA"]
    _, head = doc.find_paragraph(key)
    if head is None:
        return [f"[2.8] OPC-UA 표준연계 그룹이 있는데 '{key}' 절이 없습니다"] if opc else []
    if not opc:
        return [f"[2.8] OPC-UA 표준연계 그룹이 없는데 '{para_text(head).strip()}' 절이 있습니다(가점을 신청하지 않으면 절을 뺍니다)"]
    body, inside = [], False
    head_re = re.compile(r"^\s*\d+(\.\d+)+\.?\s")
    for _, p in doc.iter_paragraphs():
        if p is head:
            inside = True
            continue
        if inside:
            if next(p.iterancestors(HP + "tc"), None) is None and head_re.match(para_text(p)):
                break
            body.append(norm(para_text(p)))
    text = "".join(body)
    out = []
    for g in opc:
        for t in g["targets"]:
            if norm(display_name(prj, t)) not in text:
                out.append(f"[2.8] 표준연계 본문에 OPC-UA 대상 설비 '{display_name(prj, t)}'이(가) 나오지 않습니다")
    return out


def check_collection_doc(doc: HwpxDoc, prj: Project, col: dict) -> list[str]:
    """수집 구성과 문서(2.7.3 표, 1.4 표, 2.8 표준연계)의 어긋남. 문서는 바꾸지 않는다. 그룹이 없으면 빈 목록."""
    if not col["groups"]:
        return []
    h = headings(col, doc)
    return (_plan_table_findings(doc, prj, col, h["plan_table"]) + _goal_table_findings(doc, prj, col, h["goal_table"])
            + _standard_findings(doc, prj, col, h["standard"]) + _renamed_findings(doc, col))


# ---------- 표기 통일 ----------
def diagram_names(prj: Project, col: dict) -> set[str]:
    """2.1 HW 구성도에 그리는 이름(띄어쓰기 무시): 상위 시스템, 사무실 기기, 집계 장치, 대상 설비, 입력 장치."""
    refs = list(col.get("upper") or []) + list(col["office"])
    for g in col["groups"]:
        refs += [g["collector"]] + g["targets"] + [x["ref"] for x in g.get("inputs", [])]
    return {norm(display_name(prj, r)) for r in refs}


def renamed_notes(prj: Project, col: dict) -> list[str]:
    """2.1 HW 구성도를 다시 그렸을 때 변경 내역에 남길 표기 통일 알림."""
    names = diagram_names(prj, col)
    out = []
    for old, new in (col.get("renamed") or {}).items():
        if norm(new) in names:
            out.append(f"[표기 통일] 2.1 HW 구성도: 이전 표기 '{old}'을(를) '{new}'(으)로 그렸습니다")
        else:
            out.append(f"[확인 필요] 표기 통일 '{old}' -> '{new}': 수집 구성에 '{new}'이(가) 없습니다")
    return out


_HANGUL_RE = re.compile(r"[가-힣A-Za-z0-9]")


def has_label(text: str, label: str) -> bool:
    """text 에 설비 표기 label 이 있는가(띄어쓰기 무시). 이름 뒤에 조사가 붙는 것('침지조에서')은 찾고,
    띄어쓰기를 무시해 다른 단어에 걸친 것('침지 조건')과 다른 단어의 중간('기존침지조')은 찾지 않는다."""
    key = norm(label)
    if not key:
        return False
    last = label.split()[-1]
    for m in re.finditer(r"\s*".join(map(re.escape, key)), text):
        s, e = m.start(), m.end()
        if s > 0 and _HANGUL_RE.match(text[s - 1]):
            continue                                 # 다른 단어의 중간에서 시작한다
        if e < len(text) and _HANGUL_RE.match(text[e]) and not m.group().split()[-1].endswith(last):
            continue                                 # 마지막 낱말이 이름의 마지막 낱말로 끝나지 않는다('침지 조건')
        return True
    return False


def _renamed_findings(doc: HwpxDoc, col: dict) -> list[str]:
    """본문·표에 이전 표기가 남아 있는 곳(다른 담당 영역일 수 있으므로 고치지 않고 알린다). 그림 속 글자는 읽지 못한다."""
    from checker import _heading_of

    pairs = list((col.get("renamed") or {}).items())
    if not pairs:
        return []
    heads = _heading_of(doc)
    out = []
    for _, p in doc.iter_paragraphs():
        text = para_text(p)
        for old, new in pairs:
            if has_label(text, old):
                where = heads.get(p) or "문서 앞부분"
                out.append(f"이전 표기 '{old}'이(가) 남아 있습니다('{new}'(으)로 통일): {where} / {text.strip()[:40]!r}")
    return out


# ---------- 문서의 수집 표에서 가져오기(roadmap 5.3 방안 B, milestones M4) ----------
MANUAL_HINTS = ("태블릿", "PC", "모바일", "키오스크", "스캐너", "POP")   # 사람이 입력하는 장치로 볼 이름(띄어쓰기 무시)
DATA_SPLIT_RE = re.compile(r"[,、]")
DATA_END_RE = re.compile(r"(?<=\S)\s*등(?=\s|$|[,.])|\s+데이터[를은는가](?=\s|$)")   # 항목 나열의 끝: "… 등", "… 데이터를"
DATA_ITEM_MAX = 25                                          # 이보다 긴 조각은 설명 문장으로 보고 버린다


def data_items(text: str) -> list[str]:
    """데이터 칸의 글에서 항목 이름을 뽑는다. 제조AI특화 2.7.3 '데이터 개요'는 "급수 시간, 배수 시간 등 기존 … 수집하고, … 활용"처럼
    항목을 나열한 뒤 설명이 이어지므로 첫 "등" 또는 "데이터를" 앞까지만 보고, 쉼표로 나눈 뒤 긴 조각(설명 문장)은 버린다."""
    m = DATA_END_RE.search(text)
    head = text[:m.start()] if m else text
    return [s.strip() for s in DATA_SPLIT_RE.split(head) if s.strip() and len(s.strip()) <= DATA_ITEM_MAX]


def import_from_doc(doc: HwpxDoc, prj: Project, col: dict) -> tuple[list[dict], list[str]]:
    """사업계획서의 수집 표(양식 설정 headings.plan_table, 열 이름 plan_columns)에서 수집 그룹 초안을 만든다.

    돌려주는 값: (그룹 목록, 알림). 저장하지 않는다(화면의 데이터 수집 구성 창이 확인 뒤 저장한다).
    - 행을 (공정, 대상 설비, 수집 장치)로 묶는다. 대상 설비 열이 없는 양식(정부일반형 2.5)은 (공정, 수집 장치)로 묶는다.
    - 수집 장치는 기준정보 H/W 설비여야 집계 장치가 된다. 기준정보에 없는 장치(예: 온도 센서)의 행은 같은 공정·대상 설비 그룹에
      데이터 항목만 합치고, 합칠 그룹이 없으면 알린다.
    - 대상 설비는 기준정보와 띄어쓰기 무시로 맞추고, 없으면 적힌 이름(자유 글자)으로 둔다. 공정이 공정 목록에 없으면 비우고 알린다.
    - 신규·기존은 집계 장치의 기준정보 수량에서, 사람이 입력하는 장치(태블릿 등) 여부는 이름으로 짐작한다. 연결은 그에 따라 무선·유선.
    - 데이터 항목은 데이터 칸의 글에서 뽑는다(data_items: 첫 '등'·'데이터를' 앞까지, 쉼표로 나누고 설명 문장은 버린다).
      칸 안의 줄바꿈은 띄어쓰기로 읽는다.
    """
    pc = form_of(doc)["plan_columns"]
    key = headings(col, doc)["plan_table"]
    t = doc.table_after(key)
    if t is None:
        return [], [f"'{key}' 다음의 표를 찾지 못해 가져오지 못했습니다"]
    grid = _filled_grid(t)
    names = {k: norm(pc.get(k, "")) for k in ("equipment", "device", "process", "data", "data_type", "cycle", "location")}
    head = next((i for i, row in enumerate(grid) if names["device"] and names["device"] in {norm(c) for c in row}), None)
    if head is None:
        return [], [f"표에서 '{pc['device']}' 머리글을 찾지 못해 가져오지 못했습니다"]
    cols = {norm(c): k for k, c in enumerate(grid[head])}
    at = {k: cols.get(v) for k, v in names.items() if v}

    def cell(row, k):               # 칸 안의 줄바꿈은 좁은 칸에서 글자가 접힌 것이므로 띄어쓰기로 읽는다("세척수\n압력")
        return " ".join(row[at[k]].split()) if at.get(k) is not None and at[k] < len(row) else ""

    procs = {norm(p): p for p in prj.processes}
    groups: dict[tuple, dict] = {}
    pending, notes = [], []
    for row in grid[head + 1:]:
        dev_text = cell(row, "device")
        if not dev_text or norm(dev_text) == names["device"]:
            continue
        p_text = cell(row, "process")
        proc = procs.get(norm(p_text), "")
        if p_text and not proc:
            notes.append(f"공정 '{p_text}'이(가) 공정 목록에 없어 비워 두었습니다")
        tgt_text = cell(row, "equipment")
        tgt = resolve(prj, tgt_text)
        target = (tgt.id if tgt else tgt_text) if tgt_text else ""
        data = data_items(cell(row, "data"))
        dev = resolve(prj, dev_text)
        if dev is None:
            pending.append((proc, target, dev_text, data))
            continue
        k = (proc, target, dev.id)
        g = groups.get(k)
        if g is None:
            manual = any(norm(h) in norm(dev.name) for h in MANUAL_HINTS) or "keyin" in norm(cell(row, "cycle")).lower()
            g = groups[k] = {"id": f"g{len(groups) + 1}", "collector": dev.id, "kind": kind_of(prj, dev.id),
                             "link": "무선" if manual else "유선", "process": proc, "location": "", "targets": [target] if target else [],
                             "plc": False, "port": "", "port_down": "", "inputs": [], "standard": "", "manual": manual,
                             "data": [], "data_type": cell(row, "data_type"), "cycle": cell(row, "cycle")}
        g["data"] += [x for x in data if x not in g["data"]]
        for part in cell(row, "location").split(","):   # 설치 위치(양식에 열이 있을 때): 여러 행이면 겹치지 않게 쉼표로 잇는다
            have = [x.strip() for x in g["location"].split(",") if x.strip()]
            joined = ", ".join(have + [part.strip()])
            if part.strip() and part.strip() not in have and len(joined) <= TEXT_MAX:
                g["location"] = joined
    for proc, target, dev_text, data in pending:    # 기준정보에 없는 장치(센서 등): 같은 공정·대상 설비 그룹에 데이터만 합친다
        g = next((g for (p, tg, _), g in groups.items() if p == proc and tg == target and not g["manual"]), None)
        if g is None:
            notes.append(f"'{dev_text}'은(는) 기준정보 H/W 설비가 아니고 합칠 그룹도 없어 가져오지 못했습니다"
                         f"({proc or '공정 없음'} · {display_name(prj, target) if target else '대상 없음'})")
            continue
        g["data"] += [x for x in data if x not in g["data"]]
        notes.append(f"'{dev_text}'의 데이터 항목을 {g['id']}({display_name(prj, g['collector'])})에 합쳤습니다")
    out = list(groups.values())
    for g in out:
        if len(g["data"]) > LIST_MAX:
            notes.append(f"{g['id']}: 데이터 항목이 {len(g['data'])}개라 앞의 {LIST_MAX}개만 가져왔습니다")
            g["data"] = g["data"][:LIST_MAX]
    if len(out) > GROUPS_MAX:
        notes.append(f"수집 그룹이 {len(out)}개라 앞의 {GROUPS_MAX}개만 가져왔습니다")
        out = out[:GROUPS_MAX]
    return out, list(dict.fromkeys(notes))
