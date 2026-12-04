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

    def test_launcher_and_build_agree_on_parts_and_nas_folder(self):
        src = (BUILD / "launcher.cs").read_text(encoding="utf-8")
        self.assertIn('@"' + build_dist.DEFAULT_UPDATE_DIR + '"', src)
        for key, rel in build_dist.PARTS:
            self.assertIn('new[] { "%s", @"%s" }' % (key, rel.replace("/", "\\")), src)


class TestShutdown(unittest.TestCase):
    """프로그램 끝내기(docs/local_exe.md 5.3절): 실행 중인 작업이 있으면 거부하고, 없으면 서버를 멈춘다. 화면 알림이 오래 없으면 끝난다."""

    def setUp(self):
        import json
        import threading
        import urllib.request
        import layout_server
        self.json, self.request, self.ls = json, urllib.request, layout_server
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.srv = layout_server.serve(str(self.dir), 0)      # 빈 작업 폴더, 빈 포트
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        if self.thread.is_alive():
            self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def call(self, path, post=False):
        req = self.request.Request(self.base + path, data=b"{}" if post else None,
                                   headers={"Content-Type": "application/json"}, method="POST" if post else "GET")
        with self.request.urlopen(req, timeout=5) as r:
            return self.json.loads(r.read().decode("utf-8"))

    def fake_company(self, name, **jobs):
        from types import SimpleNamespace
        d = self.dir / name
        d.mkdir(exist_ok=True)
        app = SimpleNamespace(dir=d, **{k: {"state": "idle"} for k in ("_sync", "_review", "_rooms", "_pptx")})
        for k, v in jobs.items():
            setattr(app, k, {"state": v})
        self.srv.studio.apps[name] = app
        return app

    def test_alive_records_time(self):
        self.srv.studio.last_seen = 0
        r = self.call("/api/alive")                         # 판 번호도 준다(화면이 낡은 창을 알아챈다, 2026-12-04)
        self.assertEqual((r["ok"], r["api_version"], "gone" in r), (True, __import__("layout_server").API_VERSION, False))
        self.assertGreater(self.srv.studio.last_seen, 0)

    def test_refused_while_job_runs_then_stops(self):
        app = self.fake_company("가나식품", _sync="running")
        r = self.call("/api/shutdown", post=True)
        self.assertFalse(r["ok"])
        self.assertEqual(r["busy"], ["가나식품: 사업계획서 반영"])
        self.assertIn("끝난 뒤 다시", r["errors"][0])
        self.thread.join(0.5)
        self.assertTrue(self.thread.is_alive())             # 거부하면 서버는 그대로 돈다
        self.assertTrue(self.call("/api/alive")["ok"])
        app._sync = {"state": "done"}
        self.assertEqual(self.call("/api/shutdown", post=True), {"ok": True})
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())            # serve_forever 가 끝나 프로그램이 끝난다

    def test_each_job_and_hwp_conversion_count_as_busy(self):
        for attr, label in self.ls.Studio.JOBS:
            self.srv.studio.apps.clear()
            self.fake_company("가", **{attr: "running"})
            self.assertEqual(self.srv.studio.busy(), [f"가: {label}"])
        self.srv.studio.apps.clear()
        app = self.fake_company("나")
        (app.dir / "plans.json").write_text('{"plans": [{"id": "p1", "status": "converting"}]}', encoding="utf-8")
        self.assertEqual(self.srv.studio.busy(), ["나: 사업계획서 한글 변환"])

    def test_idle_exit_waits_for_minutes_and_jobs(self):
        studio = self.srv.studio
        clock = {"t": 1000.0}
        stopped = []

        class Fake:
            pass
        fake = Fake()
        fake.studio, fake.shutdown = studio, lambda: stopped.append(clock["t"])
        app = self.fake_company("가", _review="running")

        def wait(sec):
            clock["t"] += sec
            if clock["t"] >= 1000 + 30 * 6:
                app._review = {"state": "done"}               # 3분째에 작업이 끝난다

        studio.last_seen = 1000.0
        t = self.ls.start_idle_exit(fake, 1, interval=30, clock=lambda: clock["t"], wait=wait)
        t.join(5)
        self.assertEqual(stopped, [1000 + 30 * 6])          # 1분이 지났어도 작업이 끝날 때까지 기다린다

    def test_idle_exit_restarts_count_after_pc_sleep(self):
        studio = self.srv.studio
        clock = {"t": 0.0, "n": 0}
        stopped = []

        class Fake:
            pass
        fake = Fake()
        fake.studio, fake.shutdown = studio, lambda: stopped.append(clock["t"])

        def wait(sec):
            clock["n"] += 1
            clock["t"] += 3600 if clock["n"] == 1 else sec   # 처음 기다리는 사이 PC 가 한 시간 잠들었다

        studio.last_seen = 0.0
        t = self.ls.start_idle_exit(fake, 1, interval=30, clock=lambda: clock["t"], wait=wait)
        t.join(5)
        self.assertEqual(stopped, [3600 + 30 * 3])          # 깬 뒤부터 1분을 다시 센다(바로 끝내지 않는다)

    def test_layout_command_starts_idle_exit_only_when_asked(self):
        ws = str(self.dir / "ws")
        for env, want in (({"BPA_WORKSPACE": ws, "BPA_IDLE_EXIT_MIN": "30"}, [30.0]), ({"BPA_WORKSPACE": ws}, [])):
            calls = []
            clean = {k: v for k, v in os.environ.items() if k != "BPA_IDLE_EXIT_MIN"}
            with mock.patch.dict(os.environ, {**clean, **env}, clear=True), \
                    mock.patch("layout_server.serve", return_value=_Server()), \
                    mock.patch("layout_server.start_idle_exit", side_effect=lambda srv, m: calls.append(m)):
                bpa.main(["layout"])
            self.assertEqual(calls, want, env)


class TestPublish(unittest.TestCase):
    """NAS 배포: 새 파일만 만들고, 바뀐 부품·실행기만 올린다(시험은 임시 폴더만 쓴다)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.nas = self.dir / "모델"
        self.nas.mkdir()
        self.dist = self.dir / "dist"
        self.files = self.dir / "_files"
        for key, rel in build_dist.PARTS:
            (self.dist / rel).mkdir(parents=True)
            (self.dist / rel / "a.txt").write_text(key, encoding="utf-8")
        (self.dist / "설비편집.exe").write_bytes(b"exe-1")
        self.src = self.dir / "launcher.cs"
        self.src.write_text("// 1", encoding="utf-8")
        # [HEAD, HEAD~1]. git 저장소가 아닌 사본(git archive 로 꺼낸 시험 사본 등)에서는 없는 커밋을 쓰고, 바뀐 내용은 "찾지 못함"으로 적힌다
        try:
            self.commits = build_dist.git("log", "-2", "--format=%h").split()
            self.in_git = len(self.commits) == 2
        except SystemExit:
            self.in_git = False
        if not self.in_git:
            self.commits = ["0000002", "0000001"]

    def tearDown(self):
        self.tmp.cleanup()

    def publish(self, version, commit):
        parts = build_dist.make_parts(self.dist, self.files)
        return build_dist.publish(self.dist, parts, self.files, self.nas, version, commit, self.src)

    def test_tree_hash_follows_content_only(self):
        d = self.dist / "app" / "poc"
        h1 = build_dist.tree_hash(d)
        (d / "__pycache__").mkdir()
        (d / "__pycache__" / "x.pyc").write_bytes(b"0")
        self.assertEqual(build_dist.tree_hash(d), h1)
        (d / "a.txt").write_text("바뀜", encoding="utf-8")
        self.assertNotEqual(build_dist.tree_hash(d), h1)

    def test_next_version_skips_used_numbers_of_today(self):
        import datetime as dt
        day = dt.date(2026, 11, 30)
        self.assertEqual(build_dist.next_version(None, day, 3), "2026.11.30-3")
        self.assertEqual(build_dist.next_version(self.nas, day, 1), "2026.11.30-1")
        (self.nas / "2026.11.30-1").mkdir()            # 올리다 멈춘 판(release.txt 없음)도 번호를 다시 쓰지 않는다
        (self.nas / "2026.11.29-7").mkdir()
        self.assertEqual(build_dist.next_version(self.nas, day, 1), "2026.11.30-2")

    def test_publish_creates_only_new_files(self):
        rel1 = self.publish("2026.11.30-1", self.commits[1])
        kv = build_dist.read_kv(rel1 / "release.txt")
        self.assertEqual(kv["version"], "2026.11.30-1")
        self.assertEqual({k for k, _ in build_dist.PARTS} - set(kv), set())
        for key, _ in build_dist.PARTS:
            self.assertTrue((self.nas / "_files" / kv[key]).is_file())
        self.assertEqual((rel1 / "설비편집.exe").read_bytes(), b"exe-1")
        self.assertEqual(kv["launcher"], build_dist.file_sha256(rel1 / "설비편집.exe"))
        self.assertTrue((self.nas / "읽어 주십시오.txt").is_file())
        self.assertIn("처음 판", (rel1 / "바뀐 내용.txt").read_text(encoding="utf-8"))
        self.assertEqual(list(self.nas.rglob("*.tmp")), [])
        before = {p: p.stat().st_mtime_ns for p in self.nas.rglob("*") if p.is_file()}

        # 다음 판: poc 만 바뀌고 실행기 원본은 같다. csc 가 다른 파일을 내도 NAS 의 실행기를 그대로 쓴다
        (self.dist / "app" / "poc" / "a.txt").write_text("새 코드", encoding="utf-8")
        (self.dist / "설비편집.exe").write_bytes(b"exe-1-rebuilt")
        rel2 = self.publish("2026.11.30-2", self.commits[0])
        kv2 = build_dist.read_kv(rel2 / "release.txt")
        self.assertNotEqual(kv2["poc"], kv["poc"])
        self.assertEqual((kv2["python"], kv2["templates"], kv2["launcher"]), (kv["python"], kv["templates"], kv["launcher"]))
        self.assertEqual((rel2 / "설비편집.exe").read_bytes(), b"exe-1")
        notes = (rel2 / "바뀐 내용.txt").read_text(encoding="utf-8")
        self.assertIn(self.commits[0] if self.in_git else "찾지 못했습니다", notes)
        new = {p for p in self.nas.rglob("*") if p.is_file()} - set(before)
        self.assertEqual({p.name for p in new}, {kv2["poc"], "설비편집.exe", "바뀐 내용.txt", "release.txt"})
        for p, t in before.items():            # 있던 파일은 그대로다
            self.assertEqual(p.stat().st_mtime_ns, t, p)

        # 실행기 원본이 바뀌면 새 실행기를 올린다. 같은 판 번호로는 다시 올리지 않는다
        self.src.write_text("// 2", encoding="utf-8")
        (self.dist / "설비편집.exe").write_bytes(b"exe-2")
        rel3 = self.publish("2026.11.30-3", self.commits[0])
        self.assertEqual((rel3 / "설비편집.exe").read_bytes(), b"exe-2")
        with self.assertRaises(FileExistsError):
            self.publish("2026.11.30-3", self.commits[0])
        self.assertEqual(build_dist.releases(self.nas), ["2026.11.30-1", "2026.11.30-2", "2026.11.30-3"])

    def test_release_order_is_numeric(self):
        for v in ("2026.11.30-2", "2026.11.30-10", "2026.12.01-1"):
            (self.nas / v).mkdir()
            (self.nas / v / "release.txt").write_text("version=" + v, encoding="utf-8")
        (self.nas / "2026.12.02-1").mkdir()            # release.txt 가 없는 판은 보지 않는다
        self.assertEqual(build_dist.releases(self.nas), ["2026.11.30-2", "2026.11.30-10", "2026.12.01-1"])


if __name__ == "__main__":
    unittest.main()
