"""양식 설정(form_config) 테스트: 설정 읽기, 표 찾기, 다른 사업 문서(정부일반형)에서 설정만으로 표를 찾는지.

실행: python -m unittest test_form_config   (poc 폴더에서)
통합 테스트는 samples/dulpul/plan_v4.hwpx(정부일반형 2026 문서 사본)가 있을 때만 실행된다. 양식 판별의 동점 시험(TestProbeTie)은
samples/templates/forms 의 충남소기업형_2026 공고 양식 사본이 있을 때만 실행된다.
"""
import json
import tempfile
import unittest
from pathlib import Path

from equipment import Equipment, Project
from form_config import DEFAULT_FORM, FormError, attach, find_table, form_of, heading, load_form, open_doc, preset_names
from hwpx_doc import norm as norm_
from test_draft import form_copy

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
DULPUL = SAMPLES / "dulpul" / "plan_v4.hwpx"


class TestLoadForm(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, data):
        (self.dir / "form.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_default_without_file(self):
        self.assertEqual(load_form(self.dir), DEFAULT_FORM)
        self.assertEqual(load_form(None)["headings"]["t22"], "도입예정 장비 세부내역")

    def test_base_preset_then_own_values(self):
        self.assertIn("정부일반형_2026", preset_names())
        self.write({"base": "정부일반형_2026", "headings": {"t44": "N/W 구축비(D)"}})
        form = load_form(self.dir)
        self.assertEqual(form["name"], "정부일반형 2026")
        # 사업별 설정. 수집 표 제목은 목록이다: 들풀은 "2.5 데이터 집계 포인트" 아래 "<데이터집계표>", 광스틸은 2.5 절 밖에 "<데이터 집계표>"가
        # 있어 "데이터 집계 포인트"로 찾으면 다른 표를 잡았다(양식 판별이 경기도형으로 잘못 골랐다, 2026-11-23 광스틸 V5.0)
        self.assertEqual(form["headings"]["plan_table"], ["데이터 집계표", "데이터 집계 포인트"])
        self.assertEqual(form["headings"]["t44"], "N/W 구축비(D)")                 # 고객사 설정이 덮어씀
        self.assertEqual(form["headings"]["t22"], DEFAULT_FORM["headings"]["t22"])  # 나머지는 기본값
        self.assertEqual(form["plan_columns"], {"equipment": "", "device": "장비", "process": "공정", "data": "데이터 유형",
                                                "data_type": "데이터 종류", "cycle": "데이터 전송 주기", "location": "위치"})
        self.assertEqual(DEFAULT_FORM["plan_columns"]["device"], "디바이스")         # 기본값은 바뀌지 않는다

    def test_jeonbuk_has_no_existing_rows_in_t16(self):
        """전북지역특화형 1.6 에는 기존 장비(PC·모바일) 행이 없다(2026-11-23 사용자 결정). 점검이 그 행을 기대하지 않는다."""
        self.write({"base": "전북지역특화형_2026"})
        self.assertIs(load_form(self.dir)["t16_existing_rows"], False)

    def test_errors(self):
        self.write({"base": "없는 양식"})
        with self.assertRaises(FormError):
            load_form(self.dir)
        self.write({"headings": {"t99": "x"}})
        with self.assertRaises(FormError):
            load_form(self.dir)
        (self.dir / "form.json").write_text("{", encoding="utf-8")
        with self.assertRaises(FormError):
            load_form(self.dir)
        self.write({"absent": ["t99"]})                 # 없는 항목(absent)은 headings 의 이름만 받는다
        with self.assertRaises(FormError):
            load_form(self.dir)
        self.write({"absent": ["t16", "hw"]})
        self.assertEqual(load_form(self.dir)["absent"], ["t16", "hw"])
        self.assertEqual(DEFAULT_FORM["absent"], [])

    def test_form_of_and_heading(self):
        class Doc:
            def __init__(self):
                self.asked = []

            def table_after(self, h):
                self.asked.append(h)
                return "표" if h == "S/W 개발비" else None
        d = Doc()
        self.assertIs(form_of(d), DEFAULT_FORM)                    # 설정이 붙지 않으면 기본값
        self.assertEqual(find_table(d, "t42"), "표")                # 제목 목록은 앞에서부터 찾는다
        self.assertEqual(d.asked, ["S/W 구입·개발비", "S/W 개발비"])
        attach(d, {**DEFAULT_FORM, "headings": {**DEFAULT_FORM["headings"], "layout": "설치 위치"}})
        self.assertEqual(heading(d, "layout"), "설치 위치")


@unittest.skipUnless(DULPUL.exists(), "samples/dulpul/plan_v4.hwpx(정부일반형 문서 사본)가 있어야 합니다")
class TestGovernmentForm(unittest.TestCase):
    """정부일반형 2026 문서: 설정 파일만으로 설비 표와 수집 표를 모두 찾는다."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name)
        (cls.dir / "form.json").write_text(json.dumps({"base": "정부일반형_2026"}), encoding="utf-8")
        cls.doc = open_doc(DULPUL, cls.dir)
        cls.plain = open_doc(DULPUL, None)                     # 설정 없음(제조AI특화 기본값)
        cls.prj = Project("들풀", "정부일반형", ["보관", "세척"], [
            Equipment("col", "데이터 수집장치", unit_price=2500000, qty_new={"세척": 7}),
            Equipment("tab", "태블릿 PC", unit_price=600000, qty_new={"보관": 6})])

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_equipment_tables_found_and_read(self):
        from checker import check_all
        findings = check_all(self.doc, self.prj)                 # 표 계산식 =SUM(ABOVE) 도 읽는다
        self.assertFalse([f for f in findings if f.field == "표"], "표를 찾지 못한 절이 있습니다")
        for key in ("t16", "t22", "t43", "t44", "t41"):
            self.assertIsNotNone(find_table(self.doc, key), key)
        from sync import budget_summary
        self.assertEqual([k for k, _ in budget_summary(self.doc)][-1], "4.2 할인(원)")

    def test_two_level_process_header(self):
        """2.2 공정 머리글이 두 단(2F 식용란 공정 > 입고·세척…)이면 아래 단의 공정을 읽는다. 한 단 표는 이전과 같다."""
        from checker import _header_cols, process_cols
        procs = process_cols(find_table(self.doc, "t22"))
        self.assertEqual((procs["입고"], procs["세척"], procs["사무실"], procs["합계"]), (2, 6, 18, 20))
        self.assertNotIn(norm_("2F 식용란 공정"), procs)
        pulip = SAMPLES / "pulip" / "plan_v5.hwpx"
        if pulip.exists():
            t = find_table(open_doc(pulip, None), "t22")
            self.assertEqual(process_cols(t), {k: v for k, v in _header_cols(t, 1).items() if k})

    def test_plan_table_columns_follow_form(self):
        from collection import check_collection_doc, group_label, normalize
        col = normalize({"groups": [{"id": "g1", "collector": "col", "process": "세척", "targets": []},
                                    {"id": "g2", "collector": "센서 허브", "process": "보관", "targets": []}]})
        found = [m for m in check_collection_doc(self.doc, self.prj, col) if m.startswith("[2.7.3]")]
        self.assertEqual(found, [
            f"[2.7.3] 수집 그룹 '{group_label(self.prj, col['groups'][1])}'에 해당하는 행(디바이스 '센서 허브')이 없습니다",
            "[2.7.3] 표에 있는 '태블릿 PC'이(가) 수집 구성에 없습니다"])   # '장비' 열(수집 장치)에서 찾은 데이터 수집장치는 알리지 않는다
        plain = [m for m in check_collection_doc(self.plain, self.prj, col) if m.startswith("[2.7.3]")]
        self.assertEqual(plain, ["[2.7.3] 'AI 제조데이터 수집' 다음의 표를 찾지 못했습니다"])   # 설정이 없으면 찾지 못한다


# 충남 소기업형 공고 양식 사본. 전에는 고객사 사본(samples/티니호박/plans/p1.hwpx)을 써서, 2026-11-26 화면에서 그 고객사를 지운 뒤로
# 아래 두 시험이 실패 없이 건너뛰어졌다(2026-12-02 확인). 고객사를 지워도 남는 양식 사본을 쓴다.
TINY = form_copy("충남소기업형_2026")


@unittest.skipUnless(TINY.exists(), "samples/templates/forms 의 충남소기업형_2026 공고 양식 사본이 있어야 합니다")
class TestProbeTie(unittest.TestCase):
    def test_cover_title_wins_a_tie(self):
        """회귀(2026-11-24): 충남 소기업형 공고 양식에서 '경기도형'과 '충남 소기업형'이 같은 점수(8)였고, 이름 순서로 경기도형을
        추천했다. 표지 제목이 맞는 양식(cover)을 고른다. 이 추천이 틀려 양식 초안 없이 반영된 일이 있었다.
        2026-11-25: 제목 다음의 표를 그 절 안에서만 찾게 되어(hwpx_doc.table_after) 경기도형 설정은 이 양식의 4.1 표를 찾지 못하고
        점수가 갈린다. 그래서 동점일 때의 규칙은 점수를 모두 같게 만들어 확인한다."""
        import form_probe
        from form_probe import probe
        r = probe(TINY, None)
        self.assertTrue(r["forms"]["충남소기업형_2026"]["cover"])
        self.assertEqual(r["best"], "충남소기업형_2026")
        real = form_probe.score_form

        def tied(doc, form, title=None):
            return {**real(doc, form, title), "score": 5}
        form_probe.score_form = tied
        try:
            self.assertEqual(probe(TINY, None)["best"], "충남소기업형_2026")      # 점수가 모두 같으면 표지 제목이 맞는 설정
        finally:
            form_probe.score_form = real

    def test_blank_form_is_detected_only_with_its_setting(self):
        """기본 설정(제조AI특화)은 충남 4.1 표('금 액' 열)를 작성 전 양식으로 알아보지 못한다. 충남 설정이면 알아본다."""
        from draft import is_blank_form
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "form.json").write_text(json.dumps({"base": "충남소기업형_2026"}), encoding="utf-8")
            self.assertTrue(is_blank_form(open_doc(TINY, tmp)))
        self.assertFalse(is_blank_form(open_doc(TINY, None)))


if __name__ == "__main__":
    unittest.main()
