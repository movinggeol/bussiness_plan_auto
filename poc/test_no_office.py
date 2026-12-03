"""한글·PowerPoint 가 없는 PC(Q-MES 운영 서버 등, 2026-12-03 사용자 결정) 동작 테스트(docs/no_office.md).

환경변수 BPA_NO_OFFICE 로 이 PC에 있어도 없는 것으로 보고 확인한다. 실제 Claude·한글·PowerPoint 는 부르지 않는다.
실행: python -m unittest test_no_office   (poc 폴더에서)
사업계획서를 쓰는 시험은 samples/pulip 의 plan_v5.hwpx 와 project_fixture.json 이 있을 때만 실행된다.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_review import FINDINGS, HAVE, PULIP, FakeClient, FakePopen, TestReview, cli_output, tool_event

NO_HANGUL = {"BPA_NO_OFFICE": "hangul"}


class TestOfficeCheck(unittest.TestCase):
    def test_env_turns_programs_off(self):
        import hwp_auto
        with mock.patch.dict(os.environ, {"BPA_NO_OFFICE": "all"}):
            self.assertEqual(hwp_auto.office_apps(), {"hangul": False, "powerpoint": False})
        with mock.patch.dict(os.environ, {"BPA_NO_OFFICE": "powerpoint"}), \
                mock.patch.object(hwp_auto, "_registered", return_value=True), mock.patch.object(hwp_auto, "PS32", __file__):
            self.assertEqual(hwp_auto.office_apps(), {"hangul": True, "powerpoint": False})

    def test_missing_program_is_not_registered(self):
        import hwp_auto
        with mock.patch.dict(os.environ, {"BPA_NO_OFFICE": ""}), mock.patch.object(hwp_auto, "_registered", return_value=False):
            self.assertEqual(hwp_auto.office_apps(), {"hangul": False, "powerpoint": False})
        self.assertFalse(hwp_auto._registered("없는프로그램.없는개체"))

    def test_slide_png_does_not_start_powershell_without_powerpoint(self):
        import subprocess
        from ppt_import import slide_png
        with mock.patch.dict(os.environ, {"BPA_NO_OFFICE": "powerpoint"}), mock.patch.object(subprocess, "run") as run:
            self.assertFalse(slide_png("a.pptx", 1, "a.png"))
        run.assert_not_called()

    def test_workspace_tells_screen_what_is_installed(self):
        from layout_server import Studio
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"BPA_NO_OFFICE": "all"}):
            self.assertEqual(Studio(tmp).workspace()["office"], {"hangul": False, "powerpoint": False})

    def test_hwp_plan_is_refused_without_hangul(self):
        from hwp_auto import NO_HANGUL_HWP
        from workspace import WorkspaceError, add_plan, list_plans
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, NO_HANGUL):
            with self.assertRaises(WorkspaceError) as e:
                add_plan(Path(tmp), "v1", "원본.hwp", b"\xd0\xcf\x11\xe0 hwp")
            self.assertEqual(str(e.exception), NO_HANGUL_HWP)
            self.assertEqual(list_plans(Path(tmp)), [])
            self.assertEqual(add_plan(Path(tmp), "v1", "원본.hwpx", b"PK..")["status"], "ready")


@unittest.skipUnless(HAVE, "samples/pulip 사본이 없으면 건너뛴다")
class TestPlanText(unittest.TestCase):
    def test_plan_lines_keep_order_tables_and_pictures(self):
        from hwpx_doc import HwpxDoc
        from plan_text import plan_lines
        with tempfile.TemporaryDirectory() as tmp:
            lines, images = plan_lines(HwpxDoc(str(PULIP / "plan_v5.hwpx")), Path(tmp))
            text = "\n".join(lines)
            self.assertIn("2.2 도입예정 장비 세부내역", text)
            self.assertLess(text.index("1.3"), text.index("2.2 도입예정 장비 세부내역"))     # 문서 순서
            heads = [ln for ln in lines if ln.startswith("[표 ") and "행" in ln and "열" in ln and "안]" not in ln]
            self.assertTrue(heads)
            self.assertEqual(len(heads), sum(1 for ln in lines if ln.startswith("[표 ") and ln.endswith(" 끝]")))
            self.assertTrue(any(ln.startswith("| ") and ln.endswith(" |") for ln in lines))
            self.assertTrue(images)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), sorted(images))   # 보낸 그림만 파일로 둔다
            self.assertTrue(all(f"{n}" in text for n in images))

    def test_image_limit_is_written_in_text(self):
        from hwpx_doc import HwpxDoc
        from plan_text import plan_lines
        lines, images = plan_lines(HwpxDoc(str(PULIP / "plan_v5.hwpx")), None, max_images=1)
        self.assertEqual(images, ["img_001" + Path(images[0]).suffix])
        self.assertTrue(any("보내지 않음(그림 수 한도 1장)" in ln for ln in lines))

    def test_export_text_splits_parts(self):
        from plan_text import export_text
        with tempfile.TemporaryDirectory() as tmp:
            parts, _ = export_text(PULIP / "plan_v5.hwpx", tmp, max_images=0, part_lines=100)
            self.assertGreater(len(parts), 1)
            self.assertEqual(parts[0][:2], ("plan_001.md", 1))
            for (_, _, end), (_, start, _) in zip(parts, parts[1:]):
                self.assertEqual(start, end + 1)
            n = sum(len((Path(tmp) / name).read_text(encoding="utf-8").splitlines()) for name, _, _ in parts)
            self.assertEqual(n, parts[-1][2])


@unittest.skipUnless(HAVE, "samples/pulip 사본이 없으면 건너뛴다")
class TestNoHangulSyncAndReview(unittest.TestCase):
    """한글이 없으면 반영은 PDF 없이, 설비 찾기는 HWPX 글과 그림으로 한다."""

    def setUp(self):
        TestReview.setUp(self)
        pt = mock.patch.dict(os.environ, NO_HANGUL)
        pt.start()
        self.addCleanup(pt.stop)
        self.addCleanup(self._tmp.cleanup)

    def test_sync_skips_pdf_and_says_why(self):
        from hwp_auto import NO_HANGUL_PDF
        from sync_run import run_sync
        from workspace import plan_hwpx
        out = self.dir / "out" / "r.hwpx"
        r = run_sync(self.dir, plan_hwpx(self.dir, self.pid), out, pdf=True, pdf_required=False)
        self.assertIsNone(r["files"]["pdf"])
        self.assertTrue(out.exists())
        self.assertIn(NO_HANGUL_PDF, r["notes"])
        with self.assertRaises(RuntimeError):                               # PDF 가 꼭 있어야 하는 호출은 멈춘다
            run_sync(self.dir, plan_hwpx(self.dir, self.pid), out, pdf=True)

    def test_cli_reads_hwpx_text_and_images(self):
        import sys
        from plan_review import capture_dir, load_review
        steps = []
        run = FakePopen([tool_event("Read", file_path="C:/임시/plan_001.md"), tool_event("Read", file_path="C:/임시/img_001.png"),
                         tool_event("StructuredOutput"), cli_output()])
        with mock.patch.dict(os.environ, {"REVIEW_BACKEND": "cli", "CLAUDE_CLI": sys.executable}):
            from plan_review import analyze
            r = analyze(self.dir, self.pid, popen=run, progress=steps.append)
        self.assertIn("plan_001.md", run.files)
        self.assertTrue(any(f.startswith("img_") for f in run.files))
        self.assertFalse(any(f.endswith(".pdf") for f in run.files))
        self.assertIn("이 PC에는 한글이 없어 PDF가 없습니다", run.input)
        self.assertIn("- plan_001.md: 전체 글 1~", run.input)
        self.assertIn("page 는 0", run.input)
        self.assertTrue(any(s.startswith("Claude Code가 문서를 읽는 중 1/") and s.endswith("줄)") for s in steps))
        self.assertIn("Claude Code가 문서의 그림을 보는 중(img_001.png)", steps)
        self.assertEqual(r["source"], "text")
        self.assertEqual(r["pdf"], "")
        self.assertEqual({(f["pdf_page"], f["found"]) for f in r["findings"]}, {(None, "")})
        self.assertFalse(capture_dir(self.dir, self.pid).exists())           # 캡처를 만들지 않는다
        self.assertFalse((self.dir / "plans" / f"{self.pid}.pdf").exists())  # 한글을 부르지 않는다
        self.assertEqual(load_review(self.dir, self.pid)["source"], "text")

    def test_api_sends_text_document_and_images(self):
        from plan_review import analyze
        client = FakeClient({"summary": "제조AI특화 양식", "findings": FINDINGS})
        analyze(self.dir, self.pid, client=client)
        blocks = client.sent["messages"][0]["content"]
        self.assertEqual((blocks[0]["type"], blocks[0]["source"]["type"], blocks[0]["source"]["media_type"]),
                         ("document", "text", "text/plain"))
        self.assertIn("2.2 도입예정 장비 세부내역", blocks[0]["source"]["data"])
        self.assertTrue(any(b["type"] == "image" for b in blocks))
        self.assertIn("데이터 수집장치", blocks[-2]["text"])                  # 기준정보 요약
        self.assertIn("page 는 0", blocks[-1]["text"])

    def test_preview_without_pdf_and_server_view_has_no_images(self):
        import sys
        from hwpx_doc import HwpxDoc, para_text
        from layout_server import App
        from plan_review import analyze, preview
        from test_review import FIXED
        with mock.patch.dict(os.environ, {"REVIEW_BACKEND": "cli", "CLAUDE_CLI": sys.executable}):
            analyze(self.dir, self.pid, popen=FakePopen([cli_output()]))
        st = preview(self.dir, self.pid, ["f2"])
        self.assertEqual(st["pdf"], "")
        self.assertEqual((st["pairs"][0]["after_page"], st["pairs"][0]["after_found"]), (None, ""))
        out = HwpxDoc(str(self.dir / "out" / st["hwpx"]))
        self.assertTrue(any(FIXED in para_text(p) for _, p in out.iter_paragraphs()))
        view = App(self.dir).review_get(self.pid)["review"]
        self.assertEqual(view["source"], "text")
        self.assertEqual({f["image"] for f in view["findings"]}, {None})
        self.assertEqual({(p["before"], p["after"]) for p in view["preview"]["pairs"]}, {(None, None)})


if __name__ == "__main__":
    unittest.main()
