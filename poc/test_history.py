"""삭제·변경 기록(history.py)과 큰 삭제 전 사본 시험.

회귀(2026-12-03 사용자 점검): 지운 기록에 누가·어느 창에서 지웠는지가 없었고, 도면 표시를 한꺼번에 지우면 되돌릴 사본이 없었다.
"""
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

import history
from equipment import Equipment, Project
from layout import save_layout
from master_edit import WHO_FILE, backup_master, delete_equipment, list_backups, restore_backup, set_locations


def _company(root: Path, name: str, n: int = 6) -> Path:
    pdir = root / name
    pdir.mkdir()
    Project("㈜시험", "사업", ["침지"], [Equipment("col", "데이터 수집장치", qty_new={"침지": n}),
                                       Equipment("pc", "작업용 PC", qty_new={"침지": 1})]).save(pdir / "project.json")
    (pdir / "overrides.json").write_text(json.dumps({"company": "㈜시험", "business": "사업", "processes": ["침지"], "quotes": [],
                                                     "equipment": {}}), encoding="utf-8")
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(buf, "PNG")
    (pdir / "drawing.png").write_bytes(buf.getvalue())
    save_layout(pdir, {"drawing": "drawing.png", "zones": [],
                       "items": [{"eq": "col", "kind": "new", "x": 10 + 5 * i, "y": 10} for i in range(n)]})
    return pdir


class TestHistory(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        history.set_window("")

    def tearDown(self):
        history.set_window("")
        self._tmp.cleanup()

    def test_layout_delete_is_recorded_with_window_and_big_delete_keeps_backup(self):
        from layout_server import serve
        pdir = _company(self.root, "가업체")
        srv = serve(str(self.root), 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        win = {"X-Company": urllib.parse.quote("가업체"), "X-Client": "w1ab"}

        def call(path, obj=None):
            data = json.dumps(obj).encode("utf-8") if obj is not None else None
            req = urllib.request.Request(base + path, data=data, method="POST" if obj is not None else "GET",
                                         headers={"Content-Type": "application/json", **win})
            with urllib.request.urlopen(req) as r:
                return json.loads(r.read().decode("utf-8"))
        try:
            items = call("/api/state")["layout"]["items"]
            self.assertEqual(len(items), 6)
            self.assertTrue(call("/api/layout", {"zones": [], "items": items[:5]})["ok"])         # 하나 지움: 기록만
            h = history.read(pdir)
            self.assertEqual((h[0]["action"], h[0]["count"], h[0]["window"]), ("배치 삭제", 1, "w1ab"))
            self.assertNotIn("backup", h[0])
            self.assertIn("데이터 수집장치", h[0]["detail"])
            self.assertTrue(call("/api/layout", {"zones": [], "items": []})["ok"])                # 모두 지움: 지우기 전 사본
            h = history.read(pdir)[0]
            self.assertEqual((h["count"], h["window"]), (5, "w1ab"))
            self.assertTrue(h["backup"].endswith("_배치 삭제"), h)
            who = json.loads((pdir / "backup" / h["backup"] / WHO_FILE).read_text(encoding="utf-8"))
            self.assertEqual(who["window"], "w1ab")
            m = call("/api/manage")                                                                # 관리 창: 기록과 누가
            self.assertEqual(m["history"][0]["backup"], h["backup"])
            self.assertIn("창 w1ab", m["history"][0]["who"])
            self.assertIn("창 w1ab", m["backups"][0]["who"])
            self.assertTrue(call("/api/manage/restore-backup", {"name": h["backup"]})["ok"])     # 그 직전으로 되돌리기
            self.assertEqual(len(call("/api/state")["layout"]["items"]), 5)
            self.assertEqual(history.read(pdir)[0]["action"], "사본 복원")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_equipment_and_location_deletes_are_recorded(self):
        pdir = _company(self.root, "가업체")
        history.set_window("abcd")
        self.assertEqual(delete_equipment(pdir, "col"), 6)
        h = history.read(pdir)[0]
        self.assertEqual((h["action"], h["count"], h["window"]), ("설비 삭제", 6, "abcd"))
        self.assertIn("데이터 수집장치", h["detail"])
        self.assertTrue((pdir / "backup" / h["backup"] / "project.json").is_file())
        set_locations(pdir, ["포장"], None)                                                       # 침지를 빼면 작업용 PC 1대가 미정으로
        h = history.read(pdir)[0]
        self.assertEqual((h["action"], h["count"]), ("설치 위치 삭제", 1))
        self.assertIn("침지", h["detail"])

    def test_backup_keeps_diagram_layouts_but_not_who_file(self):
        pdir = _company(self.root, "가업체")
        (pdir / "hw_canvas.json").write_text('{"group": {"on": true}}', encoding="utf-8")
        folder = backup_master(pdir, "시험")
        self.assertTrue((folder / "hw_canvas.json").is_file())
        (pdir / "hw_canvas.json").write_text('{"group": {"on": false}}', encoding="utf-8")
        restore_backup(pdir, folder.name)
        self.assertIn("true", (pdir / "hw_canvas.json").read_text(encoding="utf-8"))
        self.assertFalse((pdir / WHO_FILE).exists())
        self.assertEqual(list_backups(pdir)[0]["reason"], "사본 복원")


if __name__ == "__main__":
    unittest.main()
