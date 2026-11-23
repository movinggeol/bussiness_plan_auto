"""그림 속 설비명 대조(milestones M6, 2026-11-23).

도구가 그리지 않은 2.1 HW 구성도 그림과 범례 그림의 글자를 Windows 내장 OCR(ocr_win.ps1, 한국어, 새 설치 없음)로 읽어,
2.2 도입장비(범례에 넣는 H/W 설비)가 그림에 보이지 않으면 알린다. 저장소 규칙: 2.2 도입장비는 2.1 HW 구성도·2.3 설치 위치도와 같아야 한다.
도구가 그린 그림(표시 bpa:hw, bpa:legend)은 기준정보로 그렸으므로 읽지 않는다. 설치 위치도는 번호만 있어 읽지 않는다.

- 글자 인식은 틀릴 수 있으므로 결과는 "확인 필요" 알림으로만 쓴다. 이름은 띄어쓰기를 무시하고, 한두 글자가 틀려도 같은 이름으로 본다.
- 설비명을 하나도 읽지 못한 그림은 번호·아이콘으로 그린 그림(이름은 범례에만, 예: 메딕 2.1)으로 보고 대조하지 않는다.
- 읽은 글은 그림 파일 내용의 해시로 고객사 폴더 out/ocr_cache.json 에 남겨 같은 그림을 다시 읽지 않는다(지워도 다시 만든다).
- OCR 을 쓸 수 없는 PC(한국어 인식기 없음 등)에서는 대조하지 않고 한 줄로 알린다.
설계: docs/picture_check.md
"""
from __future__ import annotations

import difflib
import hashlib
import io
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from hwpx_doc import norm

SCRIPT = Path(__file__).resolve().parent / "ocr_win.ps1"
CACHE = "out/ocr_cache.json"
MIN_SIDE = 2000          # 이보다 작은 그림은 키워서 읽는다(작은 글자 인식률)
MATCH_RATIO = 0.8        # 글자 인식 오류를 감안한 이름 일치 기준
_SEEN: dict[str, str] = {}   # 이 실행에서 실제 OCR 로 읽은 글(그림 해시 -> 글)


class OcrError(RuntimeError):
    """글자 인식을 할 수 없다."""


def flatten(payload: bytes) -> bytes:
    """그림을 흰 바탕 PNG 로 만든다(투명 바탕은 OCR 에서 검게 읽힌다). 작은 그림은 키운다."""
    with Image.open(io.BytesIO(payload)) as src:
        im = src.convert("RGBA")
    out = Image.new("RGB", im.size, "white")
    out.paste(im, mask=im.split()[3])
    k = MIN_SIDE / max(out.size)
    if k > 1:
        out = out.resize((int(out.width * k), int(out.height * k)), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def run_ocr(png: bytes) -> str:
    """Windows OCR 로 글자를 읽는다(줄마다 한 줄). 실패하면 OcrError."""
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "pic.png"
        p.write_bytes(png)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Path", str(p)],
                           capture_output=True, timeout=180)
    if r.returncode != 0:
        raise OcrError((r.stderr.decode("utf-8", "replace") or "알 수 없는 오류").strip().splitlines()[0][:200])
    return r.stdout.decode("utf-8", "replace")


def ocr_text(payload: bytes, project_dir: str | Path | None = None, ocr=run_ocr) -> str:
    """그림 파일 내용의 글자. project_dir 를 주면 out/ocr_cache.json 에 남겨 다시 쓴다."""
    key = hashlib.sha1(payload).hexdigest()
    if ocr is run_ocr and key in _SEEN:          # 같은 실행 안에서 읽은 그림(시험·반영 창을 여러 번 열 때)
        return _SEEN[key]
    cache_file = Path(project_dir) / CACHE if project_dir else None
    cache = {}
    if cache_file and cache_file.exists():
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except ValueError:
            cache = {}
    if key in cache:
        return cache[key]
    text = ocr(flatten(payload))
    if ocr is run_ocr:
        _SEEN[key] = text
    if cache_file:
        cache[key] = text
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return text


def contains_name(text: str, name: str) -> bool:
    """글자 인식 결과에 설비명이 있는지: 띄어쓰기·줄바꿈 무시, 한두 글자 오인식 허용(같은 길이 구간과의 유사도)."""
    t, n = norm(text), norm(name)
    if not n or n in t:
        return bool(n)
    if len(n) < 3:
        return False
    best = max((difflib.SequenceMatcher(None, t[i:i + len(n)], n).ratio() for i in range(max(1, len(t) - len(n) + 1))),
               default=0.0)
    return best >= MATCH_RATIO


def picture_findings(doc, prj, project_dir=None, ocr=run_ocr) -> list[str]:
    """도구가 그리지 않은 2.1 HW 구성도 그림과 범례 그림에 2.2 도입장비(범례 대상 설비) 이름이 보이는지 대조한다."""
    from diagrams import HW_TAG
    from form_config import heading
    from legend import find_legend_picture, legend_items
    names = [e.name for e in legend_items(prj)]
    if not names:
        return []
    targets = []
    if doc.find_picture(HW_TAG) is None:
        pics = [x for x in doc.pictures_in_section(heading(doc, "hw")) if not x[3].split("\n", 1)[0].startswith("bpa:")]
        targets += [(f"2.1 HW 구성도 그림({href})", href) for _, _, href, _ in pics[:1]]
    lg = find_legend_picture(doc)
    if lg is not None and lg[3] != "표시":
        targets.append((f"범례 그림({lg[2]})", lg[2]))
    out = []
    for label, href in targets:
        try:
            text = ocr_text(doc.data[href], project_dir, ocr)
        except (OcrError, OSError, subprocess.SubprocessError) as e:
            return [f"[그림] 그림 글자를 읽지 못해 그림 속 설비명을 대조하지 않았습니다: {e}"]
        if not norm(text):
            out.append(f"[그림] {label}에서 글자를 읽지 못했습니다")
            continue
        missing = [n for n in names if not contains_name(text, n)]
        if len(missing) == len(names):       # 이름을 하나도 읽지 못함: 번호·아이콘으로 그린 그림(이름은 범례에만)으로 보고 대조하지 않는다
            continue
        for n in missing:
            words = n.split()
            core = " ".join(words[1:]) if len(words) > 1 else ""
            hint = (f". 그림에 '{core}'은(는) 있습니다(표기 차이인지 확인)" if core and len(norm(core)) >= 3
                    and contains_name(text, core) else "")
            out.append(f"[그림] {label}에 '{n}'이(가) 보이지 않습니다(글자 인식 결과, 확인 필요){hint}")
    return out
