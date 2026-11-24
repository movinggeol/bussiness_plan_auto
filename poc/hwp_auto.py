"""한글 자동화 호출(변환·PDF 출력)과 PDF 쪽 번호 찾기.

한글 2024 는 32비트이므로 32비트 PowerShell 로 hwp_com.ps1 을 실행한다(보안 승인 모듈 등록 필요, README 참고).
"""
from __future__ import annotations

import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

import pymupdf

from hwpx_doc import norm

PS32 = r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
SCRIPT = Path(__file__).resolve().parent / "hwp_com.ps1"
FOOTER_RE = re.compile(r"^\s*-\s*(\d+)\s*-\s*$", re.M)   # 바닥글 한 줄 전체가 '- 64 -'
PRINT_METHOD_RE = re.compile(rb'(<config:config-item name="PrintMethod"[^>]*>)(\d+)(<)')   # 0: 한 장에 한 쪽, 그 밖: 모아 찍기 등


def single_page_copy(src: str | Path, dst: str | Path) -> bool:
    """모아 찍기로 저장된 .hwpx(settings.xml 의 PrintMethod 가 0 이 아님)를 한 장에 한 쪽씩 찍도록 고친 사본 dst 를 만든다.
    고칠 것이 없으면 사본을 만들지 않고 False.

    한글은 PDF 로 저장할 때 문서에 저장된 인쇄 방식을 따른다. 모아 찍기 문서는 PDF 한 장에 두 쪽이 들어가, 쪽 번호 찾기
    (printed_pages)와 절 그림(대비표, 설비 찾기)이 어긋난다(2026-11-23 상진·서광테크·해성메탈·들풀에서 확인)."""
    with zipfile.ZipFile(src) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
    fixed, n = PRINT_METHOD_RE.subn(rb"\g<1>0\g<3>", data.get("settings.xml", b""))
    if not n or fixed == data["settings.xml"]:
        return False
    data["settings.xml"] = fixed
    with zipfile.ZipFile(dst, "w") as z:
        for i in infos:                              # 원래 순서·압축 방식 유지(mimetype 은 맨 앞, 무압축)
            z.writestr(i, data[i.filename], compress_type=i.compress_type)
    return True


def hwp_convert(src: str | Path, dst: str | Path, fmt: str = "PDF", timeout: int = 240) -> None:
    """한글로 src 를 열어 dst 로 저장한다(fmt: PDF, HWPX, HWP). 실패하면 RuntimeError.
    PDF 는 문서의 인쇄 방식이 모아 찍기여도 한 장에 한 쪽씩 만든다(single_page_copy). .hwp 는 인쇄 방식을 파일에서
    고칠 수 없어 임시 .hwpx 로 바꾼 뒤 만든다."""
    if fmt == "PDF":
        with tempfile.TemporaryDirectory(prefix="bpa_pdf_") as tmp:
            one = Path(tmp) / "single.hwpx"
            if Path(src).suffix.lower() == ".hwp":
                _convert(src, one, "HWPX", timeout)
                src = one
            if single_page_copy(src, Path(tmp) / "print.hwpx"):
                src = Path(tmp) / "print.hwpx"
            _convert(src, dst, fmt, timeout)
        return
    _convert(src, dst, fmt, timeout)


def _convert(src: str | Path, dst: str | Path, fmt: str, timeout: int) -> None:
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
