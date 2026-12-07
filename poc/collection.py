"""데이터 수집 구성(collection.json): 어느 장치가 어느 설비의 어떤 데이터를 모으는지.

2.1 HW 구성도 그림을 이 자료로 만들고(diagrams.py), 2.7.3 표·1.4 표·2.8 표준연계와
게이트웨이 규칙을 이 자료와 대조한다. 설계는 docs/collection.md 를 본다.

collection.json (프로젝트 폴더에 둔다)
{
  "upper": ["AI Server", "MES", "Edge PC"],     상위 시스템(위에서 아래 순서). 마지막이 수집 장치가 붙는 집계 서버
  "upper_link": "OPC-UA",                         집계 서버와 수집 장치 사이 선의 표기
  "office_link": "TCP-IP",                        상위 시스템과 사무실 기기 사이 선의 표기
  "office": ["control_monitor", "PC - 생산량", "tablet_pc", "tablet_pc~2"],
                                                  연결 기기(HW 구성도 오른쪽 열, 틀에 붙이면 그 틀 안). 마스터 설비 식별자·명칭 또는 자유 글자.
                                                  같은 기기를 여러 번 놓을 수 있다(2026-12-04 사용자 요청, 담꽃 V3.1 2.1 의 공정마다 태블릿 PC):
                                                  첫째는 그대로, 둘째부터 끝에 "~2", "~3"(빈 번호 중 가장 작은 것)을 붙인 열쇠로 적는다.
                                                  설비·이름은 그것을 뗀 값(office_base)으로 찾고, 화면·그림·문서에는 붙인 번호를 보이지 않는다.
                                                  아래의 기기별 값과 좌표 배치의 열쇠("office:<열쇠>")는 이 열쇠 그대로라 놓은 것마다 따로다
  "office_at": {"tablet_pc~2": {"host": "g1", "under": "eq_1", "space": "충진", "place": "below"}},   붙일 곳(수집 그룹·그 대상 설비 또는 공정, 틀 아래)
                                                  그룹별 그림은 host, 공정별 그림은 space(없으면 host 그룹의 공정)를 쓴다. "loose": true 면
                                                  공정별 그림에서는 붙이지 않는다(host 만 남긴 것, 2026-12-07 한 그림에서 끌어 놓을 때)
  "office_side": {"tablet_pc": "top"},            선이 붙는 쪽(top|bottom|left|right, 없으면 자동)
  "office_counts": {"tablet_pc": 2},              놓은 대수(2 이상만). 기준정보 수량 중 이 그림에 놓은 대수는 같은 기기의 합이다
  "office_style": {"tablet_pc": {"border": "dashed", "edge": "#7030a0"}},   상자 외곽선(틀에 붙인 기기는 "none" 으로 기본 점선 상자를 끈다)
  "lines": [{"name": "두부라인_제조실", "groups": ["g1", "g2"]}],   라인 묶음(HW 구성도의 머리 띠). 그룹 순서가 열 순서다.
                                                  "box": true 면 그 그룹들을 한 틀에 묶고, "band": false 면 이름 띠를 그리지 않는다
  "per_row": 3,                                   HW 구성도 한 줄의 칸 수(선택, 1~12). 없으면 그림 너비에 맞춰 자동으로 나눈다
  "columns": "group",                             사업계획서(2.1)에 넣는 HW 구성도: group(그룹별 그림, 수집 그룹마다) | process(공정별 그림,
                                                  공정마다, 담꽃 v3.1 2.1, Figma 양식). 적지 않은 파일은 group. 파일이 없는 새 고객사는 process.
                                                  두 그림은 따로 있다(2026-11-30 시연 회의 조치): 수집 그룹 자료는 같이 쓰고, 한 줄 칸 수·공간·
                                                  위치 조정(hw_layout.json 의 group·process)은 그림마다 따로 둔다
  "process_per_row": 2,                           공정별 그림 한 줄의 칸 수(per_row 는 그룹별 그림의 것)
  "inner_links": [{"fig": "process", "from": "group:g1/plc", "to": "group:g1/target:침지조", "arrow": true}],
                                                  공정 안 요소 잇기(선택, 2026-12-02, docs/hw_inner_links.md). 끝은 요소의 뜻으로 가리키는 열쇠.
                                                  메모의 지시선도 이것이다(note:<메모 id> → 상자, docs/hw_notes.md)
                                                  선 모양(선택, 2026-12-07): "line": "solid"(없으면 점선), "w": "thick"(없으면 가늘게),
                                                  "color": "#rrggbb" 또는 "trunk"(집계 선 색. 없으면 검정), "arrow": true(끝) | "both"(양쪽).
                                                  같은 두 요소 사이에 둘까지 둔다(둘이면 나란히 긋는다)
  "upper_lines": [{"fig": "group", "to": "MES", "hide": true}, {"fig": "group", "to": "Edge PC", "color": "trunk"}],
                                                  상위 시스템 사이 기본 선의 모양(선택, 2026-12-07). "to" 는 선이 내려가 닿는 상위 시스템.
                                                  "hide": true 면 긋지 않는다. "line"·"color" 는 inner_links 와 같고, "w": "thin"(없으면 굵게),
                                                  "arrow": "start"(위) | "end"(아래) | "both"
  "legend_dir": "vertical",                       그룹별 그림 안 범례를 세로로 쌓는다(선택, 2026-12-07, 풀잎라인 v5.0 2.1). 없으면 가로 한 줄.
                                                  공정별 그림은 "process_legend_dir"
  "notes": [{"id": "n1", "pos": {"group": [x, y]}, "lines": [글 줄], "spans": [{"l", "s", "e", "c", "b"}], "style": "memo", "round": true, ...}],
                                                  도면에서 추가하는 메모(선택, 2026-12-02, docs/hw_notes.md). 그림별 자리(pos)가 있는 그림에만 그린다.
                                                  spans 는 줄 안 글자 범위의 색·굵게, 형태 값은 _note_shape 와 같고 round 는 둥근 모서리.
                                                  메모의 이미지는 pictures 의 "note:<메모 id>"(2026-12-07, 글 왼쪽에 그린다)
  "obj_groups": [{"fig": "group", "keys": ["note:n1", "upper:AI Server"]}],
                                                  그림별 그룹(선택, 2026-12-02): 함께 고르고 함께 옮기는 요소들(열쇠는 inner_links 와 같다)
  "obj_ungrouped": [{"fig": "group", "gid": "g2"}],
                                                  수집 그룹은 기본으로 그 그룹의 상자를 한 그룹으로 다룬다(2026-12-04 사용자 지시). '그룹 해제'한 수집 그룹(선택)
  "process_flow": true,                           공정별 그림에서 공정 목록 순서대로 이웃한 공정을 회색 화살표로 잇는다(선택, 2026-12-02, 담꽃 V3.1 2.1)
  "process_row_link": "gap",                      다음 줄 집계 장치로 가는 선의 길(선택, 2026-12-02): gap 은 윗줄 틀 사이로 내려와 줄 사이를 지난다(담꽃 V3.1 2.1).
                                                  없으면 왼쪽 여백으로 내려간다. row_link 는 그룹별 그림의 것
  "groups": [{                                    수집 그룹: 집계 장치 1대와 그 장치가 모으는 설비·데이터
     "id": "g1",                                  배치 자료(layout.json)의 items[].group 이 가리키는 식별자
     "collector": "data_collector",               집계 장치(마스터 H/W 설비 식별자). 비우면 빈 그룹(2026-12-03 사용자 결정): 틀(공정별 그림은 공정명 띠와 틀)만
                                                  그리고 PLC 는 없다. 2.7.1 집계 포인트·2.8 표준연계·집계 장치 수량 점검에서 빠진다.
                                                  사람 입력 그룹(manual)도 비울 수 있다(2026-12-04 사용자 요청): 빈 그룹과 같이 틀만 그리고, 태블릿 등은
                                                  연결 기기를 그 틀 안에 끌어 놓아 둔다(office_at). 상자가 있는 사람 입력 그룹인지는 manual_box 로 본다
     "upper_line": false,                         상위 시스템(집계) 선을 이 그룹에 잇는가(선택, 2026-12-03). 없으면 집계 장치가 있을 때만 잇는다
     "kind": "new",                               집계 장치의 신규(new)·기존(existing)
     "link": "유선",                              유선 | 무선
     "process": "침지",                           공정(마스터 공정 목록 중 하나. 비워도 된다)
     "targets": ["bean_feeder", "침지조"],        데이터를 내는 설비. 마스터 설비 식별자·명칭 또는 자유 글자
     "plc": true, "port": "RS485",                PLC 를 거치는지, 집계 장치와 PLC 사이 통신 방식
     "port_down": "RS232C",                       PLC 와 대상 설비 사이 통신 방식
     "inputs": [{"ref": "POP", "data": ["출하실적"]}, {"ref": "바코드 프린터"}],   열 아래 입력 장치(첫째는 데이터 목록을 함께 쓴다)
                                                  "under": 대상 설비(targets 의 값)를 적으면 그 설비 바로 아래에 붙여 그린다(1:N, 2026-11-30)
                                                  "place": "below" 면 틀 아래에 둔다(없으면 틀 안)
     "host": "g1", "under": "eq_1", "place": "below",   사람 입력 그룹(manual)을 붙일 수집 그룹·그 대상 설비, 틀 아래 두기(2026-11-30)
     "standard": "",                              "OPC-UA" 이면 2.8 표준연계 대상
     "manual": false,                             사람이 입력하는 그룹(태블릿 등). 집계 장치 칸에 기기를 골랐으면 그 기기를 HW 구성도 아래 칸에 그린다.
                                                  집계 장치가 없으면 틀만 그리고, 1.4 표 대조에서 자동 수집 그룹으로 세지 않는 뜻만 남는다
     "data": ["가동 시간"], "data_type": "수치 계측값", "cycle": "1분"
                                                  설치 위치("location", 실 이름)는 2026-12-04 사용자 요청으로 없앴다(그림의 메모로 적는다).
                                                  옛 파일의 값은 정리(normalize)에서 버려 다음 저장 때 파일에서 없어진다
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
    """수집 구성 파일이 없는 고객사의 처음 값. HW 구성도의 열 기준은 양식(Figma HW구성도_양식)대로 공정별로 시작한다.
    이미 있는 파일은 적힌 대로 읽는다(normalize: columns 가 없으면 수집 그룹별)."""
    return {"upper": list(DEFAULT_UPPER), "upper_link": DEFAULT_UPPER_LINK, "office_link": DEFAULT_OFFICE_LINK,
            "office": [], "columns": "process", "groups": []}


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


# 판(collection_rev)과 마지막에 쓴 창(2026-12-04 기능 점검: 먼저 열어 둔 '수정' 창의 '저장'이 그 뒤 다른 창에서 저장한 수량을 통째로 지웠다).
# 고객사 폴더 → (쓴 뒤의 판, 창 식별자 X-Client). 서버가 떠 있는 동안만 기억한다
_writers: dict[str, tuple[str, str]] = {}


def collection_rev(project_dir: str | Path) -> str:
    """collection.json 의 판(내용 해시 앞 12자). 파일이 없으면 ""."""
    import hashlib
    p = Path(project_dir) / COLLECTION_FILE
    return hashlib.sha1(p.read_bytes()).hexdigest()[:12] if p.exists() else ""


def save_collection(project_dir: str | Path, col: dict) -> None:
    atomic_write(Path(project_dir) / COLLECTION_FILE, json.dumps(col, ensure_ascii=False, indent=2))
    from history import actor
    _writers[str(Path(project_dir).resolve())] = (collection_rev(project_dir), actor()["window"])


def stale_base(project_dir: str | Path, base: str, window: str) -> bool:
    """창이 마지막으로 맞춘 판(base) 뒤에 다른 창이 수집 구성을 저장했는가. 그 창(window)이 스스로 마지막에 쓴 것이면 아니다
    (창의 바로 저장되는 조작). base 가 비면 따지지 않는다."""
    cur = collection_rev(project_dir)
    if not base or base == cur:
        return False
    last = _writers.get(str(Path(project_dir).resolve()))
    return not (last and last[0] == cur and last[1] and last[1] == window)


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
    return [s.strip() for t in _texts(v) for s in t.splitlines() if s.strip()]   # 목록 항목 안의 줄바꿈도 줄로(그림이 한 줄씩 잰다)


COUNT_MAX = 999
INPUTS_MAX = 12          # 그룹의 입력 장치(설비 아래에 붙인 것 포함, 2026-11-30 1:N 붙이기로 6 → 12)


COUNT_ROLES = ("t", "c", "i")      # 수량을 적는 상자: 대상 설비(t), 집계 장치(c), 입력 장치(i)


def _counts(v) -> dict:
    """그룹에 넣은 상자의 수량 {"t:<설비>"|"c:<집계 장치>"|"i:<입력 장치>": 2 이상}. 없는 것은 1대(2026-11-26).
    집계 장치·입력 장치는 2026-12-03 사용자 결정(기준정보 전체 수량 대신 상자마다 적은 대수). 틀린 값은 버린다."""
    out = {}
    for k, n in (v.items() if isinstance(v, dict) else []):
        if isinstance(k, str) and k[:2] in tuple(r + ":" for r in COUNT_ROLES) and len(k) > 2 and isinstance(n, int) and not isinstance(n, bool) and 1 < n <= COUNT_MAX:
            out[k] = n
    return out


def normalize(col: dict) -> dict:
    """빠진 값을 기본값으로 채우고 글자 앞뒤 공백을 지운다(형식 확인은 validate 가 한다)."""
    out = empty_collection()
    del out["columns"]                              # 새 고객사의 처음 값일 뿐이다. 파일에 적힌 값만 따른다
    out["upper"] = _texts(col.get("upper")) or list(DEFAULT_UPPER)
    out["upper_link"] = _text(col.get("upper_link"), DEFAULT_UPPER_LINK)
    out["office_link"] = _text(col.get("office_link"), DEFAULT_OFFICE_LINK)
    out["office"] = _office_keys(_texts(col.get("office")))
    # 라인 묶음. box: 라인의 그룹들을 한 틀에 묶는다, band: 라인 이름 띠(기본 그린다)(2026-11-30 사용자 요청, 담꽃 V3.1 2.1)
    out["lines"] = [{"name": _text(ln.get("name")), "groups": _texts(ln.get("groups")),
                     **({"box": True} if ln.get("box") is True else {}), **({"band": False} if ln.get("band") is False else {})}
                    for ln in col.get("lines") or [] if isinstance(ln, dict) and _text(ln.get("name"))]
    if _text(col.get("columns")) == "process":    # 기본(수집 그룹마다)은 적지 않는다(이전 파일과 같게)
        out["columns"] = "process"
    for key in ("per_row", "process_per_row"):     # 그림 한 줄의 칸 수(선택, 1~12). 없으면 그림 너비에 맞춰 자동(2026-11-24 사용자 요청)
        try:                                        # per_row 는 그룹별 그림, process_per_row 는 공정별 그림(2026-11-30 두 그림 분리)
            n = int(col.get(key) or 0)
        except (TypeError, ValueError):
            n = 0
        if 1 <= n <= 12:
            out[key] = n
    if col.get("process_band") is False:            # 공정별 그림의 공정명 띠를 숨긴다(2026-11-30). 보이기(기본)는 적지 않는다
        out["process_band"] = False
    if col.get("process_flow") is True:             # 공정별 그림의 공정 순서 화살표(2026-12-02, 담꽃 V3.1 2.1). 없으면 긋지 않는다
        out["process_flow"] = True
    for key in ("legend_dir", "process_legend_dir"):   # 그림 안 범례를 세로로 쌓는다(2026-12-07, 풀잎라인 v5.0 2.1). 가로 한 줄(기본)은 적지 않는다
        if _text(col.get(key)) == "vertical":
            out[key] = "vertical"
    for key in ("row_link", "process_row_link"):     # 다음 줄 집계 장치로 가는 선의 길(2026-12-02, 담꽃 V3.1 2.1): gap 줄 사이. 왼쪽 여백(기본)은 적지 않는다
        if _text(col.get(key)) == "gap":
            out[key] = "gap"
    # process_spaces(공정별 그림의 공간을 따로 고르던 값, 2026-11-30)는 2026-12-01 부터 쓰지 않는다(공간은 그룹이 쓰는 공정, space_list). 저장하면 지워진다
    groups = []
    for g in col.get("groups") or []:
        if not isinstance(g, dict):
            continue
        cid = _text(g.get("collector"))
        groups.append({
            "id": _text(g.get("id")), "collector": cid, "kind": _text(g.get("kind"), "new"),
            "link": _text(g.get("link"), "유선"), "process": _text(g.get("process")),   # 설치 위치(location)는 버린다(2026-12-04 사용자 요청)
            "targets": _texts(g.get("targets")),
            "plc": bool(g.get("plc")) and bool(cid), "port": _text(g.get("port")), "port_down": _text(g.get("port_down")),   # PLC 는 집계 장치 아래
            "inputs": [{"ref": _text(x), "data": []} if isinstance(x, str) else
                       {"ref": _text(x.get("ref")), "data": _lines(x.get("data")),
                        **({"under": _text(x.get("under"))} if _text(x.get("under")) else {}),   # 붙인 대상 설비(1:N, 2026-11-30)
                        **({"place": "below"} if _text(x.get("place")) == "below" else {})}      # 틀 아래에 둔다(2026-11-30)
                       for x in g.get("inputs") or [] if (isinstance(x, str) and _text(x)) or (isinstance(x, dict) and _text(x.get("ref")))],
            "standard": _text(g.get("standard")),
            "manual": bool(g.get("manual")), "data": _texts(g.get("data")) if not isinstance(g.get("data"), str)
            else [s.strip() for s in g["data"].splitlines() if s.strip()],
            "data_type": _text(g.get("data_type")), "cycle": _text(g.get("cycle")),
            "counts": _counts(g.get("counts")),
            # 사람 입력 그룹(TCP-IP 쪽 기기)을 붙일 곳(2026-11-30 시연 회의 조치: 바깥 TCP-IP 흐름과 안쪽 OPC-UA 흐름을 그룹·공정에 맞춘다):
            # host 수집 그룹, under 그 그룹의 대상 설비, place "below" 면 틀 아래. 없으면 지금처럼(그룹별 그림의 맨 아래 줄)
            **{k: _text(g.get(k)) for k in ("host", "under") if _text(g.get(k))},
            **({"place": "below"} if _text(g.get("place")) == "below" else {}),
            # 상위 시스템 선(2026-12-03 사용자 결정): 기본(집계 장치가 있으면 잇는다)과 다를 때만 적는다(upper_line)
            **({"upper_line": g["upper_line"]} if isinstance(g.get("upper_line"), bool) and g["upper_line"] != bool(cid) else {}),
        })
    out["groups"] = groups
    oat = _office_at(col.get("office_at"), out["office"], groups)
    if oat:
        out["office_at"] = oat
    oside = _office_side(col.get("office_side"), out["office"])
    if oside:
        out["office_side"] = oside
    ocnt = _office_counts(col.get("office_counts"), out["office"])   # 연결 기기 수량(2026-12-01): 그림 이름 뒤에 적는 대수
    if ocnt:
        out["office_counts"] = ocnt
    osty = _office_style(col.get("office_style"), out["office"])   # 연결 기기 상자의 외곽선(2026-12-04)
    if osty:
        out["office_style"] = osty
    # 상위 시스템 옆 상자·메모(2026-11-30, Figma (주)풀잎라인_v5.0 2.1: AI Server 옆 'GPU 서버' 상자와 노란 메모). 없는 상위 시스템의 것은 버린다
    notes = []
    for x in col.get("upper_notes") or []:
        if isinstance(x, dict) and _text(x.get("upper")) in out["upper"] and _lines(x.get("lines")):
            notes.append({"upper": _text(x["upper"]), "lines": _lines(x.get("lines"))[:NOTE_LINES_MAX],
                          "style": "memo" if _text(x.get("style")) == "memo" else "box",
                          "side": "right" if _text(x.get("side")) == "right" else "left", **_note_shape(x)})
    if notes:
        out["upper_notes"] = notes
    # 연결 기기 메모(2026-12-01 사용자 요청: 틀 아래에 둔 태블릿 PC 같은 기기에 메모를 붙인다). 없는 연결 기기의 것은 버린다
    onotes = [{"office": _text(x["office"]), "lines": _lines(x.get("lines"))[:NOTE_LINES_MAX], **_note_shape(x)}
              for x in col.get("office_notes") or []
              if isinstance(x, dict) and _text(x.get("office")) in out["office"] and _lines(x.get("lines"))]
    if onotes:
        out["office_notes"] = onotes
    zones = _zones(col.get("zones"))               # 구역과 그 안의 요소(2026-11-30, 구성 탭)
    if zones:
        out["zones"] = zones
    fnotes = _notes(col.get("notes"))              # 도면에서 추가하는 메모(2026-12-02, docs/hw_notes.md). 열쇠(note:<id>)를 쓰는 잇기보다 먼저
    if fnotes:
        out["notes"] = fnotes
    links = _inner_links(col.get("inner_links"), out)   # 공정 안 요소 잇기(2026-12-02, docs/hw_inner_links.md)
    if links:
        out["inner_links"] = links
    ulines = _upper_lines(col.get("upper_lines"), out["upper"])   # 상위 시스템 사이 기본 선의 모양(2026-12-07)
    if ulines:
        out["upper_lines"] = ulines
    ogs = _obj_groups(col.get("obj_groups"), out)   # 그림별 그룹(2026-12-02, docs/hw_notes.md)
    if ogs:
        out["obj_groups"] = ogs
    off = _obj_ungrouped(col.get("obj_ungrouped"), out)   # 기본 그룹(수집 그룹)을 해제한 것(2026-12-04)
    if off:
        out["obj_ungrouped"] = off
    std = normalize_std(col.get("std"))            # 2.8 표준연계를 사용자가 고친 값(2026-11-30). 없으면 수집 그룹으로 자동
    if std is not None:
        out["std"] = std
    if isinstance(col.get("pictures"), dict):      # 자유 글자 설비의 그림 {명칭: 경로(프로젝트 폴더 기준 상대 경로)}
        # 고객사 폴더 안의 상대 경로만 둔다(2026-12-02 전사 점검: 아무 경로나 남아 '/img/free/<명칭>'으로 PC 의 다른 파일이 읽혔다)
        out["pictures"] = {_text(k): _text(v) for k, v in col["pictures"].items() if _text(k) and _text(v) and _inside_rel(_text(v))}
    if col.get("headings"):
        out["headings"] = {k: _text(v) for k, v in col["headings"].items() if k in DEFAULT_HEADINGS and _text(v)}
    if isinstance(col.get("renamed"), dict):       # 표기 통일 {문서의 이전 표기: 통일한 표기}
        out["renamed"] = {_text(k): _text(v) for k, v in col["renamed"].items()
                          if _text(k) and _text(v) and norm(_text(k)) != norm(_text(v))}
    return out


def _zones(raw) -> list[dict]:
    """구역 목록 [{"id": "z1", "fig": 만든 그림(group|process, 그 그림에만 그린다), "host": 넣을 틀(그룹별 그림의 "frame:<그룹>"·"lframe:<라인>",
    없으면 그림 아래), "items": [요소]}].
    요소: {"t": "eq", "ref": 설비} | {"t": "text"|"list", "lines": [글 줄]}. 모르는 요소·빈 글은 버린다. 그 틀이 그림에 없으면 그림 아래에 둔다."""
    out, ids = [], set()
    for z in raw or []:
        if not isinstance(z, dict) or len(out) >= ZONES_MAX:
            continue
        zid = _text(z.get("id"))
        if not re.fullmatch(r"z\d{1,4}", zid) or zid in ids:
            continue
        host = _text(z.get("host"))
        items = []
        for it in z.get("items") or []:
            t = _text((it or {}).get("t")) if isinstance(it, dict) else ""
            if t == "eq" and _text(it.get("ref")):
                items.append({"t": "eq", "ref": _text(it["ref"])})
            elif t in ("text", "list") and _lines(it.get("lines")):
                items.append({"t": t, "lines": [s[:TEXT_MAX] for s in _lines(it["lines"])][:ZONE_LINES_MAX]})
        ids.add(zid)
        fig = _text(z.get("fig"))                    # 만든 그림(group | process). 그 그림에만 그린다(두 그림은 서로 독립, 2026-11-30)
        out.append({"id": zid, **({"fig": fig} if fig in ("group", "process") else {}),
                    **({"host": host} if re.fullmatch(r"(l?frame):.+", host) else {}), "items": items[:ZONE_ITEMS_MAX]})
    return out


def _note_lines(lines: list[str]) -> list[str]:
    """메모 글 줄. 한도를 넘으면 잘라 버리지 않고 알린다(2026-12-01 사용자 지적: 넘는 줄이 말없이 저장되지 않았다)."""
    if len(lines) > NOTE_LINES_MAX:
        raise CollectionError(f"메모는 {NOTE_LINES_MAX}줄까지 적을 수 있습니다({len(lines)}줄)")
    return lines


def inner_key_ok(key: str, col: dict) -> bool:
    """공정 안 요소 잇기의 끝(요소의 뜻으로 가리키는 열쇠, docs/hw_inner_links.md 3장)이 정리한 구성(col)에 있는가.
    group:<그룹>/collector|plc|target:<설비>|input:<설비>, office:<기기>, manual:<그룹>, zone:<구역>/eq:<설비>.
    설치 장소 상자(loc:<공정>|<장소>)는 2026-12-04 사용자 요청으로 없앴다. 옛 파일의 그 열쇠는 없는 요소로 보아 지시선·그룹 정리에서 빠진다"""
    gs = {g["id"]: g for g in col.get("groups") or []}
    m = re.fullmatch(r"group:([^/]+)/(collector|plc|target:(.+)|input:(.+))", key)
    if m:
        g = gs.get(m.group(1))
        if g is None or manual_box(g):
            return False
        if m.group(2) in ("collector", "plc"):
            return bool(g.get("collector")) if m.group(2) == "collector" else bool(g.get("plc"))   # 빈 그룹에는 집계 장치가 없다
        if m.group(3) is not None:
            return m.group(3) in g["targets"]
        return any(x["ref"] == m.group(4) for x in g.get("inputs") or [])
    m = re.fullmatch(r"office:(.+)", key)
    if m:
        return m.group(1) in (col.get("office") or [])
    m = re.fullmatch(r"manual:([^/]+)", key)
    if m:
        return manual_box(gs.get(m.group(1)) or {})
    m = re.fullmatch(r"zone:([^/]+)/eq:(.+)", key)
    if m:
        return any(z["id"] == m.group(1) and any(it.get("t") == "eq" and it.get("ref") == m.group(2) for it in z.get("items") or [])
                   for z in col.get("zones") or [])
    # 메모·상위 시스템·그룹 틀(2026-12-02, docs/hw_notes.md): 메모의 지시선과 그림의 그룹이 가리킨다
    m = re.fullmatch(r"note:(n\d{1,4})", key)
    if m:
        return any(n["id"] == m.group(1) for n in col.get("notes") or [])
    m = re.fullmatch(r"upper:(.+)", key)
    if m:
        return m.group(1) in (col.get("upper") or [])
    m = re.fullmatch(r"frame:([^/#]+)", key)
    if m:
        return m.group(1) in gs
    return False


NOTES_MAX, SPANS_MAX = 60, 400


def _spans(raw, lines: list[str]) -> list[dict]:
    """메모 글 일부의 색·굵게(2026-12-02 사용자 결정: 고른 글자만): [{l: 줄, s: 시작, e: 끝(그 글자 앞), c: "#rrggbb", b: 굵게}].
    줄·범위를 벗어난 것은 잘라 맞추고, 색도 굵게도 없거나 빈 범위는 버린다"""
    out = []
    for s in raw or []:
        if not isinstance(s, dict) or len(out) >= SPANS_MAX:
            continue
        try:
            ln, a, b = int(s.get("l")), int(s.get("s")), int(s.get("e"))
        except (TypeError, ValueError):
            continue
        if not 0 <= ln < len(lines):
            continue
        a, b = max(0, a), min(len(lines[ln]), b)
        if a >= b:
            continue
        sp = {"l": ln, "s": a, "e": b}
        c = _text(s.get("c")).lower()
        if re.fullmatch(r"#[0-9a-f]{6}", c):
            sp["c"] = c
        if s.get("b") is True:
            sp["b"] = True
        if len(sp) > 3:
            out.append(sp)
    return out


def _note_split(lines, spans) -> tuple:
    """메모 글 줄 안의 줄바꿈을 줄로 나누고 글 일부의 색·굵게 범위도 나눈 줄에 맞춘다(2026-12-03 사용자 점검: 메모 칸에서
    Shift+Enter 로 줄을 바꾸면 한 줄 안에 줄바꿈이 저장되어 구성도 전체를 그리지 못했다). 나눈 줄의 앞뒤 빈칸과 빈 줄은 뺀다."""
    if not isinstance(lines, list) or not any(isinstance(t, str) and ("\n" in t or "\r" in t) for t in lines):
        return lines, spans
    out, where = [], {}                              # where: 옛 줄마다 [(시작, 끝, 새 줄 번호, 앞 빈칸 수)]
    for i, t in enumerate(lines):
        t = ("" if t is None else str(t)).replace("\r\n", "\n").replace("\r", "\n")
        pos, parts = 0, []
        for piece in t.split("\n"):
            st = piece.strip()
            if st:
                parts.append((pos, pos + len(piece), len(out), len(piece) - len(piece.lstrip())))
                out.append(st)
            pos += len(piece) + 1
        where[i] = parts
    new_spans = []
    for sp in spans or []:
        if not isinstance(sp, dict):
            continue
        try:
            ln, a, b = int(sp.get("l")), int(sp.get("s")), int(sp.get("e"))
        except (TypeError, ValueError):
            continue
        for p0, p1, nl, lead in where.get(ln, []):
            s2, e2 = max(a, p0) - p0 - lead, min(b, p1) - p0 - lead
            if e2 > max(s2, 0):
                new_spans.append({**sp, "l": nl, "s": max(s2, 0), "e": e2})
    return out, new_spans


def _notes(raw) -> list[dict]:
    """도면에서 추가하는 메모(2026-12-02, docs/hw_notes.md 2장). 자리(pos)·글이 없거나 id 가 겹치면 버린다."""
    out, ids = [], set()
    for x in raw or []:
        if not isinstance(x, dict) or len(out) >= NOTES_MAX:
            continue
        nid = _text(x.get("id"))
        raw_lines, raw_spans = _note_split(x.get("lines"), x.get("spans"))
        lines = _lines(raw_lines)[:NOTE_LINES_MAX]
        if not re.fullmatch(r"n\d{1,4}", nid) or nid in ids or not lines:
            continue
        pos = {}
        for f, p in (x.get("pos") or {}).items() if isinstance(x.get("pos"), dict) else []:
            if f in ("group", "process") and isinstance(p, (list, tuple)) and len(p) == 2 \
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= 50000 for v in p):
                pos[f] = [round(float(p[0]), 1), round(float(p[1]), 1)]
        if not pos:
            continue
        nt = {"id": nid, "pos": pos, "lines": lines, "style": "box" if _text(x.get("style")) == "box" else "memo", **_note_shape(x)}
        spans = _spans(raw_spans, lines)
        if spans:
            nt["spans"] = spans
        if isinstance(x.get("round"), bool):
            nt["round"] = x["round"]
        ids.add(nid)
        out.append(nt)
    return out


def _obj_groups(raw, col: dict) -> list[dict]:
    """그림별 그룹(2026-12-02, docs/hw_notes.md): [{fig, keys}]. 없는 요소는 빼고, 한 요소는 한 그룹에만, 둘 미만이면 버린다."""
    out, used = [], set()
    for x in raw or []:
        if not isinstance(x, dict):
            continue
        fig = "group" if _text(x.get("fig")) == "group" else "process"
        keys = []
        for k in x.get("keys") or []:
            k = _text(k)
            if k and k not in keys and (fig, k) not in used and inner_key_ok(k, col):
                keys.append(k)
        if len(keys) >= 2:
            used |= {(fig, k) for k in keys}
            out.append({"fig": fig, "keys": keys[:50]})
    return out


def _obj_ungrouped(raw, col: dict) -> list[dict]:
    """기본 그룹을 해제한 수집 그룹(2026-12-04 사용자 지시: 그룹으로 생성한 것은 기본으로 그룹): [{fig, gid}]. 없는 그룹은 뺀다."""
    gids = {g["id"] for g in col.get("groups") or []}
    out = []
    for x in raw or []:
        if not isinstance(x, dict):
            continue
        item = {"fig": "group" if _text(x.get("fig")) == "group" else "process", "gid": _text(x.get("gid"))}
        if item["gid"] in gids and item not in out:
            out.append(item)
    return out


def _inner_links(raw, col: dict) -> list[dict]:
    """공정 안 요소 잇기(2026-12-02 사용자 결정, docs/hw_inner_links.md): [{fig: group|process, from, to, arrow?, line?, w?, color?}].
    끝이 없어진 선(설비·그룹·구역 요소 삭제), 자기 자신을 잇는 선은 버린다. 같은 두 요소의 선은 방향과 관계없이 둘까지 둔다
    (2026-12-07 사용자 지시: 풀잎라인 v5.0 2.1 의 AI Server 와 MES 사이처럼 반대 방향 화살표 둘을 나란히. 전에는 하나)"""
    out, seen = [], {}
    for x in raw or []:
        if not isinstance(x, dict):
            continue
        fig = "group" if _text(x.get("fig")) == "group" else "process"
        a, b = _text(x.get("from")), _text(x.get("to"))
        pair = (fig, frozenset((a, b)))
        if not a or not b or a == b or not inner_key_ok(a, col) or not inner_key_ok(b, col) or seen.get(pair, 0) >= PAIR_LINKS_MAX:
            continue
        seen[pair] = seen.get(pair, 0) + 1
        arrow = {"arrow": True} if x.get("arrow") is True else {"arrow": "both"} if x.get("arrow") == "both" else {}
        out.append({"fig": fig, "from": a, "to": b, **arrow, **_line_look(x, False)})
    return out


PAIR_LINKS_MAX = 2                                  # 같은 두 요소 사이에 둘 수 있는 선(나란히 긋는다, 2026-12-07)
LINE_COLOR_TRUNK = "trunk"                          # 선 색 값: 집계 선의 색(신규·기존 장비 색)을 따른다
UPPER_ARROWS = ("start", "end", "both")             # 상위 시스템 사이 기본 선의 화살촉: 위 끝, 아래 끝, 양쪽


def _line_look(x: dict, thick: bool) -> dict:
    """선 모양(2026-12-07 사용자 지시: Figma 풀잎라인·담꽃의 선을 그릴 수 있게). 기본과 다른 값만 남긴다.
    line: "solid"(기본 점선), w: 기본 굵기(thick 이면 굵게)와 다른 쪽("thin" | "thick"), color: "#rrggbb" 또는 "trunk"(집계 선 색, 기본 검정).
    사용자가 고른 빨간색도 둔다(2026-12-02 사용자 결정: 막지 않고 화면에서 옆에 알림만). 도구가 스스로 고르는 색은 검정과 집계 선 색뿐이다."""
    out = {}
    if _text(x.get("line")) == "solid":
        out["line"] = "solid"
    if _text(x.get("w")) == ("thin" if thick else "thick"):
        out["w"] = _text(x.get("w"))
    color = _text(x.get("color")).lower()
    if color == LINE_COLOR_TRUNK or re.fullmatch(r"#[0-9a-f]{6}", color):
        out["color"] = color
    return out


def _upper_lines(raw, upper: list[str]) -> list[dict]:
    """상위 시스템 사이 기본 선의 모양(2026-12-07): [{fig, to: 선이 내려가 닿는 상위 시스템, hide?, line?, w?, color?, arrow?}].
    맨 위가 아닌 상위 시스템만 가리킨다. 없어진 상위 시스템의 것, 같은 선을 두 번 적은 것, 기본과 같은 것(값이 없는 것)은 버린다."""
    out, seen = [], set()
    for x in raw or []:
        if not isinstance(x, dict):
            continue
        fig, to = ("group" if _text(x.get("fig")) == "group" else "process"), _text(x.get("to"))
        if to not in upper[1:] or (fig, to) in seen:
            continue
        look = {**({"hide": True} if x.get("hide") is True else {}), **_line_look(x, True),
                **({"arrow": x["arrow"]} if x.get("arrow") in UPPER_ARROWS else {})}
        if look:
            seen.add((fig, to))
            out.append({"fig": fig, "to": to, **look})
    return out


NOTE_BORDERS = ("none", "dashed", "solid")
NOTE_SIZE = (12, 96)                                # 메모 글자 크기 범위(그림 좌표, 기본 26)


def _note_shape(x: dict) -> dict:
    """메모 모양(2026-12-01 사용자 요청: 노란 메모뿐 아니라 틀 안의 '작업자'·데이터 목록 같은 점선 상자도). fill: 배경색 "#rrggbb" 또는
    "none"(배경 없음), border: none|dashed|solid(외곽선). 정한 값만 남긴다(없으면 원래 모양: 메모는 노란 바탕, 옆 상자는 초록 테두리)."""
    out = {}
    fill = _text(x.get("fill")).lower()
    if fill == "none" or re.fullmatch(r"#[0-9a-f]{6}", fill):   # 사용자가 고른 빨간색도 둔다(2026-12-02 사용자 결정: 막지 않고 화면에서 옆에 알림만)
        out["fill"] = fill
    if _text(x.get("border")) in NOTE_BORDERS:
        out["border"] = _text(x.get("border"))
    edge = _text(x.get("edge")).lower()                # 외곽선 색(같은 날 사용자 요청). 없으면 진회색(hw_diagram.NOTE_EDGE)
    if re.fullmatch(r"#[0-9a-f]{6}", edge):
        out["edge"] = edge
    ink = _text(x.get("ink")).lower()                  # 글자 색·크기(같은 날 사용자 요청). 없으면 원래 글자
    if re.fullmatch(r"#[0-9a-f]{6}", ink):
        out["ink"] = ink
    try:
        size = int(x.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    if NOTE_SIZE[0] <= size <= NOTE_SIZE[1]:
        out["size"] = size
    return out


# 같은 연결 기기를 여러 번 놓기(2026-12-04 사용자 요청: "한 종류의 기기를 여러 개 놓을 수도 있어야 한다". 담꽃 V3.1 2.1 은 공정마다 태블릿 PC 가 있다).
# 연결 기기 목록의 항목은 놓은 것 하나를 가리키는 열쇠다: 첫째는 기기 그대로("tablet_pc"), 둘째부터 "tablet_pc~2", "tablet_pc~3".
# 기기별 값(office_at 등)과 그림의 열쇠("office:<열쇠>")는 열쇠 그대로 쓰고, 설비·이름·이미지는 office_base 로 번호를 떼고 찾는다
OFFICE_INST_RE = re.compile(r"(.+)~([2-9]|[1-9]\d{1,2})")


def office_base(key: str) -> str:
    """연결 기기 열쇠에서 놓은 번호("~2")를 뗀 기기(마스터 설비 식별자·명칭 또는 자유 글자). 번호가 없으면 그대로."""
    m = OFFICE_INST_RE.fullmatch(key or "")
    return m.group(1) if m else key


def office_new_key(office: list[str], base: str) -> str:
    """연결 기기 목록에 base 를 하나 더 놓을 때의 열쇠: 아직 없으면 base, 있으면 빈 번호 중 가장 작은 것("base~2"부터)."""
    if base not in office:
        return base
    n = 2
    while f"{base}~{n}" in office:
        n += 1
    return f"{base}~{n}"


def _office_keys(refs: list[str]) -> list[str]:
    """연결 기기 목록의 열쇠가 겹치지 않게 한다: 글자가 똑같은 항목이 또 나오면 둘째부터 새 열쇠를 준다(기기별 값이 섞이지 않게)."""
    out: list[str] = []
    for i, r in enumerate(refs):
        out.append(office_new_key(out + refs[i + 1:], office_base(r)) if r in out else r)
    return out


def office_placed(prj: Project, col: dict, e: Equipment) -> int:
    """기준정보 설비 e 를 이 구성에 놓은 대수(화면의 hwQtyLeft 와 같은 셈): 연결 기기는 놓은 것마다 적은 대수(office_counts, 기본 1)의 합,
    수집 그룹의 집계 장치·대상 설비(수량)·입력 장치, 구역의 기기(연결 기기로도 놓았으면 같은 것이라 세지 않는다)."""
    oc = col.get("office_counts") or {}
    mine = [k for k in col.get("office") or [] if resolve(prj, office_base(k)) is e]
    used = sum(oc.get(k, 1) for k in mine)
    for g in col.get("groups") or []:
        used += 1 if g.get("collector") and resolve(prj, g["collector"]) is e else 0
        used += sum((g.get("counts") or {}).get(f"t:{t}", 1) for t in g.get("targets") or [] if resolve(prj, t) is e)
        used += sum(1 for x in g.get("inputs") or [] if resolve(prj, x["ref"]) is e)
    if not mine:
        used += sum(1 for z in col.get("zones") or [] for it in z.get("items") or [] if it.get("t") == "eq" and resolve(prj, it["ref"]) is e)
    return used


def _office_counts(raw, office: list[str]) -> dict:
    """연결 기기 수량 {기기: 대수}(2026-12-01 사용자 요청: 여러 대인 기기는 기준정보 총 수량 대신 적은 대수를 그림에 붙인다).
    2~999 만 남긴다(1대는 적지 않는다). 연결 기기 목록에 없는 기기는 버린다."""
    out = {}
    for ref, n in (raw.items() if isinstance(raw, dict) else []):
        try:
            n = int(n)
        except (TypeError, ValueError):
            continue
        if _text(ref) in office and 2 <= n <= 999:
            out[_text(ref)] = n
    return out


def _office_style(raw, office: list[str]) -> dict:
    """연결 기기 상자의 외곽선 {기기: {"border": dashed|solid, "edge": "#rrggbb"}}(2026-12-04 사용자 요청: 관제 모니터처럼 이미지 바깥에
    외곽선. 메모 형태의 외곽선 설정과 같은 값). 빈 값은 버린다(기본: 붙이지 않은 기기는 외곽선 없음, 틀에 붙인 기기는 신규·기존 색 점선 상자).
    "none" 은 틀에 붙인 기기의 그 점선 상자도 그리지 않는다는 뜻으로 남긴다(2026-12-07 사용자 결정: "점선 상자 없음 가능").
    색이 없으면 신규·기존 색으로 그린다."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        if _text(k) not in office or not isinstance(v, dict) or _text(v.get("border")) not in NOTE_BORDERS:
            continue
        st = {"border": _text(v.get("border"))}
        edge = _text(v.get("edge")).lower()
        if st["border"] != "none" and re.fullmatch(r"#[0-9a-f]{6}", edge):
            st["edge"] = edge
        out[_text(k)] = st
    return out


def _office_side(raw, office: list[str]) -> dict:
    """연결 기기 선이 붙는 쪽 {기기: top|bottom|left|right}(2026-11-30 사용자 요청). 연결 기기 목록에 없는 기기와 모르는 값은 버린다."""
    if not isinstance(raw, dict):
        return {}
    return {_text(k): _text(v) for k, v in raw.items() if _text(k) in office and _text(v) in OFFICE_SIDES}


def _office_at(raw, office: list[str], groups: list[dict]) -> dict:
    """연결 기기를 붙일 곳(2026-11-30 사용자 요청: 연결 기기를 각 그룹 또는 공정 아래에 넣는다).
    {기기: {"host": 수집 그룹, "under": 그 그룹의 대상 설비, "space": 공정, "place": "below", "loose": true}}. 연결 기기 목록에 없는 기기,
    없는 그룹, 그 그룹에 없는 대상 설비는 버린다. host·space 가 모두 없으면 붙이지 않은 것(오른쪽 열).
    loose: host 는 있고 space 는 없을 때만 남긴다. 공정별 그림에서 host 그룹의 공정 공간에 붙이지 않는다(2026-12-07)."""
    if not isinstance(raw, dict):
        return {}
    autos = {g["id"]: g for g in groups if not manual_box(g)}   # 집계 장치가 없는 사람 입력 그룹은 틀이 있다(2026-12-04)
    out = {}
    for ref, v in raw.items():
        ref = _text(ref)
        if ref not in office or not isinstance(v, dict):
            continue
        host, space = _text(v.get("host")), _text(v.get("space"))
        hg = autos.get(host)
        if hg is None:
            host = ""
        under = _text(v.get("under"))
        under = under if hg is not None and under in hg["targets"] else ""
        if not host and not space:
            continue
        x = {k: val for k, val in (("host", host), ("under", under), ("space", space)) if val}
        if _text(v.get("place")) == "below":
            x["place"] = "below"
        if v.get("loose") is True and host and not space:   # 공정별 그림에서는 붙이지 않는다(그룹별 그림의 host 만, 2026-12-07)
            x["loose"] = True
        out[ref] = x
    return out


STD_STYLES = ("pic", "pill", "pill_pic")            # 표준연계 시스템 표시: 사진(옆에 명칭), 둥근 띠 글자, 둥근 띠 글자와 사진
STD_CHAIN_MAX, STD_TARGETS_MAX = 6, 12
NOTE_LINES_MAX = 30                                 # 상위 시스템 옆 상자·메모의 줄 수(2026-12-01 사용자 지적: 8줄이 넘는 데이터 목록 메모가 잘렸다)
OFFICE_SIDES = ("top", "bottom", "left", "right")    # 연결 기기 선이 붙는 쪽(office_side). 없으면 자동(세로선을 향한 쪽, 틀에 붙인 기기는 위)
OFFICE_MAPS = ("office_at", "office_side", "office_counts", "office_style")   # 연결 기기 열쇠마다 두는 값(놓은 것마다 따로)
# 구역(2026-11-30 사용자 결정: 구성 탭에서 구역을 만들고 그 안에 요소를 더한다. Figma 담꽃 V3.1 2.1 의 작업자 · 태블릿 PC · 데이터 목록 칸)
ZONES_MAX, ZONE_ITEMS_MAX, ZONE_LINES_MAX = 12, 6, 20
ZONE_ITEM_KINDS = ("eq", "text", "list")              # 기기(사진·이름, TCP-IP 선으로 잇는다), 글 상자(회색 점선), 데이터 목록(검은 점선)


def normalize_std(std) -> dict | None:
    """2.8 표준연계 값(2026-11-30 사용자 요청: 자동이 아닌 사용자가 고친다).
    {"chain": [{"name", "style"}] 위에서 아래 순서(상위 시스템, HUB, OPC-UA 게이트웨이 등), "targets": [설비 id 또는 명칭]}.
    값이 아니면 None(수집 그룹의 OPC-UA 표준연계로 자동)."""
    if not isinstance(std, dict):
        return None
    chain = []
    for x in std.get("chain") or []:
        if isinstance(x, dict) and _text(x.get("name")):
            style = _text(x.get("style"), "pill")
            chain.append({"name": " ".join(_text(x["name"]).split()), "style": style if style in STD_STYLES else "pill"})
    return {"chain": chain, "targets": list(dict.fromkeys(_texts(std.get("targets"))))}


def validate(col: dict, prj: Project) -> list[str]:
    """형식 오류 목록(없으면 빈 목록). 화면에서 받은 구성을 저장하기 전에 확인한다."""
    errs = []
    hw = {e.id for e in prj.hw_items}
    if not 1 <= len(col["upper"]) <= UPPER_MAX:
        errs.append(f"상위 시스템은 1개 이상 {UPPER_MAX}개 이하여야 합니다")
    texts = col["upper"] + col["office"] + [col["upper_link"], col["office_link"]]
    if any(len(t) > TEXT_MAX for t in texts):
        errs.append(f"상위 시스템·연결 기기·선 표기는 {TEXT_MAX}자 이내여야 합니다")
    if len(col["office"]) > LIST_MAX:
        errs.append(f"연결 기기는 {LIST_MAX}개까지 둘 수 있습니다")
    if len(col["groups"]) > GROUPS_MAX:
        errs.append(f"수집 그룹은 {GROUPS_MAX}개까지 둘 수 있습니다")
    std = col.get("std")
    if std is not None:
        if len(std["chain"]) > STD_CHAIN_MAX or len(std["targets"]) > STD_TARGETS_MAX:
            errs.append(f"표준연계는 시스템 {STD_CHAIN_MAX}개, 설비 {STD_TARGETS_MAX}개까지 둘 수 있습니다")
        if any(len(t) > TEXT_MAX for t in [x["name"] for x in std["chain"]] + std["targets"]):
            errs.append(f"표준연계의 명칭은 {TEXT_MAX}자 이내여야 합니다")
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
        # 집계 장치는 비워도 된다(빈 그룹, 2026-12-03 사용자 결정). 사람 입력 그룹도 비울 수 있다(2026-12-04 사용자 요청: 틀만 두고
        # 태블릿 등은 연결 기기를 끌어 놓는다. 전에는 집계 장치 칸에서 입력 장치를 고르게 했다)
        if g["collector"] and g["collector"] not in hw:
            errs.append(f"{tag}: 집계 장치는 설비 기준정보의 H/W 설비여야 합니다({g['collector']})")
        if g["standard"] and not g["collector"]:
            errs.append(f"{tag}: 표준 연계는 집계 장치가 있는 그룹만 고를 수 있습니다")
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
        if len(g["inputs"]) > INPUTS_MAX or any(len(x["data"]) > LIST_MAX for x in g["inputs"]):
            errs.append(f"{tag}: 입력 장치는 {INPUTS_MAX}개, 데이터 항목은 {LIST_MAX}개까지 둘 수 있습니다")
        if any(len(t) > TEXT_MAX for t in g["targets"] + g["data"] + [g["port"], g["port_down"], g["data_type"], g["cycle"]]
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


def _inside_rel(rel: str) -> bool:
    """고객사 폴더 기준의 상대 경로이고 폴더 밖으로 나가지 않는가(절대 경로, 드라이브, '..' 은 아니다)."""
    from pathlib import PurePosixPath, PureWindowsPath
    w = PureWindowsPath(rel)
    return (bool(rel) and not w.is_absolute() and not w.drive and not rel.startswith(("/", "\\"))
            and ".." not in w.parts and ".." not in PurePosixPath(rel).parts)


def save_input(project_dir: str | Path, data: dict, prj: Project) -> dict:
    """화면에서 받은 구성을 확인해 저장한다. 바꾸기 전에 사본을 남긴다(master_edit.backup_master).

    화면이 보내지 않는 값(pictures, headings, renamed, std)은 파일의 값을 그대로 둔다. 오류가 있으면 CollectionError.
    std(2.8 표준연계)는 표준연계 창이 따로 저장하므로 HW 구성도 '수정' 창의 저장이 지우지 않는다. 지우려면 "std": null 을 보낸다.
    """
    from master_edit import backup_master

    cur = load_collection(project_dir)
    data = dict(data)
    for key in ("pictures", "headings", "renamed", "std"):
        if key not in data and key in cur:
            data[key] = cur[key]
    # 그림 경로는 이미지 업로드(set_picture)만 만든다. 화면이 보낸 pictures 는 이름을 옮기는 데만 쓰고, 파일에 없던 경로는 버린다
    # (2026-12-02 전사 점검: 요청의 경로를 그대로 저장해 PC 의 아무 파일이나 그림으로 읽혔다)
    if isinstance(data.get("pictures"), dict):
        known = set((cur.get("pictures") or {}).values())
        data["pictures"] = {k: v for k, v in data["pictures"].items() if v in known}
    col = check_input(data, prj)
    backup_master(Path(project_dir), "수집 구성 변경")
    save_collection(project_dir, col)
    return col


def picture_file_name(name: str, ext: str) -> str:
    """자유 글자 설비 그림의 파일 이름: 한글 명칭 대신 요약 값으로 짓는다(c_<요약 10자><확장자>)."""
    import hashlib
    return f"c_{hashlib.md5(name.encode('utf-8')).hexdigest()[:10]}{ext}"


def set_picture(project_dir: str | Path, name: str, filename: str, body: bytes) -> str:
    """자유 글자 설비(침지조 등)의 그림을 images/ 에 저장하고 collection.json 의 pictures 에 상대 경로를 적는다."""
    import io

    from PIL import Image

    from master_edit import IMAGE_DIR, IMAGE_EXT, backup_master

    name = _text(name)
    if not name or len(name) > TEXT_MAX:
        raise CollectionError("이미지를 붙일 설비 명칭이 없습니다.")
    ext = Path(filename).suffix.lower()
    if ext not in IMAGE_EXT:
        raise CollectionError("이미지는 PNG, JPG 파일만 업로드할 수 있습니다.")
    try:
        with Image.open(io.BytesIO(body)) as im:
            im.verify()
    except Exception:
        raise CollectionError("이미지 파일을 읽지 못했습니다.") from None
    pdir = Path(project_dir)
    col = load_collection(pdir)
    folder = pdir / IMAGE_DIR
    folder.mkdir(exist_ok=True)
    path = folder / picture_file_name(name, ext)
    backup_master(pdir, "그림 올리기")
    path.write_bytes(body)
    col.setdefault("pictures", {})[name] = f"{IMAGE_DIR}/{path.name}"
    save_collection(pdir, col)
    return col["pictures"][name]


def remove_picture(project_dir: str | Path, name: str) -> bool:
    """자유 글자 설비의 이미지를 뺀다(collection.json 의 pictures 에서 지운다, 2026-11-30 사용자 요청). 파일은 지우지 않는다.
    뺀 것이 있으면 True(바꾸기 전 사본을 남긴다)."""
    from master_edit import backup_master
    pdir = Path(project_dir)
    col = load_collection(pdir)
    if _text(name) not in (col.get("pictures") or {}):
        return False
    backup_master(pdir, "이미지 삭제")
    col["pictures"].pop(_text(name))
    save_collection(pdir, col)
    return True


def free_names(prj: Project, col: dict) -> list[str]:
    """수집 구성에 나오는 자유 글자 설비(마스터에 없는 대상·사무실 기기) 명칭. 그림을 붙일 수 있다."""
    refs = [office_base(r) for r in col["office"]] + list(col.get("upper") or [])
    for g in col["groups"]:
        if not manual_box(g):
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


def manual_box(g: dict) -> bool:
    """사람 입력 그룹의 상자(manual:<그룹>)를 그리는 그룹인가: 사람이 입력하고 집계 장치 칸에 기기(태블릿 등)를 고른 그룹.
    집계 장치가 없는 사람 입력 그룹은 빈 그룹과 같이 틀만 그린다(2026-12-04 사용자 요청: 집계 장치를 고르라고 하지 않는다. 태블릿 등은
    연결 기기를 틀 안에 끌어 놓는다). 그림·붙일 곳·열 순서는 이 값으로, 1.4 표 대조(자동 수집 그룹인가)는 manual 로 가른다."""
    return bool(g.get("manual")) and bool(g.get("collector"))


def upper_on(g: dict) -> bool:
    """이 그룹에 상위 시스템(집계) 선을 잇는가(2026-12-03 사용자 결정): 정한 값(upper_line), 없으면 집계 장치가 있을 때."""
    return bool(g.get("upper_line", bool(g.get("collector"))))


def group_label(prj: Project, g: dict) -> str:
    """화면과 점검 결과에 쓰는 그룹 이름: '침지 · 콩 자동 투입기 ← 데이터 수집장치(신규)'."""
    targets = ", ".join(display_name(prj, t) for t in g["targets"]) or "대상 없음"
    head = f"{g['process']} · " if g["process"] else ""
    if not g["collector"]:                            # 빈 그룹(2026-12-03)
        return f"{head}{targets} (집계 장치 없음)"
    return f"{head}{targets} ← {display_name(prj, g['collector'])}({'신규' if g['kind'] == 'new' else '기존'})"


# ---------- 기준정보에서 지운 설비(2026-11-30 결함: 설비를 지워도 2.1 에 식별자 'control_monitor' 가 그대로 그려졌다) ----------
def remove_refs(col: dict, eq_id: str) -> tuple[dict, dict]:
    """수집 구성에서 설비 하나(eq_id)를 가리키는 곳을 뺀 새 구성과, 되살릴 때 쓸 기록.
    연결 기기·붙일 곳, 상위 시스템, 대상 설비(수량 포함), 입력 장치, 붙인 대상(under), 표준연계 설비에서 빼고, 그 설비가 집계 장치인
    그룹은 통째로 뺀다(집계 장치는 기준정보 H/W 설비여야 저장할 수 있다). 그 그룹에 붙인 사람 입력 그룹·연결 기기는 뗀다."""
    import copy
    col = copy.deepcopy(col)
    rec: dict = {}
    oat = col.get("office_at") or {}
    # 같은 기기를 여러 번 놓았으면 모두 뺀다(2026-12-04). 놓은 것마다 붙일 곳과 그 밖의 값(선 붙는 쪽·대수·외곽선·메모)을 함께 적어 둔다
    mine = [r for r in col.get("office") or [] if office_base(r) == eq_id]
    rec["office"] = []
    for i, r in enumerate(col.get("office") or []):
        if r not in mine:
            continue
        more = {k: col[k].pop(r) for k in OFFICE_MAPS if k != "office_at" and r in (col.get(k) or {})}
        notes = [x for x in col.get("office_notes") or [] if x.get("office") == r]
        if notes:
            more["office_notes"] = notes
        rec["office"].append([i, r, oat.pop(r, None)] + ([more] if more else []))
    for k in OFFICE_MAPS:
        if k != "office_at" and k in col and not col[k]:
            col.pop(k)
    if mine and col.get("office_notes"):
        col["office_notes"] = [x for x in col["office_notes"] if x.get("office") not in mine]
        if not col["office_notes"]:
            col.pop("office_notes")
    col["office"] = [r for r in col.get("office") or [] if r not in mine]
    rec["upper"] = [[i, r] for i, r in enumerate(col.get("upper") or []) if r == eq_id]
    col["upper"] = [r for r in col.get("upper") or [] if r != eq_id]
    rec["groups"] = [[i, g] for i, g in enumerate(col["groups"]) if g.get("collector") == eq_id]
    gone = {g["id"] for _, g in rec["groups"]}
    col["groups"] = [g for g in col["groups"] if g.get("collector") != eq_id]
    rec["targets"], rec["inputs"] = [], []
    for g in col["groups"]:
        for j, t in enumerate(g.get("targets") or []):
            if t == eq_id:
                rec["targets"].append([g["id"], j, (g.get("counts") or {}).pop(f"t:{t}", None)])
        g["targets"] = [t for t in g.get("targets") or [] if t != eq_id]
        rec["inputs"] += [[g["id"], j, x] for j, x in enumerate(g.get("inputs") or []) if x.get("ref") == eq_id]
        g["inputs"] = [x for x in g.get("inputs") or [] if x.get("ref") != eq_id]
        for x in g["inputs"]:
            if x.get("under") == eq_id:
                x.pop("under")
        if g.get("under") == eq_id or g.get("host") in gone:
            g.pop("under", None)
        if g.get("host") in gone:
            g.pop("host")
    for r, at in list(oat.items()):                  # 뺀 그룹·설비에 붙인 연결 기기는 뗀다
        if at.get("host") in gone:
            at.pop("host", None)
            at.pop("under", None)
        if at.get("under") == eq_id:
            at.pop("under")
        if not at.get("host") and not at.get("space"):
            oat.pop(r)
    std = col.get("std")
    if std:
        rec["std"] = [[j, t] for j, t in enumerate(std.get("targets") or []) if t == eq_id]
        std["targets"] = [t for t in std.get("targets") or [] if t != eq_id]
    rec["zones"] = []                                # 구역의 기기 요소(2026-11-30)
    for z in col.get("zones") or []:
        rec["zones"] += [[z["id"], k, it] for k, it in enumerate(z.get("items") or []) if it.get("t") == "eq" and it.get("ref") == eq_id]
        z["items"] = [it for it in z.get("items") or [] if not (it.get("t") == "eq" and it.get("ref") == eq_id)]
    return col, {k: v for k, v in rec.items() if v}


def restore_refs(col: dict, rec: dict, new_id: str) -> dict:
    """remove_refs 의 기록으로 되살린 설비(new_id, 식별자가 바뀌었을 수 있다)를 수집 구성에 다시 넣는다. 이미 있으면 넣지 않는다."""
    import copy
    col = copy.deepcopy(col)
    for i, old, at, *more in rec.get("office", []):     # 놓은 것마다(2026-12-04): 열쇠의 번호("~2")는 그대로, 기기만 되살린 식별자로
        m = OFFICE_INST_RE.fullmatch(old or "")
        key = new_id + (f"~{m.group(2)}" if m else "")
        if key in col["office"]:
            continue
        col["office"].insert(min(i, len(col["office"])), key)
        if at:
            col.setdefault("office_at", {})[key] = at
        for k, v in (more[0] if more else {}).items():
            if k == "office_notes":
                col.setdefault(k, []).extend({**x, "office": key} for x in v)
            elif k in OFFICE_MAPS:
                col.setdefault(k, {})[key] = v
    for i, _ in rec.get("upper", []):
        if new_id not in col["upper"]:
            col["upper"].insert(min(i, len(col["upper"])), new_id)
    ids = {g["id"] for g in col["groups"]}
    for i, g in rec.get("groups", []):
        if g["id"] not in ids:
            col["groups"].insert(min(i, len(col["groups"])), {**g, "collector": new_id})
    by_id = {g["id"]: g for g in col["groups"]}
    for gid, j, n in rec.get("targets", []):
        g = by_id.get(gid)
        if g is not None and new_id not in g["targets"]:
            g["targets"].insert(min(j, len(g["targets"])), new_id)
            if n:
                g.setdefault("counts", {})[f"t:{new_id}"] = n
    for gid, j, x in rec.get("inputs", []):
        g = by_id.get(gid)
        if g is not None:
            g.setdefault("inputs", []).insert(min(j, len(g["inputs"])), {**x, "ref": new_id})
    if rec.get("std") and col.get("std") is not None:
        for j, _ in rec["std"]:
            if new_id not in col["std"]["targets"]:
                col["std"]["targets"].insert(min(j, len(col["std"]["targets"])), new_id)
    for zid, k, it in rec.get("zones", []):           # 구역의 기기 요소
        z = next((x for x in col.get("zones") or [] if x["id"] == zid), None)
        if z is not None and not any(i.get("t") == "eq" and i.get("ref") == new_id for i in z["items"]):
            z["items"].insert(min(k, len(z["items"])), {**it, "ref": new_id})
    return col


def removed_names(pdir) -> dict[str, str]:
    """overrides.json 의 삭제 기록에서 {지운 설비 식별자: 명칭}."""
    p = Path(pdir) / "overrides.json" if pdir else None
    if p is None or not p.exists():
        return {}
    ov = json.loads(p.read_text(encoding="utf-8"))
    return {d["equipment"]["id"]: d["equipment"].get("name") or d["equipment"]["id"] for d in ov.get("removed_detail", [])}


def mentioned_ids(prj: Project, col: dict) -> set[str]:
    """수집 구성 어딘가(집계 장치, 대상 설비, 사무실 기기)에 나오는 마스터 설비 식별자."""
    refs = [office_base(r) for r in col["office"]]
    for g in col["groups"]:
        refs += [g["collector"]] + g["targets"] + [x["ref"] for x in g.get("inputs", [])]
    return {e.id for e in (resolve(prj, r) for r in refs) if e is not None}


# ---------- 구성 점검 ----------
def _gateway_text(e: Equipment) -> str:
    return norm(e.model + e.spec).upper()


def _standard_groups(prj: Project, col: dict) -> list[dict]:
    """표준연계 대상 수집 그룹: 사용자가 고친 표준연계(std)가 있으면 그 설비를 대상으로 둔 그룹, 없으면 standard 가 OPC-UA 인 그룹."""
    opc = [g for g in col["groups"] if g["standard"] == "OPC-UA"]
    std = col.get("std")
    if std is None:
        return opc
    want = {e.id for e in (resolve(prj, t) for t in std.get("targets") or []) if e is not None}
    hit = [g for g in col["groups"] if not g.get("manual")
           and want & {e.id for e in (resolve(prj, t) for t in g["targets"]) if e is not None}]
    return hit or opc


def gateway_findings(prj: Project, col: dict) -> list[str]:
    """게이트웨이 규칙(기획팀 작성법): OPC-UA 표준연계(가점)를 하면 cMT-G02X, 하지 않으면 cMT-SVR-200.
    표준연계를 하는지는 2.8 그림과 같이 판단한다(standard_diagram.has_standard: 사용자가 고친 std, 없으면 OPC-UA 그룹).
    2026-12-02 알림 점검: std 로 표준연계를 정한 고객사(samples/pulip)에 'OPC-UA 표준연계 그룹이 없는데 …'가 잘못 떴다."""
    from standard_diagram import has_standard
    out = []
    if has_standard(col):
        for cid in dict.fromkeys(g["collector"] for g in _standard_groups(prj, col)):
            e = resolve(prj, cid)
            if e is not None and norm(GATEWAY_OPC).upper() not in _gateway_text(e):
                out.append(f"OPC-UA 표준연계를 하는데 집계 장치 '{e.name}' 규격의 게이트웨이가 {GATEWAY_OPC}가 아닙니다")
    else:
        for cid in dict.fromkeys(g["collector"] for g in col["groups"]):
            e = resolve(prj, cid)
            if e is not None and norm(GATEWAY_OPC).upper() in _gateway_text(e):
                out.append(f"'{e.name}' 규격의 게이트웨이가 {GATEWAY_OPC}(OPC-UA 표준연계용)인데 표준연계가 없습니다")
    return out


_KIND_LABEL = {"new": "신규", "existing": "기존"}
_KIND_AS = {"new": "신규로", "existing": "기존으로"}


def collector_count_findings(prj: Project, col: dict) -> list[str]:
    """집계 장치 대수: 그룹 하나가 장치 1대다. (장치, 신규·기존)별 그룹 수가 설비 표의 신규·기존 수량과 맞아야 한다.
    넘친 쪽은 구분(신규·기존)을 앞세워 알리고, 다른 구분에 남는 장치가 있으면 구분을 바꾸라고 함께 알린다(그 남는 장치는 따로 알리지 않는다).
    2026-11-30 사용자 지적: 신규 2대·기존 1대인데 세 그룹을 모두 신규로 정하자 '수집 그룹 3개 / 마스터 2대'로만 알려,
    장치 3대를 쓴 것이 잘못인 것처럼 읽혔다. 실제 잘못은 신규로 정한 그룹이 신규 수량보다 많은 것이다.
    문구는 사실만 적고 고칠 방법은 붙이지 않는다(2026-12-04 사용자 지시: 알림이 길다. 항목을 누르면 고칠 곳으로 간다). 다른 구분에 남는 장치는 대수만 붙인다."""
    out = []
    groups = col["groups"]
    for cid in dict.fromkeys(g["collector"] for g in groups):
        e = resolve(prj, cid)
        if e is None:
            continue
        have = {"new": e.new_total, "existing": e.existing_total}
        used = {k: sum((g.get("counts") or {}).get(f"c:{cid}", 1) for g in groups if g["collector"] == cid and g["kind"] == k) for k in have}
        told = set()
        # 상자에 2대 이상을 적은 그룹이 있으면 그룹 수가 아니라 대수로 알린다(2026-12-03, counts 의 c)
        multi = any((g.get("counts") or {}).get(f"c:{cid}", 1) > 1 for g in groups if g["collector"] == cid)
        for kind, other in (("new", "existing"), ("existing", "new")):
            over, spare = used[kind] - have[kind], have[other] - used[other]
            if over <= 0:
                continue
            label = _KIND_LABEL[kind]
            msg = (f"{e.name}({label}): 설비 표에는 " + (f"{have[kind]}대뿐인데" if have[kind] else "없는데")
                   + (f" 수집 그룹에 {used[kind]}대를 {_KIND_AS[kind]} 정했습니다" if multi else f" 수집 그룹 {used[kind]}개를 {_KIND_AS[kind]} 정했습니다"))
            if not multi and spare > 0:
                msg += f"({_KIND_LABEL[other]} {spare}대가 남음)"
                told.add(other)
            out.append(msg)
        # 남는 장치: 그룹마다 상자에 적은 대수(counts 의 c, 기본 1대)로 센다. 2026-12-03 사용자 결정 전에는 상자 하나로만 나오면 그 상자에
        # 기준정보 전체 수량을 붙이고 알리지 않았으나(2026-12-02), 그룹을 더하면 숫자가 사라져 상자마다 적은 대수만 붙이게 했다(hw_diagram.qty_mark)
        for kind in have:
            if have[kind] > used[kind] and kind not in told:
                label = _KIND_LABEL[kind]
                out.append(f"{e.name}({label}) {have[kind] - used[kind]}대가 어느 수집 그룹에도 들어 있지 않습니다")
    return out


def check_collection(prj: Project, col: dict) -> list[str]:
    """수집 구성과 마스터의 어긋남. 그룹이 없으면 지운 설비가 남은 것만 알린다.
    문구는 사실만 적고 고칠 방법은 붙이지 않는다(2026-12-04 사용자 지시: 알림이 길다. 항목을 누르면 고칠 곳으로 간다)."""
    groups = col["groups"]
    if not groups:
        return removed_ref_findings(prj, col)
    out = []
    gone = removed_names(getattr(prj, "base_dir", None))
    # 그룹은 화면의 번호("그룹 N", 수집 그룹 목록 순서)로 가리킨다(2026-12-02 알림 점검: 내부 식별자 g2 는 화면에 없다)
    for n, g in enumerate(groups, start=1):
        if g["collector"] and resolve(prj, g["collector"]) is None and g["collector"] not in gone:   # 삭제한 설비는 removed_ref_findings 가 이름으로 알린다
            out.append(f"그룹 {n}: 집계 장치 '{g['collector']}'이(가) 기준정보에 없습니다")
        if g["process"] and g["process"] not in prj.processes:
            out.append(f"그룹 {n}: 공정 '{g['process']}'이(가) 고객사 공정 목록에 없습니다")
    out += collector_count_findings(prj, col)
    # 2.2 의 신규 도입 장비는 2.1 HW 구성도에 나와야 한다(작성법: 2.2 와 2.1 일치). 상위 시스템과 구역의 기기로 그린 설비도 그림에 나온다
    # (2026-12-02 알림 점검: 그 설비도 '나오지 않습니다'로 잘못 알렸다)
    used = mentioned_ids(prj, col) | _drawn_extra_ids(prj, col)
    for e in prj.hw_items:
        if e.new_total and e.id not in used:
            out.append(f"신규 설비 '{e.name}'이(가) HW 구성도에 없습니다")
    out += gateway_findings(prj, col)
    out += removed_ref_findings(prj, col)
    return out


def _drawn_extra_ids(prj: Project, col: dict) -> set[str]:
    """mentioned_ids 밖에서 사업계획서의 HW 구성도(columns 그림)에 그리는 기준정보 설비: 상위 시스템, 그 그림의 구역의 기기 요소.
    구역은 만든 그림(fig)에만 그린다(hw_diagram.layout_hw). 다른 그림의 구역에만 넣은 설비는 문서의 2.1 에 없다(2026-12-02 점검)."""
    fig = "process" if col.get("columns") == "process" else "group"
    refs = list(col.get("upper") or []) + [it["ref"] for z in col.get("zones") or [] if z.get("fig", fig) == fig
                                           for it in z["items"] if it.get("t") == "eq"]
    return {e.id for e in (resolve(prj, r) for r in refs) if e is not None}


def removed_ref_findings(prj: Project, col: dict) -> list[str]:
    """기준정보에서 지운 설비가 수집 구성에 남아 있으면 알린다(2026-11-30 결함: 2.1 에 식별자가 그대로 그려졌다).
    이 고침 전에 지운 설비는 수집 구성이 정리되지 않았다. 지운 기록(overrides.json)의 식별자와 같은 참조를 찾는다."""
    gone = removed_names(getattr(prj, "base_dir", None))
    if not gone:
        return []
    places = []
    places += [(office_base(r), "연결 기기") for r in col.get("office") or []] + [(r, "상위 시스템") for r in col.get("upper") or []]
    for g in col["groups"]:
        places += [(g["collector"], "집계 장치")] + [(t, "대상 설비") for t in g["targets"]] + [(x["ref"], "입력 장치") for x in g.get("inputs", [])]
    places += [(t, "표준연계 설비") for t in ((col.get("std") or {}).get("targets") or [])]
    out = []
    for ref, where in places:
        if ref in gone and resolve(prj, ref) is None:
            out.append(f"삭제한 설비 '{gone[ref]}'이(가) 수집 구성({where})에 남아 있습니다")
    return list(dict.fromkeys(out))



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
        # 절은 있는데 그 절에 표가 없으면 대조할 것이 없다(2027 정부일반형 2.5 데이터 집계 포인트: 그림만 있고 수집 표가 없는 양식).
        # 전에는 이런 양식마다 "표를 찾지 못했습니다"를 알렸다. 제목 자체가 없으면(양식 설정이 맞지 않음) 지금처럼 알린다
        if doc.find_paragraph(key)[1] is not None:
            return []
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
        if not g["collector"]:                          # 빈 그룹은 2.7.1 표에 나오지 않는다(2026-12-03)
            continue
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
    # 공정을 정하지 않은 자동 수집 그룹이 있으면 그 그룹이 어느 공정인지 몰라 '자동인데 없다'고 할 수 없다(2026-12-02 알림 점검:
    # 그룹별 그림이라 공정을 비워 둔 samples/pulip 에 '침지: 자동인데 자동 수집 그룹이 없습니다'가 떴다)
    unknown = any(not g["process"] and not g["manual"] for g in col["groups"])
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
        elif value == "자동" and not auto and not unknown:
            out.append(f"[1.4] {name}: 데이터 수집이 '자동'인데 이 공정({', '.join(matched)})에 자동 수집 그룹이 없습니다")
    return out


def _standard_findings(doc: HwpxDoc, prj: Project, col: dict, key: str) -> list[str]:
    """2.8 표준연계: 표준연계를 할 때만 절을 두고(작성법), 본문에 대상 설비가 나와야 한다.
    표준연계를 하는지와 대상 설비는 2.8 그림과 같이 정한다(standard_diagram.has_standard: '표준연계 수정'의 std, 없으면 OPC-UA 그룹).
    2026-12-02 알림 점검: std 로 정한 고객사에 'OPC-UA 표준연계 그룹이 없는데 … 절이 있습니다(… 삭제합니다)'가 잘못 떴다."""
    from standard_diagram import has_standard
    on = has_standard(col)
    opc = [g for g in col["groups"] if g["standard"] == "OPC-UA"]
    _, head = doc.find_paragraph(key)
    if head is None:
        return [f"[2.8] OPC-UA 표준연계를 하는데 '{key}' 절이 없습니다"] if on else []
    if not on:
        return [f"[2.8] OPC-UA 표준연계를 하지 않는데 '{para_text(head).strip()}' 절이 있습니다. 가점을 신청하지 않으면 절을 삭제하고, "
                "신청하면 '표준연계'에서 대상 설비를 정하십시오"]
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
    std = col.get("std")
    targets = list(std.get("targets") or []) if std is not None else [t for g in opc for t in g["targets"]]
    missing = [n for n in dict.fromkeys(display_name(prj, t) for t in targets) if norm(n) not in text]
    if missing:         # 한 줄로 모은다(2026-12-02 알림 점검: 설비마다 한 줄이라 같은 설비가 두 번 나오기도 했다)
        out.append("[2.8] 표준연계 본문에 대상 설비가 나오지 않습니다: " + ", ".join(missing))
    return out


def check_collection_doc(doc: HwpxDoc, prj: Project, col: dict) -> list[str]:
    """수집 구성과 문서(2.7.3 표, 1.4 표, 2.8 표준연계)의 어긋남. 문서는 바꾸지 않는다. 그룹이 없으면 빈 목록."""
    if not col["groups"]:
        return []
    h = headings(col, doc)
    return (_plan_table_findings(doc, prj, col, h["plan_table"]) + _goal_table_findings(doc, prj, col, h["goal_table"])
            + _standard_findings(doc, prj, col, h["standard"]) + _renamed_findings(doc, prj, col))


# ---------- 표기 통일 ----------
def diagram_names(prj: Project, col: dict) -> set[str]:
    """2.1 HW 구성도에 그리는 이름(띄어쓰기 무시): 상위 시스템, 사무실 기기, 집계 장치, 대상 설비, 입력 장치."""
    refs = list(col.get("upper") or []) + [office_base(r) for r in col["office"]]
    for g in col["groups"]:
        refs += [g["collector"]] + g["targets"] + [x["ref"] for x in g.get("inputs", [])]
    return {norm(display_name(prj, r)) for r in refs if r}


def _renamed_pairs(prj: Project, col: dict) -> list[tuple[str, str]]:
    """쓸 표기 통일 기록 [(이전 표기, 통일한 표기)]. 이전 표기가 지금 기준정보 설비의 이름이면 낡은 기록이라 뺀다.
    2026-12-02 알림 점검: samples/pulip 에 '침지기 -> 침지조' 기록이 남은 채 '침지기'를 새 설비로 넣자, 기준정보 이름인 '침지기'를
    2.2·4.3 표에서 '침지조'로 통일하라고 잘못 알렸다(CLAUDE.md: 표의 명칭은 기준정보 표기로 통일한다)."""
    return [(old, new) for old, new in (col.get("renamed") or {}).items() if resolve(prj, old) is None]


def renamed_notes(prj: Project, col: dict) -> list[str]:
    """2.1 HW 구성도를 다시 그렸을 때 변경 내역에 남길 표기 통일 알림. 통일한 표기가 그림에 없으면 그 기록은 쓰지 않은 것이다
    (화면에서 고칠 수 없는 기록이라 '확인 필요'로 올리지 않는다, 2026-12-02 알림 점검)."""
    names = diagram_names(prj, col)
    out = []
    for old, new in _renamed_pairs(prj, col):
        if norm(new) in names:
            out.append(f"[표기 통일] 2.1 HW 구성도: 이전 표기 '{old}'을(를) '{new}'(으)로 그렸습니다")
        else:
            out.append(f"[표기 통일] '{old}' → '{new}' 기록은 HW 구성도에 '{new}'이(가) 없어 쓰지 않았습니다")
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


def _renamed_findings(doc: HwpxDoc, prj: Project, col: dict) -> list[str]:
    """본문·표에 이전 표기가 남아 있는 곳(다른 담당 영역일 수 있으므로 고치지 않고 알린다). 그림 속 글자는 읽지 못한다.
    이전 표기가 지금 기준정보 설비 이름인 낡은 기록은 쓰지 않는다(_renamed_pairs)."""
    from checker import _heading_of

    pairs = _renamed_pairs(prj, col)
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
    - 표의 "위치" 열(양식 설정 plan_columns.location)은 읽지 않는다(2026-12-04 사용자 요청: 수집 그룹의 설치 위치를 없앴다).
    """
    pc = form_of(doc)["plan_columns"]
    key = headings(col, doc)["plan_table"]
    t = doc.table_after(key)
    if t is None:
        return [], [f"'{key}' 다음의 표를 찾지 못해 가져오지 못했습니다"]
    grid = _filled_grid(t)
    names = {k: norm(pc.get(k, "")) for k in ("equipment", "device", "process", "data", "data_type", "cycle")}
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
                             "link": "무선" if manual else "유선", "process": proc, "targets": [target] if target else [],
                             "plc": False, "port": "", "port_down": "", "inputs": [], "standard": "", "manual": manual,
                             "data": [], "data_type": cell(row, "data_type"), "cycle": cell(row, "cycle")}
        g["data"] += [x for x in data if x not in g["data"]]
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


# ---------- 작업판 "구성" 모드에서 고치기(2026-11-25, docs/diagram_editor_design.md 8.2) ----------
EDIT_OPS = ("add_upper", "move_upper", "remove_upper", "add_group", "remove_group", "move_group", "set_collector",
            "add_target", "remove_target", "move_target", "set_plc", "set_port", "set_data", "add_input", "remove_group_input",
            "add_office", "remove_office", "move_office", "set_link", "set_count", "set_space_process",
            "attach_input", "set_input_under", "set_host", "set_place",
            "set_office_at", "set_office_place", "set_process", "add_upper_note", "set_upper_note", "remove_upper_note",
            "set_office_side", "set_office_count", "set_office_style", "set_note_shape", "merge_groups", "unmerge_line", "add_zone", "remove_zone", "set_zone_host", "add_zone_item",
            "set_zone_item", "remove_zone_item", "move_zone_item", "add_office_note", "set_office_note", "remove_office_note",
            "add_inner_link", "set_inner_link", "remove_inner_link", "dup_inner_link", "set_upper_line", "set_legend",
            "add_note", "set_note", "remove_note", "add_obj_group", "remove_obj_group", "copy_objs")


def _new_group_id(col: dict) -> str:
    ids = {g["id"] for g in col["groups"]}
    n = len(ids) + 1
    while f"g{n}" in ids:
        n += 1
    return f"g{n}"


def _kind_for(prj: Project, col: dict, ref: str, want: str = "") -> str:
    """새 수집 그룹의 신규·기존: 정해 주면 그 값, 아니면 아직 그룹에 들지 않은 신규 대수가 있으면 신규, 그다음 기존."""
    if want in KINDS:
        return want
    e = resolve(prj, ref)
    if e is None:
        return "new"
    used = sum(1 for g in col["groups"] if resolve(prj, g["collector"]) is e and g["kind"] == "new")
    return "new" if e.new_total > used or not e.existing_total else "existing"


def _move(items: list, i: int, to: int) -> None:
    """items[i] 를 to 자리(옮기기 전 기준, 0..len)에 끼운다."""
    x = items.pop(i)
    items.insert(to - 1 if to > i else to, x)


def space_list(col: dict, prj: Project) -> list[str]:
    """공정별 그림의 공간: 수집 그룹이 쓰는 공정(고객사 공정 목록 순서). '공정 없음' 공간은 없다.
    2026-12-01 사용자 결정: 그룹을 추가할 때 공정을 고르므로 공간을 따로 고르지 않는다(이전 2026-11-30 시연 회의 조치의 process_spaces 는 쓰지 않는다)."""
    procs = list(prj.processes)
    used = {g.get("process") for g in col.get("groups") or []}
    return [p for p in procs if p in used]


def hidden_in_process_figure(col: dict, prj: Project) -> list[dict]:
    """공정별 그림에 나오지 않는 수집 그룹(공정을 정하지 않았거나 그 공정이 공간에 없다)."""
    spaces = set(space_list(col, prj))
    return [g for g in col.get("groups") or [] if g.get("process") not in spaces]


def _column_order(col: dict) -> list[str]:
    """수집 그룹별 열의 순서(hw_diagram.layout_hw 와 같다): 라인 묶음의 그룹 순서, 그다음 나머지."""
    auto = [g["id"] for g in col["groups"] if not manual_box(g)]
    order: list[str] = []
    for ln in col.get("lines") or []:
        order += [gid for gid in ln["groups"] if gid in auto and gid not in order]
    return order + [gid for gid in auto if gid not in order]


def apply_edit(col: dict, prj: Project, op: dict) -> dict:
    """구성 하나를 고친 새 구성(저장 전, 형식 확인은 check_input). 틀린 요청이면 CollectionError.

    op: {"op": 이름, ...}. 상위 시스템·사무실 기기는 순번(index), 수집 그룹은 식별자(id), 대상 설비는 그룹 안 순번으로 가리킨다."""
    import copy
    col = copy.deepcopy(normalize(col))
    name = op.get("op")
    if name not in EDIT_OPS:
        raise CollectionError(f"알 수 없는 작업입니다({name})")

    def idx(key: str, items: list, extra: int = 0) -> int:
        try:
            i = int(op.get(key))
        except (TypeError, ValueError):
            raise CollectionError("순번이 올바르지 않습니다") from None
        if not 0 <= i < len(items) + extra:
            raise CollectionError("순번이 범위를 벗어났습니다")
        return i

    def group(key: str = "id") -> dict:
        g = next((x for x in col["groups"] if x["id"] == op.get(key)), None)
        if g is None:
            raise CollectionError("수집 그룹을 찾지 못했습니다")
        return g

    def line_look(row: dict, thick: bool) -> None:
        """op 의 선 모양 값(line·w·color)을 row 에 넣는다. 빈 값이면 기본으로 되돌리고, 틀린 값이면 CollectionError(2026-12-07)."""
        for key, ok in (("line", lambda v: v in ("solid", "dashed")), ("w", lambda v: v in ("thin", "thick")),
                        ("color", lambda v: v == LINE_COLOR_TRUNK or re.fullmatch(r"#[0-9a-f]{6}", v))):
            if key not in op:
                continue
            v = _text(op.get(key)).lower()
            if v and not ok(v):
                raise CollectionError("선 모양 값이 올바르지 않습니다")
            row.pop(key, None)
            if v:
                row[key] = v
        keep = _line_look(row, thick)
        for key in ("line", "w", "color"):
            row.pop(key, None)
        row.update(keep)

    def text(key: str) -> str:
        v = _text(op.get(key))
        if not v:
            raise CollectionError("이름을 적으십시오")
        return v

    if name == "add_upper":
        v = text("name")
        if any(norm(u) == norm(v) for u in col["upper"]):
            raise CollectionError("같은 상위 시스템이 이미 있습니다")
        col["upper"].insert(idx("index", col["upper"], 1) if op.get("index") is not None else 0, v)
    elif name == "move_upper":
        _move(col["upper"], idx("index", col["upper"]), idx("to", col["upper"], 1))
    elif name == "remove_upper":
        if len(col["upper"]) <= 1:
            raise CollectionError("상위 시스템은 하나 이상 있어야 합니다")
        col["upper"].pop(idx("index", col["upper"]))
    elif name in ("add_group", "add_input"):
        ref = text("ref")
        e = resolve(prj, ref)
        if e is None or e.id not in {x.id for x in prj.hw_items}:
            raise CollectionError("기준정보의 H/W 설비만 " + ("집계 장치" if name == "add_group" else "입력 장치") + "로 둘 수 있습니다")
        process = _text(op.get("process"))
        g = {"id": _new_group_id(col), "collector": e.id, "kind": _kind_for(prj, col, e.id, _text(op.get("kind"))), "link": "유선",
             "process": process, "targets": [], "plc": False, "port": "", "port_down": "", "inputs": [],
             "standard": "", "manual": name == "add_input", "data": [], "data_type": "", "cycle": ""}
        col["groups"].append(g)
    elif name == "remove_group":
        g = group()
        col["groups"].remove(g)
        for m in col["groups"]:                      # 거기 붙인 사람 입력 그룹은 뗀다(2026-11-30)
            if m.get("host") == g["id"]:
                m.pop("host", None)
                m.pop("under", None)
        for ln in col.get("lines") or []:
            ln["groups"] = [x for x in ln["groups"] if x != g["id"]]
        col["lines"] = [ln for ln in col.get("lines") or [] if ln["groups"]]
    elif name == "move_group":                       # 수집 그룹별 열의 순서. 라인 묶음이 있으면 같은 라인 안에서만 바꾼다
        g, order = group(), _column_order(col)       # to: 끼울 자리(0..열 수), 또는 before / after: 그 열의 앞·뒤
        if op.get("before") in order or op.get("after") in order:
            to = order.index(op.get("before")) if op.get("before") in order else order.index(op["after"]) + 1
        else:
            to = idx("to", order, 1)
        if g["id"] not in order:
            raise CollectionError("열이 아닌 수집 그룹입니다")
        line_of = {gid: ln for ln in col.get("lines") or [] for gid in ln["groups"]}
        ref_id = order[to] if to < len(order) else order[-1]
        ln = line_of.get(g["id"])
        if ln is not line_of.get(ref_id):
            raise CollectionError("라인 묶음이 다른 열과는 순서를 바꿀 수 없습니다. 라인 묶음은 묶음 틀의 '묶음 풀기'로 먼저 푸십시오")
        seq = ln["groups"] if ln is not None else col["groups"]
        key = (lambda x: x) if ln is not None else (lambda x: x["id"])
        ids = [key(x) for x in seq]
        i = ids.index(g["id"])
        j = ids.index(ref_id) + (1 if to >= len(order) else 0)
        _move(seq, i, j)
    elif name == "set_collector":
        g, ref = group(), text("ref")
        e = resolve(prj, ref)
        if e is None or e.id not in {x.id for x in prj.hw_items}:
            raise CollectionError("기준정보의 H/W 설비만 집계 장치로 둘 수 있습니다")
        g["collector"] = e.id
    elif name == "add_target":
        g, ref = group(), text("ref")
        e = resolve(prj, ref)
        ref = e.id if e is not None else ref
        if ref == g["collector"] or any(resolve(prj, t) is not None and resolve(prj, t) is e or t == ref for t in g["targets"]):
            raise CollectionError("이미 이 열에 있는 설비입니다")
        g["targets"].append(ref)
    elif name == "remove_target":
        g = group()
        ref = g["targets"].pop(idx("index", g["targets"]))
        g["counts"].pop(f"t:{ref}", None)
        for x in g["inputs"]:                        # 그 설비에 붙인 입력 장치는 열 아래로(지우지 않는다)
            if x.get("under") == ref:
                x.pop("under", None)
        for m in col["groups"]:                      # 그 설비 아래에 붙인 사람 입력 그룹도 그 그룹에만 붙인다
            if m.get("host") == g["id"] and m.get("under") == ref:
                m.pop("under", None)
    elif name == "move_target":
        g, to = group(), group("to")
        i = idx("index", g["targets"])
        if to is g:
            return col
        ref = g["targets"][i]
        if ref in to["targets"] or ref == to["collector"]:
            raise CollectionError("이미 그 열에 있는 설비입니다")
        g["targets"].pop(i)
        to["targets"].append(ref)
        n = g["counts"].pop(f"t:{ref}", None)            # 수량도 함께 옮긴다
        if n:
            to["counts"][f"t:{ref}"] = n
        moving = [x for x in g["inputs"] if x.get("under") == ref]   # 붙인 입력 장치도 함께 옮긴다(2026-11-30)
        g["inputs"] = [x for x in g["inputs"] if x.get("under") != ref]
        to["inputs"] += moving
    elif name == "set_count":                        # 그룹에 넣은 대상 설비(role t)의 수량(2026-11-26). 1 이면 지운다
        g, role = group(), op.get("role")            # 집계 장치(c)·입력 장치(i)도 상자마다 대수를 적는다(2026-12-03 사용자 결정, COUNT_ROLES)
        if role not in COUNT_ROLES:
            raise CollectionError("수량을 정할 수 없는 상자입니다")
        if role == "c":
            if not g["collector"]:
                raise CollectionError("집계 장치가 없는 그룹입니다")
            ref = g["collector"]
        else:
            refs = g["targets"] if role == "t" else [x["ref"] for x in g["inputs"]]
            ref = refs[idx("index", refs)]
        try:
            n = int(op.get("n"))
        except (TypeError, ValueError):
            raise CollectionError("수량은 1 이상의 정수여야 합니다") from None
        if not 1 <= n <= COUNT_MAX:
            raise CollectionError(f"수량은 1 이상 {COUNT_MAX} 이하여야 합니다")
        if n == 1:
            g["counts"].pop(f"{role}:{ref}", None)
        else:
            g["counts"][f"{role}:{ref}"] = n
    elif name == "set_plc":
        g = group()
        g["plc"] = bool(op.get("on"))
        if g["plc"] and not g["port"]:
            g["port"] = "RS485"
    elif name == "set_port":
        group()["port"] = _text(op.get("text"))
    elif name == "set_data":
        g, v = group(), op.get("lines")
        g["data"] = _lines(v) if v is not None else []
    elif name == "remove_group_input":
        g = group()
        g["inputs"].pop(idx("index", g["inputs"]))
    elif name == "add_office":
        ref = text("ref")
        e = resolve(prj, ref)
        if e is None and OFFICE_INST_RE.fullmatch(ref):
            raise CollectionError("기기 이름 끝에는 '~숫자'를 쓸 수 없습니다(같은 기기를 구분하는 표시입니다)")
        ref = e.id if e is not None else ref
        # 같은 기기를 여러 번 놓을 수 있다(2026-12-04 사용자 요청. 전에는 "이미 연결 기기에 있습니다"로 막았다). 놓은 것마다 열쇠가 따로다.
        # 기준정보 설비를 더 놓을 때는 기준정보 수량 중 남은 대수가 있어야 한다(화면의 '총 n대 중 m대 남음'과 같은 셈)
        if e is not None and any(resolve(prj, office_base(o)) is e for o in col["office"]):
            total = e.new_total + e.existing_total
            if total and office_placed(prj, col, e) >= total:
                raise CollectionError(f"{e.name}: 기준정보 수량 {total}대를 이 그림에 모두 놓았습니다")
        same = next((o for o in col["office"] if e is None and norm(office_base(o)) == norm(ref)), None)   # 띄어쓰기만 다른 자유 글자는 같은 기기
        col["office"].append(office_new_key(col["office"], office_base(same) if same else ref))
        # space: 더하면서 그 공정 틀에 바로 붙인다(2026-12-07 사용자 결정: 공정 틀 도구줄의 "연결 기기 추가". 한 번의 고치기로 더하고 붙인다)
        if _text(op.get("space")):
            col = apply_edit(col, prj, {"op": "set_office_at", "index": len(col["office"]) - 1, "space": _text(op.get("space")), "fig": "process"})
    elif name == "remove_office":
        col["office"].pop(idx("index", col["office"]))
    elif name == "move_office":
        _move(col["office"], idx("index", col["office"]), idx("to", col["office"], 1))
    elif name == "set_space_process":                # 공정별 공간 하나의 공정을 바꾸거나 뺀다(2026-11-26 사용자 요청: 공간마다 공정을 넣을지 정한다)
        procs = list(prj.processes)                  # from·to: 공정 이름, "" 는 공정 없는 공간. 공정 목록에 없는 공정은 없는 것으로 본다
        src, dst = _text(op.get("from")), _text(op.get("to"))
        if dst and dst not in procs:
            raise CollectionError("공정 목록에 없는 공정입니다. '수정' 창의 '공정 목록'에서 먼저 추가하십시오")
        hit = [g for g in col["groups"] if (g["process"] if g["process"] in procs else "") == src]
        if not hit:                                  # 공간은 그룹이 쓰는 공정이다(2026-12-01). 공간의 공정을 바꾸면 그 그룹들의 공정이 바뀐다
            raise CollectionError("그 공간에 수집 그룹이 없습니다")
        for g in hit:
            g["process"] = dst
    elif name == "attach_input":                     # 대상 설비 바로 아래에 기기를 붙인다(1:N, 2026-11-30 시연 회의 조치: 포장기에 태블릿·스캐너·프린터)
        g = group()
        under = g["targets"][idx("index", g["targets"])]
        ref = text("ref")
        e = resolve(prj, ref)
        g["inputs"].append({"ref": e.id if e is not None else ref, "data": [], "under": under})
    elif name == "set_input_under":                  # 입력 장치를 붙일 대상 설비를 바꾸거나(under) 떼어 열 아래로(빈 값)
        g = group()
        x = g["inputs"][idx("index", g["inputs"])]
        under = _text(op.get("under"))
        if under and under not in g["targets"]:
            raise CollectionError("이 그룹의 대상 설비에만 붙일 수 있습니다")
        if under:
            x["under"] = under
        else:
            x.pop("under", None)
    elif name == "set_host":                         # 사람 입력 그룹(태블릿 등)을 붙일 수집 그룹·대상 설비(2026-11-30). 빈 값이면 떼기
        m = group()
        if not manual_box(m):                        # 집계 장치가 없는 사람 입력 그룹은 틀이라 붙일 곳이 없다(2026-12-04)
            raise CollectionError("사람 입력 그룹만 붙일 곳을 정합니다")
        host, under = _text(op.get("host")), _text(op.get("under"))
        hg = next((x for x in col["groups"] if x["id"] == host and not manual_box(x)), None) if host else None
        if host and hg is None:
            raise CollectionError("붙일 수집 그룹을 찾지 못했습니다")
        if under and (hg is None or under not in hg["targets"]):
            raise CollectionError("붙일 그룹의 대상 설비에만 붙일 수 있습니다")
        for k, v in (("host", host), ("under", under)):
            if v:
                m[k] = v
            else:
                m.pop(k, None)
    elif name == "set_place":                        # 틀 안 / 틀 아래(below). index 가 있으면 그 입력 장치, 없으면 사람 입력 그룹 자체
        g = group()
        x = g["inputs"][idx("index", g["inputs"])] if op.get("index") is not None else g
        if _text(op.get("place")) == "below":
            x["place"] = "below"
        else:
            x.pop("place", None)
    elif name == "set_office_at":                    # 연결 기기를 붙일 곳(2026-11-30 사용자 요청): 수집 그룹(과 대상 설비) 또는 공정. 모두 비면 떼기
        ref = col["office"][idx("index", col["office"])]
        host, under, space = _text(op.get("host")), _text(op.get("under")), _text(op.get("space"))
        hg = next((x for x in col["groups"] if x["id"] == host and not manual_box(x)), None) if host else None
        if host and hg is None:
            raise CollectionError("붙일 수집 그룹을 찾지 못했습니다")
        if under and (hg is None or under not in hg["targets"]):
            raise CollectionError("붙일 그룹의 대상 설비에만 붙일 수 있습니다")
        if space and space not in prj.processes:
            raise CollectionError("공정 목록에 없는 공정입니다")
        oat = col.setdefault("office_at", {})
        old = oat.get(ref) or {}
        place, loose = old.get("place"), False
        fig = _text(op.get("fig"))
        if fig in ("group", "process"):
            # 한 그림에서 끌어 놓은 것(fig, 2026-12-07 사용자 점검: 공정별 그림에서 '입고'에 붙인 태블릿을 그룹별 그림의 그룹 틀에 놓으면
            # 공정별 그림의 붙일 곳이 없어졌다): 그 그림의 붙일 곳만 바꾸고 다른 그림의 붙일 곳은 그대로 둔다. 공정별 그림은 space(없으면 host
            # 그룹의 공정), 그룹별 그림은 host 를 쓴다. 다른 그림에서 지금 붙은 곳이 바뀌지 않게 space 를 적어 두거나 loose 로 막는다
            if fig == "process":                     # 공정별 그림: space 만 바꾼다(없으면 그 그림에서 뗀다)
                host, under = _text(old.get("host")), _text(old.get("under"))
            else:                                    # 그룹별 그림: host(와 그 대상 설비)만 바꾼다
                procs = {x["id"]: x["process"] for x in col["groups"]}
                space = _text(old.get("space")) or ("" if old.get("loose") else procs.get(old.get("host"), ""))
            loose = bool(host and not space)
        if host or space:
            oat[ref] = {k: v for k, v in (("host", host), ("under", under), ("space", space), ("place", place), ("loose", loose)) if v}
        else:
            oat.pop(ref, None)
        if not oat:
            col.pop("office_at")
    elif name in ("add_upper_note", "set_upper_note", "remove_upper_note"):   # 상위 시스템 옆 상자·메모(2026-11-30)
        notes = col.setdefault("upper_notes", [])
        if name == "add_upper_note":
            lines = _lines(op.get("lines"))
            if not lines:
                raise CollectionError("적을 글자가 없습니다")
            notes.append({"upper": col["upper"][idx("index", col["upper"])], "lines": _note_lines(lines),
                          "style": "memo" if _text(op.get("style")) == "memo" else "box",
                          "side": "right" if _text(op.get("side")) == "right" else "left"})
        else:
            k = idx("note", notes)
            if name == "remove_upper_note":
                notes.pop(k)
            else:
                if op.get("lines") is not None:
                    if not _lines(op.get("lines")):
                        raise CollectionError("적을 글자가 없습니다")
                    notes[k]["lines"] = _note_lines(_lines(op.get("lines")))
                if op.get("side") in ("left", "right"):
                    notes[k]["side"] = op["side"]
        if not notes:
            col.pop("upper_notes")
    elif name == "set_process":                      # 수집 그룹 하나의 공정(2026-11-30 사용자 요청: 공정별 그림에서 다른 공정 공간에 끌어 놓으면 공정을 바꾼다)
        g, p = group(), _text(op.get("process"))
        if p not in prj.processes:
            raise CollectionError("공정 목록에 없는 공정입니다")
        g["process"] = p
    elif name in ("add_zone", "remove_zone", "set_zone_host", "add_zone_item", "set_zone_item", "remove_zone_item", "move_zone_item"):
        zones = col.setdefault("zones", [])         # 구역(2026-11-30 사용자 결정, 구성 탭의 구역 만들기·요소 더하기)
        host = _text(op.get("host"))
        if host and not re.fullmatch(r"(l?frame):.+", host):
            raise CollectionError("구역을 넣을 틀이 올바르지 않습니다")
        if name == "add_zone":
            if len(zones) >= ZONES_MAX:
                raise CollectionError(f"구역은 {ZONES_MAX}개까지입니다")
            used, n = {z["id"] for z in zones}, 1
            while f"z{n}" in used:
                n += 1
            fig = _text(op.get("fig"))
            zones.append({"id": f"z{n}", **({"fig": fig} if fig in ("group", "process") else {}), **({"host": host} if host else {}), "items": []})
        else:
            z = next((x for x in zones if x["id"] == _text(op.get("id"))), None)
            if z is None:
                raise CollectionError("구역을 찾지 못했습니다")
            items = z.setdefault("items", [])
            if name == "remove_zone":
                zones.remove(z)
            elif name == "set_zone_host":
                if host:
                    z["host"] = host
                else:
                    z.pop("host", None)
            elif name == "add_zone_item":
                if len(items) >= ZONE_ITEMS_MAX:
                    raise CollectionError(f"구역 하나에 요소는 {ZONE_ITEMS_MAX}개까지입니다")
                t = _text(op.get("t"))
                if t == "eq" and _text(op.get("ref")):
                    items.append({"t": "eq", "ref": _text(op["ref"])})
                elif t in ("text", "list") and _lines(op.get("lines")):
                    items.append({"t": t, "lines": _lines(op["lines"])[:ZONE_LINES_MAX]})
                else:
                    raise CollectionError("추가할 요소가 올바르지 않습니다")
            else:
                k = idx("index", items)
                if name == "remove_zone_item":
                    items.pop(k)
                elif name == "set_zone_item":
                    if items[k]["t"] == "eq" or not _lines(op.get("lines")):
                        raise CollectionError("수정할 글자가 없습니다")
                    items[k]["lines"] = _lines(op["lines"])[:ZONE_LINES_MAX]
                else:
                    to = max(0, min(len(items) - 1, int(op.get("to", k))))
                    items.insert(to, items.pop(k))
        if not zones:
            col.pop("zones")
    elif name == "merge_groups":                     # 여러 수집 그룹을 한 틀에 묶는다(2026-11-30 사용자 결정, 구성 탭의 병합 = 라인 묶음 box)
        want = set(_texts(op.get("ids")))
        ids = [g["id"] for g in col["groups"] if not manual_box(g) and g["id"] in want]   # 구성 순서
        if len(ids) < 2:
            raise CollectionError("묶을 수집 그룹을 둘 이상 선택하십시오")
        lines = col.get("lines") or []
        same = next((ln for ln in lines if set(ln["groups"]) == set(ids)), None)
        if same is not None:                         # 이미 한 라인이면 그 라인을 한 틀로
            same["box"] = True
        else:                                        # 다른 라인에서 빼고 새 묶음(이름 띠 없음)
            lines = [{**ln, "groups": [g for g in ln["groups"] if g not in ids]} for ln in lines]
            lines = [ln for ln in lines if ln["groups"]]
            names, n = {ln["name"] for ln in lines}, 1
            while f"묶음 {n}" in names:
                n += 1
            col["lines"] = lines + [{"name": f"묶음 {n}", "groups": ids, "box": True, "band": False}]
    elif name == "unmerge_line":                     # 한 틀 묶음 풀기: 이름 띠가 있는 라인은 라인으로 남기고, 띠 없는 묶음은 없앤다
        nm = _text(op.get("name"))
        ln = next((x for x in col.get("lines") or [] if x["name"] == nm), None)
        if ln is None:
            raise CollectionError("묶음을 찾지 못했습니다")
        for z in col.get("zones") or []:            # 그 묶음 틀에 넣은 구역은 첫 그룹 틀로(그림 맨 아래로 떨어지지 않게, 2026-11-30 검토)
            if z.get("host") == "lframe:" + nm and ln["groups"]:
                z["host"] = "frame:" + ln["groups"][0]
        if ln.get("band", True):
            ln.pop("box", None)
        else:
            col["lines"] = [x for x in col["lines"] if x is not ln]
    elif name == "set_office_side":                  # 연결 기기 선이 붙는 쪽(2026-11-30 사용자 요청). 빈 값이면 자동
        ref, side = col["office"][idx("index", col["office"])], _text(op.get("side"))
        if side and side not in OFFICE_SIDES:
            raise CollectionError("선이 붙는 쪽이 올바르지 않습니다")
        os_ = col.setdefault("office_side", {})
        if side:
            os_[ref] = side
        else:
            os_.pop(ref, None)
        if not os_:
            col.pop("office_side")
    elif name == "set_office_style":                 # 연결 기기 상자의 외곽선(2026-12-04 사용자 요청). border: none|dashed|solid, edge: 색(빈 값이면 기본)
        ref = col["office"][idx("index", col["office"])]
        st = dict((col.get("office_style") or {}).get(ref) or {})
        if "border" in op:
            b = _text(op.get("border"))
            if b and b not in NOTE_BORDERS:
                raise CollectionError("외곽선 종류가 올바르지 않습니다")
            st["border"] = b
        if "edge" in op:
            e = _text(op.get("edge")).lower()
            if e and not re.fullmatch(r"#[0-9a-f]{6}", e):
                raise CollectionError("외곽선 색이 올바르지 않습니다")
            st["edge"] = e
        if "border" in op and st["border"] == "none" and ref in (col.get("office_at") or {}):
            st = {"border": "none"}                  # 틀에 붙인 기기의 '없음': 기본 점선 상자도 그리지 않는다(2026-12-07 사용자 결정)
        elif "border" in op and st["border"] in ("", "none"):
            st = {}                                  # 기본으로(붙이지 않은 기기의 '없음' 포함): 외곽선(과 그 색)을 지운다
        elif st.get("edge") and st.get("border") not in ("dashed", "solid"):
            st["border"] = "dashed"                  # 색만 고르면 점선으로 그린다
        sty = {**(col.get("office_style") or {}), ref: st}
        sty = _office_style(sty, col["office"])
        if sty:
            col["office_style"] = sty
        else:
            col.pop("office_style", None)
    elif name == "set_office_count":                 # 연결 기기 수량(2026-12-01 사용자 요청). 1 이하·빈 값이면 지운다
        ref = col["office"][idx("index", col["office"])]
        try:
            n = int(op.get("n") or 0)
        except (TypeError, ValueError):
            raise CollectionError("수량은 숫자로 적으십시오")
        if n > 999:
            raise CollectionError("수량은 999 이하로 적으십시오")
        oc = col.setdefault("office_counts", {})
        if n >= 2:
            oc[ref] = n
        else:
            oc.pop(ref, None)
        if not oc:
            col.pop("office_counts")
    elif name == "add_inner_link":                   # 공정 안 요소 잇기(2026-12-02, docs/hw_inner_links.md): 두 요소의 열쇠
        fig = "group" if _text(op.get("fig")) == "group" else "process"
        a, b = _text(op.get("from")), _text(op.get("to"))
        if not a or not b or a == b:
            raise CollectionError("서로 다른 두 상자를 고르십시오")
        if not inner_key_ok(a, col) or not inner_key_ok(b, col):
            raise CollectionError("이을 수 없는 상자입니다")
        links = col.setdefault("inner_links", [])
        if any(x["fig"] == fig and {x["from"], x["to"]} == {a, b} for x in links):
            raise CollectionError("이미 이은 상자입니다")
        links.append({"fig": fig, "from": a, "to": b})
    elif name in ("set_inner_link", "remove_inner_link", "dup_inner_link"):   # arrow: 화살촉(true 끝, "both" 양쪽, 그 밖은 없음), flip: 방향 바꾸기
        links = col.get("inner_links") or []
        k = idx("index", links)
        if name == "remove_inner_link":
            links.pop(k)
            if not links:
                col.pop("inner_links", None)
        elif name == "dup_inner_link":               # 같은 두 요소 사이에 반대 방향 선을 하나 더(2026-12-07, 같은 모양으로 나란히)
            cur = links[k]
            if sum(1 for x in links if x["fig"] == cur["fig"] and {x["from"], x["to"]} == {cur["from"], cur["to"]}) >= PAIR_LINKS_MAX:
                raise CollectionError(f"같은 두 상자 사이의 선은 {PAIR_LINKS_MAX}개까지 둘 수 있습니다")
            links.insert(k + 1, {**cur, "from": cur["to"], "to": cur["from"]})
        else:
            if "arrow" in op:
                if op.get("arrow") is True or op.get("arrow") == "both":
                    links[k]["arrow"] = op["arrow"]
                else:
                    links[k].pop("arrow", None)
            if op.get("flip") is True:
                links[k]["from"], links[k]["to"] = links[k]["to"], links[k]["from"]
            line_look(links[k], False)
    elif name == "set_upper_line":                   # 상위 시스템 사이 기본 선(2026-12-07): index 는 선이 내려가 닿는 상위 시스템의 순번(1 이상)
        fig = "group" if _text(op.get("fig")) == "group" else "process"
        to = col["upper"][idx("index", col["upper"])]
        if to not in col["upper"][1:]:
            raise CollectionError("맨 위 상위 시스템에는 위에서 내려오는 선이 없습니다")
        rows = col.setdefault("upper_lines", [])
        cur = next((x for x in rows if x["fig"] == fig and x["to"] == to), None)
        if cur is None:
            cur = {"fig": fig, "to": to}
            rows.append(cur)
        if "hide" in op:
            if op.get("hide") is True:
                cur["hide"] = True
            else:
                cur.pop("hide", None)
        if "arrow" in op:
            if op.get("arrow") in UPPER_ARROWS:
                cur["arrow"] = op["arrow"]
            elif not op.get("arrow"):
                cur.pop("arrow", None)
            else:
                raise CollectionError("선 모양 값이 올바르지 않습니다")
        line_look(cur, True)
        rows[:] = _upper_lines(rows, col["upper"])
        if not rows:
            col.pop("upper_lines", None)
    elif name == "set_legend":                       # 그림 안 범례의 방향(2026-12-07): dir "vertical" 이면 세로로 쌓고, 그 밖은 가로 한 줄
        key = "legend_dir" if _text(op.get("fig")) == "group" else "process_legend_dir"
        if _text(op.get("dir")) == "vertical":
            col[key] = "vertical"
        else:
            col.pop(key, None)
    elif name == "add_note":                         # 도면에서 메모 추가(2026-12-02, docs/hw_notes.md): 그 그림의 그 자리(그림 맞춤 전 좌표)
        fig = "group" if _text(op.get("fig")) == "group" else "process"
        try:
            x, y = float(op.get("x")), float(op.get("y"))
        except (TypeError, ValueError):
            raise CollectionError("메모 자리가 올바르지 않습니다") from None
        notes = col.setdefault("notes", [])
        if len(notes) >= NOTES_MAX:
            raise CollectionError(f"메모는 {NOTES_MAX}개까지 둘 수 있습니다")
        used = {n["id"] for n in notes}
        nid = next(f"n{k}" for k in range(1, NOTES_MAX + len(used) + 2) if f"n{k}" not in used)
        (col.get("pictures") or {}).pop("note:" + nid, None)   # 지운 메모의 이미지가 남아 있으면 새 메모에 붙지 않게(2026-12-07)
        notes.append({"id": nid, "pos": {fig: [round(x, 1), round(y, 1)]}, "lines": _note_lines(_lines(_note_split(op.get("lines"), [])[0]) or ["메모"]), "style": "memo"})
        if _text(op.get("fill")) == "none":          # 처음부터 배경 없음(2026-12-07: 외곽선을 둔 기기 상자 안에 놓는 메모, 화면이 정해 보낸다)
            notes[-1]["fill"] = "none"
    elif name in ("set_note", "remove_note"):        # 메모 글(과 글 일부의 색·굵게) 바꾸기, 지우기
        notes = col.get("notes") or []
        k = next((i for i, n in enumerate(notes) if n["id"] == _text(op.get("id"))), None)
        if k is None:
            raise CollectionError("메모를 찾지 못했습니다")
        if name == "remove_note":
            (col.get("pictures") or {}).pop("note:" + notes[k]["id"], None)   # 메모의 이미지(2026-12-07). 새 메모가 빈 번호를 다시 쓴다
            notes.pop(k)
            if not notes:
                col.pop("notes", None)
        else:
            raw_lines, raw_spans = _note_split(op.get("lines"), op.get("spans"))
            lines = _lines(raw_lines)
            if not lines:
                raise CollectionError("적을 글자가 없습니다")
            notes[k]["lines"] = _note_lines(lines)
            spans = _spans(raw_spans, notes[k]["lines"])
            if spans:
                notes[k]["spans"] = spans
            else:
                notes[k].pop("spans", None)
    elif name in ("add_obj_group", "remove_obj_group") and _text(op.get("gid")):
        # 수집 그룹의 기본 그룹(2026-12-04 사용자 지시): 해제하면 obj_ungrouped 에 남기고, 다시 그룹으로 하면 지운다
        fig, gid = ("group" if _text(op.get("fig")) == "group" else "process"), _text(op.get("gid"))
        if not any(g["id"] == gid for g in col["groups"]):
            raise CollectionError("수집 그룹을 찾지 못했습니다")
        off = [x for x in col.get("obj_ungrouped") or [] if x != {"fig": fig, "gid": gid}]
        if name == "remove_obj_group":
            off.append({"fig": fig, "gid": gid})
        if off:
            col["obj_ungrouped"] = off
        else:
            col.pop("obj_ungrouped", None)
    elif name in ("add_obj_group", "remove_obj_group"):   # 그림별 그룹·그룹 해제(2026-12-02, docs/hw_notes.md)
        fig = "group" if _text(op.get("fig")) == "group" else "process"
        groups = col.setdefault("obj_groups", [])
        if name == "add_obj_group":
            keys = [k for k in dict.fromkeys(_text(k) for k in op.get("keys") or []) if k and inner_key_ok(k, col)]
            if len(keys) < 2:
                raise CollectionError("그룹으로 묶을 수 있는 상자를 둘 이상 고르십시오")
            for g in groups:                         # 다른 그룹에 든 요소는 그 그룹에서 뺀다
                if g["fig"] == fig:
                    g["keys"] = [k for k in g["keys"] if k not in keys]
            groups[:] = [g for g in groups if len(g["keys"]) >= 2]
            groups.append({"fig": fig, "keys": keys})
        else:
            key = _text(op.get("key"))
            if not any(g["fig"] == fig and key in g["keys"] for g in groups):
                raise CollectionError("그룹을 찾지 못했습니다")
            groups[:] = [g for g in groups if not (g["fig"] == fig and key in g["keys"])]
        if not groups:
            col.pop("obj_groups", None)
    elif name == "copy_objs":
        # 복제(2026-12-07 사용자 목표: 외곽선 + 메모 + 그룹으로 꾸민 태블릿 상자를 공정 틀마다 놓는다. 하나를 꾸민 뒤 복제해 옮긴다).
        # keys: 그 그림의 연결 기기("office:<열쇠>")와 메모("note:<id>"). 연결 기기는 같은 기기를 하나 더 놓고(add_office 와 같은 수량 확인)
        # 외곽선·선 붙는 쪽·붙일 곳을 옮겨 적는다(수량은 1대). 메모는 글·형태를 그대로 두고 자리만 dx·dy 만큼 옮긴다. 복제한 것끼리의 그룹도 만든다.
        # 새 연결 기기는 office 끝에, 새 메모는 notes 끝에 keys 의 순서대로 붙는다(좌표 배치를 옮겨 적는 쪽이 그 순서로 짝짓는다, hw_canvas.copy_keys)
        fig = "group" if _text(op.get("fig")) == "group" else "process"
        keys = [k for k in dict.fromkeys(_text(k) for k in op.get("keys") or []) if k]
        offs = [k[7:] for k in keys if k.startswith("office:") and k[7:] in col["office"]]
        nids = [k[5:] for k in keys if k.startswith("note:") and any(n["id"] == k[5:] and fig in n["pos"] for n in col.get("notes") or [])]
        if not keys or len(offs) + len(nids) != len(keys):
            raise CollectionError("연결 기기와 메모만 복제할 수 있습니다")
        try:
            dx, dy = float(op.get("dx") or 0), float(op.get("dy") or 0)
        except (TypeError, ValueError):
            raise CollectionError("옮길 거리가 올바르지 않습니다") from None
        made = {}
        for ok in offs:
            col = apply_edit(col, prj, {"op": "add_office", "ref": office_base(ok)})
            nk = col["office"][-1]
            for m in ("office_at", "office_side", "office_style"):
                if ok in (col.get(m) or {}):
                    col[m][nk] = copy.deepcopy(col[m][ok])
            made["office:" + ok] = "office:" + nk
        notes = col.get("notes") or []
        for nid in nids:
            if len(notes) >= NOTES_MAX:
                raise CollectionError(f"메모는 {NOTES_MAX}개까지 둘 수 있습니다")
            src = next(n for n in notes if n["id"] == nid)
            used = {n["id"] for n in notes}
            new = next(f"n{k}" for k in range(1, NOTES_MAX + len(used) + 2) if f"n{k}" not in used)
            notes.append({**copy.deepcopy(src), "id": new, "pos": {fig: [round(src["pos"][fig][0] + dx, 1), round(src["pos"][fig][1] + dy, 1)]}})
            made["note:" + nid] = "note:" + new
        for g in list(col.get("obj_groups") or []):
            ks = [made[k] for k in g["keys"] if k in made] if g["fig"] == fig else []
            if len(ks) >= 2:
                col["obj_groups"].append({"fig": fig, "keys": ks})
    elif name == "set_note_shape":                   # 메모 모양(2026-12-01 사용자 요청): which office|upper, note 순번, fill·border(빈 값이면 원래 모양)
        if op.get("id") is not None:                 # 도면에서 추가한 메모(2026-12-02): id 로 가리킨다. round: 둥근 모서리(1|0, 빈 값이면 기본)
            nt = next((n for n in col.get("notes") or [] if n["id"] == _text(op.get("id"))), None)
            if nt is None:
                raise CollectionError("메모를 찾지 못했습니다")
            if "round" in op:
                v = _text(op.get("round")).lower()
                if not v:
                    nt.pop("round", None)
                elif v in ("1", "true", "0", "false"):
                    nt["round"] = v in ("1", "true")
                else:
                    raise CollectionError("메모 모양 값이 올바르지 않습니다")
        else:
            notes = col.get("office_notes" if _text(op.get("which")) == "office" else "upper_notes") or []
            nt = notes[idx("note", notes)]
        for key, ok in (("fill", lambda v: v == "none" or re.fullmatch(r"#[0-9a-f]{6}", v)), ("border", lambda v: v in NOTE_BORDERS),
                        ("edge", lambda v: re.fullmatch(r"#[0-9a-f]{6}", v)), ("ink", lambda v: re.fullmatch(r"#[0-9a-f]{6}", v)),
                        ("size", lambda v: v.isdigit() and NOTE_SIZE[0] <= int(v) <= NOTE_SIZE[1])):
            if key not in op:
                continue
            v = _text(op.get(key)).lower()
            if not v:
                nt.pop(key, None)
            elif ok(v):
                nt[key] = int(v) if key == "size" else v
            else:
                raise CollectionError("메모 모양 값이 올바르지 않습니다")
    elif name in ("add_office_note", "set_office_note", "remove_office_note"):   # 연결 기기 메모(2026-12-01 사용자 요청)
        notes = col.setdefault("office_notes", [])
        if name == "add_office_note":
            lines = _lines(op.get("lines"))
            if not lines:
                raise CollectionError("적을 글자가 없습니다")
            notes.append({"office": col["office"][idx("index", col["office"])], "lines": _note_lines(lines)})
        else:
            k = idx("note", notes)
            if name == "remove_office_note":
                notes.pop(k)
            else:
                if not _lines(op.get("lines")):
                    raise CollectionError("적을 글자가 없습니다")
                notes[k]["lines"] = _note_lines(_lines(op.get("lines")))
        if not notes:
            col.pop("office_notes")
    elif name == "set_office_place":                 # 붙인 연결 기기를 틀 안 / 틀 아래(below)
        ref = col["office"][idx("index", col["office"])]
        x = (col.get("office_at") or {}).get(ref)
        if not x:
            raise CollectionError("붙일 곳을 먼저 정하십시오")
        if _text(op.get("place")) == "below":
            x["place"] = "below"
        else:
            x.pop("place", None)
    elif name == "set_link":
        which = op.get("which")
        if which not in ("upper", "office"):
            raise CollectionError("선 종류가 올바르지 않습니다")
        col["upper_link" if which == "upper" else "office_link"] = _text(op.get("text"))
    if "office_at" in col:                           # 붙인 그룹·기기가 없어진 연결 기기의 붙일 곳은 뗀다(2026-11-30)
        oat = _office_at(col["office_at"], col["office"], col["groups"])
        if oat:
            col["office_at"] = oat
        else:
            del col["office_at"]
    if "office_counts" in col:                       # 뺀 연결 기기의 수량도 뗀다(2026-12-01)
        oc = _office_counts(col["office_counts"], col["office"])
        if oc:
            col["office_counts"] = oc
        else:
            del col["office_counts"]
    if "office_notes" in col:                        # 뺀 연결 기기의 메모도 뗀다(2026-12-01)
        col["office_notes"] = [x for x in col["office_notes"] if x["office"] in col["office"]]
        if not col["office_notes"]:
            del col["office_notes"]
    if "office_style" in col:                        # 뺀 연결 기기의 외곽선도 뗀다(2026-12-04)
        osty = _office_style(col["office_style"], col["office"])
        if osty:
            col["office_style"] = osty
        else:
            del col["office_style"]
    if "upper_lines" in col:                         # 빼거나 맨 위로 옮긴 상위 시스템의 선 모양도 뗀다(2026-12-07)
        ulines = _upper_lines(col["upper_lines"], col["upper"])
        if ulines:
            col["upper_lines"] = ulines
        else:
            del col["upper_lines"]
    if "office_side" in col:                         # 뺀 연결 기기의 선 붙는 쪽도 뗀다
        oside = _office_side(col["office_side"], col["office"])
        if oside:
            col["office_side"] = oside
        else:
            del col["office_side"]
    return col


def missing_parts(prj: Project, col: dict) -> list[str]:
    """빠진 것 확인(2026-11-25): 2.1 HW 구성도를 마치기 전에 채울 것. 수집 그룹이 없으면 그것 하나만 알린다.
    문구는 사실만 적고 고칠 방법은 붙이지 않는다(2026-12-04 사용자 지시: 알림이 길다. 항목을 누르면 고칠 곳으로 간다)."""
    auto = [g for g in col["groups"] if not manual_box(g)]   # 열 순서(_column_order)와 같은 기준
    if not auto:
        return ["집계 장치가 없습니다"]
    out = []
    # 그룹은 화면의 번호("그룹 N", 수집 그룹 목록 순서)로 가리킨다. 전에는 그림의 열 순서("2열")라 라인 묶음으로 순서가 바뀌면
    # 화면의 그룹 번호와 달랐다(2026-12-02 알림 점검)
    no = {g["id"]: i for i, g in enumerate(col["groups"], start=1)}
    order = _column_order(col) if col.get("columns") != "process" else [g["id"] for g in auto]
    for gid in order:
        g = next(x for x in auto if x["id"] == gid)
        tag = f"그룹 {no[gid]}({display_name(prj, g['collector'])})"
        # 대상 설비·데이터 항목이 없는 그룹은 그럴 수 있으므로 알리지 않는다(2026-12-04 사용자 지시)
        if g["plc"] and not g["port"]:
            out.append(f"{tag}의 PLC 통신 방식이 없습니다")
    if not col["office"] and not any(g.get("manual") or g.get("inputs") for g in col["groups"]):
        out.append("입력 장치(태블릿 PC 등)와 연결 기기(관제 모니터 등)가 하나도 없습니다")
    if not col["upper_link"]:
        out.append("집계 선 표기(예: OPC-UA)가 없습니다")
    if col.get("columns") == "process":            # 사업계획서에 공정별 그림을 넣을 때: 공간이 없는 그룹은 그림에 나오지 않는다(2026-11-30)
        hid = hidden_in_process_figure(col, prj)
        if hid:     # 공정 공간은 그룹이 쓰는 공정으로 자동으로 정한다(2026-12-01). 공정이 없거나 공정 목록에 없는 그룹만 남는다
            names = ", ".join(f"그룹 {no[g['id']]}(" + (f"공정 '{g['process']}'이(가) 목록에 없음" if g.get("process") else "공정 없음") + ")"
                              for g in hid)
            out.append(f"공정별 그림에 나오지 않는 그룹이 있습니다: {names}")
    return out
