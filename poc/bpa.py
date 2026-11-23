"""사업계획서 설비 영역 도구(명령줄).

프로젝트 폴더에는 overrides.json(보충 입력), 견적서, project.json(설비 마스터), layout.json·drawing.*(배치)이 있다.

  python bpa.py convert  <원본.hwp> <결과.hwpx>          한글로 .hwp 를 .hwpx(또는 .pdf)로 바꾼다
  python bpa.py master   <프로젝트 폴더> <설비규격.xlsx>   견적서 + overrides.json -> project.json
  python bpa.py check    <프로젝트 폴더> <문서.hwpx>      마스터와 문서를 대조해 어긋난 곳을 보여 준다(문서는 바꾸지 않음)
                         수집 구성(collection.json)이 있으면 구성과 2.7.3·1.4·2.8 도 대조한다
  python bpa.py hw       <프로젝트 폴더> -o <그림.png>    수집 구성으로 2.1 HW 구성도 그림을 만든다
  python bpa.py mentions <프로젝트 폴더> <문서.hwpx>      본문에서 설비가 언급된 절을 보여 준다
  python bpa.py form     <프로젝트 폴더> <문서.hwpx> [--write]
                         문서에 맞는 양식 설정(사업별 설정)을 고르고 표마다 읽은 결과를 보여 준다. --write 면 form.json 의 base 를 적는다
  python bpa.py sync     <프로젝트 폴더> <문서.hwpx> -o <결과.hwpx> [--color 보라|주황|노랑|#RRGGBB]
                         [--existing-color 파랑|#RRGGBB] [--no-layout] [--no-collect] [--change-table <대비표 양식.hwpx>] [--pdf]
                         마스터 기준으로 문서를 고치고 변경 내역(<결과>_변경내역.txt)을 남긴다
                         수집 구성이 있으면 2.1 HW 구성도·2.7.1 데이터 집계 포인트도 다시 그린다
  python bpa.py layout   <작업 폴더|프로젝트 폴더> [--port 8765]
                         설치 위치도 배치 화면을 연다. 작업 폴더(예: ../samples)를 주면 그 아래 업체를 모두 왼쪽 목록에서 고른다
  python bpa.py images   <프로젝트 폴더>                  프로젝트 폴더 밖의 설비 그림을 images/ 로 모은다(상대 경로로 바꿈)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from equipment import Project
from form_config import open_doc
from sync_run import _without_layout_section  # noqa: F401  (이전 위치에서 가져다 쓰는 코드가 있다)


def _project(pdir: str) -> Project:
    p = Path(pdir) / "project.json"
    if not p.exists():
        sys.exit(f"설비 마스터가 없습니다: {p}\n먼저 'python bpa.py master <프로젝트 폴더> <설비규격.xlsx>' 를 실행하십시오.")
    return Project.load(p)


def cmd_convert(a) -> int:
    from hwp_auto import hwp_convert
    fmt = {".hwpx": "HWPX", ".pdf": "PDF", ".hwp": "HWP"}.get(Path(a.dst).suffix.lower())
    if fmt is None:
        sys.exit("결과 파일 확장자는 .hwpx, .pdf, .hwp 중 하나여야 합니다.")
    hwp_convert(a.src, a.dst, fmt)
    print(f"변환했습니다: {a.dst}")
    return 0


def cmd_master(a) -> int:
    from p1_build_master import build
    prj = build(Path(a.project), a.catalog)
    prj.save(Path(a.project) / "project.json")
    for e in prj.equipment:
        kind = "N/W" if e.cost_type == "NW" else "H/W"
        print(f"  [{kind}] {e.name}: 단가 {e.unit_price:,}원, 신규 {e.new_total}, 기존 {e.existing_total}, 금액 {e.amount:,}원")
    print(f"H/W 합계 {prj.hw_total:,}원, N/W 합계 {prj.nw_total:,}원 -> project.json 저장")
    return 0


def cmd_standard_form(a) -> int:
    from draft import make_standard_form
    for msg in make_standard_form(a.form, a.out, a.project):
        print(" ", msg)
    print(f"표준 초안 양식을 만들었습니다: {a.out}")
    return 0


def cmd_check(a) -> int:
    from checker import doc_findings
    doc, prj = open_doc(a.doc, a.project), _project(a.project)
    findings = doc_findings(doc, prj, a.project)   # 화면의 '반영 전 점검'과 같은 점검
    for f in findings:
        print(" ", f)
    print(f"점검 결과: {len(findings)}건")
    return 1 if findings else 0


def cmd_hw(a) -> int:
    from collection import load_collection
    from diagrams import render_hw
    prj = _project(a.project)
    col = load_collection(a.project)
    if not col["groups"]:
        sys.exit(f"수집 구성(collection.json)에 그룹이 없습니다: {a.project}\n배치 화면의 '수집 구성'에서 만듭니다.")
    render_hw(prj, col, a.color).save(a.out)
    print(f"HW 구성도를 만들었습니다: {a.out}")
    return 0


def cmd_mentions(a) -> int:
    from text_sync import mention_index
    prj = _project(a.project)
    for name, where in mention_index(open_doc(a.doc, a.project), [e.name for e in prj.hw_items]).items():
        print(f"{name}: {sum(where.values())}곳")
        for head, n in where.items():
            print(f"    {head} ({n})")
    return 0


def cmd_form(a) -> int:
    from form_probe import TABLES, probe, write_base
    r = probe(a.doc, a.project)
    label = dict(TABLES)
    print(f"양식 판별: {a.doc}")
    print(f"  지금 설정: {r['current'] or '기본값'} / 맞는 설정: {r['best'] or '기본값'}")
    for name, f in sorted(r["forms"].items(), key=lambda x: -x[1]["score"]):
        print(f"  {f['score']:>3}점  {name or '기본값'} ({f['name']}){' · 표지에 사업 이름 있음' if f['cover'] else ''}")
    best = r["forms"][r["best"]]
    print(f"  '{best['name']}' 설정으로 읽은 결과:")
    for t in best["tables"]:
        print(f"    {label[t['key']]}: {t['detail']}" + (f" (제목: {t['heading']})" if t["heading"] else ""))
    print(f"    {best['plan']}")
    for k, cands in r["missing"].items():
        print(f"  찾지 못한 표 {label[k]}: 제목 후보 {', '.join(cands) if cands else '없음'}")
    if a.write:
        print(f"  {write_base(a.project, r['best'])} 에 base 를 적었습니다")
    elif r["best"] != r["current"]:
        print(f'  form.json 초안: {{"base": "{r["best"]}"}} (--write 로 적습니다)')
    return 0


def cmd_sync(a) -> int:
    from sync_run import run_sync
    _project(a.project)
    try:
        r = run_sync(a.project, a.doc, a.out, color=a.color, existing_color=a.existing_color, no_layout=a.no_layout,
                     change_table=a.change_table, pdf=a.pdf, no_collect=a.no_collect)
    except ValueError as e:
        sys.exit(str(e))
    print("\n".join(r["lines"]))
    print(f"변경 내역 파일: {r['files']['report']}")
    return 0


def cmd_images(a) -> int:
    from master_edit import collect_images
    _project(a.project)
    r = collect_images(Path(a.project))
    for name in r["copied"]:
        print(f"  복사: {name}")
    for name in r["missing"]:
        print(f"  [확인 필요] 원본 그림을 찾지 못했습니다: {name}")
    print(f"프로젝트 폴더로 모은 그림 {len(r['copied'])}개, 찾지 못한 그림 {len(r['missing'])}개")
    return 1 if r["missing"] else 0


def cmd_layout(a) -> int:
    from layout_server import serve
    # 업체 폴더(project.json 있음)면 마스터를 먼저 확인하고, 작업 폴더(업체 폴더들을 담은 폴더)면 모든 업체를 연다
    if (Path(a.project) / "project.json").exists():
        _project(a.project)
    try:
        srv = serve(a.project, a.port)
    except FileNotFoundError as e:
        sys.exit(str(e))
    print(f"설치 위치도 배치 도구: http://127.0.0.1:{a.port}  (끝내려면 Ctrl+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="사업계획서 설비 영역 도구")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("convert", help=".hwp 를 .hwpx/.pdf 로 변환")
    s.add_argument("src"), s.add_argument("dst"), s.set_defaults(fn=cmd_convert)
    s = sub.add_parser("master", help="견적서로 설비 마스터 만들기")
    s.add_argument("project"), s.add_argument("catalog"), s.set_defaults(fn=cmd_master)
    s = sub.add_parser("standard-form", help="공고 양식에 그림 자리와 표시를 넣어 표준 초안 양식을 만든다")
    s.add_argument("form", help="공고 양식(.hwpx)")
    s.add_argument("-o", "--out", required=True, help="표준 초안 양식(.hwpx)")
    s.add_argument("--project", help="양식 설정(form.json)을 읽을 고객사 폴더(없으면 기본 양식 설정)")
    s.set_defaults(fn=cmd_standard_form)
    s = sub.add_parser("check", help="마스터와 문서 대조")
    s.add_argument("project"), s.add_argument("doc"), s.set_defaults(fn=cmd_check)
    s = sub.add_parser("mentions", help="본문의 설비 언급 위치")
    s.add_argument("project"), s.add_argument("doc"), s.set_defaults(fn=cmd_mentions)
    s = sub.add_parser("form", help="문서에 맞는 양식 설정 고르기")
    s.add_argument("project"), s.add_argument("doc")
    s.add_argument("--write", action="store_true", help="고객사 form.json 에 고른 설정(base)을 적는다")
    s.set_defaults(fn=cmd_form)
    s = sub.add_parser("sync", help="마스터 기준으로 문서 고치기")
    s.add_argument("project"), s.add_argument("doc")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--color", metavar="색", help="신규 장비 색: 보라, 주황, 노랑 또는 #RRGGBB (없으면 마스터 값)")
    s.add_argument("--existing-color", metavar="색", help="기존 장비 색: 파랑 또는 #RRGGBB (없으면 마스터 값)")
    s.add_argument("--no-layout", action="store_true", help="설치 위치도 그림은 바꾸지 않는다")
    s.add_argument("--no-collect", action="store_true", help="수집 구성으로 그리는 HW 구성도·데이터 집계 포인트는 바꾸지 않는다")
    s.add_argument("--change-table", metavar="양식.hwpx", help="수정전후 대비표 초안을 만든다")
    s.add_argument("--pdf", action="store_true", help="결과를 한글로 PDF 로도 저장한다")
    s.set_defaults(fn=cmd_sync)
    s = sub.add_parser("hw", help="수집 구성으로 HW 구성도 그림 만들기")
    s.add_argument("project"), s.add_argument("-o", "--out", required=True)
    s.add_argument("--color", metavar="색", help="신규 장비 색(없으면 마스터 값)")
    s.set_defaults(fn=cmd_hw)
    s = sub.add_parser("images", help="설비 그림을 프로젝트 폴더로 모으기")
    s.add_argument("project"), s.set_defaults(fn=cmd_images)
    s = sub.add_parser("layout", help="설치 위치도 배치 화면")
    s.add_argument("project", help="작업 폴더(업체 폴더들을 담은 폴더) 또는 업체 폴더")
    s.add_argument("--port", type=int, default=8765), s.set_defaults(fn=cmd_layout)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
