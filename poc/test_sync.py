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


class TestSpecForDoc(unittest.TestCase):
    def test_adds_model_and_maker_for_q_code(self):
        e = Equipment("b", "콩 자동 투입기", model="Q-EC-IP-0002", spec="-전원: 220V")
        self.assertEqual(spec_for_doc(e), ["-전원: 220V", "- 모델명: Q-EC-IP-0002", "- 제조사: 주식회사 큐이노텍"])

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

    def test_no_change_master_only_fixes_rules(self):
        changes, _, findings, _ = self._run(Project.load(SAMPLES / "project_fixture.json"))
        # 규격에 모델명·제조사 줄을 넣어 4.3 이 길어지므로 쪽 경계에서 나눌 수 있게 바꾼다(2026-11-23부터)
        self.assertEqual(sorted({c.field for c in changes}), ["규격", "쪽 경계 나눔"])
        self.assertEqual(findings, [])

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
        # 총사업비 고정: H/W 4,670 + N/W 1,500 = 6,170천원만큼 4.2 할인을 더 깎고 S/W 개발비를 줄인다
        t41 = d.table_after("4.1 총괄")
        self.assertIn("381,000", t41.cell(t41.rows - 1, 4).text)
        self.assertIn("181,000", t41.cell(t41.rows - 1, 3).text)     # 정부지원금 합계도 그대로
        self.assertEqual(t41.cell(2, 4).text.strip(), "248,440")       # S/W 개발비 254,610 - 6,170
        self.assertEqual(t41.cell(2, 3).text.strip(), "91,140")        # 정부지원금 97,310 - 6,170
        t42 = d.table_after("S/W 구입·개발비")
        self.assertEqual(t42.cell(24, 7).text.strip(), "-64,035,712원")  # -57,865,712 - 6,170,000
        self.assertIn("248,440,000", t42.cell(25, 7).text)
        self.assertEqual(t42.cell(25, 3).text.strip(), "249,980,570")   # 고치지 않은 열의 합계(양재혁 님 영역)는 그대로
        self.assertFalse(any("총사업비가" in n for n in notes))
        self.assertTrue(any("할인 금액을" in n for n in notes))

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
        self.assertEqual(after["4.2 할인(원)"], "-64,035,712")
        self.assertEqual(before["4.1 총사업비(천원)"], after["4.1 총사업비(천원)"])

    def test_discount_cannot_turn_positive(self):
        """설비 금액이 할인보다 많이 줄면 할인은 0에서 멈추고 총사업비가 바뀐다고 알린다."""
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment = [e for e in prj.equipment if e.cost_type == "NW"]   # H/W 81,330천원이 모두 빠짐
        _, notes, _, d = self._run(prj)
        t42 = d.table_after("S/W 구입·개발비")
        self.assertEqual(t42.cell(24, 7).text.strip(), "0원")
        t41 = d.table_after("4.1 총괄")
        self.assertIn("357,535", t41.cell(t41.rows - 1, 4).text)     # 381,000 - 81,330 + 57,865.712
        self.assertTrue(any("0보다 커져야" in n for n in notes))
        self.assertTrue(any("총사업비가" in n for n in notes))

    def test_no_discount_row_changes_total(self):
        """할인 행이 없는 양식은 총사업비가 바뀌고 알린다(만들지 않는다)."""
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
        self.assertIn("387,170", t41.cell(t41.rows - 1, 4).text)   # 381,000 + H/W 4,670 + N/W 1,500
        self.assertTrue(any("'할인' 행을 찾지 못해" in n for n in notes))
        self.assertTrue(any("총사업비가" in n for n in notes))


if __name__ == "__main__":
    unittest.main()
