"""그림을 이미지 파일로 주고받기(2026-12-04 사용자 요청, docs/figure_image.md).

작업판의 "그림 ▾" 메뉴에서 지금 그림을 PNG 로 내려받고, 다른 도구로 고친 그림 파일을 올린다. 올린 그림은 사업계획서 반영 때
그 그림 자리에 자동 그림 대신 넣는다(사용자 결정 2026-12-04). "자동 그림으로 되돌리기"로 지우면 다시 도구가 그린다.
그림 키는 diagram_versions 와 같다("hw", "layout:<도면 id>", "collect:<도면 id>").
넣을 그림 고르기(2026-12-07 사용자 요청: 자동 그림과 올린 그림을 함께 관리): 올린 그림을 지우지 않고 사업계획서에 넣을 그림을
자동 그림(작업판)과 올린 그림 가운데에서 고른다(set_use). 자동 그림을 고르면 반영·다운로드는 자동 그림을 쓰고 올린 그림은 남는다.

파일: 업체 폴더의 figure_uploads/<키>.png(바탕을 흰색으로 채운 PNG)와 figure_uploads/index.json({키: {name, time, w, h, use}}).
use 가 없으면(전에 올린 그림) 올린 그림을 넣는다.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
from pathlib import Path

from PIL import Image

UPLOAD_DIR = "figure_uploads"
INDEX = "index.json"
MAX_BYTES = 50 * 1024 * 1024                   # 올릴 수 있는 그림 파일 크기
EXTS = (".png", ".jpg", ".jpeg", ".bmp")       # 받는 그림 형식(한글 문서에 넣는 그림과 같은 비트맵)


class UploadError(ValueError):
    pass


def _check_key(pdir, key: str) -> str:
    from diagram_versions import VersionError, _check_key as check
    try:
        check(pdir, key)
    except VersionError as e:
        raise UploadError(str(e)) from None
    return key


def _file(pdir, key: str) -> Path:
    return Path(pdir) / UPLOAD_DIR / (re.sub(r"[^0-9A-Za-z_-]", "_", key) + ".png")


def listing(pdir) -> dict:
    """올린 그림 목록 {키: {name, time, w, h, use}}. 파일이 없어진 항목은 뺀다. use: 사업계획서에 올린 그림을 넣는지(없으면 True)."""
    p = Path(pdir) / UPLOAD_DIR / INDEX
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: {**v, "use": v.get("use") is not False} for k, v in data.items() if isinstance(v, dict) and _file(pdir, k).is_file()}


def used(pdir, key: str) -> dict | None:
    """사업계획서에 넣기로 한 올린 그림의 목록 항목. 올린 그림이 없거나 자동 그림을 고른 그림이면 None."""
    item = listing(pdir).get(key) if pdir is not None else None
    return item if item and item["use"] else None


def set_use(pdir, key: str, use: bool) -> dict:
    """사업계획서에 넣을 그림을 고른다(use: True 면 올린 그림, False 면 자동 그림). 올린 그림은 지우지 않는다.
    올린 그림이 없으면 UploadError. 돌려주는 값은 목록의 그 항목."""
    _check_key(pdir, key)
    data = listing(pdir)
    if key not in data:
        raise UploadError("올린 그림이 없습니다.")
    data[key]["use"] = bool(use)
    _write_index(pdir, data)
    return data[key]


def _write_index(pdir, data: dict) -> None:
    p = Path(pdir) / UPLOAD_DIR / INDEX
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def save(pdir, key: str, filename: str, body: bytes) -> dict:
    """올린 그림 파일을 그 그림의 그림으로 둔다(전에 올린 것은 바꾼다). 돌려주는 값은 목록의 그 항목."""
    _check_key(pdir, key)
    if not body:
        raise UploadError("올린 파일이 비어 있습니다.")
    if len(body) > MAX_BYTES:
        raise UploadError(f"그림 파일이 너무 큽니다({MAX_BYTES // 2**20}MB까지).")
    if not filename.lower().endswith(EXTS):
        raise UploadError("그림 파일(PNG, JPG, BMP)을 올리십시오.")
    try:
        with Image.open(io.BytesIO(body)) as im:
            im.load()
            rgba = im.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError):
        raise UploadError("그림 파일을 읽지 못했습니다. PNG, JPG, BMP 파일인지 확인하십시오.") from None
    flat = Image.new("RGB", rgba.size, "white")          # 투명한 곳은 흰 바탕(문서의 그림과 같은 바탕)
    flat.paste(rgba, mask=rgba.getchannel("A"))
    f = _file(pdir, key)
    f.parent.mkdir(exist_ok=True)
    flat.save(f, "PNG")
    data = listing(pdir)
    data[key] = {"name": Path(filename).name, "time": time.strftime("%Y-%m-%d %H:%M"), "w": flat.width, "h": flat.height, "use": True}
    _write_index(pdir, data)           # 올리면 그 그림을 넣는다(자동 그림을 골라 두었어도)
    return data[key]


def remove(pdir, key: str) -> bool:
    """올린 그림을 지운다(자동 그림으로 되돌리기). 올린 그림이 없었으면 False."""
    data = listing(pdir)
    f = _file(pdir, key)
    had = key in data or f.is_file()
    f.unlink(missing_ok=True)
    data.pop(key, None)
    if had:
        _write_index(pdir, data)
    return had


def image(pdir, key: str) -> Image.Image | None:
    """사업계획서에 넣을 올린 그림. 없거나 자동 그림을 고른 그림이면 None(자동 그림을 그린다)."""
    if used(pdir, key) is None:
        return None
    with Image.open(_file(pdir, key)) as im:
        return im.convert("RGB")


def png_bytes(pdir, key: str) -> bytes | None:
    """화면의 작업판에 띄울 올린 그림(PNG 바이트). 없으면 None."""
    if key not in listing(pdir):
        return None
    return _file(pdir, key).read_bytes()


def state(pdir, key: str) -> dict | None:
    """그림 버전에 적을 올린 그림 {name, sha}(2026-12-04 사용자 요청: 올린 그림도 버전으로 불러온다). 없으면 None.
    sha 는 그림 내용의 해시라 같은 그림을 다시 올려도 같은 버전으로 본다. 자동 그림을 골랐으면 "use": False 도 적는다
    (올린 그림을 넣는 경우는 적지 않아, 전에 만든 버전과 같게 보인다)."""
    item = listing(pdir).get(key)
    if not item:
        return None
    out = {"name": item["name"], "sha": hashlib.sha256(_file(pdir, key).read_bytes()).hexdigest()[:16]}
    if not item["use"]:
        out["use"] = False
    return out


def put(pdir, key: str, name: str, png: bytes, use: bool = True) -> None:
    """버전에 남긴 올린 그림(PNG)을 지금 올린 그림으로 둔다(버전 복원). use: 그 버전에서 고른 넣을 그림."""
    f = _file(pdir, key)
    f.parent.mkdir(exist_ok=True)
    f.write_bytes(png)
    with Image.open(io.BytesIO(png)) as im:
        w, h = im.size
    data = listing(pdir)
    data[key] = {"name": name, "time": time.strftime("%Y-%m-%d %H:%M"), "w": w, "h": h, "use": bool(use)}
    _write_index(pdir, data)


def doc_note(pdir, key: str) -> str:
    """반영 알림에 붙일 말: 올린 그림을 넣으면 "올린 그림 '<파일 이름>'", 아니면 빈 글자."""
    item = used(pdir, key)
    return f"올린 그림 '{item['name']}'" if item else ""
