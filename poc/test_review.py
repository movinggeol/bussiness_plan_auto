"""설비 부분 찾기(plan_review.py) 테스트. 실제 Claude API 와 한글은 부르지 않는다(가짜 클라이언트, 가짜 PDF 변환).

실행: python -m unittest test_review   (poc 폴더에서)
samples/pulip 의 plan_v5.hwpx 와 project_fixture.json 이 있을 때만 실행된다.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pymupdf

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PULIP = SAMPLES / "pulip"
HAVE = (PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists()
SENTENCE = "ㅇ 설치 하드웨어 : 콩 자동 투입기, 식품 물성 측정기 외"
FIXED = "ㅇ 설치 하드웨어 : 콩 자동 투입기, 식품 물성 측정기 1대 외"   # 설비 값(대수)만 바꾼다(설비를 빼고 넣으면 담당 경계 위반)


def fake_pdf(texts_by_page: list[list[str]]):
    """한글 대신 쓰는 PDF 변환: 쪽마다 주어진 글자를 쓴 PDF 를 만든다. 결과 문서이면 고친 문장을 넣는다."""
    def convert(src, dst):
        from hwpx_doc import HwpxDoc, para_text
        body = " ".join(para_text(p) for _, p in HwpxDoc(str(src)).iter_paragraphs())
        d = pymupdf.open()
        for texts in texts_by_page:
            pg = d.new_page()
            y = 72
            for t in texts:
                if t == SENTENCE and FIXED in body:          # 고친 문서의 PDF 에는 고친 문장이 나온다
                    t = FIXED
                pg.insert_text((72, y), t, fontname="korea", fontsize=11)
                y += 40
        d.save(str(dst))
    return convert


FINDINGS = [
    {"page": 2, "printed_page": "23", "section": "2.2 도입예정 장비 세부내역", "kind": "table", "topic": "도입 예정 장비 표",
     "quote": "도입예정 장비 세부내역", "region": [0.1, 0.1, 0.9, 0.5], "owner": "설비", "relation": "tool_item",
     "tool_item": "tables", "issue": "일치", "before": "", "after": "", "confidence": "high"},
    {"page": 3, "printed_page": "68", "section": "6.2 유지관리", "kind": "text", "topic": "설치 하드웨어 문장",
     "quote": SENTENCE, "region": [], "owner": "다른 담당", "relation": "equipment_value", "tool_item": "none",
     "issue": "식품 물성 측정기 대수 표기", "before": SENTENCE, "after": FIXED, "confidence": "medium"},
    {"page": 1, "printed_page": "3", "section": "1.3 공정 흐름", "kind": "picture", "topic": "공정도",
     "quote": "없는 글자", "region": [0.2, 0.3, 0.8, 0.6], "owner": "다른 담당", "relation": "needs_rewrite",
     "tool_item": "none", "issue": "공정도에 투입기 그림", "before": "", "after": "", "confidence": "low"},
]


class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


class FakeClient:
    """client.beta.messages.stream(**kw) 만 흉내 낸다. 보낸 인자를 남긴다."""
    def __init__(self, result, stop_reason="end_turn"):
        self.sent = None
        usage = SimpleNamespace(input_tokens=150000, output_tokens=8000, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        msg = SimpleNamespace(stop_reason=stop_reason, model="claude-opus-5-5", usage=usage,
                              content=[SimpleNamespace(type="text", text=json.dumps(result, ensure_ascii=False))])
        outer = self

        class Messages:
            def stream(self, **kw):
                outer.sent = kw
                return FakeStream(msg)
        self.beta = SimpleNamespace(messages=Messages())


@unittest.skipUnless(HAVE, "samples/pulip 사본이 없으면 건너뛴다")
class TestReview(unittest.TestCase):
    def setUp(self):
        import os
        from unittest import mock
        import plan_review
        from workspace import add_plan
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        # 저장소의 .env(실제 키·모델)를 읽지 않게 하고 기본 모델, API 방식으로 고정한다(CLI 방식은 TestReviewCli)
        self._patches = [mock.patch.object(plan_review, "ENV_FILE", self.dir / "없음.env"),
                         mock.patch.dict(os.environ, {"ANTHROPIC_MODEL": "claude-opus-5-5", "REVIEW_BACKEND": "api"})]
        for pt in self._patches:
            pt.start()
            self.addCleanup(pt.stop)
        shutil.copy2(PULIP / "project_fixture.json", self.dir / "project.json")
        self.pid = add_plan(self.dir, "v5.0", "plan_v5.hwpx", (PULIP / "plan_v5.hwpx").read_bytes())["id"]
        self.convert = fake_pdf([["1.3 공정 흐름"], ["2.2 도입예정 장비 세부내역", "추정단가"], ["6.2 유지관리", SENTENCE]])

    def tearDown(self):
        self._tmp.cleanup()

    def analyze(self, result=None, **kw):
        from plan_review import analyze
        self.client = FakeClient(result or {"summary": "제조AI특화 양식", "findings": FINDINGS}, **kw)
        return analyze(self.dir, self.pid, client=self.client, convert=self.convert)

    def test_request_sends_pdf_master_and_schema(self):
        self.analyze()
        kw = self.client.sent
        self.assertEqual((kw["model"], kw["fallbacks"], kw["output_config"]["format"]["type"]),
                         ("claude-opus-5-5", "default", "json_schema"))
        self.assertNotIn("temperature", kw)
        blocks = kw["messages"][0]["content"]
        self.assertEqual((blocks[0]["type"], blocks[0]["source"]["media_type"]), ("document", "application/pdf"))
        self.assertIn("데이터 수집장치", blocks[1]["text"])                 # 기준정보 요약
        self.assertIn("담당 경계", kw["system"])                            # review_prompt.md 지침

    def test_findings_are_saved_with_captures_and_cost(self):
        from plan_review import capture_dir, load_review
        r = self.analyze()
        self.assertEqual([f["id"] for f in r["findings"]], ["f1", "f2", "f3"])
        self.assertEqual([f["found"] for f in r["findings"]], ["글자", "글자", "위치"])   # 글자 -> Claude 가 준 범위
        self.assertEqual(r["findings"][1]["pdf_page"], 3)
        for f in r["findings"]:
            self.assertTrue((capture_dir(self.dir, self.pid) / f"b_{f['id']}.png").exists())
        self.assertEqual(r["cost_usd"], round((150000 * 4 + 8000 * 20) / 1e6, 4))
        self.assertEqual(load_review(self.dir, self.pid)["summary"], "제조AI특화 양식")

    def test_plan_id_stays_inside_review_folder(self):
        """회귀(2026-12-02 전사 점검): 요청의 사업계획서 id 를 그대로 경로에 붙여 review 폴더 밖(../ 등)을 읽고 쓸 수 있었다."""
        from plan_review import ReviewError, capture_dir, review_path
        for bad in ("../x", "..\\x", "a/b", "C:\\x", "", None, "p1.json"):
            with self.subTest(bad), self.assertRaises(ReviewError):
                review_path(self.dir, bad)
            with self.subTest(bad), self.assertRaises(ReviewError):
                capture_dir(self.dir, bad)
        self.assertEqual(review_path(self.dir, self.pid).name, f"{self.pid}.json")

    def test_refusal_and_bad_answer_are_reported(self):
        from plan_review import ReviewError
        with self.assertRaises(ReviewError):
            self.analyze(stop_reason="refusal")
        with self.assertRaises(ReviewError):
            self.analyze(stop_reason="max_tokens")

    def test_fixable_and_only_keys(self):
        from plan_review import fixable, only_keys
        self.assertEqual([fixable(f) for f in FINDINGS], [True, True, False])
        lays = [({"id": "d1"}, {}), ({"id": "d2"}, {})]
        self.assertEqual(only_keys([{"tool_item": "layout"}, {"tool_item": "tables"}, {"tool_item": "tables"}], lays),
                         ["layout:d1", "layout:d2", "tables"])

    def test_preview_fixes_sentence_and_makes_after_captures(self):
        from hwpx_doc import HwpxDoc, para_text
        from plan_review import capture_dir, load_review, preview
        self.analyze()
        st = preview(self.dir, self.pid, ["f2", "f3"], convert=self.convert)
        self.assertEqual((st["ids"], st["only"]), (["f2"], []))              # 고칠 수 없는 곳(f3)은 빠진다
        out = HwpxDoc(str(self.dir / "out" / st["hwpx"]))
        texts = [para_text(p) for _, p in out.iter_paragraphs()]
        self.assertTrue(any(FIXED in t for t in texts))
        self.assertFalse(any(SENTENCE in t for t in texts))
        self.assertTrue(any("문장(검토)" in c for c in st["changes"]))
        pair = next(p for p in st["pairs"] if p["id"] == "f2")
        self.assertEqual((pair["after_page"], pair["after_found"]), (3, "글자"))   # 고친 문장을 결과 PDF 에서 찾는다
        self.assertTrue((capture_dir(self.dir, self.pid) / "a_f2.png").exists())
        self.assertEqual(load_review(self.dir, self.pid)["preview"]["hwpx"], st["hwpx"])

    def test_check_items_grouped_and_marked_against_claude(self):
        # 도구 대조(check)를 설비 찾기 창에 합친다(2026-11-23 사용자 요청). 표 차이는 반영 항목 묶음으로 나누고,
        # Claude 가 같은 절에서 그 설비를 짚었는지 표시한다
        from plan_review import check_items, mark_claude
        chk = check_items(self.dir, self.pid)
        self.assertEqual(chk["note"], "")
        by = {(i["section"], i["item"], i["kind"]): i["tool_item"] for i in chk["items"]}
        self.assertEqual(by[("4.3 H/W 구입비", "태블릿 PC", "불일치")], "tables")
        self.assertEqual(by[("문서 앞부분", "공급기업 표기", "규칙")], "none")              # 도구가 고치지 않는 곳
        self.assertEqual(by[("4.3 H/W 구입비(B)", "공급기업 표기", "규칙")], "tables")
        # 실제 결과(Sonnet, 2026-11-23)처럼 "식품 물성 측정기는 일치"라고만 적은 설명은 모델명 규칙을 짚은 것이 아니다
        claude = [{"section": "4.3 H/W 구입비(B)", "relation": "tool_item", "topic": "H/W 구입비 표",
                   "issue": "태블릿PC 규격에 케이스 문구 없음(식품 물성 측정기는 일치)", "before": ""},
                  {"section": "4.3 H/W 구입비(B)", "relation": "reference_only", "topic": "", "issue": "식품 물성 측정기 일치",
                   "before": ""},
                  {"section": "2.2 도입예정 장비", "relation": "tool_item", "topic": "", "issue": "데이터 수집장치 수량", "before": ""}]
        marked = {(i["section"], i["item"], i["kind"]): i["claude"] for i in mark_claude(chk["items"], claude)}
        self.assertTrue(marked[("4.3 H/W 구입비", "태블릿 PC", "불일치")])                   # 띄어쓰기 무시
        self.assertFalse(marked[("4.3 H/W 구입비", "식품 물성 측정기", "규칙")])               # 확인만은 짚은 것이 아니다
        self.assertFalse(marked[("4.3 H/W 구입비", "데이터 수집장치", "규칙")])                # 다른 절에서 짚은 것
        self.assertFalse(marked[("문서 앞부분", "공급기업 표기", "규칙")])

    def test_preview_with_check_group_only(self):
        # Claude 가 짚지 않은 표 차이도 도구 대조 묶음(chk:tables)을 골라 고칠 수 있다
        from plan_review import preview
        self.analyze()
        st = preview(self.dir, self.pid, ["chk:tables", "chk:none", "chk:모름"], convert=self.convert)
        self.assertEqual((st["only"], st["ids"], st["pairs"]), (["tables"], ["chk:tables"], []))

    def test_server_review_includes_check(self):
        from layout_server import App
        app = App(self.dir)
        r = app.review_get(self.pid, check=True)                             # 찾기 전에도 대조 결과를 보인다
        self.assertIsNone(r["review"])
        self.assertTrue(r["check"]["items"])
        self.assertFalse(any(i["claude"] for i in r["check"]["items"]))
        self.analyze()
        items = app.review_get(self.pid)["check"]["items"]                    # 찾기 결과가 바뀌면 다시 대조한다
        self.assertEqual(len(items), len(r["check"]["items"]))

    def test_text_fix_runs_before_tool_sentence_rules(self):
        # 표 항목과 함께 고르면 도구의 문장 규칙(설치 하드웨어 목록)이 뒤에 돈다. 검토 문장은 원문 기준으로 먼저 고친다
        from plan_review import preview
        self.analyze()
        st = preview(self.dir, self.pid, ["f1", "f2"], convert=self.convert)
        self.assertEqual(st["only"], ["tables"])
        self.assertFalse(any("찾지 못했습니다" in n for n in st["notes"]))
        self.assertTrue(any("문장(검토)" in c for c in st["changes"]))

    def test_sentence_not_found_is_reported_not_guessed(self):
        from plan_review import preview
        bad = [dict(FINDINGS[1], before="문서에 없는 문장입니다", after="바꾼 문장")]
        self.analyze({"summary": "", "findings": bad})
        st = preview(self.dir, self.pid, ["f1"], convert=self.convert)
        self.assertTrue(any("찾지 못했습니다" in n for n in st["notes"]))

    def test_adopt_registers_new_version(self):
        from plan_review import adopt, preview
        from workspace import list_plans
        self.analyze()
        preview(self.dir, self.pid, ["f2"], convert=self.convert)
        plan = adopt(self.dir, self.pid, "v5.1 설비 검토")
        self.assertEqual([p["version"] for p in list_plans(self.dir)], ["v5.0", "v5.1 설비 검토"])
        self.assertEqual(plan["status"], "ready")

    def test_guard_boundary_blocks_adding_or_removing_equipment(self):
        # 실제 실행(2026-11-20, Opus): 6.2 설치 하드웨어 목록에서 설비를 빼고 넣는 안을 equipment_value 로 냈다(담당 경계 위반)
        from plan_review import BOUNDARY_NOTE, fixable, guard_boundary
        names = ["콩 자동 투입기", "식품 물성 측정기", "데이터 수집장치"]
        mk = lambda b, a: {"relation": "equipment_value", "tool_item": "none", "issue": "차이", "before": b, "after": a}  # noqa: E731
        swap = mk("설치 하드웨어 : 콩 자동 투입기, 식품 물성 측정기 외", "설치 하드웨어 : 식품 물성 측정기, 데이터 수집장치 외")
        add = mk("설치 하드웨어 : 식품 물성 측정기 외", "설치 하드웨어 : 식품 물성 측정기, 데이터 수집장치 외")
        rename = mk("콩 자동 투입 장치 및 식품 물성 측정기를 활용하여", "콩 자동 투입기 및 식품 물성 측정기를 활용하여")
        value = mk("경도, 응집성, 강성, 복원성 등", "경도, 응집성, 점성, 복원성 등")
        guard_boundary([swap, add, rename, value], names)
        self.assertEqual([f["relation"] for f in (swap, add, rename, value)],
                         ["needs_rewrite", "needs_rewrite", "equipment_value", "equipment_value"])
        self.assertTrue(swap["issue"].endswith(BOUNDARY_NOTE))
        self.assertFalse(fixable(swap))
        self.assertTrue(fixable(rename))

    def test_locate_long_quote_beats_wrong_region(self):
        # 실제 실행(2026-11-20): 2.7.3 표의 "경도, 응집성, ... 복원성"을 글자로 찾았지만 Claude 의 어림 범위(다른 행)와
        # 겹치지 않아 범위를 캡처했다. 인용 전체가 길게 맞으면 범위보다 글자를 믿는다
        from plan_review import locate
        d = pymupdf.open()
        pg = d.new_page(width=595, height=842)
        pg.insert_text((300, 160), "가동 시간, 비가동 시간", fontname="korea", fontsize=10)    # 범위가 가리키는 다른 행
        for n, line in enumerate(("경도, 응집성, 탄력성,", "검성, 씹힘성, 강성,", "복원성 등 물성 측정")):
            pg.insert_text((300, 340 + n * 14), line, fontname="korea", fontsize=10)
        f = {"page": 1, "kind": "text", "region": [0.1, 0.17, 0.92, 0.22]}
        page, rect, how = locate(d, f, "경도, 응집성, 탄력성, 검성, 씹힘성, 강성, 복원성")
        self.assertEqual((page, how), (0, "글자"))
        self.assertTrue(320 < rect.y0 < 345 and rect.y1 > 355, rect)     # 여러 줄을 덮는다

    def test_before_capture_stays_on_claude_page_for_pictures(self):
        # 실제 결과(2026-11-23): 그림 속 글자 "2공장 (기존 구축지)"는 검색되지 않아, 같은 글자가 있는 3쪽 뒤 표를 캡처했다.
        # 그림·표는 Claude 가 본 쪽에서만 찾고, 없으면 알려 준 범위를 쓴다. 고친 뒤 캡처(window=None)는 지금처럼 넓게 찾는다
        from plan_review import locate, page_window
        d = pymupdf.open()
        for _ in range(4):
            d.new_page(width=595, height=842)
        d[3].insert_text((72, 100), "2공장 (기존 구축지) 데이터 집계표", fontname="korea", fontsize=10)
        pic = {"page": 1, "kind": "picture", "region": [0.1, 0.1, 0.9, 0.6]}
        self.assertEqual(page_window(pic), 0)
        self.assertEqual(locate(d, pic, "2공장 (기존 구축지)", page_window(pic))[::2], (0, "위치"))
        self.assertEqual(locate(d, pic, "2공장 (기존 구축지)")[::2], (3, "글자"))
        self.assertEqual(page_window({"kind": "text"}), 1)

    def test_locate_ignores_spacing_difference(self):
        # 설비명은 띄어쓰기만 다를 수 있다(문서 "식품 물성 측정기", 인용 "식품물성측정기"). search_for 는 띄어쓰기를 맞춰야 찾는다
        from plan_review import locate
        d = pymupdf.open()
        pg = d.new_page(width=595, height=842)
        pg.insert_text((100, 500), "신규 도입 식품 물성 측정기 1대", fontname="korea", fontsize=10)
        self.assertEqual(pg.search_for("식품물성측정기"), [])
        page, rect, how = locate(d, {"page": 1, "kind": "text", "region": []}, "식품물성측정기")
        self.assertEqual((page, how), (0, "글자"))
        self.assertTrue(485 < rect.y0 < 500, rect)

    def test_locate_prefers_claude_region_over_text_elsewhere(self):
        # 같은 글자가 Claude 가 본 범위 밖(다른 표의 행)에만 있으면 그 글자 대신 범위를 쓴다
        from plan_review import capture, locate
        d = pymupdf.open()
        pg = d.new_page(width=842, height=595)                        # 두 쪽이 나란한 가로 장
        pg.insert_text((60, 100), "H/W 구입비(B)", fontname="korea", fontsize=11)
        f = {"page": 1, "kind": "table", "region": [0.52, 0.05, 0.98, 0.9]}
        page, rect, how = locate(d, f, "H/W 구입비(B)")
        self.assertEqual((page, how), (0, "위치"))
        self.assertGreater(rect.x0, 421)
        f2 = {"page": 1, "kind": "table", "region": [0.02, 0.1, 0.45, 0.5]}
        self.assertEqual(locate(d, f2, "H/W 구입비(B)")[2], "글자")
        out = self.dir / "c.png"
        capture(d, 0, rect, out, "table")
        from PIL import Image
        with Image.open(out) as im:
            self.assertLess(im.width, 842 * 110 / 72 * 0.6)              # 그 곳이 있는 절반만 자른다

    def test_request_args_follow_model(self):
        # Haiku 4.5 는 노력(effort)을 받지 않고, Haiku 는 서버 대체 모델이 없다(보내면 400)
        from plan_review import cost_usd, request_args
        opus, haiku = request_args("claude-opus-5-5"), request_args("claude-haiku-4-5")
        self.assertEqual((opus["output_config"]["effort"], opus["fallbacks"]), ("high", "default"))
        self.assertNotIn("effort", haiku["output_config"])
        self.assertNotIn("fallbacks", haiku)
        self.assertNotIn("betas", haiku)
        self.assertEqual(haiku["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(cost_usd({"input_tokens": 1_000_000, "output_tokens": 100_000}, "claude-haiku-4-5"), 1.5)
        self.assertEqual(cost_usd({"input_tokens": 50_000, "output_tokens": 10_000}, "claude-haiku-5-5"), 0.01)
        self.assertEqual(cost_usd({"input_tokens": 200_000, "output_tokens": 10_000}, "claude-haiku-5-5"), 0.125)   # 10만 토큰 초과 단가

    def test_model_from_env_file(self):
        import os
        from unittest import mock
        import plan_review
        env = self.dir / "t.env"
        env.write_text("ANTHROPIC_MODEL=claude-haiku-4-5\nREVIEW_BACKEND=api\n# 주석\n", encoding="utf-8")
        with mock.patch.object(plan_review, "ENV_FILE", env), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual((plan_review.model_name(), plan_review.backend()), ("claude-haiku-4-5", "api"))
            self.analyze()
            self.assertEqual(self.client.sent["model"], "claude-haiku-4-5")
        # 실행 파일은 BPA_ENV_FILE 로 사용자 설정 파일을 준다(docs/local_exe.md). 저장소 .env 보다 먼저 본다
        user_env = self.dir / "settings.env"
        user_env.write_text("ANTHROPIC_MODEL=claude-opus-5-5\n", encoding="utf-8")
        with mock.patch.object(plan_review, "ENV_FILE", env), mock.patch.dict(os.environ, {"BPA_ENV_FILE": str(user_env)}, clear=True):
            self.assertEqual(plan_review.model_name(), "claude-opus-5-5")
        # 설정이 없으면 기본 모델(2026-11-23 사용자 결정: Sonnet 5.5)과 CLI 방식
        with mock.patch.object(plan_review, "ENV_FILE", self.dir / "없음.env"), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual((plan_review.model_name(), plan_review.backend()), ("claude-sonnet-5-5", "cli"))

    def test_missing_key_is_explained(self):
        import os
        from unittest import mock
        from plan_review import ReviewError, _client
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch("pathlib.Path.home", return_value=self.dir):
            with self.assertRaises(ReviewError) as cm:
                _client()
        self.assertIn("ANTHROPIC_API_KEY", str(cm.exception))


def cli_output(found=None, **over) -> str:
    """claude -p --output-format stream-json 의 마지막 result 줄(2.1.327·2.1.330 에서 확인한 필드)."""
    out = {"type": "result", "subtype": "success", "is_error": False, "result": "", "total_cost_usd": 0.4321,
           "structured_output": found if found is not None else {"summary": "제조AI특화 양식", "findings": FINDINGS},
           "modelUsage": {"claude-opus-5-5": {"inputTokens": 1200, "outputTokens": 9000, "cacheReadInputTokens": 50000,
                                              "cacheCreationInputTokens": 160000, "costUSD": 0.4},
                          "claude-haiku-5-5": {"inputTokens": 300, "outputTokens": 40, "cacheReadInputTokens": 0,
                                               "cacheCreationInputTokens": 0, "costUSD": 0.0321}}}
    out.update(over)
    return json.dumps(out, ensure_ascii=False)


def tool_event(name: str, **inp) -> str:
    """stream-json 의 assistant 줄(도구 호출)."""
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}},
                      ensure_ascii=False)


class FakePopen:
    """subprocess.Popen 대신 실행 인자와 입력을 기록하고 정해 둔 줄을 내보낸다(실제 Claude Code 는 실행하지 않는다).
    hang: 끝내라고(kill) 할 때까지 아무것도 내보내지 않는다(시간 한도 시험)."""

    def __init__(self, lines: list[str], returncode: int = 0, stderr: str = "", hang: bool = False):
        self.lines, self.returncode, self.err, self.hang = lines, returncode, stderr, hang

    def __call__(self, cmd, **kw):
        import io
        import threading
        self.cmd, self.kw = cmd, kw
        self.files = sorted(p.name for p in Path(kw["cwd"]).iterdir())     # 실행할 때 작업 폴더에 있던 파일
        if "--append-system-prompt-file" in cmd:                            # 실행할 때 넘긴 지침 파일의 글
            self.system = Path(cmd[cmd.index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8")
        self.killed = threading.Event()
        fake = self

        class Stdin(io.StringIO):
            def close(self):
                fake.input = self.getvalue()

        self.stdin, self.stderr = Stdin(), io.StringIO(self.err)
        self.stdout = self._lines()
        return self

    def _lines(self):
        if self.hang:
            self.killed.wait(10)
            return
        for line in self.lines:
            yield line + "\n"

    def wait(self):
        return self.returncode

    def kill(self):
        self.killed.set()


@unittest.skipUnless(HAVE, "samples/pulip 사본이 없으면 건너뛴다")
class TestReviewCli(unittest.TestCase):
    """REVIEW_BACKEND=cli: Claude Code CLI(구독 로그인)로 찾는다."""

    def setUp(self):
        import os
        import sys
        from unittest import mock
        TestReview.setUp(self)
        pt = mock.patch.dict(os.environ, {"REVIEW_BACKEND": "cli", "CLAUDE_CLI": sys.executable,
                                          "ANTHROPIC_API_KEY": "sk-ant-시험값", "CLAUDECODE": "1",
                                          "CLAUDE_CODE_ENTRYPOINT": "claude-vscode",
                                          "CLAUDE_CODE_OAUTH_TOKEN": "시험토큰"})
        pt.start()
        self.addCleanup(pt.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def analyze(self, run, model=None):
        from plan_review import analyze
        self.run, self.steps = run, []
        return analyze(self.dir, self.pid, convert=self.convert, popen=run, model=model, progress=self.steps.append)

    def test_cli_command_env_and_saved_result(self):
        import sys
        from plan_review import SCHEMA, load_review
        part = f"{self.pid}_p001-003.pdf"
        r = self.analyze(FakePopen([tool_event("Read", file_path=f"C:/임시/{part}"), tool_event("StructuredOutput"), cli_output()]))
        cmd, kw, sent = self.run.cmd, self.run.kw, self.run.input
        self.assertEqual(cmd[:2], [sys.executable, "-p"])
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "stream-json")
        self.assertIn("--verbose", cmd)                                     # stream-json 은 --verbose 가 있어야 한다
        # 진행 문구: 몇 번째 묶음을 읽는지, 결과를 쓰는 중인지
        self.assertIn("Claude Code가 문서를 읽는 중 1/1(원본 1~3쪽)", self.steps)
        self.assertIn("Claude Code가 결과를 쓰는 중", self.steps)
        self.assertEqual(cmd[cmd.index("--model") + 1], "claude-opus-5-5")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "Read")
        self.assertEqual(cmd[cmd.index("--effort") + 1], "high")
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), SCHEMA)
        # 지침은 review_prompt.md 의 system 절만, PDF 를 읽는 작업 폴더 밖의 임시 파일로 넘기고 끝나면 지운다
        guide = Path(cmd[cmd.index("--append-system-prompt-file") + 1])
        self.assertNotEqual(guide.parent, Path(kw["cwd"]))
        self.assertFalse(guide.exists())
        self.assertIn("담당 경계", self.run.system)
        self.assertNotIn("<!--", self.run.system)
        self.assertNotIn("## cli", self.run.system)
        self.assertIn("--no-session-persistence", cmd)
        # API 키가 넘어가면 CLI 도 API 로 과금된다. 이 도구를 띄운 Claude Code 세션 정보도 넘기지 않는다
        for k in ("ANTHROPIC_API_KEY", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
            self.assertNotIn(k, kw["env"])
        # 서버는 구독 토큰(claude setup-token)을 환경변수로 받으므로 그것은 넘긴다
        self.assertEqual(kw["env"].get("CLAUDE_CODE_OAUTH_TOKEN"), "시험토큰")
        # 저장소 밖 임시 폴더에 나눈 PDF 만 두고 실행한다(저장소 CLAUDE.md 를 읽지 않는다). 끝나면 지운다
        self.assertNotIn(str(SAMPLES.parent).lower(), kw["cwd"].lower())
        self.assertEqual(self.run.files, [part])
        self.assertFalse(Path(kw["cwd"]).exists())
        self.assertIn(f"- {part}: 원본 1~3쪽", sent)
        self.assertIn("pages 인자 없이", sent)
        self.assertIn("데이터 수집장치", sent)                        # 기준정보 요약
        self.assertEqual(r["backend"], "cli")
        self.assertEqual(r["model"], "claude-opus-5-5")                      # 출력이 가장 많은 모델
        self.assertEqual(r["cost_usd"], 0.4321)                              # API 환산 참고값
        self.assertEqual(r["usage"], {"input_tokens": 1500, "output_tokens": 9040, "cache_creation_input_tokens": 160000,
                                      "cache_read_input_tokens": 50000})
        self.assertEqual([f["id"] for f in r["findings"]], ["f1", "f2", "f3"])
        self.assertEqual(load_review(self.dir, self.pid)["backend"], "cli")

    def test_split_pdf_into_parts_of_ten_pages(self):
        # Read 도구는 10쪽을 넘는 PDF 를 쪽 범위(pdftoppm 필요)로만 읽어, 83쪽을 그대로 주면 한 쪽도 읽지 못했다(2026-11-20)
        from plan_review import split_pdf
        src = self.dir / "long.pdf"
        d = pymupdf.open()
        for i in range(23):
            d.new_page().insert_text((72, 72), f"page {i + 1}")
        d.save(src)
        parts = split_pdf(src, self.dir)
        self.assertEqual(parts, [("long_p001-010.pdf", 1, 10), ("long_p011-020.pdf", 11, 20), ("long_p021-023.pdf", 21, 23)])
        with pymupdf.open(self.dir / "long_p011-020.pdf") as p:
            self.assertEqual((p.page_count, p[0].get_text().strip()), (10, "page 11"))

    def test_cli_skips_effort_for_haiku_45_and_reads_result_text(self):
        res = {"summary": "요약", "findings": []}
        self.analyze(FakePopen([cli_output(structured_output=None, result=json.dumps(res))]), model="claude-haiku-4-5")
        self.assertNotIn("--effort", self.run.cmd)

    def test_cli_errors_are_explained(self):
        from plan_review import ReviewError
        cases = [(FakePopen([cli_output(is_error=True, subtype="success", result="Claude AI usage limit reached")]), "사용 한도"),
                 (FakePopen([], 1, "Not logged in · Please run /login"), "로그인"),
                 (FakePopen([cli_output(structured_output={"summary": "답만"})]), "찾은 곳 목록")]
        for run, words in cases:
            with self.subTest(words), self.assertRaises(ReviewError) as cm:
                self.analyze(run)
            self.assertIn(words, str(cm.exception))

    def test_cli_progress_steps(self):
        from plan_review import cli_step
        parts = [("p1_p001-010.pdf", 1, 10), ("p1_p011-020.pdf", 11, 20)]
        seen = set()
        ev = lambda line: json.loads(line)                                   # noqa: E731
        self.assertIsNone(cli_step({"type": "system", "subtype": "init"}, parts, seen))
        self.assertEqual(cli_step(ev(tool_event("Read", file_path="C:\\t\\p1_p001-010.pdf")), parts, seen),
                         "Claude Code가 문서를 읽는 중 1/2(원본 1~10쪽)")
        self.assertIsNone(cli_step({"type": "assistant", "message": {"content": [{"type": "text", "text": "…"}]}}, parts, seen))
        self.assertEqual(cli_step(ev(tool_event("Read", file_path="C:/t/p1_p011-020.pdf")), parts, seen),
                         "Claude Code가 문서를 읽는 중 2/2(원본 11~20쪽)")
        self.assertEqual(cli_step({"type": "assistant", "message": {"content": [{"type": "thinking"}]}}, parts, seen),
                         "Claude Code가 기준정보와 비교해 찾은 곳을 정리하는 중")

    def test_server_job_shows_elapsed_time(self):
        # 찾기는 수 분 걸리므로 화면에 진행 문구와 경과 시간을 함께 보인다
        import time
        from layout_server import App
        app = App(self.dir)
        app._review = {"state": "running", "step": "Claude Code가 문서를 읽는 중 3/9(원본 21~30쪽)", "doc": self.pid,
                       "action": "analyze", "error": "", "t0": time.monotonic() - 125}
        job = app.review_get(self.pid)["job"]
        self.assertEqual(job["step"], "Claude Code가 문서를 읽는 중 3/9(원본 21~30쪽)")
        # 서버는 도구 대조(몇 초)를 한 뒤 경과 시간을 계산하므로 부하에 따라 125초보다 조금 클 수 있다
        self.assertTrue(125 <= job["elapsed"] < 140, job["elapsed"])
        self.assertNotIn("t0", job)
        self.assertIn("t0", app._review)                                    # 서버의 상태는 그대로 둔다

    def test_cli_timeout_stops_the_run(self):
        from unittest import mock
        import plan_review
        run = FakePopen([], hang=True)
        with mock.patch.object(plan_review, "CLI_TIMEOUT", 0.3), self.assertRaises(plan_review.ReviewError) as cm:
            self.analyze(run)
        self.assertIn("끝나지 않았습니다", str(cm.exception))
        self.assertTrue(run.killed.is_set())

    def test_backend_and_cli_location(self):
        import os
        from unittest import mock
        import plan_review
        for value, want in ((None, "cli"), ("API", "api"), ("기타", "cli")):
            env = {k: v for k, v in os.environ.items() if k != "REVIEW_BACKEND"} | ({"REVIEW_BACKEND": value} if value else {})
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(plan_review.backend(), want)
        # PATH 에 없으면 VS Code 확장 중 가장 높은 버전(숫자 비교: 2.1.10 > 2.1.9)을 쓴다
        ext = self.dir / ".vscode" / "extensions"
        for v in ("2.1.9", "2.1.10"):
            exe = ext / f"anthropic.claude-code-{v}-win32-x64" / "resources" / "native-binary" / "claude.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CLI"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch("pathlib.Path.home", return_value=self.dir), \
                mock.patch("shutil.which", return_value=None):
            self.assertIn("claude-code-2.1.10-", plan_review.find_cli())
            shutil.rmtree(ext)
            with self.assertRaises(plan_review.ReviewError):
                plan_review.find_cli()


class TestClaudeLogin(unittest.TestCase):
    """화면의 Claude 로그인 확인(auth_status)과 로그인 창 띄우기(start_login). 실제 claude 는 부르지 않는다.
    실행 파일을 쓰는 동료는 VS Code·터미널을 쓰지 않으므로 화면에서 로그인한다(2026-12-01 사용자 요청)."""

    def setUp(self):
        import os
        import sys
        from unittest import mock
        import plan_review
        pt = mock.patch.dict(os.environ, {"REVIEW_BACKEND": "cli", "CLAUDE_CLI": sys.executable,
                                          "ANTHROPIC_API_KEY": "sk-ant-시험값"})
        pt.start()
        self.addCleanup(pt.stop)
        self.pr, self.mock = plan_review, mock
        plan_review._login["proc"] = None
        self.addCleanup(lambda: plan_review._login.update(proc=None))

    def status(self, stdout="", code=0, error=None):
        from datetime import datetime, timezone
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            if error:
                raise error
            return SimpleNamespace(returncode=code, stdout=stdout, stderr="")
        with self.mock.patch.object(self.pr.subprocess, "run", run):
            r = self.pr.auth_status(now=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc))
        return r, calls

    def test_logged_in_with_days_left_and_no_api_key(self):
        import sys
        r, calls = self.status(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "loginExpiresAt": "2026-12-11T12:00:00.000Z"}))
        self.assertEqual((r["installed"], r["logged_in"], r["method"], r["days_left"]), (True, True, "claude.ai", 10.5))
        self.assertEqual(calls[0][0], [sys.executable, "auth", "status"])
        self.assertNotIn("ANTHROPIC_API_KEY", calls[0][1]["env"])        # API 키가 넘어가면 구독 대신 키의 상태를 본다
        self.assertEqual(r["warn_days"], self.pr.LOGIN_WARN_DAYS)

    def test_not_logged_in(self):
        r, _ = self.status(json.dumps({"loggedIn": False, "authMethod": "none"}), code=1)
        self.assertEqual((r["logged_in"], r["ends"], r["days_left"]), (False, None, None))

    def test_not_installed_shows_install_command(self):
        with self.mock.patch.object(self.pr, "find_cli", side_effect=self.pr.ReviewError("없음")):
            r, calls = self.status()
        self.assertEqual((r["installed"], r["logged_in"], calls), (False, False, []))
        self.assertIn("install.ps1", r["install_cmd"])

    def test_unknown_answer_does_not_block(self):
        # 이전 판 CLI(auth status 없음)나 시간 초과는 막지 않는다(None). 화면은 실행해 보고 그 오류를 보인다
        import subprocess
        for kw in ({"stdout": "error: unknown command 'auth'", "code": 1}, {"error": subprocess.TimeoutExpired("claude", 30)},
                   {"stdout": "[]"}):
            with self.subTest(kw):
                self.assertIsNone(self.status(**kw)[0]["logged_in"])

    def test_api_backend_skips_check(self):
        import os
        with self.mock.patch.dict(os.environ, {"REVIEW_BACKEND": "api"}):
            r, calls = self.status()
            self.assertEqual((r["backend"], r["logged_in"], calls), ("api", None, []))
            self.assertFalse(self.pr.start_login()["ok"])

    def test_start_login_opens_window_once(self):
        import sys
        started = []

        class Proc:
            def __init__(self, cmd, **kw):
                started.append((cmd, kw))
                self.done = None

            def poll(self):
                return self.done
        with self.mock.patch.object(self.pr.subprocess, "Popen", Proc):
            self.assertEqual(self.pr.start_login(), {"ok": True, "running": False})
            self.assertEqual(self.pr.start_login(), {"ok": True, "running": True})       # 띄운 창이 아직 열려 있다
            self.pr._login["proc"].done = 0
            self.assertEqual(self.pr.start_login(), {"ok": True, "running": False})      # 끝난 뒤에는 다시 띄운다
        self.assertEqual(len(started), 2)
        cmd, kw = started[0]
        self.assertEqual(cmd, [sys.executable, "auth", "login", "--claudeai"])
        self.assertNotIn("ANTHROPIC_API_KEY", kw["env"])
        self.assertEqual(kw["creationflags"], self.pr._NEW_CONSOLE)

    def test_messages_do_not_assume_vs_code(self):
        from unittest import mock
        self.assertNotIn("VS Code", self.pr._cli_error("Not logged in · Please run /login"))
        self.assertIn("Claude 로그인", self.pr._cli_error("Login expired"))
        import os
        with mock.patch.dict(os.environ, {"CLAUDE_CLI": ""}), mock.patch("shutil.which", return_value=None), \
                mock.patch.object(self.pr.Path, "home", return_value=Path(tempfile.mkdtemp())):
            with self.assertRaises(self.pr.ReviewError) as cm:
                self.pr.find_cli()
        self.assertIn(self.pr.INSTALL_CMD, str(cm.exception))
        self.assertNotIn("VS Code", str(cm.exception))


class TestPromptFiles(unittest.TestCase):
    """요청문 파일(room_prompt.md, ppt_prompt.md)을 읽어 채우는 것. 샘플 없이 실행된다."""

    def test_parts_and_fill(self):
        from plan_review import fill_prompt, prompt_parts
        p = Path(tempfile.mkdtemp()) / "p.md"
        p.write_text("<!--\n설명 $x\n## no\n-->\n## prompt\n\n가 $a\n$b\n$c\n값 $$5\n\n## row\n- $a\n", encoding="utf-8")
        part = prompt_parts(p)
        self.assertEqual(set(part), {"prompt", "row"})                       # 설명 상자 안의 '## no' 는 절이 아니다
        self.assertEqual(fill_prompt(part["prompt"], a="A", b="", c="$c 그대로"), "가 A\n$c 그대로\n값 $5")
        with self.assertRaises(KeyError):
            fill_prompt(part["row"])

    def test_review_prompt(self):
        import plan_review as pr
        self.assertEqual(set(pr.prompt_parts(pr.PROMPT_FILE)), {"system", "cli", "cli.part", "cli.text", "cli.text.part",
                                                            "api.summary", "api.ask", "api.text.ask"})
        system = pr.system_prompt()
        self.assertTrue(system.startswith("# 사업계획서 설비 관련 부분 찾기 지침"))
        self.assertIn("\n## 담당 경계\n", system)                              # 한글 제목은 절이 아니라 지침의 일부
        self.assertTrue(system.endswith("두세 문장으로 적는다."))
        text = pr._cli_prompt([("a_p001-010.pdf", 1, 10), ("a_p011-012.pdf", 11, 12)], {"x": "$1"})
        self.assertTrue(text.startswith(f"사업계획서 PDF(모두 12쪽)를 {pr.CLI_PAGES}쪽씩 나눈 파일이"))
        self.assertIn("\n- a_p001-010.pdf: 원본 1~10쪽\n- a_p011-012.pdf: 원본 11~12쪽\n\nRead 도구로", text)
        self.assertIn('"x": "$1"', text)
        self.assertEqual(pr.api_texts({})[1], "지침대로 이 사업계획서에서 설비 관련 부분을 모두 찾아 주십시오.")

    def test_room_prompt(self):
        from room_find import _prompt
        text = _prompt(["세척실", "사무실"], (1200, 800))
        self.assertIn("(가로 1200, 세로 800 화소)", text)
        self.assertTrue(text.endswith("설치 위치 목록:\n- 세척실\n- 사무실"))
        self.assertTrue(_prompt([], (1, 1)).endswith("설치 위치 목록:\n- (없음)"))
        self.assertNotIn("<!--", text)

    def test_ppt_prompt(self):
        from ppt_import import _claude_prompt
        fig = {"key": "layout:a", "label": "설치 위치도",
               "new_shapes": [{"type": "sp", "name": "글자 1", "text": "$x 창고", "box": [1, 2, 3, 4]}]}
        text = _claude_prompt(fig, True)
        self.assertIn("'설치 위치도' 그림", text)
        self.assertIn("\n0. 종류 sp, 이름 '글자 1', 글자 '$x 창고', 범위 [1, 2, 3, 4]\n", text)
        self.assertIn("slide.png", text)
        self.assertIn("action add_text", text)
        other = _claude_prompt(dict(fig, key="hw:b"), False)
        self.assertNotIn("slide.png", other)                                  # 그림이 없으면 그 줄이 빠진다
        self.assertNotIn("\n\n", other)
        self.assertIn("데이터 수집 구성 창", other)


if __name__ == "__main__":
    unittest.main()
