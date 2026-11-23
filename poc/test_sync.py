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
        self.assertEqual(sorted({c.field for c in changes}), ["규격"])
        self.assertEqual(findings, [])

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
