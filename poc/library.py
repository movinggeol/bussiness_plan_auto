"""기획팀 라이브러리에서 설비 사진 고르기(milestones M7, roadmap 5.9 방안 C).

라이브러리(기본: NAS 의 범례 생성기 images 폴더)는 설비 이름별 폴더에 사진이 여러 장 있고(예: "데이터 수집장치/1.png"),
폴더 밖에도 낱장 사진이 있다("PLC.png", "모바일1.png"). 설비 정보 창에서 목록을 보고 고르면 사진을 고객사 폴더로 복사한다
(master_edit.set_equipment_image, 그림 올리기와 같은 함수). 라이브러리는 읽기만 한다.

- 위치: 환경변수 BPA_LIBRARY_DIR, 없으면 LIBRARY_DIR.
- 순서: 설비 이름과 같은 폴더(띄어쓰기 무시) -> 이름이 서로 포함되는 폴더·낱장 -> 나머지. 낱장 이름 끝의 번호("(1)", "1")는 떼고 견준다.
설계: docs/layout_tool.md 4.8.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from hwpx_doc import norm

LIBRARY_DIR = r"\\RoemKY\기획팀\2. 라이브러리\범례(생성기)\images"
IMAGE_EXT = (".png", ".jpg", ".jpeg")
TAIL_NUM_RE = re.compile(r"\s*(\(\d+\)|\d+)$")


class LibraryError(ValueError):
    """화면에 그대로 보여 줄 수 있는 라이브러리 오류."""


def library_root() -> Path:
    return Path(os.environ.get("BPA_LIBRARY_DIR") or LIBRARY_DIR)


def _label(rel: Path) -> str:
    """견줄 이름: 폴더 안 사진은 폴더 이름, 낱장은 파일 이름에서 끝 번호를 뗀 것."""
    return rel.parts[0] if len(rel.parts) > 1 else TAIL_NUM_RE.sub("", rel.stem)


def list_library(name: str, root: Path | None = None) -> list[dict]:
    """라이브러리 사진 목록 [{"path": 라이브러리 기준 경로(/ 구분), "label": 견준 이름, "match": "exact"|"partial"|""}].
    라이브러리에 연결할 수 없으면 LibraryError."""
    root = Path(root or library_root())
    if not root.is_dir():
        raise LibraryError(f"라이브러리에 연결할 수 없습니다({root}). NAS 연결을 확인하십시오.")
    key = norm(name)
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXT:
            continue
        rel = p.relative_to(root)
        label = _label(rel)
        lk = norm(label)
        match = "exact" if key and lk == key else "partial" if key and lk and (lk in key or key in lk) else ""
        out.append({"path": rel.as_posix(), "label": label, "match": match})
    rank = {"exact": 0, "partial": 1, "": 2}
    return sorted(out, key=lambda x: rank[x["match"]])          # 같은 순위 안에서는 경로 순서를 지킨다


def read_library(rel: str, root: Path | None = None) -> bytes:
    """라이브러리 사진 파일 내용. 라이브러리 밖을 가리키거나 그림 파일이 아니면 LibraryError."""
    root = Path(root or library_root()).resolve()
    p = (root / rel).resolve()
    if root not in p.parents or p.suffix.lower() not in IMAGE_EXT or not p.is_file():
        raise LibraryError(f"라이브러리 사진이 아닙니다: {rel}")
    return p.read_bytes()
