"""데이터 집계 포인트(도면 작업판의 탭, collect_diagram.py) 테스트: 그룹과 설비 표시 짝짓기, 집계 영역 합치기, 위치 조정,
다른 도면에 놓인 그룹, 그림(빨간색 없음), 서버 주소. 설계: docs/collect_point_plan.md.

실행: python -m unittest test_collect_diagram   (poc 폴더에서)
"""
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from collect_diagram import (assign, build_areas, collect_points, geometry_for_screen, groups_elsewhere, layout_collect,
                             load_offsets, render, save_offsets)
from collection import normalize
from equipment import Equipment, Project, is_red


def _project() -> Project:
    return Project("테스트", "사업", ["침지", "포장"], [
        Equipment("col", "데이터 수집장치", qty_new={"침지": 2}, qty_existing={"침지": 1}),
        Equipment("feeder", "콩 자동 투입기", qty_new={"침지": 1}),
        Equipment("tester", "식품 물성 측정기", qty_new={"침지": 1}),
        Equipment("tab", "태블릿 PC", qty_new={"포장": 1}),
        Equipment("mon", "관제 모니터", qty_new={"포장": 1}),
    ])


def _collection() -> dict:
    return normalize({
        "upper": ["AI Server", "MES", "Edge PC"], "office": ["mon", "PC - 생산량"],
        "groups": [
            {"id": "g1", "collector": "col", "kind": "existing", "targets": ["침지조"], "data": ["수온"]},
            {"id": "g2", "collector": "col", "kind": "new", "targets": ["feeder"], "data": ["가동 시간"]},
            {"id": "g3", "collector": "col", "kind": "new", "targets": ["tester"], "standard": "OPC-UA", "data": ["경도"]},
            {"id": "g4", "collector": "tab", "kind": "new", "link": "무선", "manual": True, "targets": ["작업자"], "data": ["투입량"]},
        ]})


def _layout(**extra) -> dict:
    """도면 800x500. 수집 장치 3대(신규 둘은 투입기·측정기 곁, 기존 하나는 떨어진 곳), 태블릿과 관제 모니터는 붙어 있다."""
    items = [
        {"eq": "col", "kind": "new", "x": 600, "y": 100}, {"eq": "feeder", "kind": "new", "x": 120, "y": 100},
        {"eq": "col", "kind": "new", "x": 150, "y": 100}, {"eq": "tester", "kind": "new", "x": 630, "y": 100},
        {"eq": "col", "kind": "existing", "x": 400, "y": 400},
        {"eq": "tab", "kind": "new", "x": 700, "y": 420}, {"eq": "mon", "kind": "new", "x": 722, "y": 420},
    ]
    return {"drawing": "drawing.png", "zones": [], "items": items, **extra}


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        Image.new("RGB", (800, 500), "white").save(self.dir / "drawing.png")

    def tearDown(self):
        self._tmp.cleanup()


class TestAssignAndAreas(Base):
    def test_each_group_takes_its_own_nearest_collector(self):
        members, unplaced, office = assign(_project(), _collection(), _layout())
        self.assertEqual(members["g1"]["collector"], 4)                    # 기존 그룹은 기존 수집 장치
        self.assertEqual(members["g2"], {"collector": 2, "targets": [1], "inputs": []})   # 투입기 곁의 신규 수집 장치
        self.assertEqual(members["g3"], {"collector": 0, "targets": [3], "inputs": []})   # 남은 신규 수집 장치(측정기 곁)
        self.assertEqual(members["g4"]["collector"], 5)
        self.assertEqual((unplaced, office), ([], {"mon": [6]}))
        placed, _ = collect_points(_project(), _collection(), _layout())
        self.assertEqual([g["id"] for g, _, _ in placed], ["g1", "g2", "g3", "g4"])
        # 빈 그룹(집계 장치 없음, 2026-12-03 사용자 결정)은 2.7.1 에 나오지 않는다(놓지 않은 그룹 알림에도 없다)
        col = _collection()
        col["groups"].append({**col["groups"][1], "id": "g5", "collector": "", "targets": [], "plc": False})
        members, unplaced, _ = assign(_project(), col, _layout())
        self.assertNotIn("g5", members)
        self.assertEqual(unplaced, [])

    def test_touching_marks_make_one_area(self):
        prj, col, lay = _project(), _collection(), _layout()
        members, _, office = assign(prj, col, lay)
        areas = {a["key"]: a for a in build_areas(prj, col, lay, members, office, 46)}
        self.assertEqual(set(areas), {"area:g1", "area:g2", "area:g3", "area:g4+o.mon"})   # 태블릿과 관제 모니터는 붙어 있어 하나
        self.assertEqual((areas["area:g1"]["kind"], areas["area:g2"]["kind"]), ("existing", "new"))
        self.assertTrue(areas["area:g2"]["bus"] and not areas["area:g2"]["net"])           # 유선 수집 그룹: 집계 선
        self.assertTrue(areas["area:g4+o.mon"]["net"] and not areas["area:g4+o.mon"]["bus"])  # 사람 입력·사무실 기기: 사무실 선


class TestChosenArea(Base):
    """화면에서 설비 표시의 집계 영역을 직접 고른 값(items[].area, 2026-11-26)."""

    def _members(self, pins: dict):
        lay = _layout()
        for i, area in pins.items():
            lay["items"][i]["area"] = area
        return assign(_project(), _collection(), lay)

    def test_chosen_collector_and_target(self):
        members, _, _ = self._members({0: "g2", 3: "g2"})       # 측정기 곁 수집 장치와 측정기를 투입기 그룹으로
        self.assertEqual(members["g2"]["collector"], 0)
        self.assertEqual(sorted(members["g2"]["targets"]), [1, 3])  # 투입기(자동) + 고른 측정기
        self.assertEqual(members["g3"]["collector"], 2)           # 남은 신규 수집 장치
        self.assertEqual(members["g3"]["targets"], [])            # 측정기는 g2 가 가져갔다

    def test_none_and_unknown_group(self):
        members, _, office = self._members({6: "-", 1: "없는그룹"})
        self.assertEqual(office, {})                              # "-": 어느 영역에도 넣지 않는다
        self.assertEqual(members["g2"], {"collector": 2, "targets": [1], "inputs": []})   # 없는 그룹은 자동과 같다

    def test_without_choice_is_unchanged(self):
        self.assertEqual(self._members({}), assign(_project(), _collection(), _layout()))

    def test_screen_geometry_reports_groups_and_links(self):
        lay = _layout()
        lay["items"][3]["area"] = "g2"
        geo = geometry_for_screen(_project(), _collection(), lay, self.dir, None)
        self.assertEqual(geo["item_group"]["3"], "g2")
        self.assertEqual(geo["item_group"]["6"], "office")
        links = {b["id"] for b in geo["boxes"] if b["kind"] == "link"}
        self.assertEqual(links, {"link:upper", "link:office"})    # 눌러서 고치는 통신 표기 띠

    def test_validate_area(self):
        from layout import validate_layout
        prj = _project()
        lay = _layout()
        lay["items"][0]["area"] = "g2"
        self.assertFalse([e for e in validate_layout(lay, prj) if "area" in e])
        lay["items"][0]["area"] = 3
        self.assertTrue([e for e in validate_layout(lay, prj) if "area" in e])


class TestOutsideBoundary(Base):
    """경계 밖으로 옮긴 집계 영역·상위 시스템도 그린다(2026-11-26: 경계 밖 부분이 투명하게 잘렸다)."""

    def test_area_moved_left_and_up_widens_picture(self):
        prj, col, lay = _project(), _collection(), _layout()
        base = layout_collect(prj, col, lay, self.dir)
        a0 = next(a for a in base["areas"] if a["key"] == "area:g2")
        dx, dy = -(a0["cx"] + 200), -(a0["cy"] + 150)              # 영역 가운데를 그림 왼쪽 위 바깥으로
        geo = layout_collect(prj, col, lay, self.dir, {"area:g2": {"dx": dx, "dy": dy}})
        a = next(x for x in geo["areas"] if x["key"] == "area:g2")
        self.assertGreater(geo["ox"], 0)
        self.assertGreaterEqual(a["cx"] - a["rx"], 0)              # 영역 전체가 그림 안
        self.assertGreaterEqual(a["cy"] - a["ry"], 0)
        self.assertGreater(geo["w"], base["w"])
        self.assertGreater(geo["h"], base["h"])
        im = render(prj, col, lay, self.dir, offsets={"area:g2": {"dx": dx, "dy": dy}})
        self.assertEqual(im.size, (geo["w"], geo["h"]))
        self.assertNotEqual(im.getpixel((round(a["cx"]), round(a["cy"]))), (255, 255, 255))   # 밖으로 나간 영역도 칠했다
        sc = geometry_for_screen(prj, col, lay, self.dir, None)    # 화면의 도면 좌표 변환도 그만큼 민다(옮기지 않은 값과 같은지)
        self.assertEqual(sc["map"]["x0"], base["bounds"][0])

    def test_area_moved_right_and_down_widens_picture(self):
        prj, col, lay = _project(), _collection(), _layout()
        base = layout_collect(prj, col, lay, self.dir)
        geo = layout_collect(prj, col, lay, self.dir, {"area:g2": {"dx": base["w"], "dy": base["h"]}})
        a = next(x for x in geo["areas"] if x["key"] == "area:g2")
        self.assertEqual(geo["ox"], 0)
        self.assertLessEqual(a["cx"] + a["rx"], geo["w"])
        self.assertLessEqual(a["cy"] + a["ry"], geo["h"])

    def test_upper_moved_out_is_inside(self):
        prj, col, lay = _project(), _collection(), _layout()
        geo = layout_collect(prj, col, lay, self.dir, {"upper": {"dx": -2000, "dy": -300}})
        self.assertTrue(all(b["x"] >= 0 and b["y"] >= 0 for b in geo["uppers"]))


class TestGeometry(Base):
    def test_handles_lines_and_labels(self):
        geo = layout_collect(_project(), _collection(), _layout(), self.dir)
        self.assertEqual(geo["w"], 2400)
        self.assertEqual([h["id"] for h in geo["handles"]], ["upper", "area:g1", "area:g2", "area:g3", "area:g4+o.mon"])
        texts = [lb["text"] for lb in geo["labels"]]
        self.assertIn("OPC-UA", texts)                                      # 통신 방식 표기
        self.assertIn("TCP-IP", texts)
        area = next(a for a in geo["areas"] if a["key"] == "area:g2")
        top = (area["cx"], area["cy"] - area["ry"])
        self.assertTrue(any(ln["pts"][-1] == top and ln.get("dot") for ln in geo["lines"]))   # 집계 선이 영역에 닿는다
        self.assertGreater(area["cy"] - area["ry"], geo["band"] - 1)        # 영역은 도면 쪽(띠 아래)에 있다

    def test_offsets_move_boxes_and_unknown_ids_are_reported(self):
        prj, col, lay = _project(), _collection(), _layout()
        base = layout_collect(prj, col, lay, self.dir)
        moved = layout_collect(prj, col, lay, self.dir, {"upper": {"dx": 300, "dy": 20}, "area:g2": {"dx": -15, "dy": 30},
                                                         "area:없음": {"dx": 1, "dy": 1}})
        h0, h1 = ({h["id"]: h for h in g["handles"]} for g in (base, moved))
        self.assertEqual((h1["upper"]["x"] - h0["upper"]["x"], h1["upper"]["y"] - h0["upper"]["y"]), (300, 20))
        self.assertEqual((h1["area:g2"]["x"] - h0["area:g2"]["x"], h1["area:g2"]["y"] - h0["area:g2"]["y"]), (-15, 30))
        self.assertEqual(h1["area:g3"]["x"], h0["area:g3"]["x"])
        self.assertEqual(moved["unused"], ["area:없음"])
        ex = moved["uppers"][-1]["x"] + moved["uppers"][-1]["w"] / 2
        self.assertTrue(any(ln["pts"][0][0] == ex and ln["dash"] for ln in moved["lines"]))   # 집계 선이 옮긴 상위 시스템에서 나온다

    def test_unplaced_group_is_a_note_and_other_drawing_group_is_skipped(self):
        prj, col = _project(), _collection()
        lay = _layout()
        lay["items"] = [it for it in lay["items"] if it["eq"] != "tab"]     # 태블릿을 이 도면에 놓지 않았다
        geo = layout_collect(prj, col, lay, self.dir)
        self.assertEqual([n["id"] for n in geo["notes"]], ["note:g4"])
        other = {"drawing": "drawing.png", "items": [{"eq": "tab", "kind": "new", "x": 10, "y": 10}]}
        self.assertEqual(groups_elsewhere(prj, col, lay, [other]), {"g4"})
        skipped = layout_collect(prj, col, lay, self.dir, skip={"g4"})
        self.assertEqual((skipped["notes"], skipped["skipped"]), ([], ["g4"]))

    def test_title_element_is_not_drawn(self):
        lay = _layout(elements=[{"type": "text", "x": 10, "y": -60, "size": 22, "text": "장비 설치 위치도"},
                                {"type": "key", "x": 600, "y": -45, "size": 11}])
        geo = layout_collect(_project(), _collection(), lay, self.dir)
        self.assertEqual([e["type"] for e in geo["view"]["elements"]], ["key"])     # 제목은 설치 위치도의 것


class TestRenderAndFiles(Base):
    def test_render_without_items_for_screen(self):
        """화면 작업판용(2026-11-24): 설비 표시를 빼고 그린다. 그림 크기와 영역은 같고 설비 자리만 다르다."""
        prj, col, lay = _project(), _collection(), _layout()
        full = render(prj, col, lay, self.dir, offsets={})
        bare = render(prj, col, lay, self.dir, offsets={}, draw_items=False)
        self.assertEqual(full.size, bare.size)
        geo = layout_collect(prj, col, lay, self.dir, {})
        it = lay["items"][0]
        x, y = (it["x"] - geo["bounds"][0]) * geo["f"], (it["y"] - geo["bounds"][1]) * geo["f"] + geo["band"]
        self.assertNotEqual(full.getpixel((round(x), round(y))), bare.getpixel((round(x), round(y))))   # 설비 표시가 있던 자리

    def test_collect_preview_for_dialog(self):
        """데이터 수집 구성 창(집계 포인트 모양)의 미리 보기: 저장하지 않은 구성으로 그리고 파일은 바꾸지 않는다(2026-11-24)."""
        from collection import CollectionError
        from layout_server import App
        _project().save(self.dir / "project.json")
        (self.dir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
        app = App(self.dir)
        before = (self.dir / "collection.json").read_bytes() if (self.dir / "collection.json").exists() else None
        col = _collection()
        col["upper"] = ["MES"]
        with Image.open(io.BytesIO(app.collect_preview(col))) as im:
            self.assertEqual((im.format, im.width), ("PNG", 1600))
        after = (self.dir / "collection.json").read_bytes() if (self.dir / "collection.json").exists() else None
        self.assertEqual(before, after)
        col["groups"][0]["collector"] = "없는 설비"
        with self.assertRaises(CollectionError):
            app.collect_preview(col)

    def test_render_has_no_red_and_tints_areas_under_marks(self):
        prj, col, lay = _project(), _collection(), _layout()
        im = render(prj, col, lay, self.dir, offsets={})
        self.assertEqual((im.mode, im.width), ("RGB", 2400))
        small = im.resize((240, max(1, im.height // 10)))
        self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in set(small.getdata())))
        geo = layout_collect(prj, col, lay, self.dir, {})
        a = next(a for a in geo["areas"] if a["key"] == "area:g1")
        inside = im.getpixel((round(a["cx"]), round(a["cy"] - a["ry"] * 0.6)))
        self.assertNotEqual(inside, (255, 255, 255))                        # 영역 안은 옅게 칠해진다

    def test_arrow_into_upper_system(self):
        """데이터 집계포인트 양식(2026-11-24): 집계 선이 상위 시스템으로 들어가는 화살촉."""
        from hw_diagram import arrow_head
        prj, col, lay = _project(), _collection(), _layout()
        geo = layout_collect(prj, col, lay, self.dir, {})
        last = geo["uppers"][-1]
        tip = (last["x"] + last["w"] / 2, last["y"] + last["h"])
        trunk = [ln for ln in geo["lines"] if ln.get("arrow")]
        self.assertEqual([(ln["arrow"], ln["pts"][0]) for ln in trunk], [("start", tip)])   # 마지막 상위 시스템 아래 끝이 촉
        head = arrow_head(trunk[0]["pts"], "start")
        self.assertEqual(head[0], tip)
        self.assertTrue(all(y > tip[1] for _, y in head[1:]))                 # 촉은 위를 향한다
        im = render(prj, col, lay, self.dir, offsets={})
        self.assertNotEqual(im.getpixel((round(tip[0]), round(tip[1] + 14))), (255, 255, 255))   # 화살촉이 칠해진다

    def test_offsets_file_keeps_other_drawings(self):
        save_offsets(self.dir, "d1", {"upper": {"dx": 10.4, "dy": 0}, "area:g1": {"dx": 0, "dy": 0}})
        save_offsets(self.dir, "d2", {"area:g2": {"dx": 0, "dy": -5}})
        self.assertEqual(load_offsets(self.dir, "d1"), {"upper": {"dx": 10, "dy": 0}})   # 0 인 값은 남기지 않는다
        save_offsets(self.dir, "d2", {})
        data = json.loads((self.dir / "collect_layout.json").read_text(encoding="utf-8"))
        self.assertEqual(list(data["drawings"]), ["d1"])
        self.assertEqual(load_offsets(self.dir, "없는 도면"), {})


class TestServer(Base):
    def test_collect_routes_and_bundled_images(self):
        from layout_server import App
        _project().save(self.dir / "project.json")
        (self.dir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
        app = App(self.dir)
        g = app.collect_geometry()
        self.assertTrue(g["ok"] and g["has_groups"] and g["has_drawing"])
        self.assertIn("area:g2", {b["id"] for b in g["boxes"]})
        did = app.meta()["id"]
        r = app.save_collect_layout({"boxes": {"area:g2": {"dx": 20, "dy": 0}, "모름": {"dx": 1, "dy": 1}}})
        self.assertTrue(r["ok"])
        self.assertEqual(load_offsets(self.dir, did), {"area:g2": {"dx": 20, "dy": 0}})
        self.assertFalse(app.save_collect_layout({"boxes": {"upper": {"dx": "a", "dy": 0}}})["ok"])
        with Image.open(io.BytesIO(app.collect_png())) as im:
            self.assertEqual((im.format, im.width), ("PNG", 2400))
        out = app.render()                                                   # 설치 위치도와 데이터 집계 포인트를 함께 만든다
        self.assertEqual(out["files"], ["layout.png", "collect.png"])
        self.assertTrue((self.dir / "collect.png").exists())
        self.assertEqual(geometry_for_screen(_project(), _collection(), _layout(), self.dir, did)["boxes"][1]["offset"], None)

    def test_preview_with_unsaved_collector_pick(self):
        """수집 구성 창에서 미리 보기의 후보 중 집계 장치를 고르면(_area_pins) 저장 전에도 그 표시로 그린다. 파일은 바뀌지 않는다(2026-11-26)."""
        from layout_server import App
        _project().save(self.dir / "project.json")
        (self.dir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
        app = App(self.dir)
        before = (self.dir / "layout.json").read_bytes()
        plain = app.preview_geometry("collect", dict(_collection()))
        self.assertEqual((plain["item_group"]["2"], plain["item_group"]["0"]), ("g2", "g3"))   # 거리 기준: 투입기 곁 2번이 g2
        self.assertIn("map", plain)
        picked = app.preview_geometry("collect", {**_collection(), "_area_pins": {"0": "g2", "2": ""}})
        self.assertEqual(picked["item_group"]["0"], "g2")                     # 고른 0번이 g2 의 집계 장치
        self.assertEqual((self.dir / "layout.json").read_bytes(), before)
        with Image.open(io.BytesIO(app.collect_preview({**_collection(), "_area_pins": {"0": "g2"}}))) as im:
            self.assertEqual(im.format, "PNG")


class TestZones(Base):
    """집계 원(2026-11-26 사용자 요청: 설비를 눌러 고른 원 + 연결할 상위 시스템 + 크기 조절. 신규·기존과 유선·무선은 고르지 않는다)."""

    def _lay(self):
        lay = _layout()
        for i in (1, 3):                    # 투입기·측정기 -> 원 z1
            lay["items"][i]["area"] = "@z1"
        for i in (5, 6):                    # 태블릿·관제 모니터 -> 원 z2
            lay["items"][i]["area"] = "@z2"
        lay["items"][4]["area"] = "@z9"     # 목록에 없는 원: 그리지 않는다
        return lay

    def test_zones_replace_group_areas_and_lines_go_to_chosen_upper(self):
        prj, col = _project(), _collection()
        zones = [{"id": "z1", "to": "Edge PC"}, {"id": "z2", "to": "MES"}]
        geo = layout_collect(prj, col, self._lay(), self.dir, {}, zones=zones)
        self.assertTrue(geo["direct"])
        self.assertEqual([a["key"] for a in geo["areas"]], ["area:@z1", "area:@z2"])
        self.assertEqual(geo["notes"], [])                                  # 수집 그룹 글자 상자는 그리지 않는다
        self.assertEqual([sorted(a["idx"]) for a in geo["areas"]], [[1, 3], [5, 6]])
        self.assertEqual({a["kind"] for a in geo["areas"]}, {"new"})       # 든 설비가 신규라 신규 색
        z1, z2 = geo["areas"]
        top1 = (z1["cx"], z1["cy"] - z1["ry"])
        bus = [ln for ln in geo["lines"] if ln.get("dot") and ln["pts"][-1] == top1]
        self.assertEqual(len(bus), 1)                                       # z1 은 마지막 상위 시스템(Edge PC)의 집계 선
        mes = geo["uppers"][1]
        side = (mes["x"] + mes["w"], mes["y"] + mes["h"] / 2)
        self.assertTrue(any(ln["pts"][0] == side for ln in geo["lines"]))   # z2 는 MES 오른쪽에서 나온 선
        top2 = (z2["cx"], z2["cy"] - z2["ry"])
        self.assertTrue(any(ln.get("dot") and ln["pts"][-1] == top2 for ln in geo["lines"]))
        self.assertEqual(sum(1 for ln in geo["lines"] if ln.get("arrow")), 1)
        self.assertNotIn("무선", [lb["text"] for lb in geo["labels"]])      # 유선·무선은 고르지 않는다
        # 원마다 상위 시스템까지의 집계 선(2026-11-30 사용자 요청: 원을 고르면 그 원이 집계되는 선까지 강조한다)
        self.assertEqual(z1["path"][0], top1)                               # 원 위쪽에서
        last = geo["uppers"][-1]
        self.assertEqual(z1["path"][-1], (last["x"] + last["w"] / 2, last["y"] + last["h"]))   # Edge PC 아래까지
        self.assertEqual((z2["path"][0], z2["path"][-1]), (top2, side))     # MES 오른쪽까지
        sc = geometry_for_screen(prj, col, self._lay(), self.dir, None, zones=zones)
        self.assertEqual(set(sc["zone_paths"]), {"z1", "z2"})
        self.assertEqual(sc["zone_paths"]["z2"][-1], [round(side[0], 1), round(side[1], 1)])

    def test_existing_only_zone_is_existing_and_unconnected_zone_has_no_line(self):
        prj, col = _project(), _collection()
        lay = self._lay()
        lay["items"][4]["area"] = "@z3"                                     # 기존 수집 장치 하나
        geo = layout_collect(prj, col, lay, self.dir, {}, zones=[{"id": "z3", "to": ""}])
        self.assertEqual([(a["key"], a["kind"]) for a in geo["areas"]], [("area:@z3", "existing")])
        self.assertFalse([ln for ln in geo["lines"] if ln.get("dot")])     # 잇지 않은 원은 선이 없다

    def test_chosen_size_and_unknown_upper(self):
        prj, col = _project(), _collection()
        auto = layout_collect(prj, col, self._lay(), self.dir, {}, zones=[{"id": "z1", "to": "없는 시스템"}])
        sized = layout_collect(prj, col, self._lay(), self.dir, {}, zones=[{"id": "z1", "to": "없는 시스템", "rx": 300, "ry": 120}])
        a0, a1 = auto["areas"][0], sized["areas"][0]
        self.assertEqual((a1["rx"], a1["ry"]), (300, 120))
        self.assertEqual((a1["cx"], a1["cy"]), (a0["cx"], a0["cy"]))        # 크기만 바뀌고 가운데는 그대로
        # 목록에 없는 이름은 잇지 않는다(2026-12-04 사용자 요청: 이전에는 마지막 상위 시스템으로 이어 화면의 '목록에 없음'과 그림이 달랐다)
        self.assertFalse([ln for ln in auto["lines"] if ln.get("arrow") or ln.get("dot")])
        self.assertFalse(auto["zone_paths"] if "zone_paths" in auto else [a for a in auto["areas"] if a.get("path")])
        self.assertNotIn("없는 시스템", auto["areas"][0].get("label", ""))

    def test_empty_zone_list_draws_nothing_but_uppers(self):
        geo = layout_collect(_project(), _collection(), _layout(), self.dir, {}, zones=[])
        self.assertEqual((geo["areas"], geo["notes"]), ([], []))

    def test_auto_zones_carry_the_current_group_areas(self):
        """처음 원을 만들 때 지금 자동 영역을 원 목록으로 옮겨 그림이 이어지게 한다."""
        prj, col = _project(), _collection()
        geo = layout_collect(prj, col, _layout(), self.dir, {})
        self.assertFalse(geo["direct"])
        auto = geo["auto_zones"]
        self.assertEqual([z["items"] for z in auto], [a["idx"] for a in geo["areas"]])
        self.assertEqual(auto[0]["to"], "Edge PC")                          # 집계 선 영역은 마지막 상위 시스템
        self.assertEqual(auto[-1]["to"], "MES")                             # 사람 입력·사무실 기기 영역은 사무실 선 상위 시스템
        lay = _layout()
        for z in auto:
            for i in z["items"]:
                lay["items"][i]["area"] = "@" + z["id"]
        again = layout_collect(prj, col, lay, self.dir, {}, zones=[{"id": z["id"], "to": z["to"]} for z in auto])
        self.assertEqual([sorted(a["idx"]) for a in again["areas"]], [sorted(z["items"]) for z in auto])

    def test_zone_file_and_offsets_keep_each_other(self):
        from collect_diagram import check_zones, has_zones, load_zones, save_zones
        self.assertIsNone(load_zones(self.dir, "d1"))
        self.assertFalse(has_zones(self.dir))
        save_offsets(self.dir, "d1", {"upper": {"dx": 5, "dy": 0}})
        save_zones(self.dir, "d1", [{"id": "z1", "to": "MES", "rx": 200.4}])
        save_offsets(self.dir, "d1", {"area:@z1": {"dx": 3, "dy": 4}})       # 위치 조정을 저장해도 원 목록은 남는다
        self.assertEqual(load_zones(self.dir, "d1"), [{"id": "z1", "to": "MES", "rx": 200}])
        self.assertEqual(load_offsets(self.dir, "d1"), {"area:@z1": {"dx": 3, "dy": 4}})
        self.assertTrue(has_zones(self.dir))
        save_offsets(self.dir, "d1", {})
        self.assertEqual(load_zones(self.dir, "d1"), [{"id": "z1", "to": "MES", "rx": 200}])
        save_zones(self.dir, "d1", None)                                     # 지우면 수집 그룹의 자동 영역으로
        self.assertIsNone(load_zones(self.dir, "d1"))
        self.assertFalse((self.dir / "collect_layout.json").read_text(encoding="utf-8").count("d1"))
        for bad in ([{"id": "g1", "to": ""}], [{"id": "z1"}, {"id": "z1"}], [{"id": "z1", "rx": 5}], [{"id": "z1", "to": 3}], "z1"):
            with self.assertRaises(ValueError):
                check_zones(bad)

    def test_server_route_screen_values_and_document_items(self):
        from layout_server import App
        from sync_plan import item_keys
        from workspace import layouts
        _project().save(self.dir / "project.json")
        col = _collection()
        col["groups"] = []                                                   # 수집 그룹이 없어도 원만으로 집계 그림을 넣는다
        (self.dir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps(self._lay(), ensure_ascii=False), encoding="utf-8")
        app = App(self.dir)
        g = app.collect_geometry()
        self.assertIsNone(g["zones"])
        self.assertEqual(g["uppers"], ["AI Server", "MES", "Edge PC"])
        self.assertNotIn("collect", item_keys(layouts(self.dir), col, None, self.dir))
        r = app.save_collect_zones({"zones": [{"id": "z1", "to": "Edge PC", "rx": 260, "ry": 160}]})
        self.assertTrue(r["ok"])
        self.assertEqual(r["zones"], [{"id": "z1", "to": "Edge PC", "rx": 260, "ry": 160}])
        self.assertEqual({k: v for k, v in r["item_group"].items()}, {"1": "@z1", "3": "@z1"})
        area = next(b for b in r["boxes"] if b["id"] == "area:@z1")
        self.assertEqual((area["kind"], area["w"], area["h"]), ("area", 520, 320))
        self.assertIn("collect", item_keys(layouts(self.dir), col, None, self.dir))
        self.assertFalse(app.save_collect_zones({"zones": [{"id": "나쁨"}]})["ok"])
        self.assertFalse(app.save_collect_zones({})["ok"])
        with Image.open(io.BytesIO(app.collect_png())) as im:
            self.assertEqual(im.format, "PNG")
        self.assertTrue(app.save_collect_zones({"zones": None})["ok"])
        self.assertIsNone(app.collect_geometry()["zones"])

    def test_side_line_is_straight_and_bends_move(self):
        """원 하나를 AI Server 에 이으면 상자 오른쪽에서 나와 꺾임 없이 원으로 내려온다(2026-11-30 사용자 요청: 중간에 꺾일 필요가 없다).
        꺾이는 자리는 손잡이(wire:*)로 옮기고, 집계 선 높이도 옮긴다(설치 위치도 지시선처럼)."""
        prj, col = _project(), _collection()
        lay = self._lay()
        for it in lay["items"]:
            it.pop("area", None)
        lay["items"].append({"eq": "tester", "kind": "new", "x": 470, "y": 100, "area": "@z1"})   # AI Server 상자 오른쪽 끝 바로 옆
        lay["items"][1]["area"] = "@z2"                                     # 투입기: 마지막 상위 시스템(집계 선)
        zones = [{"id": "z1", "to": "AI Server"}, {"id": "z2", "to": "Edge PC"}]
        geo = layout_collect(prj, col, lay, self.dir, {}, zones=zones)
        z1 = next(a for a in geo["areas"] if a["zone"] == "z1")
        top = (z1["cx"], z1["cy"] - z1["ry"])
        sx = geo["uppers"][0]["x"] + geo["uppers"][0]["w"]
        self.assertTrue(sx + 40 <= top[0] < sx + 120, (sx, top))             # 전에는 sx+120 까지 나갔다가 되돌아와 꺾였다
        side = [ln for ln in geo["lines"] if ln["pts"][0][0] == sx]
        self.assertEqual(len(side), 1)
        self.assertEqual(side[0]["pts"][1][0], top[0])                       # 세로로 내려오는 자리 = 원이 닿는 자리
        self.assertFalse([ln for ln in geo["lines"] if len(ln["pts"]) == 2 and ln["pts"][0][1] == ln["pts"][1][1]
                          and ln["pts"][0][1] == side[0]["pts"][2][1] and not ln.get("dot")])   # 갈라지는 가로 토막 없음
        ids = {h["id"]: h for h in geo["handles"] if h["kind"] == "wire"}
        self.assertEqual(set(ids), {"wire:bus", "wire:u0:x", "wire:u0:y"})
        self.assertEqual((ids["wire:bus"]["axis"], ids["wire:u0:x"]["axis"]), ("y", "x"))
        moved = layout_collect(prj, col, lay, self.dir, {"wire:u0:x": {"dx": 80, "dy": 0}, "wire:bus": {"dx": 0, "dy": 40}}, zones=zones)
        side2 = [ln for ln in moved["lines"] if ln["pts"][0][0] == moved["uppers"][0]["x"] + moved["uppers"][0]["w"]][0]
        self.assertEqual(side2["pts"][1][0], top[0] + 80)                    # 세로 선을 옮기면 원까지 가로로 꺾여 간다
        self.assertTrue(any(ln["pts"][0][1] == ln["pts"][1][1] and min(p[0] for p in ln["pts"]) <= top[0]
                            and max(p[0] for p in ln["pts"]) >= top[0] + 80 for ln in moved["lines"]))
        self.assertEqual(moved["unused"], [])                                # 손잡이 식별자는 저장해도 버려지지 않는다
        bus0 = [h for h in geo["handles"] if h["id"] == "wire:bus"][0]["y"]
        bus1 = [h for h in moved["handles"] if h["id"] == "wire:bus"][0]["y"]
        self.assertEqual(bus1 - bus0, 40)

    def test_side_lines_of_two_uppers_do_not_cross(self):
        """AI Server 와 MES 에 각각 왼쪽 원을 이으면 위 상자(AI Server)의 선이 바깥으로 나가 깊이 내려온다.
        전에는 AI Server 의 세로 선이 MES 의 가로 토막과 TCP-IP 표기를 가로질렀다(2026-11-30 표본 그림에서 확인)."""
        from hw_diagram import link_pill
        prj, col = _project(), _collection()
        col["office_link"] = "TCP-IP"
        lay = self._lay()
        for it in lay["items"]:
            it.pop("area", None)
        lay["items"][1]["area"] = "@z1"                                     # 투입기(왼쪽) -> AI Server
        lay["items"][2]["area"] = "@z2"                                     # 수집 장치(왼쪽) -> MES
        zones = [{"id": "z1", "to": "AI Server"}, {"id": "z2", "to": "MES"}]
        geo = layout_collect(prj, col, lay, self.dir, {}, zones=zones)
        up = geo["uppers"]
        side = {t: next(ln for ln in geo["lines"] if len(ln["pts"]) == 3 and ln["pts"][0] == (up[t]["x"] + up[t]["w"],
                                                                                          up[t]["y"] + up[t]["h"] / 2))
                for t in (0, 1)}
        ai_x, ai_top, ai_level = side[0]["pts"][1][0], side[0]["pts"][1][1], side[0]["pts"][2][1]
        mes_x0, mes_y, mes_x1, mes_level = side[1]["pts"][0][0], side[1]["pts"][0][1], side[1]["pts"][1][0], side[1]["pts"][2][1]
        self.assertGreater(ai_x, mes_x1)                                    # MES 가로 토막 바깥에서 내려온다
        self.assertGreater(ai_level, mes_level)                             # 더 깊이: AI 가로 선이 MES 세로 선을 지나지 않는다
        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        from diagrams import FONT_B, _font
        for lb in geo["labels"]:
            if lb["text"] == "TCP-IP" and lb["y"] == mes_y:                  # MES 의 TCP-IP 표기를 AI 선이 지나지 않는다
                x0, y0, x1, y1 = link_pill(lb, probe.textlength(lb["text"], font=_font(FONT_B, 28)))
                self.assertFalse(x0 <= ai_x <= x1 and ai_top <= y1, (x0, x1, ai_x))
        self.assertTrue(mes_x0 < mes_x1 and ai_top < mes_y)

    def test_zone_style_color_alpha_line(self):
        """원마다 색·투명도·외곽선(2026-11-27 사용자 요청). 사용자가 고른 빨간색은 받는다(2026-12-02 사용자 결정). 그림과 PPT 가 같은 값을 쓴다."""
        from collect_diagram import area_style, check_zones
        self.assertEqual(check_zones([{"id": "z1", "color": "#33aa55", "alpha": 0.3, "line": "dash"}]),
                         [{"id": "z1", "to": "", "color": "#33AA55", "alpha": 0.3, "line": "dash"}])
        self.assertEqual(check_zones([{"id": "z1", "color": "#ff0000"}])[0]["color"], "#FF0000")
        for bad in ([{"id": "z1", "color": "green"}], [{"id": "z1", "alpha": 0}],
                    [{"id": "z1", "alpha": 1.5}], [{"id": "z1", "line": "dot"}]):
            with self.assertRaises(ValueError):
                check_zones(bad)
        prj, col, lay = _project(), _collection(), self._lay()

        def draw(**style):
            zones = [{"id": "z1", "to": "Edge PC", **style}]
            geo = layout_collect(prj, col, lay, self.dir, {}, zones=zones)
            a = geo["areas"][0]
            self.assertEqual(area_style(a, "#7030A0", "#2E75B6")[0], style.get("color", "#7030A0"))
            im = render(prj, col, lay, self.dir, offsets={}, zones=zones)
            # 외곽선 자리: 원의 왼쪽 끝(가운데 높이), 채우기 자리: 왼쪽 끝 조금 안
            return im, (round(a["cx"] - a["rx"]), round(a["cy"])), (round(a["cx"] - a["rx"] + 25), round(a["cy"] + 10))
        solid, edge, inner = draw()
        none, _, _ = draw(line="none")
        self.assertNotEqual(solid.getpixel(edge), none.getpixel(edge))     # 외곽선 없음
        faint, _, _ = draw(alpha=0.1)
        self.assertGreater(sum(faint.getpixel(inner)), sum(solid.getpixel(inner)))   # 더 투명하면 더 흰색에 가깝다
        green, _, _ = draw(color="#2E8B57")
        self.assertNotEqual(green.getpixel(inner), solid.getpixel(inner))
        dash, _, _ = draw(line="dash")
        self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in set(dash.resize((240, max(1, dash.height // 10))).getdata())))

    def test_dialog_preview_with_unsaved_zones(self):
        """'수정' 창(같은 날 사용자 요청: 작업판에서 바로 고치지 말고 '수정'에서)의 미리 보기는 저장하지 않은 원(_zones)으로 그린다.
        파일(배치, collect_layout.json)은 바뀌지 않는다."""
        from collection import CollectionError
        from layout_server import App
        _project().save(self.dir / "project.json")
        (self.dir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
        app = App(self.dir)
        before = (self.dir / "layout.json").read_bytes()
        draft = {"zones": [{"id": "z1", "to": "MES", "rx": 200, "ry": 90}], "items": {"0": "z1", "3": "z1", "4": "없는 원"}}
        geo = app.preview_geometry("collect", {**_collection(), "_zones": draft})
        self.assertEqual(geo["item_group"], {"0": "@z1", "3": "@z1"})
        area = next(b for b in geo["boxes"] if b["id"] == "area:@z1")
        self.assertEqual((area["w"], area["h"]), (400, 180))
        self.assertEqual(geo["zones"], [{"id": "z1", "to": "MES", "rx": 200, "ry": 90}])
        plain = app.preview_geometry("collect", dict(_collection()))
        self.assertIsNone(plain["zones"])                                   # 보내지 않으면 파일의 값(없음)
        self.assertTrue(plain["auto_zones"])
        with Image.open(io.BytesIO(app.collect_preview({**_collection(), "_zones": draft}))) as im:
            self.assertEqual(im.format, "PNG")
        self.assertEqual((self.dir / "layout.json").read_bytes(), before)
        self.assertFalse((self.dir / "collect_layout.json").exists())
        with self.assertRaises(CollectionError):
            app.preview_geometry("collect", {**_collection(), "_zones": {"zones": [{"id": "x"}], "items": {}}})


class TestHwPreviewPack(unittest.TestCase):
    def test_pack_gives_same_boxes_with_one_layout(self):
        """2026-12-02 전사 점검 4단계: 데이터 수집 구성 창이 미리 보기 그림(/api/hw/preview)과 상자(/api/hw/preview/geo)를 따로 물어
        서버가 같은 배치를 두세 번 계산했다. hw_preview_pack 은 배치 한 번으로 그림(줄이지 않음)과 같은 상자를 함께 준다. 파일은 바꾸지 않는다."""
        import base64
        import io
        import json
        import tempfile
        from unittest import mock
        import hw_diagram
        from collection import CollectionError
        from layout_server import App
        from test_hw_diagram import _collection as hw_collection, _project as hw_project
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            hw_project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(hw_collection(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            before = (pdir / "collection.json").read_bytes()
            draft = {**hw_collection(), "upper": ["MES"], "_figure": "group"}
            with mock.patch.object(hw_diagram, "layout_hw", wraps=hw_diagram.layout_hw) as lay:
                r = app.hw_preview_pack(dict(draft))
                packed = lay.call_count
                lay.reset_mock()
                app.hw_preview(dict(draft)); geo = app.preview_geometry("hw", dict(draft))
                apart = lay.call_count
            self.assertTrue(r["ok"])
            self.assertEqual((r["w"], r["h"], r["boxes"]), (geo["w"], geo["h"], geo["boxes"]))
            self.assertLess(packed, apart)
            with Image.open(io.BytesIO(base64.b64decode(r["png"]))) as im:
                self.assertEqual((im.format, im.width), ("PNG", round(r["w"])))   # 줄이지 않는다(창이 맞춰 줄인다)
            self.assertEqual((pdir / "collection.json").read_bytes(), before)
            draft["groups"][0]["collector"] = "없는 설비"
            with self.assertRaises(CollectionError):
                app.hw_preview_pack(draft)


class TestFontCache(unittest.TestCase):
    def test_font_is_opened_once_per_size_and_thread(self):
        """2026-12-02 전사 점검 4단계: 배치 계산 시간의 약 30%가 글꼴 열기였다. (경로, 크기)마다 스레드별로 한 번만 연다.
        다른 스레드는 따로 연다(한 글꼴 객체를 여러 스레드가 함께 쓰지 않게)."""
        import threading
        from unittest import mock
        import diagrams
        from PIL import ImageFont
        with mock.patch.object(ImageFont, "truetype", wraps=ImageFont.truetype) as tt:
            f1, f2 = diagrams._font(diagrams.FONT_B, 13.2), diagrams._font(diagrams.FONT_B, 12.8)
            self.assertIs(f1, f2)                                   # 반올림한 크기가 같으면 같은 객체
            self.assertIsNot(diagrams._font(diagrams.FONT_B, 14), f1)
            other = []
            t = threading.Thread(target=lambda: other.append(diagrams._font(diagrams.FONT_B, 13)))
            t.start(); t.join()
            self.assertIsNot(other[0], f1)
            opened = [c.args[1] for c in tt.call_args_list]
            self.assertLessEqual(opened.count(13), 2)                # 이 스레드와 다른 스레드에서 한 번씩(먼저 연 것이 있으면 더 적다)


if __name__ == "__main__":
    unittest.main()
