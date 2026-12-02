"""기획팀 라이브러리에서 설비 사진 고르기(milestones M7, roadmap 5.9 방안 C).

0. 아이콘 폴더(2026-11-30 사용자 결정, 있으면 이것만 쓴다): NAS 기본 경로의 "0. 공용 자료\\아이콘"(nas_store.root_dir 기준).
   파일 이름이 명칭이다. "데이터 수집장치.png", "데이터 수집장치 (2).png" 는 같은 설비의 다른 그림이다(한 폴더에 같은 이름을 둘 수 없으므로).
   아래 두 원천의 명칭과 그림을 export_icons 로 옮겨 담고(bpa.py icons), 사용자는 화면에서 명칭과 그림을 넣어 더한다(add_icon, 새 파일만).
   위치: 환경변수 BPA_ICON_DIR(빈 값이면 쓰지 않는다). 사진 폴더를 따로 정했으면(BPA_LIBRARY_DIR, 인자) 기본 위치는 쓰지 않는다.
아이콘 폴더가 없거나 비어 있으면 아래 두 원천을 쓴다. 둘 다 읽기만 한다.
1. 사진 폴더(기본: NAS 의 범례 생성기 images 폴더): 설비 이름별 폴더에 사진이 여러 장 있고(예: "데이터 수집장치/1.png"),
   폴더 밖에도 낱장 사진이 있다("PLC.png", "모바일1.png").
2. 아이콘 모음(기본: 사진 폴더에서 두 단계 위의 "아이콘모음.pptx", Figma "아이콘_모음" 섹션의 원본, 2026-11-24): 제목이 "아이콘"인
   쪽의 그림을 가장 가까운 이름표와 짝지어 "아이콘모음/<이름>/<쪽>-<번호>.png"로 보인다. 그림의 잘린 범위(PowerPoint 자르기)를 그대로 따른다.
3. 다른 고객사의 설비 그림(2026-12-02 사용자 요청: 라이브러리 창에 다른 고객사에서 쓴 그림이 나오지 않았다): 같은 작업 폴더의 다른
   고객사 폴더 images/ 에 있는 설비 그림을 "고객사/<폴더 이름>/<파일 이름>"으로 보인다(이름은 그 고객사의 설비 명칭, company 에 업체명).
   설비 정보 창의 목록과 읽기에만 쓴다(고객사 폴더 pdir 을 줄 때). 양식 초안의 자동 채우기·자주 쓰는 설비의 그림 고르기에는 쓰지 않는다.
설비 정보 창에서 목록을 보고 고르면 사진을 고객사 폴더로 복사한다(master_edit.set_equipment_image, 그림 올리기와 같은 함수).
양식 초안을 만들 때는 그림이 없는 설비에 이름이 같은 첫 그림을 자동으로 넣는다(fill_pictures).

- 위치: 환경변수 BPA_LIBRARY_DIR(없으면 LIBRARY_DIR), BPA_ICON_DECK(없으면 사진 폴더 기준 위치. 빈 값이면 쓰지 않는다).
- 순서: 설비 이름과 같은 이름(띄어쓰기 무시) -> 이름이 서로 포함되는 것 -> 나머지(이름이 비슷한 순서). 낱장 이름 끝의 번호("(1)", "1")와
  이름표의 괄호 설명("(데모센터)")은 떼고 견준다. 이름표가 여러 줄이면("클라우드 서버 / CLOUD SERVER") 어느 줄과 같아도 같은 이름이다.
설계: docs/layout_tool.md 4.8.
"""
from __future__ import annotations

import difflib
import hashlib
import io
import os
import re
import zipfile
import zlib
from pathlib import Path

from hwpx_doc import norm

LIBRARY_DIR = r"\\RoemKY\기획팀\2. 라이브러리\범례(생성기)\images"
ICON_DECK_NAME = "아이콘모음.pptx"          # 사진 폴더에서 두 단계 위(라이브러리 폴더)에 있다
ICON_PREFIX = "아이콘모음"                  # 아이콘 모음 그림의 경로 머리
ICON_TITLE = "아이콘"                       # 이 제목이 있는 쪽만 설비 아이콘 쪽으로 본다(화면 예시 쪽은 뺀다)
IMAGE_EXT = (".png", ".jpg", ".jpeg")
TAIL_NUM_RE = re.compile(r"\s*(\(\d+\)|\d+)$")
PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")
ICON_DIR_NAME = "아이콘"                     # NAS 기본 경로의 "0. 공용 자료" 아래
ICON_DIR_PREFIX = "아이콘"                   # 아이콘 폴더 그림의 경로 머리("아이콘/<파일 이름>")
COPY_TAIL_RE = re.compile(r"\s*\((\d+)\)$")   # "명칭 (2)": 같은 설비의 다른 그림
CLOSE_RATIO = 0.4                            # 찾기: 이름이 이만큼 비슷하면 보인다(서로 포함되면 늘 보인다)
COMPANY_PREFIX = "고객사"                    # 같은 작업 폴더의 다른 고객사 설비 그림("고객사/<폴더 이름>/<images 의 파일 이름>", 2026-12-02)
_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
       "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
_deck_cache: dict = {}                      # (경로, 고친 시각, 크기) -> 아이콘 목록


class LibraryError(ValueError):
    """화면에 그대로 보여 줄 수 있는 라이브러리 오류."""


def library_root() -> Path:
    return Path(os.environ.get("BPA_LIBRARY_DIR") or LIBRARY_DIR)


def icon_deck(root: Path | None = None) -> Path | None:
    """아이콘 모음 파일. 환경변수 BPA_ICON_DECK 가 있으면 그 값(빈 값이면 없음), 없으면 사진 폴더에서 두 단계 위. 파일이 없으면 None."""
    env = os.environ.get("BPA_ICON_DECK")
    if env is not None:
        p = Path(env) if env else None
    else:
        p = Path(root or library_root()).parent.parent / ICON_DECK_NAME
    try:
        return p if p is not None and p.is_file() else None
    except OSError:
        return None


def icon_dir(root_given: bool = False) -> Path | None:
    """아이콘 폴더. BPA_ICON_DIR 가 있으면 그 값(빈 값이면 없음). 사진 폴더를 따로 정했으면(root_given 또는 BPA_LIBRARY_DIR) 없음.
    그 밖에는 NAS 기본 경로(nas_store.root_dir, 화면에서 바꾼다)의 "0. 공용 자료\\아이콘". 폴더가 아니면 None."""
    env = os.environ.get("BPA_ICON_DIR")
    if env is not None:
        p = Path(env) if env else None
    elif root_given or os.environ.get("BPA_LIBRARY_DIR"):
        p = None
    else:
        import nas_store
        p = nas_store.root_dir() / nas_store.COMMON_DIR / ICON_DIR_NAME
    try:
        return p if p is not None and p.is_dir() else None
    except OSError:
        return None


def icon_label(stem: str) -> str:
    """아이콘 폴더 파일 이름의 명칭: 끝의 " (2)" 를 뗀다."""
    return COPY_TAIL_RE.sub("", stem).strip()


def _icon_files(folder: Path) -> list[Path]:
    try:
        return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXT and not p.name.startswith("~$")),
                      key=lambda p: (icon_label(p.stem).casefold(), _copy_no(p.stem), p.name))
    except OSError:
        return []


def _copy_no(stem: str) -> int:
    m = COPY_TAIL_RE.search(stem)
    return int(m.group(1)) if m else 1


def _label(rel: Path) -> str:
    """견줄 이름: 폴더 안 사진은 폴더 이름, 낱장은 파일 이름에서 끝 번호를 뗀 것."""
    return rel.parts[0] if len(rel.parts) > 1 else TAIL_NUM_RE.sub("", rel.stem)


def _match(key: str, names: list[str]) -> str:
    keys = [norm(n).casefold() for n in names if norm(n)]          # 영문 이름표는 대소문자를 가리지 않는다
    if key and key in keys:
        return "exact"
    return "partial" if key and any(k in key or key in k for k in keys) else ""


# ---------- 아이콘 모음(pptx) ----------
def _shapes(tree, rels: dict) -> tuple[list[dict], list[dict]]:
    """한 쪽의 그림과 이름표. 좌표는 쪽 기준(묶음 안의 것도 풀어서). 묶음 안의 글자는 아이콘의 일부("AP")라 이름표로 보지 않는다."""
    pics, labels = [], []

    def walk(el, tf, depth):
        a, b, c, d = tf
        for ch in el:
            tag = ch.tag.rsplit("}", 1)[-1]
            if tag == "grpSp":
                x = ch.find("p:grpSpPr/a:xfrm", _NS)
                if x is None or any(x.find(f"a:{k}", _NS) is None for k in ("off", "ext", "chOff", "chExt")):
                    walk(ch, tf, depth + 1)
                    continue
                off, ext, cho, che = (x.find(f"a:{k}", _NS) for k in ("off", "ext", "chOff", "chExt"))
                sx = int(ext.get("cx")) / max(1, int(che.get("cx")))
                sy = int(ext.get("cy")) / max(1, int(che.get("cy")))
                walk(ch, (a * sx, a * (int(off.get("x")) - int(cho.get("x")) * sx) + b,
                          c * sy, c * (int(off.get("y")) - int(cho.get("y")) * sy) + d), depth + 1)
            elif tag in ("pic", "sp"):
                x = ch.find("p:spPr/a:xfrm", _NS)
                if x is None or x.find("a:off", _NS) is None or x.find("a:ext", _NS) is None:
                    continue
                off, ext = x.find("a:off", _NS), x.find("a:ext", _NS)
                box = (a * int(off.get("x")) + b, c * int(off.get("y")) + d, a * int(ext.get("cx")), c * int(ext.get("cy")))
                if tag == "pic":
                    blip = ch.find(".//a:blip", _NS)
                    target = rels.get(blip.get(f"{{{_NS['r']}}}embed")) if blip is not None else None
                    if not target or not target.lower().endswith(IMAGE_EXT):
                        continue
                    sr = ch.find(".//a:srcRect", _NS)
                    crop = tuple(int(sr.get(k, 0)) / 100000 for k in "ltrb") if sr is not None else (0, 0, 0, 0)
                    pics.append({"box": box, "media": "ppt/" + target.replace("../", ""), "crop": crop})
                elif depth == 0:
                    lines = ["".join(t.text or "" for t in p.findall(".//a:t", _NS)).strip() for p in ch.findall(".//a:p", _NS)]
                    lines = [s for s in lines if s]
                    if lines:
                        labels.append({"box": box, "lines": lines})

    walk(tree.find("p:cSld/p:spTree", _NS), (1, 0, 1, 0), 0)
    return pics, labels


def _nearest_label(pic: dict, labels: list[dict]) -> dict | None:
    """그림과 짝인 이름표: 그림 바로 아래에 있고 가로로 가까운 것. 그림보다 위에 있는 이름표는 멀게 친다."""
    px, py, pw, ph = pic["box"]
    best, best_cost = None, None
    for lb in labels:
        lx, ly, lw, lh = lb["box"]
        dy = ly - (py + ph)
        dx = max(0.0, lx - (px + pw / 2), (px + pw / 2) - (lx + lw))
        cost = (dy if dy >= 0 else -dy * 3) + dx * 0.3
        if best_cost is None or cost < best_cost:
            best, best_cost = lb, cost
    return best


def deck_icons(deck: Path) -> list[dict]:
    """아이콘 모음의 그림 목록 [{"path", "label", "names", "media", "crop"}]. 같은 파일은 다시 읽지 않는다."""
    from lxml import etree

    st = deck.stat()
    key = (str(deck), st.st_mtime_ns, st.st_size)
    if key in _deck_cache:
        return _deck_cache[key]
    out = []
    try:
        with zipfile.ZipFile(deck) as z:
            names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
            for slide in sorted(names, key=lambda n: int(re.findall(r"\d+", n)[-1])):
                no = int(re.findall(r"\d+", slide)[-1])
                rel_name = f"ppt/slides/_rels/slide{no}.xml.rels"
                rels = {r.get("Id"): r.get("Target") for r in etree.fromstring(z.read(rel_name))} if rel_name in z.namelist() else {}
                pics, labels = _shapes(etree.fromstring(z.read(slide)), rels)
                if not any(lb["lines"] == [ICON_TITLE] for lb in labels):
                    continue
                labels = [lb for lb in labels if lb["lines"] != [ICON_TITLE]]
                for i, pic in enumerate(pics, 1):
                    lb = _nearest_label(pic, labels)
                    if lb is None:
                        continue
                    names_ = [PAREN_RE.sub("", s) or s for s in lb["lines"]]
                    if len(lb["lines"]) > 1:                     # 한 이름이 줄만 바뀐 경우("온도데이터 / 수집장치")
                        names_.append("".join(lb["lines"]))
                    label = re.sub(r'[\\/:*?"<>|]', " ", lb["lines"][0]).strip()
                    out.append({"path": f"{ICON_PREFIX}/{label}/{no}-{i}.png", "label": label, "names": names_,
                                "media": pic["media"], "crop": pic["crop"]})
    except (zipfile.BadZipFile, KeyError, OSError, etree.XMLSyntaxError) as e:
        raise LibraryError(f"아이콘 모음을 읽지 못했습니다({deck.name}): {e}") from e
    _deck_cache.clear()
    _deck_cache[key] = out
    return out


def _deck_picture(deck: Path, icon: dict) -> bytes:
    """아이콘 모음의 그림 한 장(PNG). PowerPoint 에서 자른 범위만 남긴다."""
    from PIL import Image

    with zipfile.ZipFile(deck) as z:
        raw = z.read(icon["media"])
    with Image.open(io.BytesIO(raw)) as im:
        im = im.convert("RGBA")
        l, t, r, b = icon["crop"]
        if any(icon["crop"]):
            box = (int(im.width * max(0, l)), int(im.height * max(0, t)),
                   int(im.width * (1 - max(0, r))), int(im.height * (1 - max(0, b))))
            if box[2] > box[0] and box[3] > box[1]:
                im = im.crop(box)
        buf = io.BytesIO()
        im.save(buf, "PNG")
    return buf.getvalue()


# ---------- 목록과 읽기 ----------
def _similar(key: str, names: list[str]) -> float:
    """이름이 비슷한 정도(0~1, 띄어쓰기·대소문자 무시). 여러 이름이면 가장 비슷한 것."""
    keys = [norm(n).casefold() for n in names if norm(n)]
    return max((difflib.SequenceMatcher(None, key, k).ratio() for k in keys), default=0.0) if key else 0.0


def _source_items(root: Path | None) -> list[dict]:
    """원천의 그림 [{"path", "label", "names"}]. 아이콘 폴더가 있고 그림이 있으면 그것만, 없으면 사진 폴더와 아이콘 모음.
    쓸 수 있는 원천이 없으면 LibraryError."""
    folder = icon_dir(root_given=root is not None)
    if folder is not None:
        files = _icon_files(folder)
        if files:
            # 견줄 이름: 명칭과, 끝의 괄호 설명을 뗀 명칭("온도모니터링(위젯)" -> "온도모니터링", 아이콘 모음 이름표와 같은 규칙)
            return [{"path": f"{ICON_DIR_PREFIX}/{p.name}", "label": icon_label(p.stem),
                     "names": [icon_label(p.stem), PAREN_RE.sub("", icon_label(p.stem)) or icon_label(p.stem)]} for p in files]
    root = Path(root or library_root())
    deck = icon_deck(root)
    if not root.is_dir() and deck is None:
        raise LibraryError(f"라이브러리에 연결할 수 없습니다({root}). NAS 연결을 확인하십시오.")
    out = []
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in IMAGE_EXT:
                continue
            rel = p.relative_to(root)
            label = _label(rel)
            out.append({"path": rel.as_posix(), "label": label, "names": [label]})
    if deck is not None:
        out += [{"path": ic["path"], "label": ic["label"], "names": ic["names"]} for ic in deck_icons(deck)]
    return out


def _company_items(pdir) -> list[dict]:
    """같은 작업 폴더의 다른 고객사 설비 그림 [{"path": "고객사/<폴더 이름>/<파일 이름>", "label": 설비 명칭, "names", "company": 업체명}].
    설비 마스터(project.json)의 image 가 그 고객사 폴더의 images/ 안 파일을 가리키는 것만(폴더 이름 순, 마스터의 설비 순서).
    읽지 못하는 고객사는 건너뛴다."""
    from equipment import Project
    from master_edit import IMAGE_DIR

    pdir = Path(pdir).resolve()
    try:
        dirs = sorted(p for p in pdir.parent.iterdir() if p.is_dir() and p.resolve() != pdir and (p / "project.json").is_file())
    except OSError:
        return []
    out, seen = [], set()
    for d in dirs:
        try:
            prj = Project.load(d / "project.json")
        except (ValueError, KeyError, TypeError, OSError):
            continue
        for e in prj.equipment:
            rel = str(e.image or "").replace("\\", "/")
            name = rel.rsplit("/", 1)[-1]
            if rel != f"{IMAGE_DIR}/{name}" or Path(name).suffix.lower() not in IMAGE_EXT or not (d / IMAGE_DIR / name).is_file():
                continue
            path = f"{COMPANY_PREFIX}/{d.name}/{name}"
            if path not in seen and norm(e.name):
                seen.add(path)
                out.append({"path": path, "label": e.name, "names": [e.name], "company": prj.company or d.name})
    return out


def list_library(name: str, root: Path | None = None, close_only: bool = False, pdir=None) -> list[dict]:
    """라이브러리 사진 목록 [{"path": 라이브러리 기준 경로(/ 구분), "label": 견준 이름, "match": "exact"|"partial"|"", "score", "company"}].
    순서: 같은 이름 -> 서로 포함되는 이름 -> 나머지. 같은 순위 안에서는 이름이 비슷한 순서(같으면 원천·경로 순서, 다른 고객사 그림은 뒤).
    close_only(찾기): 같거나 포함되거나 비슷한 정도가 CLOSE_RATIO 이상인 것만.
    pdir(지금 고객사 폴더)를 주면 같은 작업 폴더의 다른 고객사 설비 그림도 넣는다(company 에 업체명, 라이브러리 그림은 "").
    쓸 수 있는 원천이 없으면 LibraryError(다른 고객사 그림이 있으면 그것만 돌려준다)."""
    key = norm(name).casefold()
    try:
        items = _source_items(root)
    except LibraryError:
        items = _company_items(pdir) if pdir is not None else []
        if not items:
            raise
    else:
        if pdir is not None:
            items = items + _company_items(pdir)
    out = []
    for it in items:
        m, s = _match(key, it["names"]), _similar(key, it["names"])
        if close_only and key and not m and s < CLOSE_RATIO:
            continue
        out.append({"path": it["path"], "label": it["label"], "match": m, "score": round(s, 3), "company": it.get("company", "")})
    rank = {"exact": 0, "partial": 1, "": 2}
    return sorted(out, key=lambda x: (rank[x["match"]], -x["score"]))    # sorted 는 안정 정렬: 같으면 원천 순서


def pick_same(name: str, seed: str, root: Path | None = None) -> str | None:
    """이름이 같은 그림 중 하나의 경로. 무작위로 고르되 seed(고객사 폴더 이름)와 이름이 같으면 늘 같은 그림이다
    (2026-11-30 사용자: "명칭과 일치하면 일치하는 이미지 중에서 무작위로", equipment_presets 와 같은 방식). 없으면 None."""
    hits = [it["path"] for it in list_library(name, root) if it["match"] == "exact"]
    if not hits:
        return None
    return hits[zlib.crc32((seed + "|" + norm(name).casefold()).encode("utf-8")) % len(hits)]


def read_library(rel: str, root: Path | None = None, pdir=None) -> bytes:
    """라이브러리 사진 파일 내용. 라이브러리 밖을 가리키거나 그림 파일이 아니면 LibraryError.
    pdir(지금 고객사 폴더)를 주면 "고객사/<폴더 이름>/<파일 이름>"(다른 고객사 설비 그림, _company_items)도 읽는다:
    같은 작업 폴더에 있는 다른 고객사 폴더(project.json 이 있는 것)의 images/ 바로 아래 그림 파일만."""
    if pdir is not None and rel.startswith(COMPANY_PREFIX + "/"):
        from master_edit import IMAGE_DIR
        parts = rel.split("/")
        here = Path(pdir).resolve()
        folder = here.parent / parts[1] if len(parts) == 3 and parts[1] not in ("", ".", "..") and "\\" not in rel else None
        p = folder / IMAGE_DIR / parts[2] if folder is not None and parts[2] not in ("", ".", "..") else None
        if (p is None or folder.resolve().parent != here.parent or folder.resolve() == here or not (folder / "project.json").is_file()
                or p.resolve().parent != (folder / IMAGE_DIR).resolve() or p.suffix.lower() not in IMAGE_EXT or not p.is_file()):
            raise LibraryError(f"라이브러리 이미지가 아닙니다: {rel}")
        return p.read_bytes()
    base = Path(root or library_root())
    if rel.startswith(ICON_DIR_PREFIX + "/"):
        folder = icon_dir(root_given=root is not None)
        name = rel[len(ICON_DIR_PREFIX) + 1:]
        p = folder / name if folder is not None and "/" not in name and "\\" not in name else None
        if p is None or p.suffix.lower() not in IMAGE_EXT or not p.is_file():
            raise LibraryError(f"라이브러리 이미지가 아닙니다: {rel}")
        return p.read_bytes()
    if rel.startswith(ICON_PREFIX + "/"):
        deck = icon_deck(base)
        icon = next((ic for ic in deck_icons(deck) if ic["path"] == rel), None) if deck is not None else None
        if icon is None:
            raise LibraryError(f"라이브러리 이미지가 아닙니다: {rel}")
        return _deck_picture(deck, icon)
    root = base.resolve()
    p = (root / rel).resolve()
    if root not in p.parents or p.suffix.lower() not in IMAGE_EXT or not p.is_file():
        raise LibraryError(f"라이브러리 이미지가 아닙니다: {rel}")
    return p.read_bytes()


# ---------- 그림 자동 채우기(양식 초안) ----------
def fill_pictures(pdir, root: Path | None = None) -> tuple[list[tuple[str, str]], list[str]]:
    """그림이 없는 설비에 라이브러리에서 이름이 같은(띄어쓰기 무시) 그림을 넣는다(2026-11-24, 양식 초안을 만들 때 쓴다).
    이름이 같은 그림이 여럿이면 그중 무작위 하나다(고객사마다 고정, pick_same, 2026-11-30).

    기준정보의 설비: 그림을 고객사 폴더의 images/<식별자>.<확장자> 로 복사하고 기준정보에 적는다(라이브러리에서 고르기와 같은 결과).
    수집 구성의 자유 글자 장치(PLC, 기준정보에 없는 대상 설비·사무실 기기·상위 시스템): collection.json 의 pictures 에 적는다.
    이름이 일부만 같은 그림은 넣지 않는다. 그림이 이미 있는 것은 그대로 둔다. 바꾸기 전에 사본을 한 번 남긴다.
    돌려주는 값: (넣은 것 [(명칭, 라이브러리 경로)], 같은 이름의 그림이 없어 넣지 못한 기준정보 설비 명칭).
    채울 것이 있는데 라이브러리에 연결할 수 없으면 LibraryError.
    """
    from collection import COLLECTION_FILE, free_names, load_collection, picture_file_name, save_collection
    from diagrams import picture_of
    from master_edit import IMAGE_DIR, _load, backup_master, save_master

    pdir = Path(pdir)
    prj = _load(pdir)

    def absent(p) -> bool:
        return p is None or not Path(p).is_file()

    todo = [e for e in prj.equipment if absent(prj.image_path(e))]
    has_col = (pdir / COLLECTION_FILE).exists()
    col = load_collection(pdir) if has_col else None
    free = [n for n in free_names(prj, col) if absent(picture_of(prj, col, n))] if col else []
    if not todo and not free:
        return [], []

    def first_same(name: str):                       # 이름이 같은 그림 중 무작위 하나(고객사마다 고정, pick_same)
        path = pick_same(name, pdir.name, root)
        return None if path is None else (path, read_library(path, root))

    picked = [(e, first_same(e.name)) for e in todo]
    left = [e.name for e, hit in picked if hit is None]
    picked = [(e, hit) for e, hit in picked if hit is not None]
    picked_free = [(n, hit) for n, hit in ((n, first_same(n)) for n in free) if hit is not None]
    filled = []
    if picked or picked_free:
        backup_master(pdir, "그림 자동 채우기")
        folder = pdir / IMAGE_DIR
        folder.mkdir(exist_ok=True)
    for e, (rel, body) in picked:
        name = f"{e.id}{Path(rel).suffix.lower()}"
        (folder / name).write_bytes(body)
        e.image = f"{IMAGE_DIR}/{name}"              # 프로젝트 폴더 기준 상대 경로
        filled.append((e.name, rel))
    if picked:
        save_master(pdir, prj)
    for n, (rel, body) in picked_free:
        name = picture_file_name(n, Path(rel).suffix.lower())
        (folder / name).write_bytes(body)
        col.setdefault("pictures", {})[n] = f"{IMAGE_DIR}/{name}"
        filled.append((n, rel))
    if picked_free:
        save_collection(pdir, col)
    return filled, left


# ---------- 아이콘 폴더에 더하기(2026-11-30 사용자 결정: 새 파일만, 같은 명칭은 "명칭 (2)") ----------
def icon_name(name: str) -> str:
    """명칭을 파일 이름으로 쓸 수 있게: 쓸 수 없는 글자는 띄어쓰기로, 끝의 " (2)" 꼴과 점·공백은 뗀다."""
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(name or ""))
    s = re.sub(r"\s+", " ", icon_label(s)).strip().rstrip(". ")
    return s


def _free_path(folder: Path, label: str, ext: str, taken: set[str]) -> Path:
    """"명칭.확장자", 있으면 "명칭 (2).확장자", "명칭 (3)..." 중 비어 있는 것(확장자가 달라도 같은 줄기는 쓰지 않는다)."""
    stems = {p.stem.casefold() for p in _icon_files(folder)} | taken
    n = 1
    while True:
        stem = label if n == 1 else f"{label} ({n})"
        if stem.casefold() not in stems:
            return folder / f"{stem}{ext}"
        n += 1


def _write_new(path: Path, body: bytes) -> Path:
    """없을 때만 만든다("xb"). 그사이 같은 이름이 생겼으면 다음 번호로."""
    for _ in range(100):
        try:
            with open(path, "xb") as f:
                f.write(body)
            return path
        except FileExistsError:
            path = _free_path(path.parent, icon_label(path.stem), path.suffix, set())
    raise LibraryError(f"넣을 이름을 정하지 못했습니다: {path.name}")


def _image_ext(filename: str, body: bytes) -> str:
    from PIL import Image
    ext = Path(filename or "").suffix.lower()
    if ext not in IMAGE_EXT:
        raise LibraryError("PNG·JPG 이미지만 추가할 수 있습니다.")
    try:
        with Image.open(io.BytesIO(body)) as im:
            im.verify()
    except Exception as e:                       # PIL 은 형식마다 다른 오류를 낸다
        raise LibraryError(f"그림 파일을 읽지 못했습니다: {e}") from e
    return ".jpg" if ext == ".jpeg" else ext


def add_icon(name: str, filename: str, body: bytes, folder: Path | None = None) -> dict:
    """사용자가 명칭과 그림을 넣어 아이콘 폴더에 더한다. 같은 명칭이 있으면 "명칭 (2)"로 둔다(같은 설비의 다른 그림).
    기존 파일은 덮어쓰지 않는다. 돌려주는 값: {"path": "아이콘/<파일 이름>", "label", "file"}."""
    label = icon_name(name)
    if not label:
        raise LibraryError("명칭을 넣으십시오.")
    folder = Path(folder) if folder is not None else icon_dir()
    if folder is None or not folder.is_dir():
        raise LibraryError("아이콘 폴더에 닿지 못했습니다. NAS 연결이나 NAS 기본 경로를 확인하십시오.")
    ext = _image_ext(filename, body)
    for p in _icon_files(folder):                # 같은 명칭에 같은 그림이 이미 있으면 더하지 않는다
        if icon_label(p.stem).casefold() == label.casefold() and p.read_bytes() == body:
            raise LibraryError(f"같은 그림이 이미 있습니다: {p.name}")
    path = _write_new(_free_path(folder, label, ext, set()), body)
    return {"path": f"{ICON_DIR_PREFIX}/{path.name}", "label": label, "file": str(path)}


def export_icons(dest: Path, root: Path | None = None, apply: bool = False) -> dict:
    """사진 폴더와 아이콘 모음의 명칭·그림을 아이콘 폴더(dest)에 "명칭.확장자"로 옮겨 담는다(아이콘 모음 그림은 PNG).
    같은 명칭에 같은 그림이 이미 있으면 건너뛰고, 같은 명칭의 다른 그림은 "명칭 (2)"로 둔다. 기존 파일은 고치지 않는다.
    apply 가 거짓이면 목록만 만든다. 돌려주는 값: {"items": [{"src", "label", "name", "action": "copy"|"skip"}], "copied"}."""
    dest = Path(dest)
    if not dest.is_dir():
        raise LibraryError(f"아이콘 폴더가 없습니다({dest}).")
    root = Path(root or library_root())
    deck = icon_deck(root)
    sources: list[tuple[str, str, object]] = []             # (원천 경로, 명칭, 읽기)
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in IMAGE_EXT:
                sources.append((p.relative_to(root).as_posix(), _label(p.relative_to(root)), p))
    if deck is not None:
        sources += [(ic["path"], ic["label"], ic) for ic in deck_icons(deck)]
    if not sources:
        raise LibraryError(f"옮겨 담을 그림이 없습니다({root}).")
    have: dict[str, set[str]] = {}                          # 명칭 -> 이미 있는 그림의 해시
    for p in _icon_files(dest):
        have.setdefault(icon_label(p.stem).casefold(), set()).add(hashlib.sha256(p.read_bytes()).hexdigest())
    items, taken, copied = [], set(), 0
    for src, label, ref in sources:
        label = icon_name(label)
        if not label:
            continue
        body = ref.read_bytes() if isinstance(ref, Path) else _deck_picture(deck, ref)
        ext = ".png" if not isinstance(ref, Path) else (".jpg" if ref.suffix.lower() == ".jpeg" else ref.suffix.lower())
        digest = hashlib.sha256(body).hexdigest()
        seen = have.setdefault(label.casefold(), set())
        if digest in seen:
            items.append({"src": src, "label": label, "name": "", "action": "skip"})
            continue
        path = _free_path(dest, label, ext, taken)
        taken.add(path.stem.casefold())
        seen.add(digest)
        if apply:
            path = _write_new(path, body)
            copied += 1
        items.append({"src": src, "label": label, "name": path.name, "action": "copy"})
    return {"items": items, "copied": copied}

# ---------- 자주 쓰는 설비(설비 추가 창의 명칭 목록, 2026-11-27 시연 회의) ----------
def equipment_presets(pdir, root: Path | None = None) -> dict:
    """설비 추가 창의 명칭 ▼ 목록. 고르면 한 번에 값과 그림이 채워진다(2026-11-27 시연 회의: "클릭 한 번이면 끝나게").

    - 이름: 같은 작업 폴더의 다른 고객사에서 쓴 H/W 설비(쓴 고객사 수가 많은 것 먼저)와 라이브러리 사진의 이름.
    - values: 다른 고객사에서 쓴 값(구분, 모델명, 단가, 제조사, 규격). 여러 곳에서 썼으면 가장 최근에 고친 고객사의 값. 라이브러리에만 있으면 None.
    - sources: 값을 가져올 수 있는 고객사 [{"company": 업체명, "values"}] (최근에 고친 고객사 먼저, 값이 같은 고객사는 앞의 것 하나만).
      값이 서로 다른 고객사가 여럿이면 화면이 어느 고객사의 값을 쓸지 고르게 한다(2026-12-02 사용자 요청). 라이브러리에만 있으면 [].
    - pick: 이름이 같은 라이브러리 사진 중 하나. 고객사마다 무작위로 고르되 같은 고객사에서는 늘 같은 사진이다(고객사 폴더 이름과 설비 이름으로 정한다,
      "한 사업에서는 같은 그림, 처음 고를 때는 무작위"). 이름이 같은 사진이 없으면 None.
    돌려주는 값: {"items": [{"name", "count", "values", "pick", "pictures"}], "library_error": 라이브러리에 닿지 못한 이유 또는 ""}.
    """
    import zlib
    from equipment import Project

    pdir = Path(pdir)
    used: dict[str, dict] = {}
    for d in sorted(p for p in pdir.parent.iterdir() if p.is_dir() and p != pdir and (p / "project.json").is_file()):
        try:
            prj = Project.load(d / "project.json")
        except (ValueError, KeyError, TypeError, OSError):
            continue
        when = (d / "project.json").stat().st_mtime
        for e in prj.hw_items:
            k = norm(e.name).casefold()
            if not k:
                continue
            u = used.setdefault(k, {"name": e.name, "companies": set(), "when": -1.0, "values": None, "all": []})
            u["companies"].add(d.name)
            values = {"group": e.group, "subgroup": e.subgroup, "model": e.model, "unit_price": e.unit_price, "maker": e.maker, "spec": e.spec}
            u["all"].append((when, prj.company or d.name, values))
            if when > u["when"]:
                u["when"], u["name"], u["values"] = when, e.name, values
    pics: dict[str, dict] = {}
    error = ""
    try:
        for it in list_library("", root):
            k = norm(it["label"]).casefold()
            if k:
                pics.setdefault(k, {"name": it["label"], "paths": []})["paths"].append(it["path"])
    except LibraryError as e:
        error = str(e)
    items = []
    for k in list(used) + [k for k in pics if k not in used]:
        u, p = used.get(k), pics.get(k)
        paths = p["paths"] if p else []
        pick = paths[zlib.crc32((pdir.name + "|" + k).encode("utf-8")) % len(paths)] if paths else None
        sources = []
        for _, company, values in sorted(u["all"], key=lambda x: -x[0]) if u else []:   # sorted 는 안정 정렬: 같은 시각이면 폴더 순서
            if all(s["values"] != values for s in sources):
                sources.append({"company": company, "values": values})
        items.append({"name": u["name"] if u else p["name"], "count": len(u["companies"]) if u else 0,
                      "values": u["values"] if u else None, "sources": sources, "pick": pick, "pictures": len(paths)})
    items.sort(key=lambda x: -x["count"])                       # 쓴 고객사가 많은 것 먼저(같으면 위의 순서: 쓴 설비, 라이브러리)
    return {"items": items, "library_error": error}
