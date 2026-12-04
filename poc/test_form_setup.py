"""새 공고 양식에서 자리 찾기(form_setup.py)와 2027 양식의 초안 반영.

2027 공고 양식 사본(samples/templates/forms/2027/*.hwpx)이 있을 때만 실행된다. .hwp 로 받은 양식은 한글로 바꾼 .hwpx 사본을 쓴다.
실행: python -m unittest test_form_setup   (poc 폴더에서)
"""
import json
import tempfile
import unittest
from pathlib import Path

from equipment import Equipment, Project
from form_config import DEFAULT_FORM, attach, find_table, open_doc, preset_form
from hwpx_doc import HwpxDoc, para_text
from test_draft import form_copy

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
F2027 = SAMPLES / "templates" / "forms" / "2027"


def form27(*words: str) -> Path:
    """파일 이름에 낱말이 모두 든 2027 양식(없으면 없는 경로)."""
    for p in sorted(F2027.glob("*.hwpx")):
        if all(w in p.name for w in words):
            return p
    return F2027 / "없음.hwpx"


def old_form(name: str) -> Path:
    """samples/templates/forms 의 2026 공고 양식 사본(폴더 이름 앞에 번호가 붙거나 연도 폴더 아래에 있어도 찾는다, test_draft.form_copy)."""
    return form_copy(name)


GOV = form27("의료제품", "구축지원사업")           # 정부일반형 계열: "4.3 H/W 구입비(C)", 2.2 예시 행의 합계가 어긋남
GOV_B = form27("방위산업 진입", "구축지원사업")     # 같은 계열인데 "4.3 H/W 구입비(B)"
GOV_REGION = form27("정부일반형(지역전략)")
AI = form27("K-뷰티", "제조AI특화")
AI_REGION = form27("제조AI특화(지역전략)")
AUTO = form27("자율형공장")                         # 차례가 있고, 글머리표 제목, 연차별 사업비 표
HAVE = all(p.exists() for p in (GOV, GOV_B, GOV_REGION, AI, AI_REGION, AUTO))


def small_project(pdir: Path) -> Project:
    prj = Project("시험", "사업", ["입고", "가공", "검사"], [
        Equipment("tab", "태블릿 PC", group="IT 시스템", subgroup="키오스크", unit_price=400000, spec="11인치", qty_new={"입고": 1, "가공": 2}),
        Equipment("scan", "무선 바코드 스캐너", group="식별시스템", subgroup="바코드", unit_price=280000, spec="2D",
                  qty_new={"입고": 1}, qty_existing={"검사": 1}),
        Equipment("pc", "PC", group="IT 시스템", qty_existing={"검사": 1}),
        Equipment("ap", "무선AP", group="N/W 공사", unit_price=180000, spec="Wi-Fi 6", qty_new={"가공": 2}, cost_type="NW")])
    prj.save(pdir / "project.json")
    return prj


@unittest.skipUnless(HAVE, "samples/templates/forms/2027 의 공고 양식 사본이 있어야 합니다")
class TestHeadingSearch(unittest.TestCase):
    def test_toc_lines_are_skipped(self):
        """회귀(2026-11-25 자율형공장 양식): 차례의 "2.3. 시설·장비 구축·도입계획 00"이 본문 제목보다 먼저 나와, 제목으로 찾으면
        차례 줄이 잡히고 그 뒤 첫 표(표지 다음의 다른 표)를 2.2 표로 읽었다. 차례 줄은 건너뛴다."""
        doc = HwpxDoc(str(AUTO))
        self.assertGreater(len(doc.toc_paragraphs()), 20)
        _, p = doc.find_paragraph("시설·장비 구축·도입계획")
        self.assertEqual(" ".join(para_text(p).split()), "2.3 시설·장비 구축·도입계획 (예시)")
        t = doc.table_after("시설·장비 구축·도입계획")
        self.assertEqual((t.rows, t.cols, t.cell(0, 0).text.strip()), (7, 19, "구분"))
        self.assertEqual(HwpxDoc(str(GOV)).toc_paragraphs(), set())          # 차례가 없는 양식

    def test_table_search_stays_in_section(self):
        """회귀(2026-11-25): 표가 없는 절의 제목으로 찾으면 절을 넘어 다음 표를 돌려줬다. 충남 소기업형 양식의 '데이터 집계 포인트'가
        2.6 절의 AS-IS·TO-BE 표를 잡았고, 2027 정부일반형 계열 양식의 '4. 사업비 내역'이 4.1 총괄 표를 잡았다."""
        doc = HwpxDoc(str(GOV))
        self.assertIsNone(doc.table_after("사업비 내역"))                    # "4. 사업비 내역" 다음은 "4.1 총괄" 제목이다
        self.assertIsNone(doc.table_after("데이터 집계 포인트"))             # 2.5 절에는 그림만 있다
        self.assertEqual(doc.table_after("4.1 총괄").cell(0, 0).text.strip(), "구분")
        chungnam = old_form("충남소기업형_2026")
        if chungnam.exists():
            self.assertIsNone(HwpxDoc(str(chungnam)).table_after("데이터 집계 포인트"))

    def test_picture_section_stops_at_bullet_heading(self):
        """글머리표 제목(□)으로 된 양식은 같은 글머리표 제목에서 절이 끝난다. 전에는 다음 번호 제목까지를 한 절로 보아 뒤 절의 그림이
        섞였다(경기도형 양식: H/W구성도 절의 그림 3개 가운데 2개가 뒤 절의 것)."""
        gyeonggi = old_form("경기도형_2026")
        if not gyeonggi.exists():
            self.skipTest("경기도형_2026 공고 양식 사본이 없습니다")
        doc = HwpxDoc(str(gyeonggi))
        self.assertEqual(len(doc.pictures_in_section("H/W구성도")), 1)
        self.assertEqual(len(doc.pictures_in_section("장비설치 위치")), 1)


@unittest.skipUnless(HAVE, "samples/templates/forms/2027 의 공고 양식 사본이 있어야 합니다")
class TestPropose(unittest.TestCase):
    def test_government_form(self):
        from form_setup import REQUIRED, as_preset, propose
        r = propose(HwpxDoc(str(GOV)))
        status = {it["key"]: it["status"] for it in r["items"]}
        self.assertEqual({k: status[k] for k in REQUIRED}, dict.fromkeys(REQUIRED, "ok"))
        self.assertEqual(status["plan_table"], "none")                       # 이 양식의 2.5 절에는 수집 표가 없다
        self.assertEqual((r["headings"]["t43"], r["headings"]["t41"], r["headings"]["hw"]), ("H/W 구입비(C)", "4.1 총괄", "HW 구성도"))
        self.assertEqual(as_preset(r, "시험"), {"name": "시험", "headings": {"t43": "H/W 구입비(C)"}})   # 기본 설정과 다른 것만

    def test_form_with_toc_and_bullet_headings(self):
        from form_setup import propose
        r = propose(HwpxDoc(str(AUTO)))
        it = {x["key"]: x for x in r["items"]}
        self.assertEqual((it["t22"]["status"], r["headings"]["t22"]), ("ok", "시설·장비 구축·도입계획"))
        self.assertEqual((it["layout"]["status"], it["layout"]["heading"]), ("partial", "□ 주요 장비 설치 위치"))   # 절에 그림이 없다
        self.assertEqual((it["t16"]["status"], it["hw"]["status"]), ("none", "none"))               # 이 양식에 없는 절
        self.assertEqual(it["t43"]["status"], "partial")
        self.assertIn("연차별 표", it["t43"]["detail"])
        self.assertEqual((r["units"]["t43"], r["units"]["t22"]), ("원", "만원"))

    def test_complete_writes_only_missing_required_headings(self):
        from form_setup import REQUIRED, complete, missing_keys
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(complete(open_doc(AI, tmp), tmp), [])           # 모두 찾는 문서: 아무것도 적지 않는다
            self.assertFalse(Path(tmp, "form.json").exists())
            Path(tmp, "form.json").write_text(json.dumps({"base": "경기도형_2026", "headings": {"hw": "없는 제목"}}), encoding="utf-8")
            done = complete(open_doc(GOV, tmp), tmp)
            own = json.loads(Path(tmp, "form.json").read_text(encoding="utf-8"))
            # 사람이 적어 둔 hw 는 그대로, 찾지 못하던 필수 항목(집계 포인트 그림, 4.1 표)만 문서에서 찾아 적는다
            self.assertEqual(own, {"base": "경기도형_2026", "headings": {"hw": "없는 제목", "collect": "데이터 집계 포인트", "t41": "4.1 총괄"}})
            self.assertEqual(len(done), 2)
            self.assertEqual([k for k in missing_keys(open_doc(GOV, tmp)) if k in REQUIRED], ["hw"])


@unittest.skipUnless(HAVE, "samples/templates/forms/2027 의 공고 양식 사본이 있어야 합니다")
class TestProbe2027(unittest.TestCase):
    def test_best_setting(self):
        """2027 양식마다 맞는 설정을 고른다. 전에는 정부일반형 계열(4.3 제목이 "H/W 구입비(C)")이 경기도형(금액 단위 원)으로 골라졌다."""
        from form_probe import probe
        want = {GOV: "정부일반형_2027", GOV_B: "정부일반형_2027", GOV_REGION: "정부일반형_2027", AI: "", AI_REGION: "",
                AUTO: "자율형공장_2027"}
        for path, best in want.items():
            with self.subTest(path.name):
                r = probe(path, None)
                self.assertEqual(r["best"], best)
                t22 = next(t for t in r["forms"][best]["tables"] if t["key"] == "t22")
                self.assertTrue(t22["ok"], t22["detail"])                    # 예시 행의 합계가 어긋나도 구조는 읽는다

    def test_blank_form_and_cost_tables(self):
        from draft import is_blank_form
        from table_layout import read_22, read_cost
        gov = attach(HwpxDoc(str(GOV)), preset_form("정부일반형_2027"))
        t22 = find_table(gov, "t22")
        self.assertFalse(read_22(t22).ok)                                    # 예시 행 9개의 합계가 모두 어긋난다(계산식 =SUM(B?:H?))
        self.assertTrue(read_22(t22, verify=False).ok)
        self.assertEqual(read_cost(find_table(gov, "t43")), [])
        auto = attach(HwpxDoc(str(AUTO)), preset_form("자율형공장_2027"))
        self.assertTrue(is_blank_form(auto))                                 # 품명 칸의 "OOOO"와 되풀이된 머리글은 빈 칸으로 본다
        self.assertIn("연차별 표", "; ".join(read_cost(find_table(auto, "t43"))))


@unittest.skipUnless(HAVE, "samples/templates/forms/2027 의 공고 양식 사본이 있어야 합니다")
class TestDraft2027(unittest.TestCase):
    def test_screen_flow_fills_tables(self):
        """회귀(2026-11-25): 2027 정부일반형 계열 양식을 화면처럼(반영 계획이 미리 고른 항목만) 반영하면 표가 하나도 채워지지 않았다.
        반영 계획이 2.2 예시 행의 합계가 맞지 않는다는 이유로 표 항목을 막았고, 양식 설정도 경기도형으로 정했다.
        다시 반영하면 변경이 없어야 한다(4.3 구분 표기 때문에 변경 2건이 되풀이해 나왔다)."""
        from checker import check_all
        from sync_plan import plan
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj = small_project(pdir)
            p = plan(pdir, GOV, "p1")
            self.assertEqual(json.loads((pdir / "form.json").read_text(encoding="utf-8")), {"base": "정부일반형_2027"})
            items = {it["key"]: it for it in p["items"]}
            self.assertTrue(all(items[k]["available"] and items[k]["check"] for k in ("draft", "tables", "t16")), items)
            only = [it["key"] for it in p["items"] if it["check"]]
            r = run_sync(pdir, GOV, pdir / "out" / "draft.hwpx", only=only, state_key="p1")
            self.assertEqual(r["applied"][:3], ["draft", "t16", "tables"])
            doc = open_doc(r["files"]["hwpx"], pdir)
            self.assertEqual([str(f) for f in check_all(doc, prj) if f.kind != "규칙"], [])
            t43 = find_table(doc, "t43")
            names = [c.text.strip() for c in t43.cells() if c.col == 2 and 1 <= c.row <= 2]
            self.assertEqual(names, ["태블릿 PC", "무선 바코드 스캐너"])
            again = run_sync(pdir, r["files"]["hwpx"], pdir / "out" / "draft2.hwpx", only=only, state_key="p2")
            self.assertEqual(again["changes"], [])

    def test_total_without_formula_is_reported(self):
        """2027 공고 양식의 4.1 에는 계산식이 없다. 총사업비를 글자로 적은 문서에서 설비 금액을 바꾸면 총사업비가 다시 계산되지 않으므로
        비목 합과 다르다고 알린다(전에는 '할인 행을 찾지 못했다'는 알림만 나오고 총사업비가 맞지 않는 채로 남았다)."""
        from hwpx_doc import cell_number, norm
        from sync import _set_tc
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj = small_project(pdir)
            (pdir / "form.json").write_text(json.dumps({"base": "정부일반형_2027"}), encoding="utf-8")
            draft = run_sync(pdir, GOV, pdir / "out" / "draft.hwpx", only=["draft", "t16", "tables"])["files"]["hwpx"]
            doc = open_doc(draft, pdir)                     # 다른 담당자가 S/W 개발비와 총사업비를 적은 것으로 만든다
            t = find_table(doc, "t41")
            col = {norm(c.text): c.col for c in t.cells() if c.row == 0}
            row = {norm(c.text)[:5]: c.row for c in t.cells() if c.col == 0}
            hw = cell_number(t.cell(row["H/W구입"], col["합계"]).text) + cell_number(t.cell(row["N/W구축"], col["합계"]).text)
            for r, v in ((row["S/W개발"], "100,000"), (row["총사업비"], f"{int(hw + 100000):,}")):
                _set_tc(t.cell(r, col["합계"]).tc, v)
            written = pdir / "out" / "written.hwpx"
            doc.save(str(written))
            same = run_sync(pdir, written, pdir / "out" / "same.hwpx", only=["t16", "tables"])
            self.assertFalse([n for n in same["notes"] if "계산식이 없어" in n])          # 설비가 그대로면 알리지 않는다
            prj.equipment[0].unit_price = 500000                                          # 태블릿 PC 40만 -> 50만(3대, +300천원)
            prj.save(pdir / "project.json")
            r = run_sync(pdir, written, pdir / "out" / "changed.hwpx", only=["t16", "tables"])
            self.assertIn(f"[확인 필요] 4.1 총괄: 총사업비 칸에 계산식이 없어 다시 계산하지 못했습니다. 비목 합계 {hw + 100300:,.0f}천원과 "
                          f"총사업비 {hw + 100000:,.0f}천원이 다릅니다. 총사업비와 S/W 개발비를 확인하십시오", r["notes"])

    def test_unchanged_pictures_are_not_reported_after_the_draft(self):
        """회귀(2026-11-25): 초안에 총사업비가 채워져 '작성된 문서'가 된 뒤 처음 반영하면, 내용이 같은 설치 위치도·데이터 집계 포인트 그림이
        "다시 그린 그림"으로 변경 목록(과 대비표)에 나왔다. 초안은 thumbnail 로, 작성된 문서는 틀에 맞춰 다시 줄여 화소가 조금 달랐다."""
        from PIL import Image
        from hwpx_doc import cell_number, norm
        from sync import _set_tc
        from sync_plan import plan
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            small_project(pdir)
            Image.new("RGB", (3300, 2040), "white").save(pdir / "drawing.png")      # 본문 너비보다 큰 도면(줄여서 넣는다)
            items = [{"eq": "tab", "kind": "new", "x": 300 + 200 * k, "y": 400} for k in range(3)] + [
                {"eq": "scan", "kind": "new", "x": 1500, "y": 900}, {"eq": "scan", "kind": "existing", "x": 1700, "y": 900},
                {"eq": "pc", "kind": "existing", "x": 2500, "y": 1500}]
            (pdir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "items": items}), encoding="utf-8")
            (pdir / "collection.json").write_text(json.dumps({"upper": ["MES"], "office": ["pc"], "groups": [
                {"id": "g1", "collector": "tab", "kind": "new", "link": "무선", "process": "가공", "targets": ["작업자"],
                 "manual": True, "data": ["작업 실적"]}]}, ensure_ascii=False), encoding="utf-8")
            p = plan(pdir, GOV, "p1")
            only = [it["key"] for it in p["items"] if it["check"]]
            self.assertTrue({"layout:d1", "legend", "hw", "collect"} <= set(only), only)
            draft = run_sync(pdir, GOV, pdir / "out" / "draft.hwpx", only=only, state_key="p1")["files"]["hwpx"]
            doc = open_doc(draft, pdir)
            t = find_table(doc, "t41")
            col = {norm(c.text): c.col for c in t.cells() if c.row == 0}
            row = {norm(c.text)[:5]: c.row for c in t.cells() if c.col == 0}
            hw = cell_number(t.cell(row["H/W구입"], col["합계"]).text) + cell_number(t.cell(row["N/W구축"], col["합계"]).text)
            for r, v in ((row["S/W개발"], "100,000"), (row["총사업비"], f"{int(hw + 100000):,}")):
                _set_tc(t.cell(r, col["합계"]).tc, v)
            written = pdir / "out" / "written.hwpx"
            doc.save(str(written))
            p2 = plan(pdir, written, "p2")
            only2 = [it["key"] for it in p2["items"] if it["check"]]
            self.assertNotIn("draft", only2)
            self.assertEqual(run_sync(pdir, written, pdir / "out" / "again.hwpx", only=only2, state_key="p2")["changes"], [])

    def test_unsupported_tables_do_not_stop_the_draft(self):
        """회귀(2026-11-25): 자율형공장 양식은 4.3 표에 '합계' 행이 없어 반영이 StopIteration 으로 멈췄다. 쓸 수 없는 표는 건너뛰고
        알리며, 쓸 수 있는 표(2.3 시설·장비 구축·도입계획)는 채운다."""
        from sync_plan import plan
        from sync_run import run_sync
        from table_layout import read_22
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            small_project(pdir)
            p = plan(pdir, AUTO, "p1")
            self.assertEqual(json.loads((pdir / "form.json").read_text(encoding="utf-8")), {"base": "자율형공장_2027"})
            only = [it["key"] for it in p["items"] if it["check"]]
            self.assertIn("tables", only)
            # 이 양식에 원래 없는 항목(양식 설정의 absent)은 설정을 확인하라고 하지 않고 없는 항목이라고 알린다
            gone = {it["key"]: it["reason"] for it in p["items"] if not it["available"]}
            self.assertEqual({k: gone.get(k) for k in ("t16", "hw")}, dict.fromkeys(("t16", "hw"), "이 양식에는 없는 항목입니다"))
            self.assertIn("설비 표 4개 중 3개 읽음", p["form"]["text"])           # 없는 1.6 표는 세지 않는다
            r = run_sync(pdir, AUTO, pdir / "out" / "draft.hwpx", only=only, state_key="p1")
            notes = "\n".join(r["notes"])
            self.assertIn("4.3 H/W 구입비: 이 양식의 표 구성이 달라 반영하지 않았습니다(연차별 표", notes)
            self.assertIn("4.4 N/W 구축비: 이 양식의 표 구성이 달라 반영하지 않았습니다", notes)
            doc = open_doc(r["files"]["hwpx"], pdir)
            lay = read_22(find_table(doc, "t22"))
            self.assertTrue(lay.ok, lay.reason)
            self.assertEqual(list(lay.process_cols)[:3], ["입고", "가공", "검사"])
            self.assertEqual(len(lay.data_rows), 3)                          # H/W 설비 3종(N/W 항목은 넣지 않는다)
            from checker import check_16, check_43, check_44
            from equipment import Project
            prj = Project.load(pdir / "project.json")
            self.assertEqual(check_16(doc, prj), [])                         # 1.6 표가 없는 양식: 없다고 알리지 않는다
            found = check_43(doc, prj) + check_44(doc, prj)                  # 쓰지 못하는 표는 행마다 알리지 않고 표마다 한 건으로 알린다
            self.assertEqual([(f.kind, f.section[:3], f.doc) for f in found], [("구조", "4.3", "읽지 못함"), ("구조", "4.4", "읽지 못함")])

    def test_values_edited_in_a_draft_are_offered_for_import(self):
        """회귀(2026-11-25): 양식 초안은 총사업비가 비어 있어 계속 '작성 전 양식'으로 보인다. 그래서 초안의 표를 한글에서 고쳐도
        값 가져오기가 알리지 않았고 다음 반영이 그 값을 되돌렸다. 도구가 만든 초안(반영 표시와 기준 값이 있다)은 고친 값을 후보로 낸다.
        자율형공장의 연차별 4.3 표는 읽지 않는다(자리 글자 "OOOO"와 되풀이된 머리글 "품 명"을 추가된 설비로 읽어 기준정보에 넣었다)."""
        from doc_import import candidates
        from draft import is_blank_form
        from equipment import Project
        from hwpx_doc import cell_number, norm
        from sync import _set_tc
        from sync_plan import plan
        from sync_run import run_sync
        for form in (GOV, AUTO):
            with tempfile.TemporaryDirectory() as tmp:
                pdir = Path(tmp)
                small_project(pdir)
                p = plan(pdir, form, "p1")                                    # 양식 설정(form.json)을 정한다
                self.assertEqual(candidates(open_doc(form, pdir), Project.load(pdir / "project.json"), pdir)["notes"],
                                 ["작성 전 양식이므로 가져올 값이 없습니다."])                    # 초안을 만들기 전의 양식
                only = [it["key"] for it in p["items"] if it["check"]]
                draft = run_sync(pdir, form, pdir / "out" / "draft.hwpx", only=only, state_key="p1")["files"]["hwpx"]
                prj = Project.load(pdir / "project.json")
                doc = open_doc(draft, pdir)
                self.assertTrue(is_blank_form(doc), form.name)               # 총사업비가 비어 있어 여전히 작성 전 양식이다
                self.assertEqual(candidates(doc, prj, pdir)["items"], [], form.name)      # 고치지 않았으면 후보가 없다
                t = find_table(doc, "t22")
                row = next(c.row for c in t.cells() if c.col == 0 and norm(c.text) == norm("태블릿 PC"))
                cell = next(c for c in t.cells() if c.row == row and c.col > 1 and cell_number(c.text) == 1)      # 입고 신규 1
                _set_tc(cell.tc, "3")
                edited = pdir / "out" / "edited.hwpx"
                doc.save(str(edited))
                c = candidates(open_doc(edited, pdir), prj, pdir)
                self.assertEqual([(it["label"], it["state"], it["check"]) for it in c["items"]], [("태블릿 PC", "doc", True)], form.name)
                self.assertEqual(c["count"], 1)
                self.assertEqual(plan(pdir, edited, "p2")["import_count"], 1)   # 반영 창이 "문서에서 고친 값 1건"을 알린다

    def test_section_without_plan_table_is_not_reported(self):
        """2027 정부일반형 양식의 2.5 데이터 집계 포인트 절에는 그림만 있고 수집 표가 없다. 대조할 표가 없는 것은 문제가 아니므로
        알리지 않는다(양식 초안마다 "표를 찾지 못했습니다"가 나왔다, 2026-11-25). 제목이 문서에 없을 때는 지금처럼 알린다."""
        from collection import check_collection_doc, normalize
        with tempfile.TemporaryDirectory() as tmp:
            prj = small_project(Path(tmp))
        col = normalize({"upper": ["MES"], "office": [], "groups": [
            {"id": "g1", "collector": "tab", "kind": "new", "process": "가공", "manual": True, "targets": ["작업자"], "data": ["작업 실적"]}]})
        doc = attach(HwpxDoc(str(GOV)), preset_form("정부일반형_2027"))
        self.assertEqual([m for m in check_collection_doc(doc, prj, col) if "표를 찾지 못했습니다" in m], [])
        plain = attach(HwpxDoc(str(GOV)), DEFAULT_FORM)                      # 제조AI특화 설정: "AI 제조데이터 수집" 제목이 이 문서에 없다
        self.assertEqual([m for m in check_collection_doc(plain, prj, col) if "표를 찾지 못했습니다" in m],
                         ["[2.7.3] 'AI 제조데이터 수집' 다음의 표를 찾지 못했습니다"])

    def test_tables_keep_form_settings(self):
        """회귀(2026-12-04 사용자 지적, 2027 양식): 2.2·1.6 표를 셀 단위로 나뉘는 표로 바꾸고 첫 줄 칸이 덮는 줄을 제목 줄로 정해,
        통째로 다음 쪽으로 넘어가던 표가 넘치는 부분만 머리글과 함께 다음 쪽으로 나뉘었다. 양식의 표 속성은 그대로 둔다."""
        from test_sync import table_settings
        from sync_plan import plan
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            small_project(pdir)
            p = plan(pdir, AI, "p1")
            only = [it["key"] for it in p["items"] if it["check"]]
            doc = open_doc(run_sync(pdir, AI, pdir / "out" / "d.hwpx", only=only, state_key="p1")["files"]["hwpx"], pdir)
            src = open_doc(AI, pdir)
            for key in ("t22", "t16", "t43"):
                self.assertEqual(table_settings(find_table(doc, key)), table_settings(find_table(src, key)), key)

    def test_long_table_is_reported_not_changed(self):
        """회귀(2026-12-04 2027 식품일반 양식 담꽃 초안 한글 PDF): 1.6 표가 설비 행으로 한 쪽보다 길어져 쪽 끝에서 잘렸다(8쪽에 제목만,
        9쪽에 'PC' 행까지). 표 속성은 바꾸지 않고(사용자 결정) '[확인 필요]'로 알린다. 한 쪽에 들어가는 표는 알리지 않는다
        (test_sync.test_tables_keep_document_settings)."""
        from sync_plan import plan
        from sync_run import run_sync
        from test_sync import table_settings
        food = form27("식품일반", "구축지원사업")
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj = small_project(pdir)
            prj.equipment += [Equipment(f"e{k}", f"설비{k}", group="자동화 설비", unit_price=100000, spec="규격", qty_new={"가공": 1})
                              for k in range(12)]
            prj.save(pdir / "project.json")
            r = run_sync(pdir, food, pdir / "out" / "l.hwpx", only=[it["key"] for it in plan(pdir, food, "p1")["items"] if it["check"]],
                         state_key="p1")
            self.assertEqual([n.split(":")[0] for n in r["notes"] if "한 쪽보다 길어졌습니다" in n], ["[확인 필요] 1.6 SW·HW 보유현황"])
            doc, src = open_doc(r["files"]["hwpx"], pdir), open_doc(food, pdir)
            self.assertEqual(table_settings(find_table(doc, "t16")), table_settings(find_table(src, "t16")))

    def test_zero_quantity_equipment_leaves_the_tables(self):
        """회귀(2026-11-26 화면 시연): 설비 표에서 수량을 0 으로 줄인 설비가 2.2 에 빈 행으로 남고, 1.6 에는 신규 도입 √ 와 금액이
        남은 채 "마스터에 없지만 지우지 않았습니다"라고 알렸다(4.3 과 범례에서는 빠졌다). 수량이 0 이면 2.2·1.6 에서도 뺀다."""
        from equipment import Project
        from hwpx_doc import norm
        from sync_plan import plan
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            small_project(pdir)
            p = plan(pdir, GOV, "p1")
            draft = run_sync(pdir, GOV, pdir / "out" / "d.hwpx", only=[it["key"] for it in p["items"] if it["check"]], state_key="p1")["files"]["hwpx"]
            prj = Project.load(pdir / "project.json")
            next(e for e in prj.equipment if e.id == "scan").qty_new = {}
            next(e for e in prj.equipment if e.id == "scan").qty_existing = {}
            prj.save(pdir / "project.json")
            p2 = plan(pdir, draft, "p2")
            r = run_sync(pdir, draft, pdir / "out" / "d2.hwpx", only=[it["key"] for it in p2["items"] if it["check"]], state_key="p2")
            doc = open_doc(r["files"]["hwpx"], pdir)
            names22 = {norm(c.text) for c in find_table(doc, "t22").cells() if c.col == 0}
            names16 = {norm(c.text) for c in find_table(doc, "t16").cells() if c.col == 1}
            self.assertNotIn(norm("무선 바코드 스캐너"), names22)
            self.assertNotIn(norm("무선 바코드 스캐너"), names16)
            self.assertIn(norm("태블릿 PC"), names22)
            self.assertFalse([n for n in r["notes"] if "기준정보에 없지만" in n], r["notes"])

    def test_picture_slot_is_made_in_empty_section(self):
        """자율형공장 양식의 "□ 주요 장비 설치 위치" 절에는 그림 대신 "<그림>" 글자가 있다. 그 자리에 설치 위치도 자리와 범례 자리를 만든다.
        표준연계 절에 그림이 없는 양식(2027 지역전략)은 자리를 만들지 않는다."""
        from diagrams import STANDARD_TAG
        from draft import prepare_form
        from layout import LAYOUT_TAG
        from legend import LEGEND_TAG
        doc = attach(HwpxDoc(str(AUTO)), preset_form("자율형공장_2027"))
        self.assertEqual(doc.pictures_in_section("주요 장비 설치 위치"), [])
        prepare_form(doc)
        pics = doc.pictures_in_section("주요 장비 설치 위치")
        self.assertEqual([c.split("\n")[0] for *_, c in pics], [LAYOUT_TAG, LEGEND_TAG])
        _, head = doc.find_paragraph("주요 장비 설치 위치")
        self.assertEqual(para_text(head.getnext()).strip(), "")              # "<그림>" 글자는 지운다
        region = attach(HwpxDoc(str(AI_REGION)), preset_form(""))
        prepare_form(region)
        self.assertIsNone(region.find_picture(STANDARD_TAG))


@unittest.skipUnless(HAVE, "samples/templates/forms/2027 의 공고 양식 사본이 있어야 합니다")
class TestGrownPicture(unittest.TestCase):
    def test_offset_and_indent_are_cleared(self):
        """회귀(2026-11-25 한글 PDF 확인): 양식의 예시 그림에는 틀 안에서 옮긴 값(offset)이 있다. 본문 너비로 키운 그림이 그만큼 밀려
        자율형공장 양식의 데이터 집계포인트 그림은 오른쪽이 잘렸고(offset x=7415), 다른 양식의 그림은 왼쪽 여백으로 나갔다(HW 구성도 -3962).
        그림만 든 문단의 내어쓰기·여백도 없앤다."""
        from hwpx_doc import HP, NS
        for path, title in ((AUTO, "데이터 집계포인트"), (GOV, "HW 구성도")):
            with self.subTest(path.name):
                doc = HwpxDoc(str(path))
                pic = doc.pictures_in_section(title)[0][0]
                self.assertNotEqual(pic.find("hp:offset", NS).get("x"), "0")       # 양식의 그림은 옮겨져 있다
                self.assertIsNotNone(doc.grow_picture(pic, (2000, 1500)))
                off = pic.find("hp:offset", NS)
                self.assertEqual((off.get("x"), off.get("y")), ("0", "0"))
                para = next(pic.iterancestors(HP + "p"))
                pr = doc.header.find(f".//hh:paraPr[@id='{para.get('paraPrIDRef')}']", NS)
                vals = {x.get("value") for m in pr.iter("{%s}margin" % NS["hh"]) for x in m
                        if x.tag.rsplit("}", 1)[1] in ("intent", "left", "right")}
                self.assertEqual(vals, {"0"})

    def test_narrow_picture_is_centered_and_keeps_its_scale(self):
        """회귀(2026-11-25 한글 PDF 확인): 세로로 긴 HW 구성도는 높이 한도에 걸려 본문보다 좁게 들어가는데, 양식의 그림 문단 정렬을
        따라 한쪽에 붙었다. 내용이 좁은 표준연계 그림(한 열 880화소)은 본문 너비까지 키워져 양식 예시의 두 배가 넘었다."""
        from hwpx_doc import HP, NS
        doc = HwpxDoc(str(GOV))
        page = doc.sections[sorted(doc.sections)[0]].find(".//hp:pagePr", NS)
        m = page.find("hp:margin", NS)
        text_w = int(page.get("width")) - int(m.get("left")) - int(m.get("right")) - int(m.get("gutter") or 0)

        def align(pic):
            para = next(pic.iterancestors(HP + "p"))
            pr = doc.header.find(f".//hh:paraPr[@id='{para.get('paraPrIDRef')}']", NS)
            return {a.get("horizontal") for a in pr.iter("{%s}align" % NS["hh"])}
        hw = doc.pictures_in_section("HW 구성도")[0][0]
        w, h = doc.grow_picture(hw, (2000, 2475))                       # 세로로 긴 그림: 높이 한도에 걸려 본문보다 좁다
        self.assertLess(w, text_w)
        self.assertEqual(align(hw), {"CENTER"})
        std = doc.pictures_in_section("표준연계")[0][0]
        w2, h2 = doc.grow_picture(std, (880, 1274), width_ratio=1.3 * 880 / 2400)
        self.assertAlmostEqual(w2 / text_w, 1.3 * 880 / 2400, places=2)  # 본문 너비의 절반 안쪽
        self.assertAlmostEqual(h2 / w2, 1274 / 880, places=2)
        self.assertEqual(align(std), {"CENTER"})
        lay = doc.pictures_in_section("주요 장비 설치 위치도")[0][0]
        w3, _ = doc.grow_picture(lay, (2000, 1236))                      # 본문 너비 그림
        self.assertEqual(w3, text_w)


@unittest.skipUnless(HAVE, "samples/templates/forms/2027 의 공고 양식 사본이 있어야 합니다")
class TestGuard(unittest.TestCase):
    def test_failed_table_is_restored(self):
        """표를 고치다 멈추면 그 표를 고치기 전 모양으로 되돌리고 그 표의 변경 기록을 지운다(반쯤 고친 표를 남기지 않는다)."""
        from hwpx_doc import delete_row
        from sync import Change, _guard
        doc = attach(HwpxDoc(str(AI)), preset_form(""))
        before = find_table(doc, "t43").grid_text()
        changes, notes = [Change("앞 표", "x", "y", "1", "2")], []

        def broken():
            t = find_table(doc, "t43")
            delete_row(t, 3)
            changes.append(Change("4.3 H/W 구입비", "a", "b", "1", "2"))
            raise StopIteration

        self.assertEqual(_guard(doc, "t43", "4.3 H/W 구입비", changes, notes, broken, "기본값"), "기본값")
        self.assertEqual(find_table(doc, "t43").grid_text(), before)
        self.assertEqual(len(changes), 1)
        self.assertIn("4.3 H/W 구입비: 이 양식의 표 구성을 읽지 못해 반영하지 않았습니다(StopIteration)", notes[0])


if __name__ == "__main__":
    unittest.main()
