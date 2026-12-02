"""설비 편집 화면(Vue)의 빌드 결과 찾기와 다시 빌드하기(ui_build.py, docs/vue_ui.md 4장).

빌드 도구(Node.js)는 부르지 않고 가짜 빌드로 확인한다. 실제 빌드와 화면 동작은 test_ui(브라우저 점검)가 확인한다.
"""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import ui_build
from ui_build import UiBuildError, asset, ensure_built, fingerprint


def make_ui(root: Path) -> Path:
    """원본이 있는 화면 폴더(개발 PC 와 같은 모양)."""
    ui = root / "ui"
    (ui / "src" / "legacy").mkdir(parents=True)
    (ui / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (ui / "src" / "App.vue").write_text("<template><main/></template>", encoding="utf-8")
    (ui / "src" / "legacy" / "01_state.js").write_text("let S = null;\n", encoding="utf-8")
    vite = ui / "node_modules" / "vite" / "bin" / "vite.js"
    vite.parent.mkdir(parents=True)
    vite.write_text("", encoding="utf-8")
    return ui


class FakeBuild:
    """vite build 대신 --outDir 에 index.html 과 ui/app.js 를 만든다. 부른 횟수를 센다."""

    def __init__(self, fail: str | None = None, delay: float = 0):
        self.calls, self.fail, self.delay = 0, fail, delay

    def __call__(self, cmd, cwd=None, **_kw):
        self.calls += 1
        time.sleep(self.delay)
        if self.fail:
            return mock.Mock(returncode=1, stdout="", stderr=self.fail)
        out = Path(cmd[cmd.index("--outDir") + 1])
        (out / "ui").mkdir(parents=True)
        (out / "index.html").write_text(f"build {self.calls}", encoding="utf-8")
        (out / "ui" / "app.js").write_text("export {}", encoding="utf-8")
        return mock.Mock(returncode=0, stdout="", stderr="")


def touch_later(p: Path, text: str) -> None:
    """수정 시각이 확실히 달라지게 고친다."""
    p.write_text(text, encoding="utf-8")
    st = p.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))


@mock.patch("ui_build.shutil.which", lambda name: "node")
class TestUiBuild(unittest.TestCase):
    def test_builds_once_then_again_only_after_source_change(self):
        with tempfile.TemporaryDirectory() as d:
            ui, run = make_ui(Path(d)), FakeBuild()
            dist = ensure_built(ui, run)
            self.assertEqual((dist / "index.html").read_text(encoding="utf-8"), "build 1")
            ensure_built(ui, run)
            self.assertEqual(run.calls, 1)                                   # 원본이 그대로면 다시 빌드하지 않는다
            touch_later(ui / "src" / "legacy" / "01_state.js", "let S = {};\n")
            self.assertEqual((ensure_built(ui, run) / "index.html").read_text(encoding="utf-8"), "build 2")
            (ui / "src" / "legacy" / "02_api.js").write_text("", encoding="utf-8")   # 새 파일도 바뀐 것이다
            ensure_built(ui, run)
            self.assertEqual(run.calls, 3)
            self.assertEqual(sorted(p.name for p in ui.iterdir() if p.name.startswith("dist")), ["dist"])   # 임시 폴더를 남기지 않는다

    def test_deleted_source_file_rebuilds(self):
        with tempfile.TemporaryDirectory() as d:
            ui, run = make_ui(Path(d)), FakeBuild()
            ensure_built(ui, run)
            fp = fingerprint(ui)
            (ui / "src" / "App.vue").unlink()
            self.assertNotEqual(fingerprint(ui), fp)
            ensure_built(ui, run)
            self.assertEqual(run.calls, 2)

    def test_failed_build_keeps_previous_result(self):
        with tempfile.TemporaryDirectory() as d:
            ui = make_ui(Path(d))
            ensure_built(ui, FakeBuild())
            touch_later(ui / "src" / "App.vue", "<template><main>")
            with self.assertRaises(UiBuildError) as e:
                ensure_built(ui, FakeBuild(fail="Element is missing end tag."))
            self.assertIn("Element is missing end tag.", str(e.exception))          # 빌드 도구의 오류를 그대로 보인다
            self.assertEqual((ui / "dist" / "index.html").read_text(encoding="utf-8"), "build 1")
            self.assertFalse((ui / ui_build.LOCK).exists())                          # 실패해도 잠금을 남기지 않는다

    def test_missing_tools_are_reported(self):
        with tempfile.TemporaryDirectory() as d:
            ui = make_ui(Path(d))
            (ui / "node_modules" / "vite" / "bin" / "vite.js").unlink()
            with self.assertRaisesRegex(UiBuildError, "npm ci"):
                ensure_built(ui, FakeBuild())
            with mock.patch("ui_build.shutil.which", lambda name: None), self.assertRaisesRegex(UiBuildError, "Node.js"):
                ensure_built(ui, FakeBuild())

    def test_release_copy_without_sources_is_not_built(self):
        with tempfile.TemporaryDirectory() as d:
            ui = Path(d) / "ui"
            with self.assertRaisesRegex(UiBuildError, "화면 파일이 없습니다"):
                ensure_built(ui, FakeBuild())
            (ui / "dist" / "ui").mkdir(parents=True)
            (ui / "dist" / "index.html").write_text("released", encoding="utf-8")
            run = FakeBuild()
            self.assertEqual(ensure_built(ui, run), ui / "dist")
            self.assertEqual(run.calls, 0)                                           # 배포본은 빌드 결과만 쓴다

    def test_concurrent_requests_build_once(self):
        with tempfile.TemporaryDirectory() as d:
            ui, run = make_ui(Path(d)), FakeBuild(delay=0.3)
            errors = []

            def go():
                try:
                    ensure_built(ui, run)
                except Exception as e:  # noqa: BLE001 (스레드의 예외를 모아 본다)
                    errors.append(e)
            threads = [threading.Thread(target=go) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.assertEqual(run.calls, 1)                                           # 기다린 쪽은 먼저 한 빌드를 쓴다

    def test_stale_lock_is_removed(self):
        with tempfile.TemporaryDirectory() as d:
            ui = make_ui(Path(d))
            lock = ui / ui_build.LOCK
            lock.write_text("", encoding="utf-8")
            old = time.time() - ui_build.LOCK_WAIT - 10
            os.utime(lock, (old, old))                                               # 끝나지 못한 빌드가 남긴 잠금
            ensure_built(ui, FakeBuild())
            self.assertFalse(lock.exists())

    def test_asset_stays_inside_build_folder(self):
        with tempfile.TemporaryDirectory() as d:
            ui = make_ui(Path(d))
            ensure_built(ui, FakeBuild())
            f, ctype = asset("app.js", ui)
            self.assertEqual(f.name, "app.js")
            self.assertEqual(ctype, "text/javascript; charset=utf-8")                # 모듈 스크립트는 이 형식이어야 실행된다
            self.assertIsNone(asset("../index.html", ui))
            self.assertIsNone(asset("../../src/App.vue", ui))
            self.assertIsNone(asset("none.js", ui))


@unittest.skipUnless(ui_build.shutil.which("node") and (ui_build.UI_DIR / "node_modules" / "vite").is_dir(),
                     "Node.js 와 poc/ui 의 npm ci 가 있어야 합니다")
class TestRealBuild(unittest.TestCase):
    """실제 빌드: 기존 스크립트 묶음이 원본(src/legacy)과 같게 나와야 한다(docs/vue_ui.md 3장).
    빌드 도구가 쓰지 않는 코드를 지우거나 문법을 바꾸면 동작과 오류 위치가 원래 화면과 달라진다."""

    def test_legacy_bundle_equals_sources(self):
        dist = ensure_built()
        bundle = next((dist / "ui").glob("_virtual_bpa-legacy-*.js")).read_text(encoding="utf-8")
        body, bridge = bundle.split("// ---- 최상위 이름을 window", 1)
        lines = lambda s: [ln.rstrip() for ln in s.replace("\r\n", "\n").split("\n")
                           if ln.strip() and not ln.startswith("// ==== src/legacy/")]
        src = "".join(p.read_text(encoding="utf-8") for p in sorted((ui_build.UI_DIR / "src" / "legacy").glob("*.js")))
        self.assertEqual(lines(body), lines(src))
        self.assertIn('["S", () => S, (v) => { S = v; }]', bridge)                 # 점검이 쓰는 이름은 window 에서 읽고 쓴다
        self.assertIn('["API_VERSION", () => API_VERSION]', bridge)                  # const 는 읽기만


if __name__ == "__main__":
    unittest.main()
