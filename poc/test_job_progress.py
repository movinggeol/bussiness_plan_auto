"""오래 걸리는 작업의 진행률 어림(job_progress.py, 2026-11-26 사용자 요청)."""
import tempfile
import time
import unittest
from pathlib import Path

from job_progress import CAP, DEFAULT_SECONDS, KEEP, estimate, expected_seconds, record


class TestJobProgress(unittest.TestCase):
    def test_expected_seconds_default_then_recent_average(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(expected_seconds(d, "sync"), DEFAULT_SECONDS["sync"])      # 기록이 없으면 기본값
            for s in (100, 200, 300, 400):
                record(d, "sync", s)
            self.assertEqual(expected_seconds(d, "sync"), sum((200, 300, 400)) / KEEP)  # 최근 KEEP 번의 평균
            self.assertEqual(expected_seconds(d, "rooms"), DEFAULT_SECONDS["rooms"])    # 작업마다 따로
            self.assertTrue((Path(d) / "out" / "job_times.json").exists())

    def test_broken_record_file_uses_default(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "out").mkdir()
            (Path(d) / "out" / "job_times.json").write_text("{깨짐", encoding="utf-8")
            self.assertEqual(expected_seconds(d, "analyze"), DEFAULT_SECONDS["analyze"])
            record(d, "analyze", 50)                                                   # 깨진 기록은 새로 쓴다
            self.assertEqual(expected_seconds(d, "analyze"), 50)

    def test_estimate_by_time_capped_before_done(self):
        self.assertEqual(estimate("sync", 0, 120), 0)
        self.assertEqual(estimate("sync", 60, 120), 50)
        self.assertEqual(estimate("sync", 500, 120), CAP)                              # 끝나기 전에는 CAP 까지
        pcts = [estimate("preview", t, 150) for t in range(0, 400, 10)]
        self.assertEqual(pcts, sorted(pcts))                                           # 시간이 가면 줄지 않는다

    def test_estimate_uses_read_parts_for_analyze_only(self):
        step = "Claude Code가 문서를 읽는 중 3/6(원본 19~27쪽)"
        self.assertEqual(estimate("analyze", 10, 240, step), 15 + 30)                  # 읽은 묶음만큼은 넘는다
        self.assertEqual(estimate("analyze", 230, 240, step), 95)                      # 시간이 더 크면 시간을 따른다
        self.assertEqual(estimate("sync", 10, 120, "3/6"), 8)                          # 다른 작업은 문구의 k/n 을 쓰지 않는다

    def test_server_job_view(self):
        from layout_server import App
        running = {"state": "running", "step": "문서를 읽는 중", "kind": "sync", "t0": time.monotonic() - 60, "expect": 120}
        v = App._job_view(running)
        self.assertEqual((v["state"], v["elapsed"], v["pct"]), ("running", 60, 50))
        self.assertNotIn("t0", v)
        self.assertNotIn("expect", v)
        self.assertEqual(App._job_view({"state": "done", "step": "끝났습니다", "kind": "sync"})["pct"], 100)
        self.assertNotIn("pct", App._job_view({"state": "idle", "step": ""}))


if __name__ == "__main__":
    unittest.main()
