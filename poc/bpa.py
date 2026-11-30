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
                         [--existing-color 파랑|#RRGGBB] [--no-layout] [--no-collect] [--no-pictures]
                         [--change-table <대비표 양식.hwpx>] [--pdf]
                         마스터 기준으로 문서를 고치고 변경 내역(<결과>_변경내역.txt)을 남긴다
                         수집 구성이 있으면 2.1 HW 구성도·2.7.1 데이터 집계 포인트도 다시 그린다
  python bpa.py import   <프로젝트 폴더> <문서.hwpx> [--apply] [--all]
                         문서(반영 결과를 고친 사업계획서)에서 고친 설비 값을 보여 준다. --apply 면 미리 고른 값(문서에서 고친 값)을,
                         --all 이면 가져올 수 있는 값을 모두 기준정보로 가져온다(docs/doc_import.md)
  python bpa.py layout   [<작업 폴더|프로젝트 폴더>] [--port 8765]   (폴더를 빼면 BPA_WORKSPACE)
                         설치 위치도 배치 화면을 연다. 작업 폴더(예: ../samples)를 주면 그 아래 업체를 모두 왼쪽 목록에서 고른다
  python bpa.py images   <프로젝트 폴더>                  프로젝트 폴더 밖의 설비 그림을 images/ 로 모은다(상대 경로로 바꿈)
  python bpa.py nas      <프로젝트 폴더> [--cats doc,pdf,report,change_table,drawings,master,assets,common] [--result <결과.hwpx>]
                         [--apply] [--pc]
                         결과물을 NAS 의 <사업명>\\<업체명>\\<분류> 에(공용 자료는 <뿌리>\\0. 공용 자료) 넣는다. 기본은 미리 보기,
                         --apply 면 복사, --pc 면 이 PC 의 내려받을 폴더\\<업체명> 에 넣는다(docs/nas_store.md)
  python bpa.py icons    [--dest <아이콘 폴더>] [--apply]
                         범례 생성기 사진 폴더와 아이콘 모음의 명칭·그림을 NAS 아이콘 폴더(0. 공용 자료\\아이콘)에 "명칭.png",
                         "명칭 (2).png" 로 옮겨 담는다. 기본은 미리 보기, 같은 그림은 건너뛴다(library.export_icons)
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
        sys.exit(f"설비 기준정보가 없습니다: {p}\n먼저 'python bpa.py master <프로젝트 폴더> <설비규격.xlsx>' 를 실행하십시오.")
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


def cmd_export(a) -> int:
    from exchange import write_equipment
    out = write_equipment(a.project, a.out)
    print(f"설비 목록을 내보냈습니다: {out}")
    return 0


def cmd_processes(a) -> int:
    from exchange import ExchangeError, read_processes
    from workspace import WorkspaceError
    try:
        r = read_processes(a.project, a.file)
    except (ExchangeError, WorkspaceError) as e:
        sys.exit(f"공정 목록을 넣지 못했습니다: {e}")
    print("공정: " + ", ".join(r["processes"]))
    for old, new in r["renamed"].items():
        print(f"  이름 바꿈: {old} -> {new}(설비 수량·수집 그룹도 옮김)")
    if r["removed"]:
        print("  제외한 공정: " + ", ".join(r["removed"]))
    return 0


def cmd_import(a) -> int:
    from doc_import import DocImportError, apply, candidates
    doc, prj = open_doc(a.doc, a.project), _project(a.project)
    c = candidates(doc, prj, Path(a.project))
    base = c["base"]
    print(f"비교 기준: 반영 {base['mark']}({base['at']}, {base['doc']})" if base else
          "비교 기준: 없음(반영 표시가 없거나 기록이 없습니다). 차이를 모두 보이고 미리 선택하지 않습니다")
    states = {"doc": "문서에서 고침", "both": "양쪽에서 고침", "nobase": "차이", "inner": "문서 안에서 다름"}
    for it in c["items"]:
        mark = "x" if it["check"] else ("-" if it["blocked"] else " ")
        was = "" if it["base"] is None else f" 기준 값={it['base']}"
        print(f"  [{mark}] {it['label']} | {it['title']}: 문서={it['doc']} 기준정보={it['master']}{was} ({states[it['state']]})")
        for line in (it["blocked"], it["note"]):
            if line:
                print(f"        {line}")
    for n in c["notes"]:
        print(f"  참고: {n}")
    picks = [it for it in c["items"] if not it["blocked"] and (it["check"] or a.all)]
    print(f"후보 {len(c['items'])}건, 미리 선택한 것 {sum(it['check'] for it in c['items'])}건")
    if not (a.apply or a.all):
        return 0
    if not picks:
        print("가져올 값이 없습니다.")
        return 0
    try:
        r = apply(Path(a.project), doc, [{"key": it["key"], "value": it["value"]} for it in picks])
    except DocImportError as e:
        sys.exit(f"가져오지 못했습니다: {e}")
    for line in r["changes"]:
        print(f"  가져옴: {line}")
    print(f"기준정보에 {len(r['changes'])}건을 가져왔습니다. 문서에 맞추려면 sync를 실행하십시오.")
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
        print(f"  {write_base(a.project, r['best'])}에 base를 적었습니다")
        from form_config import open_doc
        from form_setup import complete
        for line in complete(open_doc(a.doc, a.project), a.project):      # 그 설정으로도 찾지 못하는 필수 항목의 제목을 문서에서 찾는다
            print(f"  문서에서 찾아 form.json에 적은 제목: {line}")
    elif r["best"] != r["current"]:
        print(f'  form.json 초안: {{"base": "{r["best"]}"}} (--write로 적습니다)')
    return 0


def cmd_form_setup(a) -> int:
    """새 공고 양식의 자리 찾기: 문서에서 설비 표·그림 절의 제목을 찾아 양식 설정 초안을 보인다(docs/form_setup.md)."""
    import json

    from form_config import FORMS_DIR
    from form_setup import as_preset, outline_text, propose, report_lines
    from hwpx_doc import HwpxDoc
    doc = HwpxDoc(a.form)
    if a.outline:
        print(outline_text(doc))
        return 0
    result = propose(doc)
    print(f"자리 찾기: {a.form}")
    for line in report_lines(result):
        print(" ", line)
    name = a.name or "새_양식"
    preset = as_preset(result, name.replace("_", " "))
    text = json.dumps(preset, ensure_ascii=False, indent=2)
    if not a.write:
        print(f"  사업별 설정 초안(poc/forms/{name}.json, --name과 --write로 적습니다):")
        print("  " + text.replace("\n", "\n  "))
        return 0
    if not a.name:
        sys.exit("--write 에는 --name <설정 이름>(예: 정부일반형_2027)이 있어야 합니다")
    target = FORMS_DIR / f"{a.name}.json"
    if target.exists():
        sys.exit(f"이미 있는 설정입니다(덮어쓰지 않습니다): {target}")
    target.write_text(text + "\n", encoding="utf-8")
    print(f"  사업별 설정을 적었습니다: {target}")
    return 0


def cmd_sync(a) -> int:
    from sync_run import run_sync
    _project(a.project)
    try:
        r = run_sync(a.project, a.doc, a.out, color=a.color, existing_color=a.existing_color, no_layout=a.no_layout,
                     change_table=a.change_table, pdf=a.pdf, no_collect=a.no_collect, fill_pictures=not a.no_pictures)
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


def cmd_icons(a) -> int:
    import nas_store
    from library import ICON_DIR_NAME, LibraryError, export_icons
    dest = Path(a.dest) if a.dest else nas_store.root_dir() / nas_store.COMMON_DIR / ICON_DIR_NAME
    try:
        r = export_icons(dest, apply=a.apply)
    except LibraryError as e:
        print(f"[오류] {e}")
        return 1
    new = [it for it in r["items"] if it["action"] == "copy"]
    print(f"아이콘 폴더: {dest}")
    for it in new:
        print(f"  [새로 넣음] {it['src']} -> {it['name']}")
    print(f"새로 넣을 그림 {len(new)}장, 같은 그림이 있어 건너뛸 그림 {len(r['items']) - len(new)}장"
          + (f", 넣음 {r['copied']}장" if a.apply else ". 넣으려면 --apply를 붙이십시오."))
    return 0


def cmd_nas(a) -> int:
    import nas_store
    cats = [c.strip() for c in a.cats.split(",") if c.strip()]
    p = nas_store.plan(a.project, _project(a.project), cats, a.result)
    if not p["ok"]:
        for e in p["errors"]:
            print(f"[오류] {e}")
        return 1
    act = {"copy": "새로 넣음", "rename": "새 이름", "skip": "건너뜀", "": "NAS 닿지 않음"}
    print(f"넣을 곳: {p['folder'] if p['nas_ok'] else p['nas_error']}")
    for it in p["items"]:
        print(f"  [{act[it['action']]}] {it['cat_label']} · {Path(it['src']).name} -> {it['dest']}")
    if not p["items"]:
        print("넣을 파일이 없습니다.")
    if not a.apply:
        print("미리 보기만 했습니다. 넣으려면 --apply를 붙이십시오(이 PC에 다운로드하려면 --pc도 붙인다).")
        return 0
    if a.pc:
        r = nas_store.download(a.project, _project(a.project), p["items"])
        print(f"내려받은 폴더: {r['folder']}")
    else:
        r = nas_store.put(a.project, p["items"])
    print(f"넣음 {len(r['copied'])}개, 건너뜀 {len(r['skipped'])}개(기록: {nas_store.LOG_FILE})")
    for e in r["errors"]:
        print(f"[오류] {e}")
    return 0 if r["ok"] else 1


def cmd_layout(a) -> int:
    import os
    import time
    from layout_server import serve
    log = os.environ.get("BPA_LOG_FILE")
    if log:   # 실행 파일(pythonw)에는 콘솔이 없으므로 출력과 오류를 기록 파일로 보낸다(docs/local_exe.md)
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 시작")
    folder = a.project or os.environ.get("BPA_WORKSPACE")
    if not folder:
        sys.exit("작업 폴더를 지정하십시오(인자 또는 환경변수 BPA_WORKSPACE).")
    if not a.project:   # 실행 파일의 기본 작업 폴더는 처음 실행할 때 만든다
        Path(folder).mkdir(parents=True, exist_ok=True)
    # 업체 폴더(project.json 있음)면 마스터를 먼저 확인하고, 작업 폴더(업체 폴더들을 담은 폴더)면 모든 업체를 연다
    if (Path(folder) / "project.json").exists():
        _project(folder)
    try:
        srv = serve(folder, a.port)
    except FileNotFoundError as e:
        sys.exit(str(e))
    except OSError as e:          # 이미 띄운 서버가 같은 포트를 쓴다
        sys.exit(f"포트 {a.port}을(를) 이미 쓰고 있습니다. 먼저 띄운 화면 서버를 끄거나 --port로 다른 번호를 주십시오. ({e})")
    print(f"설치 위치도 배치 도구: http://127.0.0.1:{a.port}  (끝내려면 Ctrl+C 또는 화면의 '프로그램 끝내기')")
    idle = os.environ.get("BPA_IDLE_EXIT_MIN")   # 실행 파일의 실행기가 준다: 화면 알림이 이만큼(분) 없으면 끝난다
    if idle:
        from layout_server import start_idle_exit
        start_idle_exit(srv, float(idle))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 끝남")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="사업계획서 설비 영역 도구")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("convert", help=".hwp를 .hwpx/.pdf로 변환")
    s.add_argument("src"), s.add_argument("dst"), s.set_defaults(fn=cmd_convert)
    s = sub.add_parser("master", help="견적서로 설비 기준정보 만들기")
    s.add_argument("project"), s.add_argument("catalog"), s.set_defaults(fn=cmd_master)
    s = sub.add_parser("standard-form", help="공고 양식에 그림 자리와 표시를 넣어 표준 초안 양식을 만든다")
    s.add_argument("form", help="공고 양식(.hwpx)")
    s.add_argument("-o", "--out", required=True, help="표준 초안 양식(.hwpx)")
    s.add_argument("--project", help="양식 설정(form.json)을 읽을 고객사 폴더(없으면 기본 양식 설정)")
    s.set_defaults(fn=cmd_standard_form)
    s = sub.add_parser("export", help="설비 목록 파일(JSON)을 내보낸다(텍스트·AI 생성기용, docs/exchange.md)")
    s.add_argument("project"), s.add_argument("-o", "--out", required=True), s.set_defaults(fn=cmd_export)
    s = sub.add_parser("processes", help="공정 목록 파일(JSON)을 받아 기준정보 공정을 바꾼다(docs/exchange.md)")
    s.add_argument("project"), s.add_argument("file"), s.set_defaults(fn=cmd_processes)
    s = sub.add_parser("check", help="기준정보와 문서 대조")
    s.add_argument("project"), s.add_argument("doc"), s.set_defaults(fn=cmd_check)
    s = sub.add_parser("mentions", help="본문의 설비 언급 위치")
    s.add_argument("project"), s.add_argument("doc"), s.set_defaults(fn=cmd_mentions)
    s = sub.add_parser("form", help="문서에 맞는 양식 설정 선택")
    s.add_argument("project"), s.add_argument("doc")
    s.add_argument("--write", action="store_true", help="고객사 form.json에 선택한 설정(base)과 문서에서 찾은 제목을 적는다")
    s.set_defaults(fn=cmd_form)
    s = sub.add_parser("form-setup", help="새 공고 양식에서 설비 표·그림 절의 자리를 찾아 양식 설정 초안을 만든다(docs/form_setup.md)")
    s.add_argument("form", help="공고 양식 또는 사업계획서(.hwpx)")
    s.add_argument("--outline", action="store_true", help="문서의 차례(제목, 표, 그림)만 보인다")
    s.add_argument("--name", help="사업별 설정 이름(poc/forms/<이름>.json, 예: 정부일반형_2027)")
    s.add_argument("--write", action="store_true", help="사업별 설정 파일을 적는다(이미 있으면 적지 않는다)")
    s.set_defaults(fn=cmd_form_setup)
    s = sub.add_parser("sync", help="기준정보에 맞춰 문서 수정")
    s.add_argument("project"), s.add_argument("doc")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--color", metavar="색", help="신규 장비 색: 보라, 주황, 노랑 또는 #RRGGBB (없으면 기준정보 값)")
    s.add_argument("--existing-color", metavar="색", help="기존 장비 색: 파랑 또는 #RRGGBB (없으면 기준정보 값)")
    s.add_argument("--no-layout", action="store_true", help="설치 위치도 그림은 바꾸지 않는다")
    s.add_argument("--no-collect", action="store_true", help="수집 구성으로 그리는 HW 구성도·데이터 집계 포인트는 바꾸지 않는다")
    s.add_argument("--no-pictures", action="store_true",
                   help="양식 초안에서 그림 없는 설비에 라이브러리 그림을 넣지 않는다(기준정보를 바꾸지 않는다)")
    s.add_argument("--change-table", metavar="양식.hwpx", help="수정전후 대비표 초안을 만든다")
    s.add_argument("--pdf", action="store_true", help="결과를 한글로 PDF 로도 저장한다")
    s.set_defaults(fn=cmd_sync)
    s = sub.add_parser("import", help="사업계획서에서 고친 설비 값을 기준정보로 가져오기(docs/doc_import.md)")
    s.add_argument("project"), s.add_argument("doc")
    s.add_argument("--apply", action="store_true", help="미리 선택한 값(문서에서 수정한 값)을 가져온다")
    s.add_argument("--all", action="store_true", help="가져올 수 있는 값을 모두 가져온다(비교 기준이 없는 문서용)")
    s.set_defaults(fn=cmd_import)
    s = sub.add_parser("hw", help="수집 구성으로 HW 구성도 그림 만들기")
    s.add_argument("project"), s.add_argument("-o", "--out", required=True)
    s.add_argument("--color", metavar="색", help="신규 장비 색(없으면 기준정보 값)")
    s.set_defaults(fn=cmd_hw)
    s = sub.add_parser("images", help="설비 그림을 프로젝트 폴더로 모으기")
    s.add_argument("project"), s.set_defaults(fn=cmd_images)
    s = sub.add_parser("icons", help="라이브러리 이미지·아이콘 모음을 NAS 아이콘 폴더에 명칭 이름으로 옮겨 담기(기본은 미리 보기)")
    s.add_argument("--dest", help="아이콘 폴더(없으면 NAS 기본 경로의 0. 공용 자료\\아이콘)")
    s.add_argument("--apply", action="store_true", help="미리 보기에 보인 그림을 실제로 넣는다")
    s.set_defaults(fn=cmd_icons)
    s = sub.add_parser("nas", help="고객사 자료를 NAS의 사업·고객사 폴더에 넣기(기본은 미리 보기, docs/nas_store.md)")
    s.add_argument("project")
    s.add_argument("--cats", default="doc,pdf,report,change_table,drawings,master,assets",
                   help="넣을 분류(쉼표): doc(수정본), pdf, report(변경 내역), change_table, drawings, master, assets(설비 그림), common(공용 자료)")
    s.add_argument("--result", help="반영 결과 문서 이름(out/ 아래). 없으면 가장 최근의 *_synced*.hwpx")
    s.add_argument("--apply", action="store_true", help="미리 보기에 보인 파일을 실제로 넣는다")
    s.add_argument("--pc", action="store_true", help="NAS 대신 이 PC의 다운로드 폴더\\업체명에 넣는다")
    s.set_defaults(fn=cmd_nas)
    s = sub.add_parser("layout", help="설치 위치도 배치 화면")
    s.add_argument("project", nargs="?", help="작업 폴더(고객사 폴더들을 담은 폴더) 또는 고객사 폴더. 없으면 환경변수 BPA_WORKSPACE")
    s.add_argument("--port", type=int, default=8765), s.set_defaults(fn=cmd_layout)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
