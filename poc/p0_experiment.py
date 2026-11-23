"""P0 HWPX 기술 검증 실험 파일 생성.

사용: python p0_experiment.py <원본.hwpx> <출력폴더>
생성물
- p0_roundtrip.hwpx : E0. 읽고 그대로 저장(변경 없음)
- p0_test.hwpx      : E1~E3. 값 변경(계산식은 dirty 표시만), 행 추가, 그림 교체
"""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from hwpx_doc import (HwpxDoc, mark_formulas_dirty, recalc_table, set_cell_text, set_formula_expr)

FONT = "C:/Windows/Fonts/malgunbd.ttf"


def stamp_image(payload: bytes, label: str) -> bytes:
    """원본 그림과 같은 크기·형식으로, 가운데에 실험 표시 띠를 그린다."""
    im = Image.open(io.BytesIO(payload))
    fmt = im.format
    im = im.convert("RGB")
    w, h = im.size
    draw = ImageDraw.Draw(im)
    band = int(h * 0.12)
    draw.rectangle([0, h // 2 - band // 2, w, h // 2 + band // 2], fill=(255, 230, 0))
    font = ImageFont.truetype(FONT, int(band * 0.6))
    tw = draw.textlength(label, font=font)
    draw.text(((w - tw) / 2, h // 2 - band * 0.35), label, fill=(0, 0, 0), font=font)
    out = io.BytesIO()
    im.save(out, format=fmt)
    return out.getvalue()


def main(src: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # E0: 변경 없이 다시 저장
    HwpxDoc(src).save(str(out / "p0_roundtrip.hwpx"))
    print("E0 saved")

    d = HwpxDoc(src)

    # E1: 4.3 데이터 수집장치 2대 -> 3대 (합계 계산식은 dirty 표시만, 결과값은 그대로 둠)
    t43 = d.table_after("H/W 구입비(B)")
    row = next(c.row for c in t43.cells() if c.text.replace(" ", "") == "데이터수집장치")
    set_cell_text(t43.cell(row, 5), "3개")
    set_cell_text(t43.cell(row, 6), "7,500")
    print("E1 4.3 dirty formulas:", mark_formulas_dirty(t43))

    # E1: 2.2 데이터 수집장치 침지 신규 2 -> 3, 합계 신규 2 -> 3, 추정금액 500 -> 750
    t22 = d.table_after("도입예정 장비 세부내역")
    row22 = next(c.row for c in t22.cells() if c.text.replace(" ", "") == "데이터수집장치")
    set_cell_text(t22.cell(row22, 6), "3")
    set_cell_text(t22.cell(row22, 16), "3")
    set_cell_text(t22.cell(row22, 18), "750")
    print("E1 2.2 dirty formulas:", mark_formulas_dirty(t22))

    # E2: 4.3 'IT 시스템' 병합 구간 안(태블릿 PC 행 아래)에 행 추가, 합계 식 범위 확장
    tab_row = next(c.row for c in t43.cells() if c.text.replace(" ", "") == "태블릿PC")
    new_cells = {c.col: c for c in t43.insert_row_after(tab_row)}
    set_cell_text(new_cells[1], "테스트")
    set_cell_text(new_cells[2], "P0 테스트 장비")
    set_cell_text(new_cells[3], "P0 행 추가 검증용")
    set_cell_text(new_cells[4], "100")
    set_cell_text(new_cells[5], "1개")
    set_cell_text(new_cells[6], "100")
    total = next(c for c in t43.cells() if c.formula is not None)
    set_formula_expr(total, f"=SUM(?2:?{total.row})")  # 1부터 세는 행 번호: 2행 ~ 합계 바로 윗행
    print("E2 inserted row", tab_row + 1, "formula ->", f"=SUM(?2:?{total.row})")

    # E3: 2.3 설치 위치도 첫 그림 교체
    _, ref, href = d.pictures_after("주요 장비 설치 위치도", limit=1)[0]
    d.replace_bin(href, stamp_image(d.data[href], "P0 TEST 그림 교체"))
    print("E3 replaced", ref, href)

    d.save(str(out / "p0_test.hwpx"))
    print("saved p0_test.hwpx (계산식 dirty 표시만)")

    # E1-2: 바꾼 두 표의 계산식을 도구가 직접 다시 계산해 저장
    for label, t in (("4.3", t43), ("2.2", t22)):
        for r in recalc_table(t):
            print(f"E1-2 {label} r{r['row']}c{r['col']} {r['formula']}: {r['shown']} -> {r['new']}")
    d.save(str(out / "p0_test2.hwpx"))
    print("saved p0_test2.hwpx (계산식 재계산 반영)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
