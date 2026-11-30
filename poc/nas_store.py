"""결과물 저장: NAS 의 사업별·업체별 폴더에 넣기와 이 PC 에 내려받기(2026-11-27 팀장님 회의 결정, 범위는 2026-11-30 사용자 결정).

설계는 docs/nas_store.md.

- NAS 뿌리: 화면에서 정한 값(설정 파일) > 환경변수 BPA_NAS_SAVE_DIR > DEFAULT_ROOT. 뿌리는 만들지 않는다(없으면 NAS 연결 문제로 알린다).
- NAS 구조: <뿌리>\\<사업명>\\<업체명>\\<분류 폴더>\\<파일>. 공용 자료는 <뿌리>\\0. 공용 자료\\<상대 경로>.
  사업명·업체명은 기준정보(project.json)의 값이다.
- 이 PC 에 내려받기(화면): 하나면 브라우저 내려받기로 보내 최근 다운로드 기록에 나오게 한다(pc_file). 둘 이상이면 zip 으로 묶지 않고
  브라우저에서 고른 폴더 아래 <업체명>_결과물_<yymmdd_HHMM>\\<분류 폴더>\\<파일> 로 받는다(pc_list, 2026-11-30 사용자 결정).
- 이 PC 에 내려받기(명령줄 --pc): <내려받을 폴더>\\<업체명>\\<파일> 한 폴더에 모은다(하위 폴더 이름은 파일 이름에 붙인다).
  내려받을 폴더: 설정 파일의 값 > 환경변수 BPA_DOWNLOAD_DIR > Windows 의 다운로드 폴더.
- 분류(CATEGORIES): 수정본, PDF, 변경 내역, 수정전후 대비표, 도면·그림, 견적서·기준정보, 설비 그림, 공용 자료. 화면은 분류와 파일을 고른다.
- 쓰기 원칙(저장소 CLAUDE.md 자료 취급 절의 예외): 새 폴더와 새 파일만 만든다. 기존 파일은 덮어쓰거나 지우지 않는다.
  같은 이름이 있으면 내용이 같을 때 건너뛰고, 다르면 "이름 (2).확장자"처럼 새 이름으로 둔다.
- 먼저 plan(미리 보기)으로 무엇을 어디에 넣을지 보이고, 확인을 받은 뒤 put 으로 복사한다. 결과는 고객사 폴더의 LOG_FILE 에 남긴다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

DEFAULT_ROOT = r"\\RoemKY\기획팀\2. 라이브러리\ㅎ.자동화 프로그램 파일"
LOG_FILE = "nas_log.txt"
OUT_DIR = "out"
COMMON_DIR = "0. 공용 자료"
HERE = Path(__file__).resolve().parent

# (키, NAS 분류 폴더 이름, 화면 이름). 공용 자료의 폴더는 업체 폴더가 아니라 뿌리 아래(COMMON_DIR)다
CATEGORIES = [
    ("doc", "1. 사업계획서 반영 결과", "수정본(.hwpx)"),
    ("pdf", "1. 사업계획서 반영 결과", "PDF"),
    ("report", "1. 사업계획서 반영 결과", "변경 내역"),
    ("change_table", "2. 수정전후 대비표", "수정전후 대비표"),
    ("drawings", "3. 도면·그림", "도면·구성도 그림·PPT"),
    ("master", "4. 견적서·기준정보", "견적서·기준정보"),
    ("assets", "5. 설비 그림", "설비 그림(범례·도면에 쓰는 그림)"),
    ("common", COMMON_DIR, "공용 자료(양식·아이콘)"),
]
CAT_DIR = {k: d for k, d, _ in CATEGORIES}
CAT_LABEL = {k: lab for k, _, lab in CATEGORIES}
MASTER_FILES = ("project.json", "overrides.json", "collection.json")


class NasError(Exception):
    pass


# ---- 경로 설정(화면에서 바꾼다). 설정 파일은 사용자마다 하나: BPA_NAS_SETTINGS, 없으면 %APPDATA%\설비편집\nas.json
def settings_file() -> Path:
    given = os.environ.get("BPA_NAS_SETTINGS")
    if given:
        return Path(given)
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "설비편집" / "nas.json"


def load_settings() -> dict:
    try:
        data = json.loads(settings_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(root: str | None = None, download: str | None = None) -> dict:
    """화면에서 정한 경로를 저장한다. 빈 값이면 그 항목을 지워 기본값으로 돌린다. 없는 폴더는 거부한다."""
    data = load_settings()
    for key, value in (("root", root), ("download", download)):
        if value is None:
            continue
        value = str(value).strip().strip('"')
        if not value:
            data.pop(key, None)
            continue
        if not Path(value).is_dir():
            what = "NAS 기본 경로" if key == "root" else "내려받을 폴더"
            raise NasError(f"{what}에 닿지 못했습니다({value}). 경로와 NAS 연결을 확인하십시오.")
        data[key] = value
    f = settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return paths()


def root_dir() -> Path:
    return Path(load_settings().get("root") or os.environ.get("BPA_NAS_SAVE_DIR") or DEFAULT_ROOT)


def _known_downloads() -> Path | None:
    """Windows 의 다운로드 폴더(사용자가 위치를 옮겼어도 그 위치). 찾지 못하면 None."""
    try:
        import ctypes
        from uuid import UUID

        class GUID(ctypes.Structure):
            _fields_ = [("data", ctypes.c_byte * 16)]
        gid = GUID()
        ctypes.memmove(gid.data, UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le, 16)
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(gid), 0, None, ctypes.byref(out)) != 0:
            return None
        path = out.value
        ctypes.windll.ole32.CoTaskMemFree(out)
        return Path(path)
    except (AttributeError, OSError, ValueError):
        return None


def download_dir() -> Path:
    s = load_settings().get("download") or os.environ.get("BPA_DOWNLOAD_DIR")
    return Path(s) if s else (_known_downloads() or Path.home() / "Downloads")


def paths() -> dict:
    """화면에 보일 경로: {"root", "download", "root_default", "saved": {...}}."""
    return {"ok": True, "root": str(root_dir()), "download": str(download_dir()), "root_default": DEFAULT_ROOT,
            "saved": load_settings()}


def safe_name(s: str) -> str:
    """Windows 폴더 이름으로 쓸 수 없는 글자를 _ 로 바꾸고 끝의 점·공백을 뺀다."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(s or "")).strip()
    return s.rstrip(". ")


def company_dir(project, root: Path | None = None) -> Path:
    """<뿌리>\\<사업명>\\<업체명>. 사업명이나 업체명이 없으면 NasError(엉뚱한 폴더에 넣지 않는다)."""
    business, company = safe_name(project.business), safe_name(project.company)
    if not business:
        raise NasError("기준정보에 사업명이 없습니다. 고객사 정보에서 사업명을 먼저 정하십시오.")
    if not company:
        raise NasError("기준정보에 고객사명이 없습니다.")
    return Path(root or root_dir()) / business / company


# ---- 분류별로 넣을 파일: [(원본 경로, 분류 폴더 아래 상대 경로)]
def _latest_synced(pdir: Path) -> Path | None:
    files = sorted((pdir / OUT_DIR).glob("*_synced*.hwpx"), key=lambda p: p.stat().st_mtime)
    files = [p for p in files if not p.stem.endswith("_대비표")]
    return files[-1] if files else None


def result_files(pdir: Path, hwpx_name: str | None = None) -> dict[str, list[tuple[Path, str]]]:
    """수정본, PDF, 변경 내역, 대비표. hwpx_name: 반영 결과 문서 이름(out/ 아래). 없으면 가장 최근의 *_synced*.hwpx.
    같은 이름 줄기의 .pdf, _변경내역.txt, _대비표.hwpx 를 그 결과의 파일로 본다(sync_run 의 이름 규칙)."""
    pdir = Path(pdir)
    doc = (pdir / OUT_DIR / Path(hwpx_name).name) if hwpx_name else _latest_synced(pdir)
    out: dict[str, list[tuple[Path, str]]] = {"doc": [], "pdf": [], "report": [], "change_table": []}
    if doc is None or not doc.is_file():
        return out
    stem = doc.stem
    for key, p in (("doc", doc), ("pdf", doc.with_suffix(".pdf")), ("report", doc.with_name(f"{stem}_변경내역.txt")),
                   ("change_table", doc.with_name(f"{stem}_대비표.hwpx"))):
        if p.is_file():
            out[key].append((p, p.name))
    return out


def drawing_files(pdir: Path) -> list[tuple[Path, str]]:
    """도면 원본, 설치 위치도·집계 포인트 그림(도면마다), HW 구성도 그림, 내보낸 PPT(out/*.pptx)."""
    from workspace import layouts
    pdir = Path(pdir)
    out: list[tuple[Path, str]] = []
    for meta, lay in layouts(pdir):
        name = safe_name(meta.get("name") or meta["id"])
        first = meta["layout"] == "layout.json"
        if lay.get("drawing"):
            src = pdir / lay["drawing"]
            out.append((src, f"도면 원본_{name}{src.suffix.lower()}"))
        out.append((pdir / ("layout.png" if first else f"layout_{meta['id']}.png"), f"2.3 설치 위치도_{name}.png"))
        out.append((pdir / ("collect.png" if first else f"collect_{meta['id']}.png"), f"2.7.1 데이터 집계 포인트_{name}.png"))
    out.append((pdir / "hw.png", "2.1 HW 구성도.png"))
    out += [(p, p.name) for p in sorted((pdir / OUT_DIR).glob("*.pptx"))]
    return [(s, n) for s, n in out if s.is_file()]


def master_files(pdir: Path) -> list[tuple[Path, str]]:
    """올린 견적서(overrides.json 의 quotes)와 기준정보 파일."""
    pdir = Path(pdir)
    out: list[tuple[Path, str]] = []
    try:
        ov = json.loads((pdir / "overrides.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ov = {}
    seen = set()
    for q in ov.get("quotes") or []:
        f = Path(str(q.get("file") if isinstance(q, dict) else q)).name
        if f and f not in seen:
            seen.add(f)
            out.append((pdir / f, f))
    out += [(pdir / f, f) for f in MASTER_FILES]
    return [(s, n) for s, n in out if s.is_file()]


def asset_files(pdir: Path) -> list[tuple[Path, str]]:
    """도구가 쓰는 고객사 에셋: 설비 그림(images/ 아래, 하위 폴더 구조 유지)과 기준정보가 가리키는 폴더 밖의 그림."""
    pdir = Path(pdir)
    out: list[tuple[Path, str]] = []
    img = pdir / "images"
    if img.is_dir():
        out += [(p, "/".join(p.relative_to(img).parts)) for p in sorted(img.rglob("*")) if p.is_file()]
    try:
        from equipment import Project
        prj = Project.load(pdir / "project.json")
        for e in prj.equipment:
            p = prj.image_path(e)
            if p is not None and p.is_file() and img.resolve() not in p.resolve().parents:
                out.append((p, p.name))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    seen, uniq = set(), []
    for s, n in out:
        key = os.path.normcase(str(Path(s).resolve()))
        if key not in seen:
            seen.add(key)
            uniq.append((s, n))
    return uniq


def common_roots() -> list[tuple[Path, str]]:
    """공용 자료의 (원본 폴더, NAS 에 둘 이름): 도구 아이콘(poc/assets), 대비표·공고 양식(samples/templates).
    실행 파일판은 같은 상대 위치(app/poc, app/samples/templates)에 있다. "아이콘" 폴더는 설비 그림 모음(library.py 의 아이콘 폴더)이라
    도구 아이콘은 "도구 아이콘"에 둔다(2026-11-30)."""
    return [(HERE / "assets", "도구 아이콘"), (HERE.parent / "samples" / "templates", "양식")]


def common_files() -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for base, name in common_roots():
        if base.is_dir():
            out += [(p, "/".join((name,) + p.relative_to(base).parts)) for p in sorted(base.rglob("*"))
                    if p.is_file() and not p.name.startswith("~$")]
    return out


def gather(pdir: Path, cats: list[str], hwpx_name: str | None = None) -> list[tuple[str, Path, str]]:
    """고른 분류의 (분류, 원본, 분류 폴더 아래 상대 경로) 목록(CATEGORIES 순서)."""
    bad = [c for c in cats if c not in CAT_DIR]
    if bad:
        raise NasError(f"알 수 없는 분류입니다: {', '.join(bad)}")
    res = result_files(pdir, hwpx_name) if {"doc", "pdf", "report", "change_table"} & set(cats) else {}
    pick = {"drawings": drawing_files, "master": master_files, "assets": asset_files}
    out = []
    for key, _, _ in CATEGORIES:
        if key not in cats:
            continue
        files = res.get(key, []) if key in res else common_files() if key == "common" else pick[key](pdir)
        out += [(key, s, rel) for s, rel in files]
    return out


# ---- 같은 이름 처리
def _digest(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _same(a: Path, b: Path) -> bool:
    """같은 내용인가. 크기가 다르면 다르다. 크기와 수정 시각이 같으면 같다(넣을 때 시각을 옮겨 두므로, NAS 의 큰 파일을 매번 읽지 않는다)."""
    try:
        sa, sb = a.stat(), b.stat()
        if sa.st_size != sb.st_size:
            return False
        if int(sa.st_mtime) == int(sb.st_mtime):
            return True
        return _digest(a) == _digest(b)
    except OSError:
        return False


def _next_name(dest: Path, taken: set[str]) -> Path:
    """dest 가 있으면 "이름 (2).확장자", "이름 (3).확장자" 처럼 비어 있는 이름."""
    n = 2
    while True:
        cand = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        if not cand.exists() and str(cand) not in taken:
            return cand
        n += 1


def _decide(src: Path, dest: Path, taken: set[str]) -> dict:
    """{"action": "copy"|"rename"|"skip", "dest", "note"}. taken: 이번에 이미 쓰기로 한 경로."""
    if not dest.exists() and str(dest) not in taken:
        return {"action": "copy", "dest": dest, "note": ""}
    if dest.exists() and _same(src, dest):
        return {"action": "skip", "dest": dest, "note": "같은 파일이 이미 있습니다"}
    alt = _next_name(dest, taken)
    return {"action": "rename", "dest": alt, "note": f"같은 이름이 있어 {alt.name} 로 넣습니다"}


def _decide_all(entries: list[tuple[Path, Path]]) -> list[dict]:
    taken: set[str] = set()
    out = []
    for src, dest in entries:
        dec = _decide(src, dest, taken)
        taken.add(str(dec["dest"]))
        out.append(dec)
    return out


def _nas_dest(folder: Path, root: Path, cat: str, rel: str) -> Path:
    base = root / COMMON_DIR if cat == "common" else folder / CAT_DIR[cat]
    return base.joinpath(*rel.split("/"))


def _pc_name(rel: str) -> str:
    """이 PC 에 내려받을 때의 파일 이름(한 폴더에 모으므로 하위 폴더는 이름에 붙인다)."""
    return rel.replace("/", "_")


def plan(pdir: Path, project, cats: list[str], hwpx_name: str | None = None, root: Path | None = None) -> dict:
    """미리 보기. NAS 에는 쓰지 않는다(읽기만). NAS 에 닿지 못해도 파일 목록은 돌려준다(이 PC 에 내려받기는 할 수 있다).
    {"ok", "root", "folder", "nas_ok", "nas_error", "items": [{"id", "cat", "cat_label", "src", "rel", "dest", "name", "action", "note"}],
     "errors"}"""
    root = Path(root or root_dir())
    try:
        folder = company_dir(project, root)
        files = gather(Path(pdir), cats, hwpx_name)
    except NasError as e:
        return {"ok": False, "root": str(root), "folder": "", "items": [], "errors": [str(e)]}
    nas_ok = root.is_dir()
    decs = _decide_all([(src, _nas_dest(folder, root, cat, rel)) for cat, src, rel in files]) if nas_ok else [None] * len(files)
    items = []
    for i, ((cat, src, rel), dec) in enumerate(zip(files, decs)):
        dest = dec["dest"] if dec else _nas_dest(folder, root, cat, rel)
        items.append({"id": i, "cat": cat, "cat_label": CAT_LABEL[cat], "src": str(src), "rel": rel, "dest": str(dest),
                      "name": dest.name, "action": dec["action"] if dec else "", "note": dec["note"] if dec else ""})
    return {"ok": True, "root": str(root), "folder": str(folder), "nas_ok": nas_ok,
            "nas_error": "" if nas_ok else f"NAS 폴더에 닿지 못했습니다({root}). NAS 연결이나 기본 경로를 확인하십시오.",
            "items": items, "errors": []}


def _copy_new(src: Path, dest: Path) -> Path:
    """dest 가 없을 때만 만든다("xb"). 그사이 다른 사람이 같은 이름을 만들었으면 다음 이름으로 둔다."""
    dest.parent.mkdir(parents=True, exist_ok=True)       # 없는 폴더만 새로 만든다
    for _ in range(100):
        try:
            with open(src, "rb") as fi, open(dest, "xb") as fo:
                for chunk in iter(lambda: fi.read(1 << 20), b""):
                    fo.write(chunk)
            st = src.stat()
            os.utime(dest, (st.st_atime, st.st_mtime))
            return dest
        except FileExistsError:
            dest = _next_name(dest, set())
    raise NasError(f"넣을 이름을 정하지 못했습니다: {dest}")


def _inside(base: Path, p: Path) -> bool:
    b = os.path.normcase(os.path.abspath(base))
    try:
        return os.path.commonpath([b, os.path.normcase(os.path.abspath(p))]) == b
    except ValueError:                                     # 드라이브가 다르다
        return False


def _run(pdir: Path, base: Path, entries: list[tuple[dict, Path, str]], where: str) -> dict:
    """entries: (항목, 넣을 곳, 처리). base 밖은 거부한다."""
    copied, skipped, errors = [], [], []
    for it, dest, action in entries:
        src = Path(it["src"])
        if not _inside(base, dest):
            errors.append(f"정한 폴더 밖에는 넣지 않습니다: {dest}")
            continue
        if action == "skip":
            skipped.append({"src": str(src), "dest": str(dest)})
            continue
        if not src.is_file():
            errors.append(f"원본 파일이 없습니다: {src.name}")
            continue
        try:
            copied.append({"src": str(src), "dest": str(_copy_new(src, dest))})
        except (OSError, NasError) as e:
            errors.append(f"{src.name}: {e}")
    _log(Path(pdir), where, copied, skipped, errors)
    return {"ok": not errors, "copied": copied, "skipped": skipped, "errors": errors}


def put(pdir: Path, items: list[dict], root: Path | None = None, picks: list[int] | None = None) -> dict:
    """plan 의 items 를 NAS 에 복사한다(picks: 고른 id, None 이면 모두). 건너뛰기(skip) 항목은 복사하지 않는다.
    {"ok", "copied": [{"src", "dest"}], "skipped": [{"src", "dest"}], "errors", "folder"}. folder: 넣은(건너뛴) 파일이 든
    폴더의 공통 경로. 결과를 LOG_FILE 에 남긴다."""
    root = Path(root or root_dir())
    if not root.is_dir():
        return {"ok": False, "copied": [], "skipped": [], "errors": [f"NAS 폴더에 닿지 못했습니다({root}). NAS 연결을 확인하십시오."],
                "folder": ""}
    chosen = [it for it in items if picks is None or it["id"] in picks]
    r = _run(pdir, root, [(it, Path(it["dest"]), it.get("action", "copy")) for it in chosen], "NAS")
    return {**r, "folder": _common_folder([x["dest"] for x in r["copied"] + r["skipped"]])}


def _common_folder(dests: list[str]) -> str:
    """넣은 파일들이 든 폴더의 공통 경로(화면의 "<경로> 에 저장했습니다", 2026-11-30 사용자 요청). 없으면 빈 문자열."""
    parents = [os.path.dirname(d) for d in dests]
    if not parents:
        return ""
    try:
        return os.path.commonpath(parents)
    except ValueError:                                     # 드라이브가 다르다
        return parents[0]


def pc_list(project, items: list[dict], picks: list[int] | None = None) -> dict:
    """여러 파일을 브라우저에서 고른 폴더로 받을 때의 목록. 파일 내용은 pc_file 로 하나씩 받는다.

    2026-11-30 사용자 결정: 둘 이상이어도 zip 으로 묶지 않고 폴더로 받는다(브라우저가 폴더 선택 창을 띄우고 고른 곳에 쓴다).
    {"folder": "<업체명>_결과물_<yymmdd_HHMM>", "files": [{"id", "path"}], "errors"}. path 는 폴더 안의 "<분류 폴더>/<상대 경로>"
    (NAS 와 같은 분류 구조)이고, 겹치면 "이름 (2).확장자"로 둔다. 원본이 없는 파일은 빼고 errors 에 적는다. 남는 파일이 없으면 NasError."""
    chosen = [it for it in items if picks is None or it["id"] in picks]
    files = [it for it in chosen if Path(it["src"]).is_file()]
    errors = [f"원본 파일이 없습니다: {Path(it['src']).name}" for it in chosen if it not in files]
    if not files:
        raise NasError(" ".join(errors) or "다운로드할 파일을 하나 이상 선택하십시오.")
    taken, out = set(), []
    for it in files:
        path = f"{CAT_DIR[it['cat']]}/{it['rel']}"
        stem, dot, ext = path.rpartition(".") if "." in path.rsplit("/", 1)[-1] else (path, "", "")
        n = 2
        while path.casefold() in taken:
            path = f"{stem} ({n}){dot}{ext}"
            n += 1
        taken.add(path.casefold())
        out.append({"id": it["id"], "path": path})
    return {"folder": f"{safe_name(project.company) or '업체'}_결과물_{time.strftime('%y%m%d_%H%M')}", "files": out, "errors": errors}


def pc_file(pdir: Path, items: list[dict], fid: int, dest: str | None = None) -> tuple[str, bytes]:
    """목록(items)의 한 파일을 브라우저로 보낼 (파일 이름, 내용). 이름은 _pc_name(하위 폴더는 이름에 붙인다).
    dest: 기록에 남길 넣을 곳(폴더로 받을 때 화면이 보내는 "<폴더>/<path>", 없으면 파일 이름). 고객사 폴더의 LOG_FILE 에 남긴다.
    목록에 없거나 원본이 없으면 NasError."""
    it = next((x for x in items if x["id"] == fid), None)
    if it is None:
        raise NasError("선택한 파일이 목록에 없습니다. 목록을 다시 만든 뒤 하십시오.")
    src = Path(it["src"])
    if not src.is_file():
        err = f"원본 파일이 없습니다: {src.name}"
        _log(Path(pdir), "내려받기", [], [], [err])
        raise NasError(err)
    name = _pc_name(it["rel"])
    data = src.read_bytes()
    _log(Path(pdir), "내려받기", [{"src": str(src), "dest": dest or name}], [], [])
    return name, data


def download(pdir: Path, project, items: list[dict], picks: list[int] | None = None, base: Path | None = None) -> dict:
    """고른 항목을 이 PC 의 <내려받을 폴더>\\<업체명>\\ 한 폴더에 복사한다. 같은 이름 처리는 NAS 와 같다.
    {"ok", "folder", "copied", "skipped", "errors"}"""
    base = Path(base or download_dir())
    if not base.is_dir():
        return {"ok": False, "folder": "", "copied": [], "skipped": [], "errors": [f"내려받을 폴더가 없습니다({base})."]}
    company = safe_name(project.company) or "업체"
    folder = base / company
    chosen = [it for it in items if picks is None or it["id"] in picks]
    dests = [folder / _pc_name(it["rel"]) for it in chosen]
    decs = _decide_all(list(zip([Path(it["src"]) for it in chosen], dests)))
    r = _run(pdir, folder, [(it, d["dest"], d["action"]) for it, d in zip(chosen, decs)], "PC")
    return {**r, "folder": str(folder)}


def _log(pdir: Path, where: str, copied: list[dict], skipped: list[dict], errors: list[str]) -> None:
    """고객사 폴더의 LOG_FILE 에 한 줄씩 덧붙인다(시각, 넣은 곳 종류, 결과, 원본, 넣은 곳). NAS 에는 기록 파일을 두지 않는다
    (기존 파일을 고치지 않으므로)."""
    at = time.strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"{at}\t{where}\t넣음\t{Path(c['src']).name}\t{c['dest']}" for c in copied]
    lines += [f"{at}\t{where}\t건너뜀\t{Path(s['src']).name}\t{s['dest']}" for s in skipped]
    lines += [f"{at}\t{where}\t실패\t{e}\t" for e in errors]
    if lines:
        with open(Path(pdir) / LOG_FILE, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
