"""기획팀 라이브러리에서 설비 사진 고르기(milestones M7, roadmap 5.9 방안 C).

원천은 둘이고 둘 다 읽기만 한다.
1. 사진 폴더(기본: NAS 의 범례 생성기 images 폴더): 설비 이름별 폴더에 사진이 여러 장 있고(예: "데이터 수집장치/1.png"),
   폴더 밖에도 낱장 사진이 있다("PLC.png", "모바일1.png").
2. 아이콘 모음(기본: 사진 폴더에서 두 단계 위의 "아이콘모음.pptx", Figma "아이콘_모음" 섹션의 원본, 2026-11-24): 제목이 "아이콘"인
   쪽의 그림을 가장 가까운 이름표와 짝지어 "아이콘모음/<이름>/<쪽>-<번호>.png"로 보인다. 그림의 잘린 범위(PowerPoint 자르기)를 그대로 따른다.
설비 정보 창에서 목록을 보고 고르면 사진을 고객사 폴더로 복사한다(master_edit.set_equipment_image, 그림 올리기와 같은 함수).
양식 초안을 만들 때는 그림이 없는 설비에 이름이 같은 첫 그림을 자동으로 넣는다(fill_pictures).

- 위치: 환경변수 BPA_LIBRARY_DIR(없으면 LIBRARY_DIR), BPA_ICON_DECK(없으면 사진 폴더 기준 위치. 빈 값이면 쓰지 않는다).
- 순서: 설비 이름과 같은 이름(띄어쓰기 무시) -> 이름이 서로 포함되는 것 -> 나머지. 낱장 이름 끝의 번호("(1)", "1")와
  이름표의 괄호 설명("(데모센터)")은 떼고 견준다. 이름표가 여러 줄이면("클라우드 서버 / CLOUD SERVER") 어느 줄과 같아도 같은 이름이다.
설계: docs/layout_tool.md 4.8.
"""
from __future__ import annotations

import io
import os
import re
import zipfile
from pathlib import Path

from hwpx_doc import norm

LIBRARY_DIR = r"\\RoemKY\기획팀\2. 라이브러리\범례(생성기)\images"
ICON_DECK_NAME = "아이콘모음.pptx"          # 사진 폴더에서 두 단계 위(라이브러리 폴더)에 있다
ICON_PREFIX = "아이콘모음"                  # 아이콘 모음 그림의 경로 머리
ICON_TITLE = "아이콘"                       # 이 제목이 있는 쪽만 설비 아이콘 쪽으로 본다(화면 예시 쪽은 뺀다)
IMAGE_EXT = (".png", ".jpg", ".jpeg")
TAIL_NUM_RE = re.compile(r"\s*(\(\d+\)|\d+)$")
PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")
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
def list_library(name: str, root: Path | None = None) -> list[dict]:
    """라이브러리 사진 목록 [{"path": 라이브러리 기준 경로(/ 구분), "label": 견준 이름, "match": "exact"|"partial"|""}].
    사진 폴더 다음에 아이콘 모음을 둔다. 둘 다 쓸 수 없으면 LibraryError."""
    root = Path(root or library_root())
    deck = icon_deck(root)
    if not root.is_dir() and deck is None:
        raise LibraryError(f"라이브러리에 연결할 수 없습니다({root}). NAS 연결을 확인하십시오.")
    key = norm(name).casefold()
    out = []
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in IMAGE_EXT:
                continue
            rel = p.relative_to(root)
            label = _label(rel)
            out.append({"path": rel.as_posix(), "label": label, "match": _match(key, [label])})
    if deck is not None:
        out += [{"path": ic["path"], "label": ic["label"], "match": _match(key, ic["names"])} for ic in deck_icons(deck)]
    rank = {"exact": 0, "partial": 1, "": 2}
    return sorted(out, key=lambda x: rank[x["match"]])          # 같은 순위 안에서는 원천·경로 순서를 지킨다


def read_library(rel: str, root: Path | None = None) -> bytes:
    """라이브러리 사진 파일 내용. 라이브러리 밖을 가리키거나 그림 파일이 아니면 LibraryError."""
    base = Path(root or library_root())
    if rel.startswith(ICON_PREFIX + "/"):
        deck = icon_deck(base)
        icon = next((ic for ic in deck_icons(deck) if ic["path"] == rel), None) if deck is not None else None
        if icon is None:
            raise LibraryError(f"라이브러리 사진이 아닙니다: {rel}")
        return _deck_picture(deck, icon)
    root = base.resolve()
    p = (root / rel).resolve()
    if root not in p.parents or p.suffix.lower() not in IMAGE_EXT or not p.is_file():
        raise LibraryError(f"라이브러리 사진이 아닙니다: {rel}")
    return p.read_bytes()


# ---------- 그림 자동 채우기(양식 초안) ----------
def fill_pictures(pdir, root: Path | None = None) -> tuple[list[tuple[str, str]], list[str]]:
    """그림이 없는 설비에 라이브러리에서 이름이 같은(띄어쓰기 무시) 첫 그림을 넣는다(2026-11-24, 양식 초안을 만들 때 쓴다).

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

    def first_same(name: str):
        hit = next((it for it in list_library(name, root) if it["match"] == "exact"), None)
        return None if hit is None else (hit["path"], read_library(hit["path"], root))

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
