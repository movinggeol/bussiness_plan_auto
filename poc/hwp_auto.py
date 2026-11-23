"""한글 자동화 호출(변환·PDF 출력)과 PDF 쪽 번호 찾기.

한글 2024 는 32비트이므로 32비트 PowerShell 로 hwp_com.ps1 을 실행한다(보안 승인 모듈 등록 필요, README 참고).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pymupdf

from hwpx_doc import norm

PS32 = r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
SCRIPT = Path(__file__).resolve().parent / "hwp_com.ps1"
FOOTER_RE = re.compile(r"^\s*-\s*(\d+)\s*-\s*$", re.M)   # 바닥글 한 줄 전체가 '- 64 -'


def hwp_convert(src: str | Path, dst: str | Path, fmt: str = "PDF", timeout: int = 240) -> None:
    """한글로 src 를 열어 dst 로 저장한다(fmt: PDF, HWPX, HWP). 실패하면 RuntimeError."""
    cmd = [PS32, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Action", "convert",
           "-In", str(Path(src).resolve()), "-Out", str(Path(dst).resolve()), "-Format", fmt]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"한글 변환 시간 초과({timeout}초): {src}") from e
    if "SAVE=True" not in r.stdout:
        raise RuntimeError(f"한글 변환 실패: {src}\n{r.stdout}\n{r.stderr}")


def printed_pages(pdf: str | Path, headings: dict[str, str]) -> dict[str, str]:
    """제목 글자 -> 인쇄된 쪽 번호(바닥글 '- 64 -'). headings: {표시 이름: 제목 전체 글자}.

    제목 글자는 띄어쓰기 없이 쪽 본문에서 찾는다. 바닥글에 번호가 없으면 PDF 쪽 순서를 'PDF n' 으로 돌려준다.
    """
    out = {}
    with pymupdf.open(str(pdf)) as doc:
        texts = [doc[i].get_text() for i in range(doc.page_count)]
    flat = [norm(t) for t in texts]
    for label, heading in headings.items():
        key = norm(heading)
        for i, t in enumerate(flat):
            if key and key in t:
                m = FOOTER_RE.search(texts[i])
                out[label] = m.group(1) if m else f"PDF {i + 1}"
                break
    return out
