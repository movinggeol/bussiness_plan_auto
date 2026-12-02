"""고친 PPT 다시 올리기와 그림 버전 테스트(ppt_import.py, diagram_versions.py, 2026-11-26 docs/ppt_roundtrip.md).
PowerPoint 에서 고친 것은 내보낸 PPT 의 XML 을 고쳐 흉내 낸다. 실제 Claude 는 부르지 않는다(CLAUDE.md 자료 취급).

실행: python -m unittest test_ppt_import   (poc 폴더에서)
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from lxml import etree

from test_review import FakePopen, cli_output

PULIP = Path(__file__).resolve().parent.parent / "samples" / "pulip"
FILES = ["project.json", "overrides.json", "layout.json", "collection.json", "drawings.json", "hw_layout.json",
         "collect_layout.json", "drawing.png"]
HAVE = all((PULIP / f).exists() for f in ("project.json", "layout.json", "collection.json", "drawing.png"))


def copy_pulip(dst: Path) -> None:
    for f in FILES:
        if (PULIP / f).exists():
            shutil.copy2(PULIP / f, dst / f)
    if (PULIP / "images").exists():
        shutil.copytree(PULIP / "images", dst / "images")


class Pptx:
    """내보낸 PPT 를 고치는 도우미(PowerPoint 에서 옮기고, 지우고, 그리는 것을 흉내 낸다)."""

    def __init__(self, path: Path):
        from ppt_import import NS
        self.ns = NS
        with zipfile.ZipFile(path) as z:
            self.files = {n: z.read(n) for n in z.namelist()}
        self.roots = {n: etree.fromstring(b) for n, b in self.files.items() if n.startswith("ppt/slides/slide") and n.endswith(".xml")}

    def find(self, suffix: str):
        for root in self.roots.values():
            for nv in root.iter("{%s}cNvPr" % self.ns["p"]):
                if (nv.get("descr") or "").endswith(suffix):
                    return nv.getparent().getparent()
        raise AssertionError("도형을 찾지 못했습니다: " + suffix)

    def move(self, suffix: str, dx: int, dy: int) -> None:
        el = self.find(suffix)
        x = el.find("p:grpSpPr/a:xfrm", self.ns) if etree.QName(el).localname == "grpSp" else el.find("p:spPr/a:xfrm", self.ns)
        off = x.find("a:off", self.ns)
        off.set("x", str(int(off.get("x")) + dx))
        off.set("y", str(int(off.get("y")) + dy))

    def delete(self, suffix: str) -> None:
        el = self.find(suffix)
        el.getparent().remove(el)

    def set_text(self, suffix: str, text: str) -> None:
        el = self.find(suffix)
        ts = list(el.iter("{%s}t" % self.ns["a"]))
        ts[0].text = text
        for t in ts[1:]:
            t.text = ""

    def add_text_box(self, slide: int, text: str, x: int, y: int) -> None:
        """사람이 새로 그린 글자 상자(표시 없음)."""
        root = self.roots[f"ppt/slides/slide{slide}.xml"]
        a, p = self.ns["a"], self.ns["p"]
        sp = etree.fromstring(
            f'<p:sp xmlns:p="{p}" xmlns:a="{a}"><p:nvSpPr><p:cNvPr id="9999" name="TextBox 1"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="900000" cy="300000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>')
        root.find("p:cSld/p:spTree", self.ns).append(sp)

    def copy_shape(self, suffix: str) -> None:
        """복사해 붙이기(표시도 함께 복사된다)."""
        import copy
        el = self.find(suffix)
        el.getparent().append(copy.deepcopy(el))

    def save(self, path: Path) -> Path:
        for n, root in self.roots.items():
            self.files[n] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        with zipfile.ZipFile(path, "w") as z:
            for n, b in self.files.items():
                z.writestr(n, b)
        return path


@unittest.skipUnless(HAVE, "samples/pulip 고정본이 없으면 건너뛴다")
class TestRoundTrip(unittest.TestCase):
    def setUp(self):
        from diagram_ppt import export_pptx
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        copy_pulip(self.dir)
        self.out = export_pptx(self.dir, self.dir / "out" / "d.pptx")
        self.pptx = self.dir / "out" / "d.pptx"

    def tearDown(self):
        self._tmp.cleanup()

    def slide_of(self, key):
        from ppt_import import compare
        return next(f["slide"] for f in compare(self.dir, self.pptx)["figures"] if f["key"] == key)

    def test_export_tags_and_record(self):
        from diagram_ppt import load_export_record
        self.assertIn("데이터 집계 포인트: 도면 1", self.out["slides"])           # 집계 포인트 슬라이드(새로 내보낸다)
        rec = load_export_record(self.dir, self.out["export_id"])
        self.assertEqual(set(rec["slides"]), {"layout:d1", "collect:d1", "hw"})
        self.assertIn("it0:card", rec["slides"]["layout:d1"]["tags"])
        self.assertIn("box:upper", rec["slides"]["collect:d1"]["tags"])
        # 틀 표시: 수집 그룹별 열이면 frame:, 공정별 공간이면 pframe:(samples/pulip 의 열 기준은 사용자가 바꿀 수 있다, 2026-11-27 공정별)
        # 그룹들을 한 틀로 묶었으면 묶음 틀(lframe:)만 그린다(안쪽 그룹 틀은 그리지 않는다, 2026-12-01 사용자 자료가 한 틀로 묶임)
        self.assertTrue(any(t.startswith(("box:frame:", "box:pframe:", "box:lframe:")) for t in rec["slides"]["hw"]["tags"]))

    def test_unchanged_ppt_has_no_changes(self):
        from ppt_import import compare
        r = compare(self.dir, self.pptx)
        self.assertEqual([(f["key"], f["changes"], f["new_shapes"]) for f in r["figures"]],
                         [("layout:d1", [], []), ("collect:d1", [], []), ("hw", [], [])])

    def test_move_card_and_point_then_reexport_matches(self):
        """카드 묶음과 위치점을 옮기면 카드 가운데·설치 위치가 바뀌고, 반영 뒤 다시 내보내면 옮긴 자리에 그려진다."""
        from diagram_ppt import export_pptx, load_export_record
        from ppt_import import apply, compare
        from layout import load_layout
        p = Pptx(self.pptx)
        p.move(":it0:card", 254000, 127000)
        p.move(":it1:pt", -127000, 0)
        edited = p.save(self.dir / "e.pptx")
        moved = Pptx(edited).find(":it0:card")
        r = compare(self.dir, edited)
        lay_fig = next(f for f in r["figures"] if f["key"] == "layout:d1")
        self.assertEqual(sorted(c["op"]["t"] for c in lay_fig["changes"]), ["card", "point"])
        made = apply(self.dir, r, [c["id"] for c in lay_fig["changes"]], "e.pptx")
        self.assertEqual([(m["key"], m["source"]) for m in made], [("layout:d1", "PPT 반영")])
        lay = load_layout(self.dir)
        op = next(c["op"] for c in lay_fig["changes"] if c["op"]["t"] == "card")
        self.assertEqual((lay["items"][0]["cx"], lay["items"][0]["cy"]), (op["cx"], op["cy"]))
        again = export_pptx(self.dir, self.dir / "out" / "d2.pptx")
        rec = load_export_record(self.dir, again["export_id"])["slides"]["layout:d1"]
        x = moved.find("p:grpSpPr/a:xfrm/a:off", Pptx(edited).ns)
        box = rec["tags"]["it0:card"]["box"]
        self.assertLess(abs(box[0] - int(x.get("x"))), rec["k"] * 1.5)                # 옮긴 자리(1~2 단위 반올림)

    def test_delete_point_title_text_and_new_shape(self):
        from ppt_import import apply, compare
        from layout import load_layout
        n0 = len(load_layout(self.dir)["items"])
        p = Pptx(self.pptx)
        p.delete(":it2:pt")
        p.set_text(":el0", "1층 설치 위치도")
        p.add_text_box(1, "세척실 이전 예정", 2000000, 1000000)
        p.copy_shape(":it3:card")                                    # 복사해 붙인 도형은 새 도형으로 본다
        r = compare(self.dir, p.save(self.dir / "e.pptx"))
        fig = next(f for f in r["figures"] if f["key"] == "layout:d1")
        kinds = {c["op"]["t"] for c in fig["changes"]}
        self.assertTrue({"del_item", "el_text"} <= kinds, kinds)
        self.assertEqual(sorted(s["type"] for s in fig["new_shapes"]), ["도형", "묶음"])
        self.assertIn("세척실 이전 예정", [s["text"] for s in fig["new_shapes"]])
        apply(self.dir, r, [c["id"] for c in fig["changes"]], "e.pptx")
        lay = load_layout(self.dir)
        self.assertEqual(len(lay["items"]), n0 - 1)
        self.assertEqual(lay["elements"][0]["text"], "1층 설치 위치도")

    def test_hw_frame_move_keeps_inner_boxes(self):
        """HW 구성도에서 그룹 영역(틀)만 옮기면 틀 옮김이 바뀌고, 안 상자는 PPT 에서 그대로이므로 제자리에 남는다."""
        from collection import load_collection
        from equipment import Project
        from hw_diagram import layout_hw, load_offsets
        from ppt_import import apply, compare
        prj = Project.load(self.dir / "project.json")
        before = {b["id"]: (b["x"], b["y"]) for b in layout_hw(prj, load_collection(self.dir), 1.0, load_offsets(self.dir))["boxes"]}
        frame = next(b for b in layout_hw(prj, load_collection(self.dir), 1.0, load_offsets(self.dir))["boxes"] if b["kind"] == "frame")
        # 틀 안의 그려지는 상자(묶음 틀이면 안쪽 그룹 틀 속 상자까지). 안쪽 그룹 틀은 PPT 에 없어 틀과 함께 옮겨진다(2026-12-01)
        boxes = {b["id"]: b for b in layout_hw(prj, load_collection(self.dir), 1.0, load_offsets(self.dir))["boxes"]}

        def under(b):
            while b.get("frame") in boxes:
                if b["frame"] == frame["id"]:
                    return True
                b = boxes[b["frame"]]
            return False
        inner = [i for i, b in boxes.items() if under(b) and not b.get("inner")]
        self.assertTrue(inner)
        p = Pptx(self.pptx)
        p.move(":box:" + frame["id"], 0, 254000)
        r = compare(self.dir, p.save(self.dir / "e.pptx"))
        fig = next(f for f in r["figures"] if f["key"] == "hw")
        apply(self.dir, r, [c["id"] for c in fig["changes"]], "e.pptx")
        after = {b["id"]: (b["x"], b["y"]) for b in layout_hw(prj, load_collection(self.dir), 1.0, load_offsets(self.dir))["boxes"]}
        self.assertGreater(after[frame["id"]][1] - before[frame["id"]][1], 10)
        for bid in inner:
            self.assertLess(abs(after[bid][1] - before[bid][1]), 2, bid)

    def test_collect_upper_move(self):
        from collect_diagram import load_offsets
        from ppt_import import apply, compare
        p = Pptx(self.pptx)
        p.move(":box:upper", -381000, 0)
        r = compare(self.dir, p.save(self.dir / "e.pptx"))
        fig = next(f for f in r["figures"] if f["key"] == "collect:d1")
        self.assertEqual([c["op"]["id"] for c in fig["changes"]], ["upper"])
        apply(self.dir, r, [c["id"] for c in fig["changes"]], "e.pptx")
        self.assertLess(load_offsets(self.dir, "d1")["upper"]["dx"], -50)

    def test_ppt_without_marks_or_record_is_refused(self):
        from pptx_writer import Deck
        from ppt_import import ImportError_, compare
        d = Deck()
        d.slide(100, 100).rect(1, 1, 10, 10, fill="#336699")
        d.save(self.dir / "plain.pptx")
        with self.assertRaises(ImportError_):
            compare(self.dir, self.dir / "plain.pptx")
        shutil.rmtree(self.dir / "ppt_exports")
        with self.assertRaises(ImportError_) as cm:
            compare(self.dir, self.pptx)
        self.assertIn("내보낸 기록", str(cm.exception))

    def test_collect_slide_draws_items_as_shapes(self):
        """2.7.1 데이터 집계 포인트 슬라이드는 설치 위치도를 통 그림 한 장으로 넣지 않고 도면 그림 위에 꾸밈 요소·설비 표시를 도형마다
        그린다(2026-12-01 사용자 요청). 그 도형에는 다시 읽을 표시가 없고(_), 그대로 올리면 새 도형으로 보지 않는다."""
        import re as _re
        from diagram_ppt import export_pptx
        from ppt_import import compare, read_pptx
        r = export_pptx(self.dir, self.dir / "out" / "c.pptx", keys=["collect:d1"])
        self.assertEqual(len(r["slides"]), 1)
        self.assertTrue(r["slides"][0].endswith("데이터 집계 포인트: 도면 1"), r["slides"])
        shapes = read_pptx(self.dir / "out" / "c.pptx")[0]["shapes"]
        names = [_re.sub(r"\s+\d+$", "", sh["name"]) for sh in shapes]
        self.assertEqual(names.count("도면"), 1)                                    # 바탕은 도면 그림 한 장뿐
        self.assertTrue(any(n.startswith("카드 ") for n in names))                  # 카드 묶음
        self.assertTrue(any(n.startswith("지시선 ") or n.startswith("위치점 ") or ("(" in n and ")" in n) for n in names))
        self.assertTrue(any(n == "설치 장비 목록" or n == "색 설명 상자" for n in names))
        drawing = next(sh for sh in shapes if _re.sub(r"\s+\d+$", "", sh["name"]) == "도면")
        cards = [sh for sh in shapes if sh["name"].startswith("카드 ")]
        self.assertTrue(all(c["box"][0] < c["box"][2] and c["box"][1] < c["box"][3] for c in cards))
        self.assertLess(drawing["box"][2] - drawing["box"][0], 12192000)            # 도면이 슬라이드 안에 맞게 줄었다
        got = compare(self.dir, self.dir / "out" / "c.pptx")
        self.assertEqual([(f["key"], f["changes"], f["new_shapes"]) for f in got["figures"]], [("collect:d1", [], [])])

    def test_per_figure_export_and_upload(self):
        """PPT 다운로드·업로드는 그림마다 따로 한다(2026-11-27 사용자 요청). 내보내기는 그 그림 한 장(설치 위치도는 범례 한 장을 붙인다),
        올리기는 지금 그림만 반영 대상이고 함께 들어 있는 다른 그림은 알린다. 지금 그림이 없는 PPT 는 받지 않는다."""
        from diagram_ppt import export_pptx, load_export_record
        from layout_server import App
        hw = export_pptx(self.dir, self.dir / "out" / "hw.pptx", keys=["hw"])
        self.assertEqual(hw["slides"], ["HW 구성도"])
        self.assertEqual(set(load_export_record(self.dir, hw["export_id"])["slides"]), {"hw"})
        lay = export_pptx(self.dir, self.dir / "out" / "lay.pptx", keys=["layout:d1"])
        self.assertEqual(lay["slides"], ["설치 위치도: 도면 1", "범례"])
        app = App(self.dir)
        r = app.export_ppt("collect:d1")
        self.assertEqual((r["ok"], r["slides"]), (True, ["데이터 집계 포인트: 도면 1"]))
        self.assertTrue(r["file"].endswith(".pptx") and "도면_1" in r["file"])
        whole = self.pptx.read_bytes()                                                # 이전의 전체 PPT 를 올려도 지금 그림만
        got = app.pptx_read("전체.pptx", whole, "hw")
        self.assertEqual(([f["key"] for f in got["figures"]], got["skipped"]),
                         (["hw"], ["설치 위치도: 도면 1", "데이터 집계 포인트: 도면 1"]))
        only_hw = app.pptx_read("hw.pptx", (self.dir / "out" / "hw.pptx").read_bytes(), "layout:d1")
        self.assertFalse(only_hw["ok"])
        self.assertIn("HW 구성도", only_hw["errors"][0])

    def test_server_read_apply_and_versions(self):
        from layout_server import App
        app = App(self.dir)
        p = Pptx(self.pptx)
        p.move(":it0:card", 254000, 0)
        r = app.pptx_read("고친 도면.pptx", p.save(self.dir / "e.pptx").read_bytes())
        self.assertTrue(r["ok"], r)
        ids = [c["id"] for f in r["figures"] for c in f["changes"]]
        self.assertFalse(app.pptx_read("a.txt", b"x")["ok"])
        done = app.pptx_apply(r["import_id"], ids, [])
        self.assertTrue(done["ok"])
        v = app.versions("layout:d1")
        self.assertEqual([x["source"] for x in v["versions"]], ["PPT 반영", "PPT 반영 전"])
        self.assertEqual(v["versions"][0]["note"], "고친 도면.pptx")
        self.assertEqual(v["current"], 2)                                             # 지금 상태와 같은 버전
        back = app.version_action("restore", {"key": "layout:d1", "v": 1})
        self.assertEqual((back["version"]["v"], back["current"], len(back["versions"])), (1, 1, 2))   # 되돌려도 버전은 그대로


class TestVersions(unittest.TestCase):
    def setUp(self):
        from equipment import Equipment, Project
        from PIL import Image
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        Image.new("RGB", (200, 100), "white").save(self.dir / "drawing.png")
        Project("시험", "사업", ["입고"], [Equipment("a", "설비", unit_price=1000, qty_new={"입고": 1})]).save(self.dir / "project.json")
        self.write(10)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, x):
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": [
            {"eq": "a", "kind": "new", "x": x, "y": 20}]}), encoding="utf-8")

    def x(self):
        return json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"][0]["x"]

    def test_save_skips_same_and_restore_makes_no_version(self):
        """버전은 저장할 때만 만든다. 되돌리기는 버전을 만들지 않고, 이미 있는 버전과 같은 상태는 다시 저장하지 않는다
        (2026-11-26 사용자 요청: 되돌리기만 눌러도 바뀐 것 없이 버전이 늘었다)."""
        from diagram_versions import list_versions, restore_version, same_version, save_version
        v1 = save_version(self.dir, "layout:d1", "수동", "처음")
        self.assertTrue(v1["created"])
        self.assertFalse(save_version(self.dir, "layout:d1")["created"])            # 바뀐 것이 없으면 새로 만들지 않는다
        self.write(55)
        self.assertIsNone(same_version(self.dir, "layout:d1"))                       # 저장하지 않은 변경
        self.assertTrue(save_version(self.dir, "layout:d1", "수동", "둘째")["created"])
        for _ in range(3):                                                           # 여러 번 되돌려도 버전은 그대로 둘
            back = restore_version(self.dir, "layout:d1", 1)
            self.assertEqual((self.x(), back["v"]), (10, 1))
            restore_version(self.dir, "layout:d1", 2)
            self.assertEqual(self.x(), 55)
        restore_version(self.dir, "layout:d1", 1)
        self.assertEqual([(v["v"], v["source"]) for v in list_versions(self.dir, "layout:d1")], [(2, "수동"), (1, "수동")])
        self.assertEqual(same_version(self.dir, "layout:d1")["v"], 1)
        again = save_version(self.dir, "layout:d1")                                  # 되돌린 v1 과 같으면 새로 만들지 않는다
        self.assertEqual((again["created"], again["v"]), (False, 1))

    def test_hw_version_holds_collection_and_offsets(self):
        from diagram_versions import current_state, restore_version, save_version
        (self.dir / "collection.json").write_text(json.dumps({"groups": [], "upper": ["MES"]}), encoding="utf-8")
        save_version(self.dir, "hw")
        (self.dir / "collection.json").write_text(json.dumps({"groups": [], "upper": ["MES", "ERP"]}), encoding="utf-8")
        (self.dir / "hw_layout.json").write_text(json.dumps({"boxes": {"legend": {"dx": 5, "dy": 0}}}), encoding="utf-8")
        restore_version(self.dir, "hw", 1)
        st = current_state(self.dir, "hw")
        self.assertEqual((st["collection.json"]["upper"], st["hw_layout.json"]), (["MES"], None))

    def test_collect_version_is_per_drawing(self):
        from collect_diagram import load_offsets, save_offsets
        from diagram_versions import restore_version, save_version
        save_offsets(self.dir, "d1", {"upper": {"dx": 10, "dy": 0}})
        save_version(self.dir, "collect:d1")
        save_offsets(self.dir, "d1", {"upper": {"dx": 99, "dy": 0}})
        restore_version(self.dir, "collect:d1", 1)
        self.assertEqual(load_offsets(self.dir, "d1"), {"upper": {"dx": 10, "dy": 0}})

    def test_bad_key_and_source(self):
        from diagram_versions import VersionError, list_versions, save_version
        with self.assertRaises(VersionError):
            list_versions(self.dir, "layout:없음")
        with self.assertRaises(VersionError):
            save_version(self.dir, "hw", "아무거나")


class TestClaude(unittest.TestCase):
    FIG = {"key": "layout:d1", "label": "설치 위치도: 도면 1", "slide": 1,
           "new_shapes": [{"type": "도형", "name": "TextBox", "text": "세척실 이전 예정", "box": [100, 50, 300, 82]},
                          {"type": "선", "name": "Arrow", "text": "", "box": [10, 10, 90, 12]}]}

    def test_clean_proposals(self):
        from ppt_import import clean_proposals
        got = clean_proposals(self.FIG, [{"shape": 0, "action": "add_text", "text": "세척실 이전 예정", "reason": "안내 글자"},
                                         {"shape": 1, "action": "add_text", "text": "", "reason": "화살표"},
                                         {"shape": 7, "action": "none", "reason": "없는 도형"}])
        self.assertEqual([g["action"] for g in got], ["add_text", "none"])
        self.assertEqual(got[0]["op"], {"t": "add_text", "x": 100, "y": 50, "size": 20, "text": "세척실 이전 예정"})
        hw = clean_proposals({**self.FIG, "key": "hw"}, [{"shape": 0, "action": "add_text", "text": "x", "reason": ""}])
        self.assertEqual((hw[0]["action"], "op" in hw[0]), ("none", False))           # HW 구성도에는 글자 요소가 없다

    def test_claude_call_sends_only_shapes_and_image(self):
        from ppt_import import CLAUDE_SCHEMA, claude_proposals
        run = FakePopen([cli_output({"proposals": [{"shape": 0, "action": "add_text", "text": "세척실 이전 예정", "reason": "안내"}]})])
        with mock.patch.dict(os.environ, {"CLAUDE_CLI": sys.executable, "ANTHROPIC_API_KEY": "sk-ant-시험값"}), \
                mock.patch("ppt_import.slide_png", return_value=False):
            got = claude_proposals("없는.pptx", self.FIG, popen=run)
        self.assertEqual(got[0]["op"]["text"], "세척실 이전 예정")
        self.assertEqual(json.loads(run.cmd[run.cmd.index("--json-schema") + 1]), CLAUDE_SCHEMA)
        self.assertNotIn("ANTHROPIC_API_KEY", run.kw["env"])
        self.assertIn("세척실 이전 예정", run.input)
        self.assertEqual(run.files, [])                                            # 슬라이드 그림을 못 만들면 도형 목록만 보낸다


if __name__ == "__main__":
    unittest.main()
