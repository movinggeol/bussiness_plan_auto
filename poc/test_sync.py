"""동기화(sync) 테스트.

실행: python -m unittest test_sync   (poc 폴더에서)
- 단위: 병합 셀이 있는 행 삭제, 규격 문구 보존·보정
- 통합: 풀잎라인 v5 사본(samples/pulip)이 있으면 시나리오 A·B 를 돌려 결과 값과 점검 0건을 확인한다(없으면 건너뜀)
"""
import unittest
from pathlib import Path

from lxml import etree

from equipment import Equipment, Project, spec_core, spec_for_doc
from hwpx_doc import HP, NS, Table, delete_row

SAMPLES = Path(__file__).resolve().parent.parent / "samples" / "pulip"


def _table(spec):
    """spec: [(row, col, rowspan, colspan, text), ...] 로 표 XML 을 만든다."""
    rows = max(r + rs for r, c, rs, cs, _ in spec)
    tbl = etree.Element(HP + "tbl", rowCnt=str(rows), colCnt="3", nsmap={"hp": NS["hp"]})
    trs = {}
    for r, c, rs, cs, text in sorted(spec):
        tr = trs.setdefault(r, etree.SubElement(tbl, HP + "tr"))
        tc = etree.SubElement(tr, HP + "tc")
        p = etree.SubElement(etree.SubElement(tc, HP + "subList"), HP + "p")
        etree.SubElement(etree.SubElement(p, HP + "run"), HP + "t").text = text
        etree.SubElement(tc, HP + "cellAddr", colAddr=str(c), rowAddr=str(r))
        etree.SubElement(tc, HP + "cellSpan", colSpan=str(cs), rowSpan=str(rs))
    return Table(tbl)


class TestDeleteRow(unittest.TestCase):
    # 0행: 머리글 / 1~3행: 'IT 시스템'(세로 3칸 병합) + 품명 / 4행: 합계
    SPEC = [(0, 0, 1, 1, "구분"), (0, 1, 1, 2, "품명"),
            (1, 0, 3, 1, "IT 시스템"), (1, 1, 1, 2, "관제 모니터"),
            (2, 1, 1, 2, "태블릿 PC"), (3, 1, 1, 2, "데이터 수집장치"),
            (4, 0, 1, 3, "합계")]

    def test_delete_first_row_of_merge_moves_merged_cell(self):
        t = _table(self.SPEC)
        delete_row(t, 1)  # 병합이 시작되는 행(관제 모니터)
        self.assertEqual(t.rows, 4)
        g = t.cell(1, 0)
        self.assertEqual((g.text, g.row, g.rowspan), ("IT 시스템", 1, 2))
        self.assertEqual(t.cell(1, 1).text, "태블릿 PC")
        self.assertEqual(t.cell(3, 0).text, "합계")

    def test_delete_middle_row_shrinks_merge(self):
        t = _table(self.SPEC)
        delete_row(t, 2)
        self.assertEqual(t.cell(1, 0).rowspan, 2)
        self.assertEqual([t.cell(r, 1).text for r in (1, 2)], ["관제 모니터", "데이터 수집장치"])


class TestRowKeysModel(unittest.TestCase):
    def test_model_is_matched_as_a_whole_token(self):
        """회귀(2026-12-02 전사 점검): 같은 명칭 설비의 행을 규격 칸의 모델명으로 짝지을 때 부분 문자열로 견주어 'XGB-10' 행이
        'XGB-1' 설비와 짝지어졌다(4.3 두 행이 서로 바뀌어 거짓 변경이 남았다). 앞뒤에 영문·숫자가 붙지 않은 곳만 보고, 긴 것을 고른다."""
        from equipment import Equipment, RowKeys
        a, b = Equipment("a", "PLC", model="XGB-1"), Equipment("b", "PLC", model="XGB-10")
        rk = RowKeys([a, b])
        key = rk.doc_keyer()
        self.assertEqual([key("PLC", "- 모델명: XGB-10"), key("PLC", "- 모델명: XGB-1" + chr(10) + "- 제조사: LS")], [rk.of(b), rk.of(a)])

    def test_model_after_maker_or_before_word_is_matched(self):
        """회귀(2026-12-02 점검): 모델명 경계를 띄어쓰기를 지운 글자에서 보아 'LG 32MP60'(제조사 뒤)과 '32MP60 IPS'(뒤에 낱말)를 놓쳐
        기준정보 순서로 짝지었다(4.3 두 행의 규격·단가가 서로 바뀌었다). 붙여 쓴 'LG32MP60' 은 이전처럼 포함 여부로 맞춘다."""
        from equipment import Equipment, RowKeys
        a, b = Equipment("a", "모니터", model="27MP400"), Equipment("b", "모니터", model="32MP60")
        rk = RowKeys([a, b])
        for rows in (["- 모델명: LG 32MP60", "- 모델명: LG 27MP400"], ["- 모델명: 32MP60 IPS", "- 모델명: 27MP400 IPS"],
                     ["- 모델명: LG32MP60", "- 모델명: LG27MP400"]):
            key = rk.doc_keyer()
            self.assertEqual([key("모니터", s) for s in rows], [rk.of(b), rk.of(a)], rows)


class TestSpecForDoc(unittest.TestCase):
    def test_adds_model_and_maker_for_q_code(self):
        e = Equipment("b", "콩 자동 투입기", model="Q-EC-IP-0002", spec="-전원: 220V")
        self.assertEqual(spec_for_doc(e), ["-전원: 220V", "- 모델명: Q-EC-IP-0002", "- 제조사: 주식회사 큐이노텍"])

    def test_quote_padding_spaces_are_collapsed(self):
        # 견적서 칸의 연속 공백을 그대로 쓰면 4.3 규격 칸 가운데에 큰 빈 공간이 생긴다(2026-11-24 토백이젓갈 스마트 캡핑기, 한글 PDF 확인).
        # 견적서 문구는 한 칸으로 줄이고, 문서 문구(base)는 그대로 둔다
        e = Equipment("c", "스마트 캡핑기", spec="-질소 치환 모듈 : 질소" + " " * 50 + "가스 노즐\n-스마트 제어반")
        self.assertEqual(spec_for_doc(e), ["-질소 치환 모듈 : 질소 가스 노즐", "-스마트 제어반"])
        self.assertEqual(spec_for_doc(e, base="타입 :  원헤드"), ["타입 :  원헤드"])

    def test_keeps_document_wording_and_fixes_supplier(self):
        e = Equipment("c", "데이터 수집장치", spec="- 게이트웨이 : cMT-G02X", maker="주식회사 큐이노텍")
        doc_spec = "-게이트웨이: cMT-G02X\n-\n제작공급사 : (주)큐이노텍"
        self.assertEqual(spec_core(doc_spec), "-게이트웨이: cMT-G02X")
        self.assertEqual(spec_for_doc(e, base=doc_spec), ["-게이트웨이: cMT-G02X", "제작공급사 : 주식회사 큐이노텍"])


class TestAllowSplit(unittest.TestCase):
    """표 쪽 나눔: 행 수가 줄어도 글 줄 수가 늘면 나눌 수 있게 바꾼다(2026-11-23 담꽃 초안의 4.3 이 쪽 끝에서 잘림)."""

    def _tbl(self, rows):
        t = _table([(r, 0, 1, 1, text) for r, text in enumerate(rows)])
        etree.SubElement(t.tbl, HP + "pos", treatAsChar="1")
        t.tbl.set("pageBreak", "NONE")
        return t

    def _paras(self, t, row, n):
        sub = next(c for c in t.cells() if c.row == row).tc.find("hp:subList", NS)
        for _ in range(n - 1):
            etree.SubElement(etree.SubElement(sub, HP + "p"), HP + "run")

    def test_fewer_rows_but_more_lines_allows_split(self):
        from sync import Change, _allow_split, _table_size
        t = self._tbl(["머리글", "예시1", "예시2", "예시3", "합계"])
        old = _table_size(t)
        for r in (2, 3):                                   # 예시 행 둘을 지운 셈(행 수 5 -> 3)
            t.tbl.remove(t.tbl.findall("hp:tr", NS)[2])
        t.tbl.set("rowCnt", "3")
        self._paras(Table(t.tbl), 1, 12)                   # 남은 설비 행의 규격이 12줄
        t = Table(t.tbl)
        changes = []
        _allow_split(t, "4.3 H/W 구입비", old, changes)
        self.assertEqual((t.tbl.get("pageBreak"), t.tbl.find("hp:pos", NS).get("treatAsChar")), ("CELL", "0"))
        self.assertEqual([c.field for c in changes], ["쪽 경계 나눔"])

    def test_same_size_keeps_setting(self):
        from sync import _allow_split, _table_size
        t = self._tbl(["머리글", "설비", "합계"])
        old = _table_size(t)
        changes = []
        _allow_split(t, "4.3 H/W 구입비", old, changes)
        self.assertEqual((t.tbl.get("pageBreak"), changes), ("NONE", []))


class TestDiffRows(unittest.TestCase):
    def test_item_name_is_one_line(self):
        # 문서 칸에서 줄을 바꾼 설비명("바코드\n스캐너")은 변경 내역·대비표의 이름에서 한 줄로 쓴다(2026-11-23 메딕 화면 반영 확인)
        from sync import _diff_rows
        old = {"바코드스캐너": {"_name": "바코드\n스캐너", "구분": "식별시스템(RFID,바코드"}}
        new = {"바코드스캐너": {"_name": "바코드\n스캐너", "구분": "식별시스템(RFID,바코드)"},
               "라벨프린터": {"_name": "라벨\n프린터", "구분": "식별시스템"}}
        out = []
        _diff_rows("4.3 H/W 구입비", old, new, {"구분": "구분"}, out)
        self.assertEqual([(c.item, c.field) for c in out], [("라벨 프린터", "행 추가"), ("바코드 스캐너", "구분")])


class TestOtherCompanies(unittest.TestCase):
    """2026-11-23 다른 업체(상진, 대성정공, 서광테크, 광스틸, 토백이젓갈, 해성메탈, 후암석재) 반영 시험에서 찾아 고친 것."""

    def test_rows_keep_document_order(self):
        # 상진: 견적서 순서(Edge PC, 비전 검사기 …)로 행을 다시 만들어 문서의 행 순서(관제모니터, PC …)가 바뀌었다
        from sync import _doc_order
        items = [Equipment(i, n) for i, n in (("a", "Edge PC"), ("b", "비전 검사기"), ("c", "시험 설비"), ("d", "관제모니터"))]
        old = {"관제모니터": {}, "PC": {}, "EdgePC": {}, "비전검사기": {}}          # 문서의 행(띄어쓰기 무시한 이름) 순서
        self.assertEqual([e.name for e in _doc_order(items, old)], ["관제모니터", "Edge PC", "비전 검사기", "시험 설비"])
        self.assertEqual([e.name for e in _doc_order(items, {})], [e.name for e in items])   # 양식 초안: 기준정보 순서

    def test_maker_line_survives_spec_replacement(self):
        # 상진 게이트웨이 변경: 새 견적서 규격에 제작공급사 줄이 없어, 견적서 문구로 바꾸면서 문서의 그 줄이 사라졌다
        from sync import _kept_maker
        old = "-게이트웨이 :cMT-FHDX-820\n-LS PLC-DN32S\n제작공급사 : (주)큐이노텍"
        self.assertEqual(_kept_maker(old, ["- 게이트웨이 : cMT-G02X"]), ["제작공급사 : 주식회사 큐이노텍"])
        self.assertEqual(_kept_maker(old, ["- 게이트웨이 : cMT-G02X", "- 제조사: 주식회사 큐이노텍"]), [])

    def test_same_spec_ignores_labels_and_list_marks(self):
        from checker import same_spec
        doc = "BizOne-5200\n1D&2D(QR)\nUSB, Bluetooth"
        self.assertTrue(same_spec(doc, "-모델명 : BizOne-5200\n- 사양 : 1D&2D(QR)\nUSB, Bluetooth"))      # 광스틸 바코드 스캐너
        self.assertFalse(same_spec("BizOne-5200\n1D/2D(QR)", "-모델명 : BizOne-5200\n- 사양 : 1D&2D(QR)"))   # 글자가 다르면 다르다
        numbered = "1) 정밀도: 0.01 m/m\n  2) 제어축: X축"
        quote = "- 정밀도: 0.01 m/m\n- 제어축: X축"
        self.assertTrue(same_spec(numbered, quote))                                                          # 광스틸 오토백게이지
        # 도구가 모델명·제조사 줄을 붙인 뒤에도 판정이 같아야 다시 반영해도 바뀌지 않는다
        self.assertTrue(same_spec(numbered + "\n- 모델명: Q-EC-OP-0005\n- 제조사: 주식회사 큐이노텍", quote))
        self.assertFalse(same_spec("-게이트웨이 :cMT-FHDX-820", "- 게이트웨이 : cMT-G02X"))

    def test_group_follows_document_unless_typo(self):
        from name_match import group_from_doc, shares_word
        self.assertTrue(group_from_doc("센서/", "자동화 설비/"))                                   # 대성정공: 문서의 구분을 둔다
        self.assertTrue(group_from_doc("식별시스템\n(RFID, 바코드)/", "IT 시스템/식별시스템"))        # 토백이젓갈·광스틸·해성메탈
        self.assertFalse(group_from_doc("식별시스템 (RFID, 바코드/", "식별시스템 (RFID, 바코드)/"))   # 메딕: 오타는 기준정보로 고친다
        self.assertFalse(group_from_doc("IT\n시스템/디스플레이", "IT 시스템/디스플레이"))
        # 광스틸: 붙여 쓴 "바코드스캐너"가 1.6 의 "RFID (바코드, QR코드)" 행과 같은 설비일 수 있는데 행을 또 넣었다
        self.assertTrue(shares_word("바코드스캐너", "RFID\n(바코드, QR코드)"))
        self.assertTrue(shares_word("무선 바코드 스캐너", "RFID(바코드, QR코드)"))
        self.assertFalse(shares_word("관제모니터", "RFID (바코드, QR코드)"))

    def test_table_names_follow_master_label(self):
        # 표와 범례의 설비명은 같은 설비면 기준정보 표기로 통일한다(2026-11-24 사용자 결정). 칸 안의 줄바꿈은 띄어쓰기로 본다
        from name_match import same_label, table_label
        self.assertTrue(same_label("바코드\n스캐너", "바코드 스캐너"))
        self.assertFalse(same_label("관제 모니터", "관제모니터"))
        self.assertEqual(table_label("바코드\n스캐너", "바코드 스캐너"), "바코드\n스캐너")    # 표기가 같으면 문서의 줄바꿈을 둔다
        self.assertEqual(table_label("관제 모니터", "관제모니터"), "관제모니터")
        self.assertEqual(table_label(None, "관제모니터"), "관제모니터")

    def test_draft_rows_follow_legend_numbers(self):
        # 양식 초안의 2.2 행 순서는 범례 번호 순서다(2026-11-24 사용자 결정). 범례에 넣지 않는 설비는 뒤에 둔다
        from sync import _draft_order
        prj = Project("c", "b", ["가공"], [Equipment("a", "Edge PC", qty_new={"가공": 1}), Equipment("b", "관제모니터", qty_new={"가공": 1}),
                                           Equipment("c", "PC", qty_existing={"가공": 1}),
                                           Equipment("d", "케이블", qty_new={"가공": 1}, in_legend=False)], numbering=["b", "c"])
        self.assertEqual([e.name for e in _draft_order(prj)], ["관제모니터", "PC", "Edge PC", "케이블"])

    def test_duplicate_process_names_use_parent_heading(self):
        # 광스틸 2.2: A동과 C동에 "포장기"가 있어 한 열이 가려졌다(수량을 읽지 못하고, 반영하면 지워진다)
        from checker import process_cols
        t = _table([(0, 0, 3, 1, "구분"), (0, 1, 1, 2, "A동"), (0, 3, 1, 4, "C동"),
                    (1, 1, 1, 2, "포장기"), (1, 3, 1, 2, "출하"), (1, 5, 1, 2, "포장기"),
                    (2, 1, 1, 1, "신규"), (2, 2, 1, 1, "기존"), (2, 3, 1, 1, "신규"), (2, 4, 1, 1, "기존"),
                    (2, 5, 1, 1, "신규"), (2, 6, 1, 1, "기존")])
        self.assertEqual(process_cols(t), {"A동>포장기": 1, "출하": 3, "C동>포장기": 5})

    def test_qty_table_without_price_and_total_row(self):
        # 경기도형 유형1 공고 양식과 해성메탈 V4.1 의 2.2: 단가·금액 열과 "계" 행이 없고 합계가 "소요량 | 기존 활용 | 신규 도입"이다
        from sync import _sync_22_single
        from table_layout import SINGLE, read_22
        t = _table([(0, 0, 2, 1, "구분"), (0, 1, 2, 1, "입고"), (0, 2, 2, 1, "가공"), (0, 3, 1, 3, "합계"),
                    (1, 3, 1, 1, "소요량"), (1, 4, 1, 1, "기존 활용"), (1, 5, 1, 1, "신규 도입"),
                    (2, 0, 1, 1, "PC"), (2, 1, 1, 1, ""), (2, 2, 1, 1, "(1)"), (2, 3, 1, 1, "1"), (2, 4, 1, 1, "(1)"), (2, 5, 1, 1, ""),
                    (3, 0, 1, 1, "태블릿 PC"), (3, 1, 1, 1, "1"), (3, 2, 1, 1, "1"), (3, 3, 1, 1, "2"), (3, 4, 1, 1, ""), (3, 5, 1, 1, "2")])
        etree.SubElement(t.tbl, HP + "pos", treatAsChar="0")
        t.tbl.set("pageBreak", "CELL")
        lay = read_22(t)
        self.assertTrue(lay.ok, lay.reason)
        self.assertEqual((lay.qty_style, lay.price_col, lay.amount_col), (SINGLE, None, None))
        self.assertEqual(lay.total_cols, {"sum": 3, "old": 4, "new": 5})
        self.assertEqual(lay.data_rows, [2, 3])
        prj = Project("c", "b", ["입고", "가공"], [
            Equipment("t", "태블릿 PC", unit_price=400000, qty_new={"입고": 1, "가공": 2}),
            Equipment("p", "PC", qty_existing={"가공": 1}),
            Equipment("x", "시험 설비", unit_price=1000, qty_new={"입고": 1})])
        changes = []
        _sync_22_single(object(), prj, changes, t, lay)
        rows = [[c.text for c in sorted((c for c in Table(t.tbl).cells() if c.row == r), key=lambda c: c.col)] for r in (2, 3, 4)]
        self.assertEqual(rows, [["PC", "", "(1)", "1", "(1)", ""],            # 문서의 행 순서를 지키고 새 설비는 끝에
                                ["태블릿 PC", "1", "2", "3", "", "3"],
                                ["시험 설비", "1", "", "1", "", "1"]])
        self.assertEqual([(c.item, c.field) for c in changes if c.item != "표 속성"],
                         [("시험 설비", "행 추가"), ("태블릿 PC", "가공 수량"), ("태블릿 PC", "합계 수량"), ("태블릿 PC", "신규 수량")])


@unittest.skipUnless((SAMPLES / "plan_v5.hwpx").exists() and (SAMPLES / "project_fixture.json").exists(),
                     "풀잎라인 샘플이 없어 통합 테스트를 건너뜁니다")
class TestSyncPulip(unittest.TestCase):
    def _run(self, prj):
        import tempfile
        from checker import check_all
        from hwpx_doc import HwpxDoc
        from sync import sync_all
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        changes, notes = sync_all(d, prj)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.hwpx"
            d.save(str(out))
            d2 = HwpxDoc(str(out))
            findings = [f for f in check_all(d2, prj) if not f.section.startswith(("문서 앞부분", "1.6 SW, HW"))]
            return changes, notes, findings, d2

    def test_16_new_marks_use_document_mark_style(self):
        """회귀(2026-11-30 전 영역 기능 시험, 풀잎라인 변경 시나리오 한글 PDF): 1.6 의 원래 √ 는 굵은 글자인데, 도구가 빈 칸에 쓴 √ 는
        칸의 보통 글자 모양을 따라 같은 열 안에서 굵기가 달랐다. 새 행(바코드 스캐너), 미도입 -> 신규 도입(Edge PC),
        신규 도입 -> 미도입(지운 관제모니터) 모두 같은 열의 문서 √ 글자 모양을 쓴다."""
        from hwpx_doc import norm
        from p1_sync_demo import scenario
        from table_layout import col16
        prj = Project.load(SAMPLES / "project_fixture.json")
        scenario(prj)
        _, _, _, d2 = self._run(prj)
        t = d2.table_after("SW, HW 보유현황")
        h = {norm(c.text): c.col for c in t.cells() if c.row == 1}
        new_col, no_col = col16(h, 1), col16(h, 3)

        def mark(name, col):
            r = next(c.row for c in t.cells() if c.col == 1 and c.text.strip() == name)
            runs = [x for x in t.cell(r, col).tc.iter(HP + "run") if "√" in "".join(y.text or "" for y in x.iter(HP + "t"))]
            self.assertEqual(len(runs), 1, (name, col))
            return runs[0].get("charPrIDRef")
        self.assertEqual(mark("Edge PC", new_col), mark("콩 자동 투입기", new_col))       # 콩 자동 투입기 √ 는 손대지 않은 문서 글자
        self.assertEqual(mark("바코드 스캐너", new_col), mark("콩 자동 투입기", new_col))
        self.assertEqual(mark("관제 모니터", no_col), mark("제어시스템", no_col))

    def test_no_change_master_only_fixes_rules(self):
        changes, _, findings, _ = self._run(Project.load(SAMPLES / "project_fixture.json"))
        # 규격에 모델명·제조사 줄을 넣어 4.3 이 길어지므로 쪽 경계에서 나눌 수 있게 바꾼다(2026-11-23부터).
        # 표의 설비명은 기준정보 표기로 통일한다(2026-11-24): 문서 "관제 모니터"·"태블릿PC" -> "관제모니터"·"태블릿 PC"
        self.assertEqual(sorted({c.field for c in changes}), ["규격", "명칭", "쪽 경계 나눔"])
        self.assertTrue(all(c.before.replace(" ", "") == c.after.replace(" ", "") for c in changes if c.field == "명칭"))
        self.assertEqual(findings, [])

    def test_master_order_and_group_do_not_rewrite_document(self):
        # 기준정보의 설비 순서(견적서 순서)나 자동 분류한 구분이 문서와 달라도 문서의 행 순서·구분·"설치 하드웨어" 문장은 그대로 둔다
        # (2026-11-23 상진·대성정공 등 다른 업체 시험). 되돌리면 2.2·4.3 의 행 순서가 뒤집히고 구분이 "센서"로 바뀐다
        from hwpx_doc import HwpxDoc, para_text
        d0 = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        names = lambda d, head, col: [c.text.strip() for c in sorted(d.table_after(head).cells(), key=lambda c: c.row)      # noqa: E731
                                      if c.col == col and c.row >= 1 and c.text.strip()]
        line = para_text(d0.find_paragraph("설치 하드웨어")[1])
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment.reverse()
        next(e for e in prj.equipment if e.name == "관제모니터").group = "센서"
        changes, _, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        self.assertEqual(sorted({c.field for c in changes}), ["규격", "명칭", "쪽 경계 나눔"])   # 순서를 뒤집지 않았을 때와 같다
        flat = lambda xs: [x.replace(" ", "") for x in xs]      # noqa: E731  (설비명 표기는 기준정보로 통일되므로 띄어쓰기는 빼고 견준다)
        self.assertEqual(flat(names(d, "도입예정 장비 세부내역", 0)), flat(names(d0, "도입예정 장비 세부내역", 0)))
        self.assertEqual(flat(names(d, "H/W 구입비(B)", 2)), flat(names(d0, "H/W 구입비(B)", 2)))
        self.assertEqual(para_text(d.find_paragraph("설치 하드웨어")[1]), line)

    def test_tables_use_master_names_but_sentences_keep_theirs(self):
        # 표(1.6, 2.2, 4.3)의 설비명은 기준정보 표기로 통일하고, 본문 문장의 표기는 그대로 둔다(2026-11-24 사용자 결정).
        # 도구가 쓰지 않는 표의 표기 차이는 고치지 않고 알린다
        from checker import check_16, check_22, check_43, table_name_notes
        from hwpx_doc import HwpxDoc, para_text
        from name_match import same_label
        prj = Project.load(SAMPLES / "project_fixture.json")
        d0 = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        before = [f for f in check_16(d0, prj) + check_22(d0, prj) + check_43(d0, prj) if f.field == "명칭"]
        self.assertTrue(before)                                    # 반영 전: 표의 표기가 기준정보와 다른 곳을 알린다
        self.assertTrue(all(f.doc.replace(" ", "") == f.expected.replace(" ", "") for f in before))
        line = para_text(d0.find_paragraph("설치 하드웨어")[1])
        changes, notes, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        self.assertEqual(para_text(d.find_paragraph("설치 하드웨어")[1]), line)
        masters = {e.name.replace(" ", ""): e.name for e in prj.hw_items}
        for head, col in (("도입예정 장비 세부내역", 0), ("H/W 구입비(B)", 2), ("SW, HW 보유현황", 1)):
            for c in d.table_after(head).cells():
                key = c.text.replace(" ", "").replace("\n", "")
                if c.col == col and key in masters:
                    self.assertTrue(same_label(c.text, masters[key]), (head, c.text))
        prj.find("데이터 수집장치").name = "데이터 수집 장치"       # 다른 담당자 표(수집 표 등)에 남은 이전 표기는 알리기만 한다
        note = table_name_notes(d, prj)
        self.assertTrue(note and all("기준정보 '데이터 수집 장치'" in n for n in note), note)

    def test_rounded_amount_is_not_reported_after_sync(self):
        # 1.6 은 백만원 소수 둘째 자리로 쓴다(135,000원 -> "0.14"). 대조가 반올림 전 값(0.135)과 비교해 반영 직후에도
        # 거짓 차이가 났다(2026-11-23, 담꽃 반영 시험). 2.2 만원도 같은 방식으로 비교한다
        from checker import check_16
        prj = Project.load(SAMPLES / "project_fixture.json")
        tab = next(e for e in prj.equipment if e.name == "태블릿 PC")
        tab.unit_price = 135_000
        _, _, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        self.assertEqual([f for f in check_16(d, prj) if f.item == "태블릿 PC"], [])

    def test_empty_master_spec_keeps_document_spec(self):
        # 화면에서 규격 없이 넣은 설비를 반영하면 4.3 의 문서 규격이 빈 칸으로 지워졌다(2026-11-23, 담꽃 반영 시험).
        # 기준정보 규격이 비어 있으면 문서 규격을 두고, 대조도 규격을 비교하지 않는다
        prj = Project.load(SAMPLES / "project_fixture.json")
        mon = next(e for e in prj.equipment if e.name == "관제모니터")
        mon.spec = ""
        changes, _, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        self.assertFalse(any(c.item.replace(" ", "") == "관제모니터" and c.field == "규격" for c in changes))
        t43 = d.table_after("H/W 구입비(B)")
        self.assertIn("UHD", next(t43.cell(c.row, c.col + 1).text for c in t43.cells() if c.text.replace(" ", "") == "관제모니터"))

    def test_same_name_equipment_with_different_models(self):
        # 같은 명칭, 다른 모델명·규격·단가의 설비 두 개(2026-11-26 사용자 결정): 2.2·4.3·1.6 에 행이 하나씩 생기고, 4.3 은 규격 칸의
        # 모델명으로 짝짓는다. 반영한 문서를 다시 대조하면 차이가 없고, 다시 반영해도 표가 바뀌지 않는다(명칭 하나로 짝지으면 두 번째 설비가
        # 첫 행과 섞여 매번 "바뀜"이 나온다)
        import copy as _copy
        import tempfile
        from checker import check_all
        from hwpx_doc import HwpxDoc
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        base = prj.find("데이터 수집장치")
        twin = _copy.deepcopy(base)
        twin.id, twin.model, twin.spec, twin.unit_price, twin.maker = "eq_twin", "TWIN-100", "- 통신: LTE", 777_000, "다른제조사"
        twin.qty_new, twin.qty_existing = {prj.columns[0]: 1}, {}
        prj.equipment.insert(prj.equipment.index(base) + 1, twin)
        changes, _, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        key = "데이터수집장치"
        t22 = d.table_after("도입예정 장비 세부내역")
        self.assertEqual(sum(1 for c in t22.cells() if c.col == 0 and c.text.replace(" ", "") == key), 2)
        t43 = d.table_after("H/W 구입비(B)")
        rows = [c.row for c in t43.cells() if c.col == 2 and c.text.replace(" ", "") == key]
        specs = [t43.cell(r, 3).text for r in rows]
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum("TWIN-100" in s for s in specs), 1)
        twin_row = rows[["TWIN-100" in s for s in specs].index(True)]
        self.assertIn("777", t43.cell(twin_row, 4).text)                   # 짝지은 행에 그 설비의 단가
        with tempfile.TemporaryDirectory() as tmp:                         # 다시 반영: 표가 바뀌지 않는다
            out = Path(tmp) / "again.hwpx"
            d.save(str(out))
            d2 = HwpxDoc(str(out))
            again, _ = sync_all(d2, prj)
            self.assertEqual([c for c in again if c.section.startswith(("2.2", "4.3", "1.6"))], [])
            self.assertEqual([f for f in check_all(d2, prj) if not f.section.startswith(("문서 앞부분", "1.6 SW, HW"))], [])

    def test_removing_one_of_same_name_equipment_deletes_its_rows(self):
        """회귀(2026-12-02 전사 점검): 같은 명칭 설비 둘 중 하나를 지우고 다시 반영하면, 남은 하나로는 '같은 명칭 여럿'이 아니라서
        두 문서 행이 한 열쇠로 겹쳤다. 1.6 은 두 행 모두 남은 설비의 금액으로 덮어 금액이 두 번 들어갔고, 2.2·4.3 은 지운 설비의 행을
        남은 설비 값으로 '바꾼' 것처럼 알렸다. 둘째 행부터는 기준정보에 없는 행으로 보고 지운다."""
        import copy as _copy
        import tempfile
        from hwpx_doc import HwpxDoc
        from form_config import find_table
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        base = prj.find("데이터 수집장치")
        twin = _copy.deepcopy(base)
        twin.id, twin.model, twin.spec, twin.unit_price, twin.maker = "eq_twin", "TWIN-100", "- 통신: LTE", 777_000, "다른제조사"
        twin.qty_new, twin.qty_existing = {prj.columns[0]: 1}, {}
        prj.equipment.insert(prj.equipment.index(base) + 1, twin)
        _, _, _, d = self._run(prj)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "twins.hwpx"
            d.save(str(out))
            d2 = HwpxDoc(str(out))
            prj.equipment.remove(twin)
            changes, _ = sync_all(d2, prj)
            t16 = find_table(d2, "t16")
            self.assertEqual(sum(1 for c in t16.cells() if c.text.replace(" ", "") == "데이터수집장치" and c.col == 1), 1)
            removed = {c.section[:3] for c in changes if c.item.replace(" ", "") == "데이터수집장치" and "행 삭제" in str(c)}
            self.assertEqual(removed, {"1.6", "2.2", "4.3"})

    def test_removing_one_of_same_name_equipment_with_deletable_names(self):
        """회귀(2026-12-02 점검): 화면의 반영은 1.6 에서 지워도 되는 행을 지운 설비의 이름으로 준다(sync_run._deletable_16). 같은 명칭
        둘째 행의 열쇠("명칭#+1")를 그 이름과 견주어 지운 설비의 1.6 행이 남고 '확인 필요'만 났다. 또 그 열쇠가 없어진 것을 지운 설비로
        보아, 기준정보에 남은 설비를 본문 설치 하드웨어 목록에서 빼고 '삭제된 설비'로 알렸다."""
        import copy as _copy
        import tempfile
        from hwpx_doc import HwpxDoc, norm, para_text
        from form_config import find_table
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        base = prj.find("데이터 수집장치")
        twin = _copy.deepcopy(base)
        twin.id, twin.model, twin.spec, twin.unit_price, twin.maker = "eq_twin", "TWIN-100", "- 통신: LTE", 777_000, "다른제조사"
        twin.qty_new, twin.qty_existing = {prj.columns[0]: 1}, {}
        prj.equipment.insert(prj.equipment.index(base) + 1, twin)
        _, _, _, d = self._run(prj)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "twins.hwpx"
            d.save(str(out))
            d2 = HwpxDoc(str(out))
            _, p = d2.find_paragraph("설치 하드웨어")
            for t in p.findall(".//hp:t", NS):               # 본문 목록에 남는 설비(데이터 수집장치)를 적어 둔다
                if t.text and "콩 자동 투입기" in t.text:
                    t.text = t.text.replace("콩 자동 투입기", "콩 자동 투입기, 데이터 수집장치")
            self.assertIn("데이터 수집장치", para_text(p))
            prj.equipment.remove(twin)
            changes, notes = sync_all(d2, prj, deletable_16={norm(twin.name)})
            t16 = find_table(d2, "t16")
            self.assertEqual(sum(1 for c in t16.cells() if c.text.replace(" ", "") == "데이터수집장치" and c.col == 1), 1)
            self.assertIn("1.6", {c.section[:3] for c in changes if c.item.replace(" ", "") == "데이터수집장치" and "행 삭제" in str(c)})
            self.assertFalse([n for n in notes if "데이터 수집장치" in n and ("삭제하지 않았습니다" in n or "삭제된 설비" in n)])
            self.assertIn("데이터 수집장치", para_text(d2.find_paragraph("설치 하드웨어")[1]))

    def test_scenario_b(self):
        from p1_sync_demo import scenario
        prj = Project.load(SAMPLES / "project_fixture.json")
        scenario(prj)
        changes, notes, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        t43 = d.table_after("H/W 구입비(B)")
        self.assertIn("86,000", t43.cell(t43.rows - 1, 6).text)
        t22 = d.table_after("도입예정 장비 세부내역")
        self.assertEqual(t22.cell(t22.rows - 1, 18).text.strip(), "8,600")
        t44 = d.table_after("N/W 구축비")
        self.assertIn("1,500", t44.cell(t44.rows - 1, t44.cols - 1).text)
        # 총사업비 고정(2026-11-26 결정): H/W 4,670 + N/W 1,500 = 6,170천원은 두 행의 정부지원금 칸에서 늘었으므로
        # S/W 개발비(A)의 정부지원금 칸을 그만큼 줄이고 A 합계는 칸들의 합으로 둔다. 4.2 할인은 고치지 않는다
        t41 = d.table_after("4.1 총괄")
        total = [t41.cell(t41.rows - 1, c).text.strip() for c in (1, 2, 3, 4)]
        self.assertEqual(total, ["160,000천원", "40,000천원", "181,000천원", "381,000천원"])   # 현금·현물·정부지원금·합계 모두 그대로
        self.assertEqual(t41.cell(2, 1).text.strip(), "157,300")       # A 현금은 그대로(H/W·N/W 현금 칸이 바뀌지 않음)
        self.assertEqual(t41.cell(2, 3).text.strip(), "91,140")        # 정부지원금 97,310 - 6,170
        self.assertEqual(t41.cell(2, 4).text.strip(), "248,440")       # 157,300 + 91,140
        t42 = d.table_after("S/W 구입·개발비")
        self.assertEqual(t42.cell(24, 7).text.strip(), "-57,865,712원")  # 할인은 그대로
        self.assertIn("254,610,000", t42.cell(25, 7).text)
        self.assertFalse([c for c in changes if c.section.startswith("4.2")])
        self.assertFalse(any("총사업비" in n and "바뀌었" in n for n in notes))
        self.assertTrue(any("4.2 S/W 개발비 표와" in n and "248,440" in n for n in notes))

    def test_43_rows_copy_a_cell_with_full_borders(self):
        # 후암석재 V2.0: 4.3 첫 행의 규격 칸만 테두리 없는 모양이라(선은 옆·아래 칸의 것), 첫 행을 본떠 만든 모든 행의 규격 칸 사이
        # 가로줄이 사라졌다(2026-11-24 한글 PDF 확인). 열마다 테두리가 온전한 칸을 본뜬다
        from hwpx_doc import NS, HwpxDoc
        from sync import _border_sides, sync_all
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        hh = "{%s}" % NS["hh"]
        bare = next((b.get("id") for b in d.header.iter(hh + "borderFill")
                     if all((b.find(hh + s + "Border").get("type") or "NONE") == "NONE" for s in ("left", "right", "top", "bottom"))), None)
        if bare is None:
            self.skipTest("테두리 없는 칸 모양이 없는 문서")
        t43 = d.table_after("H/W 구입비(B)")
        first = t43.cell(1, 3)                                    # 첫 설비 행의 규격 칸을 테두리 없는 모양으로 바꾼다
        self.assertEqual(_border_sides(d, first.tc), 4)
        first.tc.set("borderFillIDRef", bare)
        sync_all(d, Project.load(SAMPLES / "project_fixture.json"))
        t43 = d.table_after("H/W 구입비(B)")
        total = next(c.row for c in t43.cells() if c.text.replace(" ", "").startswith("합계"))
        self.assertEqual([_border_sides(d, c.tc) for c in t43.cells() if c.col == 3 and 1 <= c.row < total], [4] * (total - 1))

    def test_document_nw_rows_survive_master_without_nw(self):
        # 기준정보에 N/W 항목이 없으면 문서의 4.4 행을 지우고 4.1 N/W 를 0 으로 썼다(2026-11-23 광스틸 "OPC UA 랜공사").
        # 도구가 다루지 않는 내용이므로 그대로 두고 알린다. 대조도 한 건으로만 알린다
        from checker import check_44
        from p1_sync_demo import scenario
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        scenario(prj)                                           # N/W 항목(LAN 배선 공사 1,500천원)을 넣는 시나리오
        _, _, _, d = self._run(prj)
        prj.equipment = [e for e in prj.equipment if e.cost_type != "NW"]
        changes, notes = sync_all(d, prj)
        t44 = d.table_after("N/W 구축비")
        self.assertIn("1,500", t44.cell(t44.rows - 1, t44.cols - 1).text)
        self.assertEqual([c for c in changes if c.section.startswith(("4.4", "4.1", "4.2"))], [])
        self.assertTrue(any("4.4 N/W 구축비: 기준정보에 N/W 항목이 없어" in n for n in notes))
        self.assertEqual([f.kind for f in check_44(d, prj)], ["문서에만 있음"])

    def test_existing_only_22_price_and_43(self):
        """기존 수량만 있는 설비는 4.3 구입비에 넣지 않고 2.2 추정단가는 0으로 쓰므로(2026-11-23 결정), 반영 직후 점검이 0건이다."""
        from checker import check_43
        from hwpx_doc import HwpxDoc
        prj = Project.load(SAMPLES / "project_fixture.json")
        e = prj.equipment[0]                                  # 콩 자동 투입기: 신규 1대 → 기존 1대
        e.qty_existing, e.qty_new = e.qty_new, {}
        _, _, findings, d = self._run(prj)
        self.assertEqual(findings, [])
        t22 = d.table_after("도입예정 장비 세부내역")
        row = next(c.row for c in t22.cells() if c.col == 0 and c.text.strip() == e.name)
        self.assertEqual(t22.cell(row, 1).text.strip(), "0")
        # 반영 전 문서(4.3에 그 설비 행이 남아 있음)는 "기존 설비"라는 이유로 알린다
        before = [f for f in check_43(HwpxDoc(str(SAMPLES / "plan_v5.hwpx")), prj) if f.item == e.name]
        self.assertEqual([(f.kind, f.expected) for f in before], [("문서에만 있음", "기존 설비(신규 수량 없음)")])

    def test_budget_summary_before_after(self):
        """사업비 요약: 설비가 늘면 H/W·N/W·S/W·할인이 바뀌고 총사업비는 그대로다(시나리오 B)."""
        from hwpx_doc import HwpxDoc
        from p1_sync_demo import scenario
        from sync import budget_summary
        prj = Project.load(SAMPLES / "project_fixture.json")
        scenario(prj)
        before = dict(budget_summary(HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))))
        _, _, _, d = self._run(prj)
        after = dict(budget_summary(d))
        self.assertEqual(list(after), ["4.1 H/W 구입비(천원)", "4.1 N/W 구축비(천원)", "4.1 S/W 개발비(천원)",
                                       "4.1 총사업비(천원)", "4.2 할인(원)"])
        self.assertEqual((before["4.1 S/W 개발비(천원)"], after["4.1 S/W 개발비(천원)"]), ("254,610", "248,440"))
        self.assertEqual(after["4.2 할인(원)"], before["4.2 할인(원)"])       # 할인은 고치지 않는다(2026-11-26)
        self.assertEqual(before["4.1 총사업비(천원)"], after["4.1 총사업비(천원)"])

    def test_hw_removed_moves_gov_to_sw(self):
        """H/W 가 모두 빠지면 줄어든 H/W 정부지원금만큼 S/W 개발비(A)의 정부지원금이 늘고 총사업비는 그대로다.
        전에는 4.2 할인이 0에서 멈추고 총사업비가 357,535천원으로 바뀌었다(2026-11-26 사용자 결정으로 할인은 고치지 않음)."""
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment = [e for e in prj.equipment if e.cost_type == "NW"]   # H/W 81,330천원이 모두 빠짐
        _, notes, _, d = self._run(prj)
        t42 = d.table_after("S/W 구입·개발비")
        self.assertEqual(t42.cell(24, 7).text.strip(), "-57,865,712원")
        t41 = d.table_after("4.1 총괄")
        self.assertEqual([t41.cell(t41.rows - 1, c).text.strip() for c in (1, 3, 4)], ["160,000천원", "181,000천원", "381,000천원"])
        self.assertEqual((t41.cell(2, 3).text.strip(), t41.cell(2, 4).text.strip()), ("178,640", "335,940"))   # 97,310 + 81,330
        self.assertFalse(any("총사업비" in n and "바뀌" in n for n in notes))

    def test_no_discount_row_keeps_total(self):
        """할인 행이 없는 양식도 S/W 개발비(A)로 총사업비를 지킨다(전에는 '할인 행을 찾지 못해' 총사업비가 바뀌었다)."""
        from hwpx_doc import HwpxDoc
        from p1_sync_demo import scenario
        from sync import Change, sync_41
        prj = Project.load(SAMPLES / "project_fixture.json")
        scenario(prj)
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        t42 = d.table_after("S/W 구입·개발비")
        t42.cell(24, 0).tc.find(".//hp:t", NS).text = "조정"      # 할인 행 이름을 바꿔 '없는 양식'으로 만든다
        changes: list[Change] = []
        notes: list[str] = []
        sync_41(d, prj, changes, notes)
        t41 = d.table_after("4.1 총괄")
        self.assertIn("381,000", t41.cell(t41.rows - 1, 4).text)
        self.assertEqual(t41.cell(2, 4).text.strip(), "248,440")
        self.assertFalse(any("할인' 행을 찾지 못해" in n or "총사업비가" in n for n in notes))

    def test_funding_amounts_fill_cash_and_kind(self):
        """반영 창에서 재원 금액을 적으면(2026-11-27 시연 회의, 2026-11-30 사용자 요청으로 비율 대신 금액) 4.1 H/W 구입비 행의 현금·현물을
        그 금액으로 쓰고 나머지를 정부지원금으로 쓴다. 총사업비는 지금처럼 S/W 개발비(A) 행으로 지킨다. 적지 않으면 문서의 현금·현물을
        그대로 둔다. 반영 창에는 지금 H/W 금액과 문서의 이전 값을 보인다(funding_view)."""
        from hwpx_doc import HwpxDoc, cell_number
        from sync import Change, funding_view, sync_41
        prj = Project.load(SAMPLES / "project_fixture.json")
        k = round(prj.hw_total / 1000)
        # 이 문서의 S/W 개발비(A) 행에는 현물이 없어 현물을 넣으면 총사업비가 바뀐다
        prj.funding = {"hw": {"gov": (k - 30_000) * 1000, "cash": 30_000_000, "kind": 0}}
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        view = funding_view(d, prj)
        self.assertEqual((view["hw_total"], view["cols"]), (prj.hw_total, True))
        self.assertEqual(view["before"]["hw"], {"gov": 81330, "cash": 0, "kind": None, "sum": 81330})   # 문서의 이전 값(천원, 빈칸 None)
        t41 = d.table_after("4.1 총괄")
        total0 = t41.cell(t41.rows - 1, 4).text.strip()
        changes: list[Change] = []
        notes: list[str] = []
        sync_41(d, prj, changes, notes)
        hw = next(c.row for c in t41.cells() if c.col == 0 and c.text.replace(" ", "").startswith("H/W"))
        cash, kind, gov, tot = (cell_number(t41.cell(hw, c).text) for c in (1, 2, 3, 4))
        self.assertEqual((cash, kind, gov, tot), (30_000, 0, k - 30_000, k))
        self.assertEqual(t41.cell(t41.rows - 1, 4).text.strip(), total0)          # 총사업비는 그대로
        self.assertTrue(any(c.item.startswith("H/W") and "현금" in c.field for c in changes))
        self.assertFalse(any("적은 재원의 합" in n for n in notes))

    def test_43_without_new_equipment_total_is_zero(self):
        """회귀(2026-12-02 전사 점검): 4.3 에 넣을 신규 설비가 없어 행이 0개가 되면 합계 계산식이 "=SUM(?k:?k-1)"로 합계 칸 자신을
        더해 이전 합계(81,330천원)가 남았다(한글에서는 순환 계산식). 행이 없으면 0 을 쓴다."""
        from form_config import find_table
        from hwpx_doc import HwpxDoc, cell_number
        from sync import sync_43
        prj = Project.load(SAMPLES / "project_fixture.json")
        for e in prj.equipment:                          # 모두 기존 수량으로 옮긴다
            e.qty_existing = {k: e.qty_existing.get(k, 0) + e.qty_new.get(k, 0) for k in {*e.qty_existing, *e.qty_new}}
            e.qty_new = {}
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        sync_43(d, prj, [])
        t = find_table(d, "t43")
        row = next(c.row for c in t.cells() if c.text.replace(" ", "").startswith("합계"))
        self.assertEqual(cell_number(t.cell(row, t.cols - 1).text), 0)

    def test_funding_with_sub_thousand_total_is_not_reported(self):
        """회귀(2026-12-02 전사 점검): 합계에 천원 미만 금액이 있으면(…500원) 반영이 적은 재원의 합을 천원 미만까지 견주어, 반영 창에서
        맞게 적어도 늘 '적은 재원의 합이 다르다'고 알렸다. 저장 때와 같이 천원 사사오입(master_edit.funding_total)으로 견준다."""
        from hwpx_doc import HwpxDoc
        from master_edit import funding_total
        from sync import sync_41
        prj = Project.load(SAMPLES / "project_fixture.json")
        e = next(x for x in prj.hw_items if x.new_total > 0)               # 합계를 끝자리 500원, 천원 자리 짝수로 맞춘다
        t = next(t for t in range(prj.hw_total, prj.hw_total + 4_000_000) if t % 1000 == 500 and (t // 1000) % 2 == 0
                 and (t - prj.hw_total) % e.new_total == 0)
        e.unit_price += (t - prj.hw_total) // e.new_total
        self.assertEqual(prj.hw_total % 1000, 500)
        want = funding_total(prj.hw_total)
        prj.funding = {"hw": {"gov": want - 30_000_000, "cash": 30_000_000, "kind": 0}}
        notes: list[str] = []
        sync_41(HwpxDoc(str(SAMPLES / "plan_v5.hwpx")), prj, [], notes)
        self.assertFalse(any("적은 재원의 합" in n for n in notes), notes)

    def test_funding_amounts_after_equipment_change(self):
        """재원을 적은 뒤 설비가 바뀌어 합이 지금 H/W 구입비와 다르면 현금·현물은 적은 값으로 두고 나머지를 정부지원금으로 쓰며 알린다."""
        from hwpx_doc import HwpxDoc, cell_number
        from sync import Change, sync_41
        prj = Project.load(SAMPLES / "project_fixture.json")
        k = round(prj.hw_total / 1000)
        prj.funding = {"hw": {"gov": (k + 5_000 - 10_000) * 1000, "cash": 10_000_000, "kind": 0}}   # 5,000천원 많을 때 적은 값
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        notes: list[str] = []
        sync_41(d, prj, [], notes)
        t41 = d.table_after("4.1 총괄")
        hw = next(c.row for c in t41.cells() if c.col == 0 and c.text.replace(" ", "").startswith("H/W"))
        self.assertEqual([cell_number(t41.cell(hw, c).text) for c in (1, 3)], [10_000, k - 10_000])
        self.assertTrue(any("적은 재원의 합" in n and "H/W" in n for n in notes))

    def test_sw_cell_cannot_turn_negative(self):
        """H/W 가 S/W 개발비(A)의 정부지원금보다 많이 늘면 A 정부지원금은 0에서 멈추고 총사업비가 바뀐다고 알린다."""
        prj = Project.load(SAMPLES / "project_fixture.json")
        e = next(e for e in prj.equipment if e.cost_type != "NW" and e.new_total)
        e.unit_price += 100_000_000 // e.new_total + 1          # H/W 가 1억 원 넘게 는다(A 정부지원금 97,310천원보다 많다)
        _, notes, _, d = self._run(prj)
        t41 = d.table_after("4.1 총괄")
        self.assertEqual(t41.cell(2, 3).text.strip(), "0")
        self.assertEqual(t41.cell(2, 4).text.strip(), "157,300")       # 현금만 남는다
        self.assertTrue(any("0보다 작아져야" in n for n in notes))
        self.assertTrue(any("총사업비가" in n for n in notes))

    def test_old_amount_notes_grouped_by_section(self):
        """4.1 밖에 남은 이전 금액은 절마다 한 줄로 알린다(2026-12-02 알림 점검: 4.2 의 금액 칸마다 같은 알림이 한 줄씩 나왔다)."""
        from hwpx_doc import HwpxDoc
        from sync import _notify_old_amount, find_table
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        notes = []
        _notify_old_amount(d, find_table(d, "t41"), "254,610", "S/W 개발비", notes)
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].startswith("[확인 필요] 이전 S/W 개발비 '254,610'이 남아 있습니다(다른 담당 영역이라 고치지 않았습니다): 4.2"))
        self.assertTrue(notes[0].endswith(" 외 1곳"), notes[0])

    def test_hw_over_half_of_total_is_a_check_item(self):
        """H/W 구입비가 총사업비의 절반을 넘으면 '[확인 필요]'로 알린다. 전에는 '[규칙]' 머리말이라 화면의 '그 밖의 알림'에 묶였다
        (2026-12-02 알림 점검)."""
        prj = Project.load(SAMPLES / "project_fixture.json")
        e = next(e for e in prj.equipment if e.cost_type != "NW" and e.new_total)
        e.unit_price += 400_000_000 // e.new_total + 1          # H/W 가 4억 원 넘게 는다(총사업비 절반을 넘는다)
        _, notes, _, _ = self._run(prj)
        over = [n for n in notes if "절반을 넘습니다" in n]
        self.assertEqual(len(over), 1, notes)
        self.assertTrue(over[0].startswith("[확인 필요] 4.1 H/W 구입비 "), over[0])
        self.assertIn("천원의 절반을 넘습니다(작성 규칙: H/W 구입비는 총사업비의 절반 이하)", over[0])


if __name__ == "__main__":
    unittest.main()
