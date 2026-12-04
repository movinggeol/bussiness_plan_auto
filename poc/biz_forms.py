"""NAS 사업 폴더에서 사업명과 사업계획서 양식 찾기(고객사 등록 창의 "사업명", 2026-11-26 사용자 요청).

사용자 요청: "사업명은 양식이 중요하다. NAS에서 내가 조회하는 사업명들을 보고, 해당 양식을 내려받는 게 가능하게 해라."
설계는 docs/workspace.md 4.1 "사업명과 양식".

NAS 사업 폴더 구조(2026-11-26 확인, 읽기만 한다):
    <뿌리>\\<연도>_스마트사업\\<번호>. <사업명>\\0. 공고 및 서식\\...\\<…사업계획서…양식….hwp(x)>
    <뿌리>\\2027_스마트사업\\0. 2027년 스마트공장 구축지원사업 모집공고\\사업계획서 양식\\<여러 사업의 양식>
- 뿌리는 환경변수 BPA_BIZ_DIR, 없으면 DEFAULT_ROOT.
- 사업 폴더: 연도 폴더 바로 아래의 "<번호>. <이름>"(번호 0 은 제외). 사업명은 "<연도> <이름>".
- 양식은 사업 폴더 안의 공고·서식·양식 폴더(이름이 0 으로 시작하거나 공고·서식·양식이 든 폴더)를 내려가며 찾는다(고객사 폴더는 보지 않는다).
  파일 이름에 "사업계획서"와 "양식" 또는 "서식"이 들고, 확장자가 .hwp·.hwpx 인 것. PDF·압축 파일·열린 파일의 임시본(~$)은 뺀다.
- 연도 폴더 바로 아래의 공고 폴더(이름이 0 으로 시작)에 든 양식은 파일마다 사업 하나로 본다(사업명은 파일 이름에서 만든다).
- NAS 를 읽는 데 몇 초 걸리므로 결과를 잠시(CACHE_SEC) 기억한다. 내려받기는 목록에 있는 파일만 허락한다(id 로 고른다).
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from pathlib import Path

DEFAULT_ROOT = r"\\RoemKY\work_210608\00_스마트사업"
YEAR_DIR = re.compile(r"^(20\d\d)_스마트사업$")
BIZ_DIR = re.compile(r"^(\d+(?:-\d+)?)\s*\.\s*(.+)$")
NOTICE_DIR = re.compile(r"^0|공고|서식|양식")
FORM_EXT = {".hwp", ".hwpx"}
MAX_DEPTH = 4                 # 공고 폴더 안으로 내려가는 깊이
CACHE_SEC = 600

_cache: dict[str, tuple[float, dict]] = {}
_scan_lock = threading.Lock()   # NAS 읽기는 한 번에 하나만(같은 목록을 여러 창이 함께 읽지 않게)


def root_dir() -> Path:
    return Path(os.environ.get("BPA_BIZ_DIR") or DEFAULT_ROOT)


def is_form(name: str) -> bool:
    """사업계획서 양식 파일인가(이름과 확장자로 본다)."""
    p = Path(name)
    return (p.suffix.lower() in FORM_EXT and not name.startswith("~$") and "사업계획서" in p.stem
            and ("양식" in p.stem or "서식" in p.stem))


def name_from_file(stem: str, year: str) -> str:
    """연도 공고 폴더의 양식 파일 이름에서 사업명을 만든다.
    '2027년 업종특화(K-뷰티분야) 제조AI특화 스마트공장 사업계획서(양식)' -> '2027 업종특화(K-뷰티분야) 제조AI특화 스마트공장'"""
    s = re.sub(r"[_\s]\d{6}(_\d+)?.*$", "", stem)                        # 날짜·판 꼬리(_261124_01)
    s = re.sub(r"\[?사업계획서\]?|\(?양식\)?|\(?서식\)?", " ", s)
    s = re.sub(r"^\s*20\d\d\s*년\s*도?", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" _-")
    return f"{year} {s}" if s else year


def _clean_biz(name: str, year: str) -> str:
    s = re.sub(r"^\s*20\d\d\s*년?\s*도?\s*", "", name).strip()            # 폴더 이름의 연도("2026년 ", "2026 ")는 앞에 한 번만 붙인다
    return f"{year} {s}"


def _entries(d: Path) -> list[tuple[str, bool]]:
    """(이름, 폴더인가) 목록. os.scandir 는 폴더 여부를 목록과 함께 받아 NAS 에서 빠르다. 읽지 못하면 빈 목록."""
    try:
        with os.scandir(d) as it:
            out = []
            for e in it:
                try:
                    out.append((e.name, e.is_dir()))
                except OSError:
                    continue
            return sorted(out)
    except OSError:
        return []


def _walk_forms(d: Path, depth: int) -> list[Path]:
    out: list[Path] = []
    for name, is_dir in _entries(d):
        if is_dir:
            if depth > 0:
                out += _walk_forms(d / name, depth - 1)
        elif is_form(name):
            out.append(d / name)
    return out


def years_wanted() -> set[str] | None:
    """볼 연도. 환경변수 BPA_BIZ_YEARS(쉼표, 예: 2026,2027)가 있으면 그것, 없으면 올해와 그 뒤(지난 연도는 보지 않는다, NAS 읽기가 길다)."""
    v = os.environ.get("BPA_BIZ_YEARS")
    if v:
        return {x.strip() for x in v.split(",") if x.strip()}
    return None


def _file_entry(p: Path, root: Path) -> dict:
    rel = str(p.relative_to(root))
    return {"id": hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16], "name": p.name, "ext": p.suffix.lower().lstrip("."), "rel": rel}


def _prefer(files: list[dict]) -> list[dict]:
    """같은 이름(확장자만 다름)은 한 줄로: hwpx 를 먼저 두고 나머지를 alt 로 붙인다. 이미 합친 목록을 다시 넣어도 같다."""
    flat = []
    for f in files:
        flat.append({k: f[k] for k in ("id", "name", "ext", "rel")})
        flat += [{k: a[k] for k in ("id", "name", "ext", "rel")} for a in f.get("alt", [])]
    by: dict[str, list[dict]] = {}
    for f in flat:
        group = by.setdefault(f["name"].rsplit(".", 1)[0], [])
        if all(g["id"] != f["id"] for g in group):
            group.append(f)
    out = []
    for group in by.values():
        group.sort(key=lambda f: f["ext"] != "hwpx")
        out.append(dict(group[0], alt=group[1:]))
    return sorted(out, key=lambda f: ("양식" not in f["name"], f["name"]))   # "양식"이 든 파일을 먼저


def scan(root: Path | None = None) -> dict:
    """{"ok", "root", "businesses": [{"name", "year", "no", "folder", "forms": [{id, name, ext, rel, alt}]}], "errors"}.
    최근 연도부터, 같은 연도 안에서는 번호 순서. NAS 에 닿지 못하면 ok 거짓과 이유."""
    root = Path(root) if root else root_dir()
    if not root.is_dir():
        return {"ok": False, "root": str(root), "businesses": [], "errors": [f"사업 폴더를 읽지 못했습니다({root}). NAS 연결을 확인하십시오."]}
    want = years_wanted()
    this_year = int(time.strftime("%Y"))
    years = sorted((root / n for n, is_dir in _entries(root) if is_dir and YEAR_DIR.match(n)
                    and (YEAR_DIR.match(n).group(1) in want if want else int(YEAR_DIR.match(n).group(1)) >= this_year)),
                   key=lambda p: p.name, reverse=True)
    out = []
    for ydir in years:
        year = YEAR_DIR.match(ydir.name).group(1)
        here = []
        for dname, is_dir in _entries(ydir):
            if not is_dir:
                continue
            d = ydir / dname
            m = BIZ_DIR.match(d.name)
            if m and m.group(1) != "0":                              # 사업 폴더: 그 안의 공고·서식 폴더에서 양식을 찾는다
                forms: list[Path] = []
                for n, sub_dir in _entries(d):
                    if sub_dir and NOTICE_DIR.search(n):
                        forms += _walk_forms(d / n, MAX_DEPTH)
                    elif not sub_dir and is_form(n):
                        forms.append(d / n)
                no = m.group(1)
                here.append({"name": _clean_biz(m.group(2), year), "year": year, "no": no, "folder": d.name,
                             "forms": _prefer([_file_entry(p, root) for p in forms]),
                             "_key": tuple(int(x) for x in no.split("-"))})
            elif d.name.startswith("0"):                             # 연도 공고 폴더: 양식 파일마다 사업 하나
                for p in _walk_forms(d, MAX_DEPTH):
                    here.append({"name": name_from_file(p.stem, year), "year": year, "no": "", "folder": d.name,
                                 "forms": [_file_entry(p, root)], "_key": (0,)})
        merged: dict[str, dict] = {}                                 # 같은 사업명(공고 폴더의 hwp·hwpx 등)은 합친다
        for b in sorted(here, key=lambda b: (b["_key"], b["name"])):
            cur = merged.get(b["name"])
            if cur is None:
                merged[b["name"]] = b
            else:
                cur["forms"] = _prefer(cur["forms"] + b["forms"])
        for b in merged.values():
            b.pop("_key", None)
            b["forms"] = _prefer(b["forms"])
            out.append(b)
    return {"ok": True, "root": str(root), "businesses": out, "errors": []}


def businesses(refresh: bool = False) -> dict:
    """scan 결과를 잠시 기억해 돌려준다(refresh 면 다시 읽는다)."""
    key = str(root_dir())
    asked = time.time()
    hit = _cache.get(key)
    if hit and not refresh and asked - hit[0] < CACHE_SEC:
        return hit[1]
    with _scan_lock:
        hit = _cache.get(key)                       # 기다리는 동안 다른 요청이 읽었으면 그것을 쓴다
        if hit and hit[0] >= asked:
            return hit[1]
        res = scan()
        if res["ok"]:
            _cache[key] = (time.time(), res)
        return res


def form_file(fid: str) -> Path | None:
    """목록에 있는 양식 파일(id)의 경로. 목록에 없는 id 는 None(임의 경로를 내려받지 못하게 한다)."""
    res = businesses()
    root = Path(res["root"])
    for b in res["businesses"]:
        for f in b["forms"]:
            for x in [f] + f.get("alt", []):
                if x["id"] == fid:
                    p = root / x["rel"]
                    return p if p.is_file() else None
    return None
