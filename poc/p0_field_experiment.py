"""P0 E4: 누름틀 필드 읽기·쓰기 검증.

사용: python p0_field_experiment.py <한글이 만든 필드 견본.hwpx> <원본 사업계획서.hwpx> <출력폴더>
- p0_field_sample_mod.hwpx : 한글이 만든 필드 값을 Python 으로 '3,000' 으로 변경
- p0_field_wrap.hwpx       : 6.2 '설치 하드웨어' 문장의 설비명 두 개를 Python 으로 필드로 감쌈
"""
import sys
from pathlib import Path

from hwpx_doc import (HP, HwpxDoc, clickhere_command, field_text, para_text, set_field_text,
                      wrap_in_field)


def main(sample: str, plan: str, out_dir: str) -> None:
    out = Path(out_dir)

    s = HwpxDoc(sample)
    fb = next(fb for root in s.sections.values() for fb in root.iter(HP + "fieldBegin"))
    cmd = next(sp.text for sp in fb.iter(HP + "stringParam") if sp.get("name") == "Command")
    print("한글 Command   :", repr(cmd))
    print("재구성 Command :", repr(clickhere_command("click here", "eq memo")))
    print("필드 값(변경 전):", repr(field_text(fb)))
    set_field_text(fb, "3,000")
    s.save(str(out / "p0_field_sample_mod.hwpx"))

    d = HwpxDoc(plan)
    _, p = d.find_paragraph("설치 하드웨어")
    print("대상 문단:", para_text(p))
    ok1 = wrap_in_field(p, "콩 자동 투입기", "eq.bean_feeder.name", "설비명", "설비 마스터 연동")
    ok2 = wrap_in_field(p, "식품 물성 측정기", "eq.texture_analyzer.name", "설비명", "설비 마스터 연동")
    print("감싸기:", ok1, ok2, "/ 감싼 뒤 문단:", para_text(p))
    d.save(str(out / "p0_field_wrap.hwpx"))


if __name__ == "__main__":
    main(*sys.argv[1:4])
