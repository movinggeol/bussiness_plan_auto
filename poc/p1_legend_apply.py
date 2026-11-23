"""설비 마스터로 범례를 다시 그려 사업계획서의 범례 그림을 교체한다.

사용: python p1_legend_apply.py <project.json> <원본.hwpx> <출력.hwpx> [보라|주황|노랑]
"""
import sys

from equipment import Project
from hwpx_doc import HwpxDoc
from legend import apply_legend


def main(project_json: str, src: str, out: str, color: str | None = None) -> None:
    d = HwpxDoc(src)
    print("범례 교체:", apply_legend(d, Project.load(project_json), color))
    d.save(out)


if __name__ == "__main__":
    main(*sys.argv[1:5])
