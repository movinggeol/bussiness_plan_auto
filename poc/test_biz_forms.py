"""NAS 사업명과 사업계획서 양식 찾기(biz_forms.py) 테스트. 실제 NAS 대신 같은 구조의 임시 폴더를 쓴다.

실행: python -m unittest test_biz_forms   (poc 폴더에서)
"""
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

import biz_forms


def make_nas(root: Path) -> None:
    """NAS 사업 폴더와 같은 구조(2026-11-26 확인한 모양)."""
    y26 = root / "2026_스마트사업"
    f = y26 / "30. 제조AI특화 스마트공장 구축지원사업" / "0. 공고 및 서식" / "서식" / "제출서류 양식"
    f.mkdir(parents=True)
    (f / "4. [사업계획서] 제조AI특화 스마트공장 사업계획서_양식_260326_01.hwp").write_bytes(b"hwp")
    (f / "4. [사업계획서] 제조AI특화 스마트공장 사업계획서_양식_260326_01.pdf").write_bytes(b"pdf")       # PDF 는 뺀다
    (f / "~$[사업계획서] 임시.hwp").write_bytes(b"x")                                                    # 열린 파일의 임시본은 뺀다
    (f / "1. [사업신청서] 사업신청서 양식.hwp").write_bytes(b"x")                                         # 사업계획서가 아니다
    g = y26 / "1. 정부형 스마트공장 구축사업" / "0. 공고 및 신청, 양식" / "2.(기타서류)"
    g.mkdir(parents=True)
    (g / "1. 2026년 정부일반형 사업계획서 양식_.hwp").write_bytes(b"hwp")
    (g / "1. 2026년 정부일반형 사업계획서 양식_.hwpx").write_bytes(b"hwpx")
    c = y26 / "1. 정부형 스마트공장 구축사업" / "1. (주) 풀잎라인"                                         # 고객사 폴더는 보지 않는다
    c.mkdir(parents=True)
    (c / "풀잎라인 사업계획서 양식 작성본.hwp").write_bytes(b"x")
    (y26 / "15. 2026년 충북 소기업형 지원사업").mkdir()                                                  # 양식이 없는 사업도 이름은 보인다
    y27 = root / "2027_스마트사업" / "0. 2027년 스마트공장 구축지원사업 모집공고" / "사업계획서 양식"
    y27.mkdir(parents=True)
    (y27 / "2027년 자율형공장 사업계획서 양식.hwp").write_bytes(b"hwp")
    (y27 / "2027년 자율형공장 사업계획서 양식.hwpx").write_bytes(b"hwpx")
    (y27 / "2027년도 업종특화(농산업분야) 스마트공장 구축지원사업 사업계획서(양식).hwpx").write_bytes(b"hwpx")
    (root / "2024_스마트사업" / "1. 지난 사업" / "0. 공고").mkdir(parents=True)                       # 지난 연도는 기본으로 보지 않는다


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        make_nas(self.root)
        self._env = {k: os.environ.get(k) for k in ("BPA_BIZ_DIR", "BPA_BIZ_YEARS")}
        os.environ["BPA_BIZ_DIR"] = str(self.root)
        os.environ["BPA_BIZ_YEARS"] = "2026,2027"
        biz_forms._cache.clear()

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        biz_forms._cache.clear()
        self._tmp.cleanup()


class TestScan(Base):
    def test_businesses_and_forms(self):
        r = biz_forms.scan()
        self.assertTrue(r["ok"])
        by = {b["name"]: b for b in r["businesses"]}
        self.assertEqual([b["year"] for b in r["businesses"]][:2], ["2027", "2027"])          # 최근 연도부터
        self.assertEqual([f["name"] for f in by["2026 제조AI특화 스마트공장 구축지원사업"]["forms"]],
                         ["4. [사업계획서] 제조AI특화 스마트공장 사업계획서_양식_260326_01.hwp"])
        gov = by["2026 정부형 스마트공장 구축사업"]["forms"]
        self.assertEqual((len(gov), gov[0]["ext"], [a["ext"] for a in gov[0]["alt"]]), (1, "hwpx", ["hwp"]))   # hwpx 먼저, hwp 는 alt
        self.assertEqual(by["2026 충북 소기업형 지원사업"]["forms"], [])                    # 폴더 이름의 "2026년"은 한 번만
        self.assertIn("2027 자율형공장", by)                                                     # 연도 공고 폴더: 파일마다 사업 하나
        self.assertEqual(len(by["2027 자율형공장"]["forms"]), 1)
        self.assertIn("2027 업종특화(농산업분야) 스마트공장 구축지원사업", by)
        self.assertFalse(any(b["year"] == "2024" for b in r["businesses"]))
        self.assertFalse(any("풀잎라인" in f["name"] for b in r["businesses"] for f in b["forms"]))

    def test_name_from_file(self):
        self.assertEqual(biz_forms.name_from_file("2027년 업종특화(K-뷰티분야) 제조AI특화 스마트공장 사업계획서(양식)", "2027"),
                         "2027 업종특화(K-뷰티분야) 제조AI특화 스마트공장")
        self.assertEqual(biz_forms.name_from_file("2027년 정부일반형(지역전략) 사업계획서 양식_261124_01", "2027"), "2027 정부일반형(지역전략)")

    def test_unreachable_root(self):
        r = biz_forms.scan(self.root / "없음")
        self.assertFalse(r["ok"])
        self.assertTrue(r["errors"])

    def test_form_file_only_listed(self):
        b = next(b for b in biz_forms.businesses()["businesses"] if b["name"] == "2026 정부형 스마트공장 구축사업")
        self.assertEqual(biz_forms.form_file(b["forms"][0]["alt"][0]["id"]).read_bytes(), b"hwp")
        self.assertIsNone(biz_forms.form_file("../../etc"))


class TestServer(Base):
    def test_routes_without_company(self):
        from layout_server import serve
        ws = self.root / "ws"
        ws.mkdir()
        srv = serve(str(ws), 0)                                     # 고객사가 없어도 쓴다(등록 창)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            r = json.loads(urllib.request.urlopen(base + "/api/bizforms").read().decode("utf-8"))
            b = next(b for b in r["businesses"] if b["name"] == "2027 자율형공장")
            with urllib.request.urlopen(base + "/bizforms/" + b["forms"][0]["id"]) as resp:
                self.assertEqual(resp.read(), b"hwpx")
                self.assertIn("attachment", resp.headers["Content-Disposition"])
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(base + "/bizforms/0000")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_slow_nas_does_not_stop_other_requests(self):
        """NAS 목록을 읽는 동안에도 다른 요청에 답한다(2026-12-04 기능 점검: '고객사 등록' 창을 열자 /api/alive 가 109초 무응답).
        목록 읽기가 서버 잠금(studio.lock) 안에 있으면 /api/alive 가 시간 안에 오지 않아 실패한다."""
        from unittest import mock
        from layout_server import serve
        ws = self.root / "ws"
        ws.mkdir()
        srv = serve(str(ws), 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        gate, started = threading.Event(), threading.Event()
        real = biz_forms.scan

        def slow_scan(*a, **k):
            started.set()
            gate.wait(10)
            return real(*a, **k)
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with mock.patch.object(biz_forms, "scan", slow_scan):
                got = {}
                th = threading.Thread(target=lambda: got.update(r=json.loads(urllib.request.urlopen(base + "/api/bizforms").read())))
                th.start()
                self.assertTrue(started.wait(5))
                r = json.loads(urllib.request.urlopen(base + "/api/alive", timeout=3).read().decode("utf-8"))
                self.assertTrue(r["ok"])
                gate.set()
                th.join(10)
            self.assertTrue(got["r"]["ok"])
        finally:
            gate.set()
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
