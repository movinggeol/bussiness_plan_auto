"""동기화 시험: 마스터 -> 사업계획서(2.2, 4.3, 1.6, 4.1, 범례).

사용: python p1_sync_demo.py <project.json> <원본.hwpx> <출력폴더> [보라|주황|노랑]
- p1_sync_A.hwpx : 마스터를 바꾸지 않고 동기화(작성 규칙 위반만 고쳐져야 함)
- p1_sync_B.hwpx : 시나리오 적용 후 동기화
  데이터 수집장치 2 -> 3대, 관제모니터 삭제, 바코드 스캐너 2대 추가(새 세부 구분), Edge PC 1대 추가(사무실),
  N/W 구축비에 LAN 배선 공사 1식 추가
"""
import sys
from pathlib import Path

from checker import check_all
from equipment import Equipment, Project
from hwpx_doc import HwpxDoc
from change_table import build_change_table
from hwp_auto import hwp_convert, printed_pages
from sync import section_headings, sync_all

TEMPLATE = Path(__file__).resolve().parent.parent / "samples" / "templates" / "change_table_template.hwpx"

LIB = "//RoemKY/기획팀/2. 라이브러리/범례(생성기)/images"


def scenario(prj: Project) -> None:
    prj.find("데이터 수집장치").qty_new = {"침지": 3}
    prj.equipment = [e for e in prj.equipment if e.name != "관제모니터"]
    prj.equipment.append(Equipment(
        "barcode_scanner", "바코드 스캐너", "IT 시스템", "식별시스템",
        spec="BizOne-5200 1D/2D(QR) USB, Bluetooth", unit_price=130_000, qty_new={"침지": 2},
        image=f"{LIB}/무선 바코드 스캐너/1.png", source="설비규격.xlsx"))
    prj.equipment.append(Equipment(
        "edge_pc", "Edge PC", "IT 시스템", "서버",
        spec="Intel Xeon 6325P 4C 3.5GHz CPU\n16GB RAM / 1TB SATA HDD\nLinux OS", unit_price=2_800_000,
        qty_new={"사무실": 1}, image=f"{LIB}/EdgePC/1.jpg", source="설비규격.xlsx"))
    prj.equipment.append(Equipment(
        "lan_work", "LAN 배선 공사", "네트워크", spec="UTP CAT.6 배선 및 스위칭 허브(8포트) 설치", unit_price=1_500_000,
        qty_new={"-": 1}, source="시험용", cost_type="NW"))


def run(tag: str, prj: Project, src: str, out_dir: Path, color: str | None) -> None:
    d = HwpxDoc(src)
    changes, notes = sync_all(d, prj, color)
    out = out_dir / f"p1_sync_{tag}.hwpx"
    d.save(str(out))
    print(f"\n######## {tag}: 변경 {len(changes)}건 -> {out.name}")
    for c in changes:
        print("  ", c)
    for n in notes:
        print("  *", n)
    if changes and TEMPLATE.exists():
        pdf = out.with_suffix(".pdf")
        hwp_convert(out, pdf, "PDF")
        pages = printed_pages(pdf, section_headings(d))
        ct = out_dir / f"p1_change_table_{tag}.hwpx"
        n = build_change_table(str(TEMPLATE), str(ct), changes, prj.company, prj.business, pages)
        hwp_convert(ct, ct.with_suffix(".pdf"), "PDF")
        print(f"  대비표 초안: {ct.name} (절 {n}개, 쪽 {pages})")
    remain = [f for f in check_all(HwpxDoc(str(out)), prj)]
    print(f"  점검 결과(동기화 후): {len(remain)}건")
    for f in remain:
        print("   -", f)


def main(project_json: str, src: str, out_dir: str, color: str | None = None) -> None:
    out = Path(out_dir)
    run("A", Project.load(project_json), src, out, color)
    prj = Project.load(project_json)
    scenario(prj)
    run("B", prj, src, out, color)


if __name__ == "__main__":
    main(*sys.argv[1:5])
