"""공고 양식에서 설비 항목 초안 만들기.

공고 양식(작성 전 사업계획서)에는 설비 표가 예시 행으로 채워져 있고 2.2 설치 수량 열이 예시 공정(입고, 와인딩 …)이다.
초안은 지금의 사업계획서 반영(sync_run.run_sync)을 그대로 쓰고, 양식에서만 필요한 일을 더한다.

- 양식 알아보기(is_blank_form): 4.1 총괄 표의 총사업비 합계가 비어 있으면 작성 전 양식으로 본다.
  반영 계획(sync_plan)은 이때 "양식 초안" 항목(키 draft)을 미리 고른다. 사용자가 반영 창에서 뺄 수 있다.
- 2.2 공정 열(set_processes_22): 설치 수량 열의 공정 이름을 기준정보 공정으로 바꾸고, 공정 수에 맞춰 열 쌍(신규·기존)을
  지우거나 늘린다. 설치 수량 열 전체 너비는 그대로 두고 쌍마다 같은 너비로 나눈다.
- 글자 모양(plain_written): 양식의 예시 칸은 기울임(회색·파랑) 글자이므로, 도구가 값을 쓴 2.2 본문·4.1 H/W·N/W 행은 본문 글자로 바꾼다.
- 나머지(1.6 기존 설비 행, 본문 문장 알림 정리)는 sync.sync_all 의 draft 인자로 한다.
설계: docs/form_draft.md
"""
from __future__ import annotations

from equipment import Project
from form_config import find_table
from hwpx_doc import HwpxDoc, cell_number, col_widths, delete_cols, duplicate_cols, norm, set_col_widths

DRAFT_KEY = "draft"
SEC_22 = "2.2 도입예정 장비 세부내역"
TOTAL_LABEL = "합계"          # 2.2 설치 수량의 마지막 열 쌍(공정이 아님)


def is_blank_form(doc: HwpxDoc) -> bool:
    """작성 전 양식인지: 4.1 총괄 표의 '총 사업비' 행 합계 칸에 숫자가 없다.

    4.1 표가 없거나 구성이 다른 양식(충남 소기업형·경기도형의 사업비 총괄은 구분·금액·비율 표)은 4.3 H/W 구입비 표의 품명 칸이
    모두 비어 있으면 작성 전 양식으로 본다(공고 양식의 4.3 은 구분만 적힌 빈 행이다). 전에는 이런 양식을 작성된 문서로 보아 초안을
    만들지 못했다(2026-11-23 후암석재·해성메탈 양식 시험). 작성된 문서는 H/W 가 없어도 품명에 "해당없음"이나 "-"를 적는다."""
    t = find_table(doc, "t41")
    cells = t.cells() if t is not None else []
    sum_col = next((c.col for c in cells if c.row == 0 and norm(c.text) == "합계"), None)
    tot_row = next((c.row for c in cells if c.col == 0 and norm(c.text).startswith("총사업비")), None)
    if sum_col is None or tot_row is None:
        t43 = find_table(doc, "t43")
        if t43 is None:
            return False
        c43 = t43.cells()
        name_col = next((c.col for c in c43 if c.row == 0 and norm(c.text).startswith("품명")), None)
        total = next((c.row for c in c43 if norm(c.text).startswith("합계")), t43.rows)
        # 품명 칸의 "OOOO" 같은 자리 글자와 되풀이된 머리글("품 명")은 빈 칸으로 본다(2027 자율형공장 양식의 연차별 H/W 구입비 표:
        # 1차년 행에 "OOOO", 2차년 앞에 머리글 줄이 한 번 더 있다)
        return name_col is not None and total > 1 and not any(
            c.text.strip().strip("Oo○0-. ") and norm(c.text) != "품명"
            for c in c43 if c.col == name_col and 1 <= c.row < total)
    return not cell_number(t.cell(tot_row, sum_col).text)


def plain_written(doc: HwpxDoc) -> None:
    """도구가 값을 쓴 양식 칸의 예시 글자 모양(기울임, 회색·파랑)을 본문 글자로 바꾼다.

    대상: 2.2 표의 본문 행과 '계' 행, 4.1 표의 H/W 구입비·N/W 구축비 행. 4.1 의 다른 행(다른 담당자 칸)은 그대로 둔다.
    1.6·4.3·4.4 는 양식의 본문 칸이 이미 본문 글자라 바꾸지 않는다.
    """
    t = find_table(doc, "t22")
    if t is not None:
        cells = t.cells()
        first = max(c.row + c.rowspan for c in cells if c.row == 0)
        for c in cells:
            if c.row >= first:
                doc.plain_text_in(c.tc)
    t = find_table(doc, "t41")
    if t is not None:
        rows = {c.row for c in t.cells() if c.col == 0 and norm(c.text).startswith(("H/W구입비", "N/W구축비"))}
        for c in t.cells():
            if c.row in rows and c.col > 0:
                doc.plain_text_in(c.tc)


def _pairs(t) -> tuple[list, object]:
    """설치 수량 머리글(1행)의 공정 칸(2칸 병합)을 열 순서로, 그리고 '합계' 칸."""
    heads = sorted((c for c in t.cells() if c.row == 1 and c.colspan == 2), key=lambda c: c.col)
    total = next((c for c in heads if norm(c.text) == TOTAL_LABEL), None)
    return [c for c in heads if c is not total], total


def set_processes_22(doc: HwpxDoc, prj: Project, changes: list, notes: list[str]) -> None:
    """2.2 설치 수량 열을 기준정보의 열(prj.columns: 설치 위치, 정하지 않았으면 공정, 순서 그대로)로 맞춘다.

    양식의 공정 열 쌍이 더 많으면 뒤에서부터 지우고, 적으면 마지막 공정 쌍을 복제해 늘린다. '합계' 쌍은 맨 뒤에 그대로 둔다.
    표 모양을 알 수 없으면(공정 칸이 없음, 일부만 겹치는 병합) 고치지 않고 알린다.
    """
    from sync import Change, _set_tc

    t = find_table(doc, "t22")
    if t is None:
        notes.append("[확인 필요] 이 양식에는 2.2 도입예정 장비 세부내역 표가 없어 공정 열을 바꾸지 않았습니다")
        return
    want = list(prj.columns)
    if not want:
        notes.append("[확인 필요] 기준정보에 공정이 없어 2.2 공정 열을 바꾸지 않았습니다. 고객사 정보에서 공정을 넣으십시오"
                     if prj.locations is None else
                     "[확인 필요] 기준정보에 설치 위치가 없어 2.2 설치 수량 열을 바꾸지 않았습니다. 설비 표에서 설치 위치를 넣으십시오")
        return
    from table_layout import PAIR, qty_style
    if qty_style(t) != PAIR:                         # 공정마다 한 칸인 양식(충남 소기업형, 경기도형)
        return _set_processes_single(t, want, changes, notes)
    procs, total = _pairs(t)
    if not procs:
        notes.append("[확인 필요] 2.2 표에서 공정 열(2칸 병합 머리글)을 찾지 못해 공정 열을 바꾸지 않았습니다")
        return
    before = [c.text.strip() for c in procs]
    widths = col_widths(t)
    first = procs[0].col
    last = (total or procs[-1]).col + 2
    area = sum(widths[first:last])                  # 설치 수량 열(합계 포함) 전체 너비
    try:
        if len(want) < len(procs):
            delete_cols(t, procs[len(want)].col, 2 * (len(procs) - len(want)))
        for _ in range(len(want) - len(procs)):
            duplicate_cols(t, _pairs(t)[0][-1].col, 2)
    except ValueError as e:
        notes.append(f"[확인 필요] 2.2 공정 열을 바꾸지 못했습니다: {e}")
        return
    procs, total = _pairs(t)
    for c, name in zip(procs, want):
        if c.text.strip() != name:
            _set_tc(c.tc, name)
    n = 2 * (len(procs) + (1 if total else 0))      # 공정 열 쌍 + 합계 쌍의 칸 수
    unit, rest = divmod(area, n)
    widths = col_widths(t)
    widths[first:first + n] = [unit] * (n - 1) + [unit + rest]
    set_col_widths(t, widths)
    if before != want:
        changes.append(Change(SEC_22, "머리글", "공정 열", ", ".join(before), ", ".join(want)))


def _set_processes_single(t, want: list[str], changes: list, notes: list[str]) -> None:
    """공정마다 한 칸인 2.2 표(충남 소기업형, 경기도형 공고 양식)의 공정 열을 기준정보 공정으로 맞춘다.
    공정 열이 더 많으면 뒤에서부터 지우고, 적으면 마지막 공정 열을 복제한다. 공정 열 전체 너비는 그대로 두고 같은 너비로 나눈다."""
    from sync import Change, _set_tc
    from table_layout import _covering, read_22

    lay = read_22(t, verify=False)               # 양식의 예시 행은 지울 행이므로 합계를 따지지 않는다
    cols = sorted(lay.process_cols.values())
    if not lay.ok or not cols or cols != list(range(cols[0], cols[0] + len(cols))):
        notes.append("[확인 필요] 2.2 표의 공정 열을 읽지 못해 공정 열을 바꾸지 않았습니다" + (f"({lay.reason})" if lay.reason else ""))
        return
    leaf, first = lay.header_rows - 1, cols[0]
    before = [" ".join(_covering(t.cells(), leaf, c).text.split()) for c in cols]
    area = sum(col_widths(t)[first:first + len(cols)])
    try:
        if len(want) < len(cols):
            delete_cols(t, first + len(want), len(cols) - len(want))
        for k in range(len(cols), len(want)):
            duplicate_cols(t, first + k - 1, 1)
    except ValueError as e:
        notes.append(f"[확인 필요] 2.2 공정 열을 바꾸지 못했습니다: {e}")
        return
    cells = t.cells()
    for k, name in enumerate(want):
        c = _covering(cells, leaf, first + k)
        if c.text.strip() != name:
            _set_tc(c.tc, name)
    unit, rest = divmod(area, len(want))
    widths = col_widths(t)
    widths[first:first + len(want)] = [unit] * (len(want) - 1) + [unit + rest]
    set_col_widths(t, widths)
    if before != want:
        changes.append(Change(SEC_22, "머리글", "공정 열", ", ".join(before), ", ".join(want)))


# ---------- 표준 초안 양식(roadmap 5.1 방안 C, 2026-11-23 결정) ----------
STANDARD_NOTE = "표준 초안 양식의 자리입니다. 사업계획서 반영이 이 그림을 바꿉니다. 이 줄을 지우지 마십시오."


def _placeholder_png(text: str, size: tuple[int, int] = (1600, 800)) -> bytes:
    """그림 자리에 둘 흰 그림(가운데 회색 글자). 반영하면 실제 그림으로 바뀐다."""
    import io

    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, size[0] - 1, size[1] - 1], outline="#9aa0a6", width=4)
    try:
        font = ImageFont.truetype("malgun.ttf", 56)
    except OSError:
        font = ImageFont.load_default()
    box = d.textbbox((0, 0), text, font=font)
    d.text(((size[0] - box[2]) / 2, (size[1] - box[3]) / 2), text, fill="#6b7280", font=font)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _untagged(pics):
    return [x for x in pics if not x[3].split("\n", 1)[0].strip().startswith("bpa:")]


def prepare_form(doc: HwpxDoc, legend: bool = True) -> list[str]:
    """작성 전 공고 양식의 그림 자리를 정한다(표준 초안 양식과 같은 일, 열어 둔 문서만 고치고 저장하지 않는다).
    무엇을 했는지 문장 목록을 돌려준다.

    - 2.3 설치 위치도 예시 그림에 표시(bpa:layout)를 붙인다.
    - legend: 그 바로 뒤에 범례 자리 그림을 넣고 표시(bpa:legend)를 붙인다(공고 양식 2.3 에는 범례 자리가 없다). 이미 있으면 그대로 둔다.
      2.3 절에 그림이 없으면 범례 자리를 만들지 않고 그렇게 알린다.
    - 2.1 HW 구성도 예시 그림에 표시(bpa:hw)를, 데이터 집계 포인트 예시 그림에 표시(bpa:collect)를, 표준연계 예시 그림에
      표시(bpa:standard)를 붙인다(그림이 있는 양식만).
    표시가 있으면 반영할 때 그림 자리를 위치로 짐작하지 않고, 처음 바꾸는 그림 확인도 묻지 않는다. 사업계획서 반영은 작성 전
    양식이면 이 일을 먼저 한다(2026-11-25 사용자 요청: 양식만 올려 작업하면 그림이 반영되지 않는 경우가 많았다).
    """
    from diagrams import COLLECT_TAG, HW_TAG, STANDARD_TAG
    from form_config import heading
    from hwpx_doc import set_picture_tag
    from layout import LAYOUT_TAG
    from legend import LEGEND_TAG

    done = []
    lay = doc.find_picture(LAYOUT_TAG)
    if lay is None:
        free = _untagged(doc.pictures_in_section(heading(doc, "layout")))
        if free:
            lay = free[0][:3]
            set_picture_tag(lay[0], LAYOUT_TAG, STANDARD_NOTE)
            done.append(f"2.3 설치 위치도 그림({lay[2]})에 표시 {LAYOUT_TAG}")
        elif _new_slot(doc, "layout", LAYOUT_TAG, "설치 위치도 자리(반영하면 자동으로 그립니다)") is not None:
            lay = doc.find_picture(LAYOUT_TAG)
            done.append(f"'{heading(doc, 'layout')}' 절에 그림이 없어 설치 위치도 자리 그림({lay[2]})을 넣었습니다")
    if legend and doc.find_picture(LEGEND_TAG) is None:
        if lay is None:
            done.append(f"'{heading(doc, 'layout')}' 절에 설치 위치도 그림이 없어 범례 자리를 만들지 못했습니다")
        else:
            width = int(lay[0].find("hp:sz", {"hp": "http://www.hancom.co.kr/hwpml/2011/paragraph"}).get("width"))
            pic = doc.add_picture_after(lay[0], _placeholder_png("범례 자리(반영하면 자동으로 그립니다)"),
                                        (width, width // 2), LEGEND_TAG, STANDARD_NOTE)
            href = next(h for p, _, h, _ in doc.pictures() if p is pic)
            done.append(f"2.3 설치 위치도 뒤에 범례 자리 그림({href}) 추가, 표시 {LEGEND_TAG}")
    if doc.find_picture(COLLECT_TAG) is None:      # 데이터 집계 포인트
        free = _untagged(doc.pictures_in_section(heading(doc, "collect")))
        if free:
            set_picture_tag(free[0][0], COLLECT_TAG, STANDARD_NOTE)
            done.append(f"데이터 집계 포인트 그림({free[0][2]})에 표시 {COLLECT_TAG}")
        elif _new_slot(doc, "collect", COLLECT_TAG, "데이터 집계 포인트 자리(반영하면 자동으로 그립니다)") is not None:
            done.append(f"'{heading(doc, 'collect')}' 절에 그림이 없어 데이터 집계 포인트 자리 그림을 넣었습니다")
    if doc.find_picture(STANDARD_TAG) is None:     # 표준연계: 절에 그림이 없는 양식은 그대로 둔다(자리를 만들지 않는다. 2027 지역전략
        free = _untagged(doc.pictures_in_section(heading(doc, "standard")))   # 양식의 표준연계 절은 구성도를 요구하지 않는다)
        if free:
            set_picture_tag(free[0][0], STANDARD_TAG, STANDARD_NOTE)
            done.append(f"표준연계 그림({free[0][2]})에 표시 {STANDARD_TAG}")
    if doc.find_picture(HW_TAG) is None:
        free = _untagged(doc.pictures_in_section(heading(doc, "hw")))
        if free:
            set_picture_tag(free[0][0], HW_TAG, STANDARD_NOTE)
            done.append(f"2.1 HW 구성도 그림({free[0][2]})에 표시 {HW_TAG}")
        elif _new_slot(doc, "hw", HW_TAG, "HW 구성도 자리(반영하면 자동으로 그립니다)") is not None:
            done.append(f"'{heading(doc, 'hw')}' 절에 그림이 없어 HW 구성도 자리 그림을 넣었습니다")
        else:
            done.append("2.1 HW 구성도 절에 그림이 없어 표시를 붙이지 못했습니다")
    return done


SLOT_TEXTS = ("<그림>", "(그림)", "[그림]", "그림")       # 양식이 그림 자리에 적어 둔 글자(2027 자율형공장 "<그림>")


def _new_slot(doc: HwpxDoc, key: str, tag: str, text: str):
    """제목은 있는데 그림이 없는 절에 그림 자리를 만든다(작성 전 공고 양식에서만 쓴다, prepare_form).

    제목 문단 바로 뒤에 본문 너비의 흰 그림(가운데 글자 text)을 넣고 표시(tag)를 붙인다. 제목 바로 뒤 문단이 "<그림>" 같은 자리
    글자면 그 글자를 지우고 그 뒤에 넣는다. 틀 모양은 문서의 표 밖 그림 하나를 본뜨고 글자처럼 취급으로 둔다.
    만든 그림(hp:pic)을 돌려준다. 제목을 찾지 못했거나 본뜰 그림이 없으면 None(아무것도 바꾸지 않는다)."""
    from form_config import heading
    from hwpx_doc import HP, NS, para_text, set_para_text

    _, p = doc.find_paragraph(heading(doc, key))
    proto = next((pic for pic, *_ in doc.pictures() if next(pic.iterancestors(HP + "tc"), None) is None), None)
    if p is None or proto is None:
        return None
    after, nxt = p, p.getnext()
    blank = (nxt is not None and nxt.tag == HP + "p" and norm(para_text(nxt)) in SLOT_TEXTS
             and nxt.find(".//hp:fieldBegin", NS) is None and nxt.find(".//hp:pic", NS) is None)
    try:
        pic = doc.add_picture_after(proto, _placeholder_png(text), (36000, 18000), tag, STANDARD_NOTE,
                                    after=nxt if blank else after)
    except (AttributeError, TypeError, ValueError, StopIteration):
        return None                              # 본뜬 그림의 구성이 달라 자리를 만들지 못했다(문서는 그대로)
    if blank:
        set_para_text(nxt, "")
    pos = pic.find("hp:pos", NS)
    if pos is not None:
        pos.attrib.update(dict(treatAsChar="1", vertRelTo="PARA", horzRelTo="PARA", vertOffset="0", horzOffset="0"))
    doc.grow_picture(pic, (1600, 800))
    return pic


def make_standard_form(src, out, project_dir=None) -> list[str]:
    """공고 양식(src)에서 표준 초안 양식(out)을 만든다(prepare_form 을 하고 저장한다). 무엇을 했는지 문장 목록을 돌려준다.
    2.3 절에 설치 위치도 그림이 없으면 ValueError. project_dir: 양식 설정(form.json)을 읽을 고객사 폴더(없으면 기본 양식 설정)."""
    from form_config import heading, open_doc
    from layout import LAYOUT_TAG

    doc = open_doc(src, project_dir)
    if doc.find_picture(LAYOUT_TAG) is None and not _untagged(doc.pictures_in_section(heading(doc, "layout"))):
        raise ValueError(f"'{heading(doc, 'layout')}' 절에 설치 위치도 그림이 없어 표준 초안 양식을 만들 수 없습니다")
    done = prepare_form(doc)
    doc.save(str(out))
    return done
