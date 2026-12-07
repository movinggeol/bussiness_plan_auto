"""HW 구성도 메모(도면에서 추가하는 메모, docs/hw_notes.md) 시험: 자료 정리, 고치기(op), 열쇠, 그림의 글 일부 색, PPT 조각, 옛 메모 자동 변환.

실행: python -m unittest test_hw_notes   (poc 폴더에서)
"""
import json
import tempfile
import unittest
from pathlib import Path

from collection import CollectionError, apply_edit, inner_key_ok, normalize
from hw_diagram import layout_hw, link_key, load_offsets, note_runs, render, save_offsets
from test_hw_diagram import _collection, _project

BLUE = "#2e75b6"


def _with_notes(**kw) -> dict:
    col = _collection()
    return normalize({**col, "notes": [{"id": "n1", "pos": {"group": [200, 150]}, "lines": ["GPU 서버", "-RTX5090 32GB*2"], "style": "box",
                                         "spans": [{"l": 1, "s": 0, "e": 8, "c": BLUE}]}], **kw})


class TestNoteData(unittest.TestCase):
    def test_normalize_drops_bad_notes_spans_and_groups(self):
        col = normalize({**_collection(), "notes": [
            {"id": "n1", "pos": {"group": [1, 2], "x": [3, 4]}, "lines": ["가", "나다"], "spans": [
                {"l": 1, "s": 0, "e": 99, "c": "#2E75B6"},      # 줄 끝까지로 잘라 맞춘다
                {"l": 3, "s": 0, "e": 1, "c": "#000000"},       # 없는 줄
                {"l": 0, "s": 0, "e": 1},                       # 색도 굵게도 없음
                {"l": 0, "s": 1, "e": 1, "b": True}]},          # 빈 범위
            {"id": "n1", "pos": {"group": [0, 0]}, "lines": ["겹친 id"]},
            {"id": "x1", "pos": {"group": [0, 0]}, "lines": ["잘못된 id"]},
            {"id": "n2", "pos": {}, "lines": ["자리 없음"]},
            {"id": "n3", "pos": {"process": [5, 6]}, "lines": [], "style": "이상한 값"}],
            "obj_groups": [{"fig": "group", "keys": ["note:n1", "upper:MES", "upper:없음", "note:n1"]}, {"fig": "group", "keys": ["note:n1", "frame:g1"]},
                           {"fig": "process", "keys": ["frame:g1"]}]})
        self.assertEqual(col["notes"], [{"id": "n1", "pos": {"group": [1.0, 2.0]}, "lines": ["가", "나다"], "style": "memo",
                                         "spans": [{"l": 1, "s": 0, "e": 2, "c": "#2e75b6"}]}])
        self.assertEqual(col["obj_groups"], [{"fig": "group", "keys": ["note:n1", "upper:MES"]}])   # 한 요소는 한 그룹에만, 둘 미만이면 버린다

    def test_keys(self):
        col = _with_notes()
        for k, ok in (("note:n1", True), ("note:n2", False), ("upper:MES", True), ("upper:없음", False), ("frame:g1", True), ("frame:g9", False)):
            self.assertEqual(inner_key_ok(k, col), ok, k)
        geo = layout_hw(_project(), col, mode="group")
        keys = {link_key(b) for b in geo["boxes"]}
        self.assertTrue({"note:n1", "upper:MES", "upper:VPN 라우터", "frame:g1"} <= keys, keys)

    def test_ops(self):
        prj, col = _project(), _with_notes()
        col = apply_edit(col, prj, {"op": "add_note", "fig": "process", "x": 10.04, "y": 20, "lines": ["새 메모"]})
        self.assertEqual(col["notes"][1], {"id": "n2", "pos": {"process": [10.0, 20.0]}, "lines": ["새 메모"], "style": "memo"})
        col = normalize(apply_edit(col, prj, {"op": "set_note", "id": "n2", "lines": ["첫 줄", "둘째 줄"], "spans": [{"l": 1, "s": 0, "e": 2, "c": BLUE, "b": True}]}))
        self.assertEqual(col["notes"][1]["spans"], [{"l": 1, "s": 0, "e": 2, "c": BLUE, "b": True}])
        col = apply_edit(col, prj, {"op": "set_note_shape", "id": "n2", "round": "1", "border": "dashed"})
        self.assertIs(col["notes"][1]["round"], True)
        self.assertEqual(col["notes"][1]["border"], "dashed")
        col = apply_edit(col, prj, {"op": "set_note_shape", "id": "n2", "round": ""})
        self.assertNotIn("round", col["notes"][1])
        col = apply_edit(col, prj, {"op": "add_inner_link", "fig": "group", "from": "note:n1", "to": "upper:MES"})
        col = apply_edit(col, prj, {"op": "add_obj_group", "fig": "group", "keys": ["note:n1", "upper:MES", "없는 열쇠"]})
        self.assertEqual(col["obj_groups"], [{"fig": "group", "keys": ["note:n1", "upper:MES"]}])
        col = apply_edit(col, prj, {"op": "add_obj_group", "fig": "group", "keys": ["note:n1", "frame:g1"]})   # 다른 그룹에 든 것은 옮긴다
        self.assertEqual(col["obj_groups"], [{"fig": "group", "keys": ["note:n1", "frame:g1"]}])
        self.assertNotIn("obj_groups", apply_edit(col, prj, {"op": "remove_obj_group", "fig": "group", "key": "frame:g1"}))
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "add_obj_group", "fig": "group", "keys": ["note:n1"]})
        gone = normalize(apply_edit(col, prj, {"op": "remove_note", "id": "n1"}))   # 지운 메모의 지시선·그룹도 정리에서 빠진다
        self.assertNotIn("inner_links", gone)
        self.assertNotIn("obj_groups", gone)
        for bad in ({"op": "set_note", "id": "n9", "lines": ["x"]}, {"op": "set_note", "id": "n2", "lines": []},
                    {"op": "set_note_shape", "id": "n2", "round": "가"}, {"op": "add_note", "fig": "group", "x": "?", "y": 0}):
            with self.assertRaises(CollectionError):
                apply_edit(col, prj, bad)


    def test_collection_group_is_a_group_by_default(self):
        """수집 그룹은 기본으로 그룹이다(2026-12-04 사용자 지시). '그룹 해제'는 obj_ungrouped 에 남고, 다시 '그룹'이면 지운다.
        지운 수집 그룹의 기록은 정리에서 빠진다. 기본 그룹을 함께 고르는 것은 화면(hwObjGroups)이 상자 id 로 정한다."""
        prj, col = _project(), _with_notes()
        gid = col["groups"][0]["id"]
        col = apply_edit(col, prj, {"op": "remove_obj_group", "fig": "group", "gid": gid})
        self.assertEqual(normalize(col)["obj_ungrouped"], [{"fig": "group", "gid": gid}])
        col = apply_edit(col, prj, {"op": "remove_obj_group", "fig": "process", "gid": gid})    # 그림마다 따로
        self.assertEqual(len(col["obj_ungrouped"]), 2)
        col = apply_edit(col, prj, {"op": "add_obj_group", "fig": "group", "gid": gid})
        self.assertEqual(col["obj_ungrouped"], [{"fig": "process", "gid": gid}])
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "remove_obj_group", "fig": "group", "gid": "없는 그룹"})
        gone = normalize(dict(col, groups=[g for g in col["groups"] if g["id"] != gid]))
        self.assertNotIn("obj_ungrouped", gone)

    def test_line_break_inside_a_line_becomes_lines(self):
        """2026-12-03 사용자 점검: 메모 칸에서 Shift+Enter 로 줄을 바꾸면 한 줄 안에 줄바꿈이 저장되어 구성도 전체를 그리지 못했다."""
        prj, col = _project(), _with_notes()
        col = normalize(apply_edit(col, prj, {"op": "set_note", "id": "n1", "lines": ["AI 분석 데이터\n 최적 침지 조건", "수율"],
                                              "spans": [{"l": 0, "s": 3, "e": 18, "c": BLUE}]}))
        self.assertEqual(col["notes"][0]["lines"], ["AI 분석 데이터", "최적 침지 조건", "수율"])
        self.assertEqual(col["notes"][0]["spans"], [{"l": 0, "s": 3, "e": 9, "c": BLUE}, {"l": 1, "s": 0, "e": 7, "c": BLUE}])
        raw = normalize({**_collection(), "notes": [{"id": "n1", "pos": {"group": [0, 0]}, "lines": ["가\r\n나"]}]})   # 이미 저장된 것도 읽을 때 나눈다
        self.assertEqual(raw["notes"][0]["lines"], ["가", "나"])
        render(prj, col, mode="group")                 # 그림을 그린다(전에는 multiline text 오류)


class TestNoteSize(unittest.TestCase):
    def test_note_box_is_never_smaller_than_its_text(self):
        """2026-12-03 사용자 점검: 메모 글을 고치면 상자가 처음 크기('메모')에 머물러 글이 넘쳤다. 좌표 방식('수정2')의 저장한 크기와
        위치 조정 방식('수정')의 크기 조정 모두 글 크기보다 작게 두지 않는다. 더 크게 둔 것은 그대로다."""
        prj, col = _project(), _with_notes()
        auto = next(b for b in layout_hw(prj, col, mode="group")["boxes"] if b["id"] == "note:n1")
        small = {"boxes": {"note:n1": {"x": 10, "y": 10, "w": 100, "h": 80}}}
        b = next(b for b in layout_hw(prj, col, 1.0, None, False, "group", pins=small)["boxes"] if b["id"] == "note:n1")
        self.assertEqual((b["w"], b["h"]), (auto["w"], auto["h"]))
        big = {"boxes": {"note:n1": {"x": 10, "y": 10, "w": auto["w"] + 50, "h": auto["h"] + 20}}}
        b = next(b for b in layout_hw(prj, col, 1.0, None, False, "group", pins=big)["boxes"] if b["id"] == "note:n1")
        self.assertEqual((b["w"], b["h"]), (auto["w"] + 50, auto["h"] + 20))
        b = next(b for b in layout_hw(prj, col, 1.0, {"size:note:n1": {"dx": -400, "dy": -300}}, False, "group")["boxes"] if b["id"] == "note:n1")
        self.assertEqual((b["w"], b["h"]), (auto["w"], auto["h"]))


class TestNoteDrawing(unittest.TestCase):
    def test_runs(self):
        self.assertEqual(note_runs("GPU 서버", [{"l": 0, "s": 0, "e": 3, "c": BLUE}, {"l": 0, "s": 2, "e": 5, "b": True}]),
                         [("GP", BLUE, False), ("U", BLUE, True), (" 서", None, True), ("버", None, False)])
        self.assertEqual(note_runs("", []), [("", None, False)])

    def test_box_only_in_its_figure_with_leader_and_span_color(self):
        prj = _project()
        col = normalize({**_with_notes(), "inner_links": [{"fig": "group", "from": "note:n1", "to": "upper:MES"}]})
        geo = layout_hw(prj, col, mode="group")
        nb = next(b for b in geo["boxes"] if b["id"] == "note:n1")
        self.assertEqual((nb["kind"], nb["x"] - geo["shift"][0], nb["y"] - geo["shift"][1]), ("unote", 200, 150))
        self.assertTrue(any(ln.get("ilink") == 0 for ln in geo["lines"]))           # 지시선은 공정 안 요소 잇기 선
        self.assertFalse(any(b["id"] == "note:n1" for b in layout_hw(prj, col, mode="process")["boxes"]))   # 자리가 없는 그림에는 없다
        img = render(prj, col, mode="group").convert("RGB")
        k = img.width / geo["w"]
        crop = img.crop((int(nb["x"] * k), int(nb["y"] * k), int((nb["x"] + nb["w"]) * k), int((nb["y"] + nb["h"]) * k)))
        blue = sum(n for n, p in crop.getcolors(1 << 22) if abs(p[0] - 0x2e) < 40 and abs(p[1] - 0x75) < 40 and abs(p[2] - 0xb6) < 40)
        self.assertGreater(blue, 20)                                                   # 둘째 줄 일부가 파랑으로 그려진다

    def test_round_option_changes_corners(self):
        prj = _project()
        def corner(round_):
            col = normalize({**_collection(), "notes": [{"id": "n1", "pos": {"group": [200, 150]}, "lines": ["메모"], "round": round_}]})
            geo = layout_hw(prj, col, mode="group")
            nb = next(b for b in geo["boxes"] if b["id"] == "note:n1")
            img = render(prj, col, mode="group").convert("RGB")
            k = img.width / geo["w"]
            return img.getpixel((int(nb["x"] * k) + 2, int(nb["y"] * k) + 2))
        self.assertNotEqual(corner(True), corner(False))                              # 둥글면 꼭짓점 안쪽이 바탕색이 아니다

    def test_round_unset_is_square_even_for_old_box_style(self):
        """2026-12-02 사용자 지시: 모서리는 각지게(기본)·둥글게 둘. round 를 정하지 않으면 옛 옆 상자 모양(style box)도 각지게 그린다(그림·PPT)."""
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        prj = _project()
        def col_(**kw):
            return normalize({**_collection(), "notes": [{"id": "n1", "pos": {"group": [200, 150]}, "lines": ["메모", "둘째 줄"], "style": "box", **kw}]})
        def corner(**kw):
            col = col_(**kw)
            geo = layout_hw(prj, col, mode="group")
            nb = next(b for b in geo["boxes"] if b["id"] == "note:n1")
            img = render(prj, col, mode="group").convert("RGB")
            k = img.width / geo["w"]
            return img.getpixel((int(nb["x"] * k) + 2, int(nb["y"] * k) + 2))
        self.assertEqual(corner(), corner(round=False))
        self.assertNotEqual(corner(), corner(round=True))
        rr = lambda **kw: repr(add_hw_slide(Deck(), prj, col_(**kw)).shapes).count("roundRect")
        self.assertEqual(rr(), rr(round=False))
        self.assertGreater(rr(round=True), rr())

    def test_document_figure_keeps_screen_layout_with_notes(self):
        """회귀(2026-12-02 점검): 문서 칸에 맞춰 그릴 때(render_hw_fit) 위치 조정이 없으면 칸 수·너비·세로 배율을 바꿔 다시 배치하는데,
        도면에서 둔 메모는 작업판 배치의 좌표라 메모만 제자리에 남았다. 메모가 있으면 작업판과 같은 배치로 그린다(여백만 자른다)."""
        from diagrams import render_hw, render_hw_fit, trim_white
        prj = _project()
        with tempfile.TemporaryDirectory() as d:
            prj.base_dir = Path(d)                                               # 위치 조정(hw_layout.json) 없음
            plain = _collection()
            self.assertNotEqual(render_hw_fit(prj, plain, 3.0).size, trim_white(render_hw(prj, plain)).size)   # 메모가 없으면 칸에 맞춰 다시 배치
            col = _with_notes()
            self.assertEqual(render_hw_fit(prj, col, 3.0).size, trim_white(render_hw(prj, col)).size)

    def test_ppt_runs(self):
        from pptx_writer import Deck
        d = Deck()
        s = d.slide(1000, 1000, "시험")
        s.rect(0, 0, 100, 50, text=[[("가", BLUE, True), ("나", None, None)]], size=20, bold=False, color="#000000")
        xml = s.shapes[-1][0]
        self.assertIn('b="1"', xml)
        self.assertIn("2E75B6", xml.upper())
        self.assertIn("<a:t>나</a:t>", xml)


class TestMigration(unittest.TestCase):
    def test_old_notes_become_free_notes(self):
        from hw_notes import migrate_notes
        prj = _project()
        col = normalize({**_collection(), "upper_notes": [
            {"upper": "MES", "lines": ["GPU 서버", "-RTX5090"], "style": "box"},
            {"upper": "MES", "lines": ["노란 메모"], "style": "memo", "side": "right", "fill": "none", "border": "dashed"}],
            "office_notes": [{"office": "mon", "lines": ["기기 메모"]}]})
        with tempfile.TemporaryDirectory() as d:
            prj.base_dir = Path(d)
            (Path(d) / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            save_offsets(d, {"unote:0": {"dx": 30, "dy": -10}, "size:unote:0": {"dx": 40, "dy": 0}, "upper:0": {"dx": 5, "dy": 5}}, "group")
            before = {b["id"]: (b["x"], b["y"]) for b in layout_hw(prj, col, 1.0, load_offsets(d, "group"), False, "group")["boxes"]}
            res = migrate_notes(d, prj)
            new = json.loads((Path(d) / "collection.json").read_text(encoding="utf-8"))
            self.assertEqual(res, {"notes": 3, "links": 4})
            self.assertNotIn("upper_notes", new)
            self.assertNotIn("office_notes", new)
            self.assertEqual([n["style"] for n in new["notes"]], ["box", "memo", "memo"])
            self.assertEqual(new["notes"][1].get("border"), "dashed")
            # 선으로 이어졌던 메모(형태를 정하지 않은 0번·기기 메모)만 지시선: 두 그림 모두
            self.assertEqual(sorted((x["fig"], x["from"], x["to"]) for x in new["inner_links"]),
                             [("group", "note:n1", "upper:MES"), ("group", "note:n3", "office:mon"),
                              ("process", "note:n1", "upper:MES"), ("process", "note:n3", "office:mon")])
            off = load_offsets(d, "group")
            self.assertNotIn("unote:0", off)
            self.assertEqual(off.get("size:note:n1"), {"dx": 40, "dy": 0})
            self.assertEqual(off.get("upper:0"), {"dx": 5, "dy": 5})
            after = {b["id"]: (b["x"], b["y"]) for b in layout_hw(prj, normalize(new), 1.0, off, False, "group")["boxes"]}
            self.assertEqual(after["note:n1"], before["unote:0"])                       # 보이던 자리 그대로
            self.assertEqual(after["note:n3"], before["onote:0"])
            self.assertTrue(list((Path(d) / "backup").glob("*메모 자동 변환*")))           # 바꾸기 전 사본
            self.assertIsNone(migrate_notes(d, prj))                                     # 두 번 바꾸지 않는다

    def test_migration_failing_checks_keeps_old_notes_without_backup(self):
        """회귀(2026-12-02 점검): 옛 메모가 있는 저장본이 지금 검사에 걸리면(그룹이 쓰는 공정을 공정 목록에서 뺐다) 변환이 예외를 내어
        그 고객사 화면(App.collection 을 쓰는 모든 요청)이 열리지 않았고, 요청마다 backup/ 에 사본이 쌓였다."""
        from hw_notes import migrate_notes
        from layout_server import App
        prj = _project()
        col = normalize({**_collection(), "upper_notes": [{"upper": "MES", "lines": ["메모"], "style": "box"}]})
        col["groups"][0]["process"] = "없는 공정"
        with tempfile.TemporaryDirectory() as d:
            prj.base_dir = Path(d)
            prj.save(Path(d) / "project.json")
            (Path(d) / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(CollectionError):
                migrate_notes(d, prj)
            got = App(d).collection()                                                # 예외 없이 옛 메모 그대로
            self.assertEqual(got["upper_notes"][0]["lines"], ["메모"])
            self.assertFalse(list((Path(d) / "backup").glob("*")) if (Path(d) / "backup").exists() else [])


class TestNotePicture(unittest.TestCase):
    """메모의 이미지(2026-12-07 사용자 지시: Figma 풀잎라인 v5.0 2.1 의 'GPU 서버' 상자처럼 로고를 넣는다). 수집 구성의 pictures["note:<메모 id>"]를
    글 왼쪽에 그린다. 그림·PPT 가 같은 자리를 쓰고, 메모를 지우면 이미지도 뗀다."""

    def _with_picture(self, d: str) -> tuple:
        from PIL import Image
        from collection import load_collection, save_collection, set_picture
        import io
        prj = _project()
        prj.base_dir = Path(d)
        save_collection(d, _with_notes())
        buf = io.BytesIO()
        Image.new("RGB", (60, 60), (0, 160, 160)).save(buf, "PNG")
        set_picture(d, "note:n1", "logo.png", buf.getvalue())
        return prj, load_collection(d)

    def test_picture_sits_left_of_the_text(self):
        from hw_diagram import NOTE_PIC, note_pic_rects
        with tempfile.TemporaryDirectory() as d:
            prj, col = self._with_picture(d)
            self.assertIn("note:n1", col["pictures"])
            geo = layout_hw(prj, col, mode="group")
            nb = next(b for b in geo["boxes"] if b["id"] == "note:n1")
            plain = next(b for b in layout_hw(prj, _with_notes(), mode="group")["boxes"] if b["id"] == "note:n1")
            self.assertIsNone(note_pic_rects(plain))                                   # 이미지가 없으면 지금까지와 같다
            self.assertEqual(nb["w"], plain["w"] + nb["pic_w"] + NOTE_PIC[2])          # 이미지 칸과 간격만큼 넓다
            slot, (tx0, tx1) = note_pic_rects(nb)
            self.assertTrue(nb["x"] < slot[0] < slot[2] < tx0 < tx1 <= nb["x"] + nb["w"])
            img = render(prj, col, mode="group").convert("RGB")
            k = img.width / geo["w"]
            mid = (int((slot[0] + slot[2]) / 2 * k), int((slot[1] + slot[3]) / 2 * k))
            self.assertEqual(img.getpixel(mid), (0, 160, 160))                          # 이미지가 그 칸에 그려진다
            crop = img.crop((int(tx0 * k), int(nb["y"] * k), int(tx1 * k), int((nb["y"] + nb["h"]) * k)))
            self.assertFalse(any(p == (0, 160, 160) for _, p in crop.getcolors(1 << 22)))   # 글 자리를 덮지 않는다

    def test_ppt_has_the_picture_at_the_same_place(self):
        from diagram_ppt import add_hw_slide
        from hw_diagram import note_pic_rects, saved_layout
        from pptx_writer import Deck
        with tempfile.TemporaryDirectory() as d:
            prj, col = self._with_picture(d)
            s = add_hw_slide(Deck(), prj, col)
            xml = "".join(sh[0] for sh in s.shapes)
            self.assertEqual(xml.count('name="이미지 '), 1)
            self.assertEqual(xml.count('name="메모 글 '), 1)
            memo = next(x for x in xml.split("<p:sp>") if 'name="메모 글 ' in x)
            self.assertTrue("GPU 서버" in memo and "-RTX5090" in memo and "2E75B6" in memo.upper())   # 글과 글 일부의 색은 글 상자에
            nb = next(b for b in saved_layout(prj, col)["boxes"] if b["id"] == "note:n1")
            pic = next(x for x in xml.split("<p:pic>") if 'name="이미지 ' in x)
            self.assertEqual(int(pic.split('<a:off x="')[1].split('"')[0]), s._x(note_pic_rects(nb)[0][0]))
            self.assertEqual("".join(sh[0] for sh in add_hw_slide(Deck(), prj, _with_notes()).shapes).count('name="이미지 '), 0)

    def test_removing_the_note_drops_its_picture(self):
        """새 메모는 빈 번호를 다시 쓴다. 지운 메모의 이미지가 남으면 새 메모에 붙는다."""
        with tempfile.TemporaryDirectory() as d:
            prj, col = self._with_picture(d)
            gone = apply_edit(col, prj, {"op": "remove_note", "id": "n1"})
            self.assertNotIn("note:n1", gone.get("pictures") or {})
            stale = {**gone, "pictures": {**(gone.get("pictures") or {}), "note:n1": col["pictures"]["note:n1"]}}   # 옛 판이 남긴 값
            again = apply_edit(stale, prj, {"op": "add_note", "fig": "group", "x": 10, "y": 10, "lines": ["새 메모"]})
            self.assertEqual(again["notes"][0]["id"], "n1")
            self.assertNotIn("note:n1", again.get("pictures") or {})


if __name__ == "__main__":
    unittest.main()
