"""각자 PC 실행 파일(docs/local_exe.md)에 필요한 동작 시험: 작업 폴더 환경변수, 기록 파일, 실행기 컴파일."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bpa

BUILD = Path(__file__).resolve().parent / "build"
sys.path.insert(0, str(BUILD))
import build_dist  # noqa: E402


class _Server:
    def serve_forever(self):
        raise KeyboardInterrupt


class TestLayoutCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.streams = (sys.stdout, sys.stderr)

    def tearDown(self):
        if sys.stdout is not self.streams[0]:
            sys.stdout.close()
        sys.stdout, sys.stderr = self.streams
        self.tmp.cleanup()

    def test_workspace_from_env_is_created(self):
        ws = self.dir / "사업계획서 설비"
        with mock.patch.dict(os.environ, {"BPA_WORKSPACE": str(ws)}), \
                mock.patch("layout_server.serve", return_value=_Server()) as serve:
            self.assertEqual(bpa.main(["layout", "--port", "8799"]), 0)
        serve.assert_called_once_with(str(ws), 8799)
        self.assertTrue(ws.is_dir())

    def test_argument_wins_and_missing_folder_is_not_created(self):
        given = self.dir / "없는 폴더"
        with mock.patch.dict(os.environ, {"BPA_WORKSPACE": str(self.dir / "다른 폴더")}), \
                mock.patch("layout_server.serve", side_effect=FileNotFoundError("작업 폴더가 없습니다")):
            with self.assertRaises(SystemExit):
                bpa.main(["layout", str(given)])
        self.assertFalse(given.exists())
        self.assertFalse((self.dir / "다른 폴더").exists())

    def test_no_folder_at_all(self):
        env = {k: v for k, v in os.environ.items() if k != "BPA_WORKSPACE"}
        with mock.patch.dict(os.environ, env, clear=True), self.assertRaises(SystemExit) as e:
            bpa.main(["layout"])
        self.assertIn("BPA_WORKSPACE", str(e.exception.code))

    def test_log_file_gets_output(self):
        log = self.dir / "logs" / "server.log"
        with mock.patch.dict(os.environ, {"BPA_WORKSPACE": str(self.dir / "ws"), "BPA_LOG_FILE": str(log)}), \
                mock.patch("layout_server.serve", return_value=_Server()):
            bpa.main(["layout"])
        text = log.read_text(encoding="utf-8")
        self.assertIn("시작", text)
        self.assertIn("http://127.0.0.1:8765", text)


class TestBuild(unittest.TestCase):
    def test_packages_exclude_anthropic(self):
        self.assertNotIn("anthropic", build_dist.PACKAGES)

    @unittest.skipUnless(build_dist.CSC.is_file(), "C# 컴파일러가 없는 PC")
    def test_launcher_compiles(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "설비편집.exe"
            build_dist.build_launcher(exe)
            self.assertGreater(exe.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
