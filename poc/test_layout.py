"""설치 위치도 배치(layout) 테스트.

실행: python -m unittest test_layout   (poc 폴더에서)
"""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from bpa import _without_layout_section
from equipment import EXISTING_COLOR, NEW_COLORS, Equipment, Project
from layout import (card_size, check_layout, counts, default_elements, draw_element, drop_anchors,
                    element_boxes, elements_of, fit_into, load_layout, margins, canvas_bounds,
                    render_layout, route_of, auto_bends, style_of, upgrade_layout, validate_layout)


def _project():
    return Project("테스트", "사업", ["침지", "사무실"], [
        Equipment("col", "데이터 수집장치", qty_new={"침지": 2}, qty_existing={"침지": 1}),
        Equipment("mon", "관제 모니터", qty_new={"사무실": 1}),
    ])


def _layout():
    return {"drawing": "drawing.png",
            "zones": [{"process": "침지", "x": 0, "y": 0, "w": 100, "h": 100},
                      {"process": "사무실", "x": 200, "y": 0, "w": 100, "h": 100}],
            "items": [{"eq": "col", "kind": "new", "x": 15, "y": 15},     # 숫자원(반지름 14)이 도면 안에 들도록 가장자리에서 15
                      {"eq": "col", "kind": "new", "x": 50, "y": 50},
                      {"eq": "col", "kind": "existing", "x": 20, "y": 20},
                      {"eq": "mon", "kind": "new", "x": 250, "y": 50}]}


class TestLayoutQuantities(unittest.TestCase):
    def test_old_anchor_becomes_install_position_and_card_keeps_place(self):
        """이전 판(x, y 카드 / ax, ay 위치점)은 x, y 설치 위치 / cx, cy 카드로 옮긴다. 설치 위치와 카드 자리가 그대로다."""
        lay = {"items": [{"eq": "col", "kind": "new", "x": 150, "y": 150, "ax": 50, "ay": 60},
                         {"eq": "col", "kind": "new", "x": 10, "y": 20},
                         {"eq": "col", "kind": "new", "x": 30, "y": 40, "ax": None, "ay": None}]}
        self.assertEqual(drop_anchors(lay), 1)
        self.assertEqual(lay["items"][0], {"eq": "col", "kind": "new", "x": 50, "y": 60, "cx": 150, "cy": 150})
        self.assertEqual([(it["x"], it["y"]) for it in lay["items"][1:]], [(10, 20), (30, 40)])
        self.assertFalse(any("ax" in it or "ay" in it or "cx" in it for it in lay["items"][1:]))
        with tempfile.TemporaryDirectory() as tmp:
            old = {"drawing": "drawing.png", "zones": _layout()["zones"],
                   "items": [{"eq": "col", "kind": "new", "x": 150, "y": 150, "ax": 50, "ay": 50}]}
            (Path(tmp) / "layout.json").write_text(json.dumps(old), encoding="utf-8")
            loaded = load_layout(tmp)
        self.assertEqual(loaded["items"], [{"eq": "col", "kind": "new", "x": 50, "y": 50, "cx": 150, "cy": 150}])

    def test_counts_match_master_regardless_of_position(self):
        """공정 구역은 없앴다. 놓인 수(신규·기존)만 마스터 수량 합계와 비교한다. 놓인 자리는 상관없다."""
        lay = _layout()
        self.assertEqual(counts(lay)["col"], {"new": 2, "existing": 1})
        self.assertEqual(check_layout(_project(), lay), [])
        lay["items"].append({"eq": "mon", "kind": "new", "x": 900, "y": 900})      # 어디에 놓든 1대로 센다
        lay["items"].append({"eq": "col", "kind": "new", "x": 30, "y": 30})
        self.assertEqual(check_layout(_project(), lay), ["데이터 수집장치(신규): 설비 표는 2대인데 설치 위치도에는 3대입니다. 1대를 삭제하십시오",
                                                       "관제 모니터(신규): 설비 표는 1대인데 설치 위치도에는 2대입니다. 1대를 삭제하십시오"])
        self.assertEqual(counts([lay, {"items": [{"eq": "col", "kind": "existing", "x": 0, "y": 0}]}])["col"], {"new": 3, "existing": 2})

    def test_validate_rejects_unknown_equipment_and_bad_zone(self):
        """이전 판 공정 구역은 보존만 한다. 공정 이름은 따지지 않고(공정을 뺀 뒤에도 저장되게) 좌표만 확인한다."""
        lay = _layout()
        lay["zones"].append({"process": "없는공정", "x": 0, "y": 0, "w": 5, "h": 5})
        self.assertEqual(validate_layout(lay, _project()), [])
        lay["items"].append({"eq": "nope", "kind": "new", "x": 1, "y": 1})
        lay["zones"].append({"process": "침지", "x": 0, "y": 0, "w": 0, "h": 5})
        errs = validate_layout(lay, _project())
        self.assertEqual(len(errs), 2)

    def test_validate_hidden_card(self):
        """사진 숨김 때 기억한 카드 자리(hidden_card, 2026-11-26)는 {dx, dy, bends?} 이고 그 밖은 받지 않는다."""
        lay = _layout()
        it = lay["items"][0]
        it.update(nocard=True, hidden_card={"dx": 0, "dy": -120, "bends": [[0, -60], [40, -60]]})
        self.assertEqual(validate_layout(lay, _project()), [])
        for bad in ({"dx": 0}, {"dx": "a", "dy": 1}, {"dx": 0, "dy": 0, "bends": [[1]]}, [0, 1]):
            it["hidden_card"] = bad
            self.assertEqual(len(validate_layout(lay, _project())), 1, bad)


class TestLayoutRender(unittest.TestCase):
    def test_render_uses_palette_and_never_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "white").save(Path(tmp) / "drawing.png")
            im = render_layout(_project(), _layout(), tmp, scale=2, color="주황")
        self.assertEqual(im.size, (600, 400))
        colors = {c for _, c in im.getcolors(maxcolors=1_000_000)}
        hex_to_rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))  # noqa: E731
        self.assertIn(hex_to_rgb(NEW_COLORS["주황"]), colors)
        self.assertIn(hex_to_rgb(EXISTING_COLOR), colors)
        self.assertFalse(any(r > 200 and g < 60 and b < 60 for r, g, b in colors), "빨간색이 들어가면 안 됩니다")

    def test_fit_into_keeps_aspect_ratio(self):
        out = fit_into(Image.new("RGB", (400, 100), "black"), (200, 200))
        self.assertEqual(out.size, (200, 200))
        self.assertEqual(out.getpixel((100, 100)), (0, 0, 0))        # 가운데는 그림
        self.assertEqual(out.getpixel((100, 10)), (255, 255, 255))   # 위아래는 흰 여백


class TestCardSizeAndStyle(unittest.TestCase):
    def test_card_size_follows_drawing_width_unless_set(self):
        self.assertEqual(card_size({}, None), 46)
        self.assertEqual(card_size({}, 825), 46)
        self.assertEqual(card_size({}, 300), 46)                 # 작은 도면에서도 기본값보다 작아지지 않는다
        self.assertEqual(card_size({}, 1650), 92)
        self.assertEqual(card_size({"card": 60}, 1650), 60)
        self.assertEqual(card_size({"card": 5}, 1650), 92)       # 범위를 벗어난 값은 쓰지 않는다

    def test_validate_rejects_bad_card(self):
        lay = _layout()
        self.assertEqual(validate_layout({**lay, "card": 80}, _project()), [])
        self.assertEqual(len(validate_layout({**lay, "card": 1000}, _project())), 1)

    def test_auto_card_follows_room_fit(self):
        """'자동' 크기는 자동 배치가 방 크기에 맞춰 정한 표시 지름(fit)보다 크지 않다(2026-11-27 사용자 요청). 사용자가 정한 크기(card)가
        있으면 그것을 쓰고, 지우면(화면의 '자동') 다시 방 맞춤 크기가 된다. 표시 방식마다 지름을 크기로 바꾼다(사진 = 카드 한 변, 그 밖 = 번호 원 지름)."""
        from layout import DOT_R
        self.assertEqual(card_size({"fit": 20}, 1650), round(20 * 46 / (2 * DOT_R)))     # 번호 표시: 번호 원 지름이 20 이 되는 크기
        self.assertEqual(card_size({"fit": 40, "style": "photo"}, 1650), 40)             # 사진 방식: 카드 한 변
        self.assertEqual(card_size({"fit": 200}, 825), 46)                                # 방이 넓으면 도면 너비 기준보다 키우지 않는다
        self.assertEqual(card_size({"fit": 5, "style": "photo"}, 825), 20)               # CARD_MIN 아래로 줄이지 않는다
        self.assertEqual(card_size({"fit": 20, "card": 60}, 1650), 60)                   # 사용자가 정한 크기가 먼저
        lay = _layout()
        self.assertEqual(validate_layout({**lay, "fit": 22.5}, _project()), [])
        self.assertEqual(len(validate_layout({**lay, "fit": -1}, _project())), 1)

    def test_style_values(self):
        self.assertEqual(upgrade_layout({"items": [], "style": "card"})["style"], "card")
        self.assertNotIn("style", upgrade_layout({"items": [], "style": "star"}))       # 모르는 값은 지운다
        self.assertEqual((style_of({}), style_of({"style": "card"})), ("dot", "card"))   # 정하지 않았으면 숫자원
        self.assertEqual(len(validate_layout({**_layout(), "style": "star"}, _project())), 1)

    def test_route_is_orthogonal_by_default_and_uses_given_bends(self):
        it = {"eq": "col", "kind": "new", "x": 100, "y": 200}
        self.assertEqual(route_of(it), [[100, 200], [100, 200]])                     # 카드를 떼지 않았다
        it.update(cx=40, cy=20)
        self.assertEqual(auto_bends(it), [[40, 110], [100, 110]])                    # 세로-가로-세로
        self.assertEqual(route_of(it), [[40, 20], [40, 110], [100, 110], [100, 200]])
        self.assertEqual(auto_bends({**it, "cx": 100}), [])                          # 같은 세로줄이면 꺾지 않는다
        it["bends"] = [[40, 60], [100, 60]]
        self.assertEqual(route_of(it), [[40, 20], [40, 60], [100, 60], [100, 200]])
        self.assertEqual(validate_layout({**_layout(), "items": [it]}, _project()), [])
        for bad in ({"cx": 1}, {"cx": 1, "cy": "가"}, {"bends": [[1, 2, 3]]}, {"bends": [[0, 0]] * 21}):
            with self.subTest(bad):
                self.assertTrue(validate_layout({**_layout(), "items": [{"eq": "col", "kind": "new", "x": 1, "y": 1, **bad}]}, _project()))

    def test_overlapping_leader_segments_draw_as_one_dashed_line(self):
        """지시선 병합(2026-11-20): 같은 줄 위에 겹친 토막은 점선 무늬가 그림 좌표에 맞춰져 한 줄과 똑같이 그려진다.
        전에는 토막마다 시작점에서 무늬가 시작해, 같은 자리에 겹친 두 선이 어긋난 점선 두 줄로 보였다."""
        from PIL import ImageDraw
        from layout import _dashed_axis_line

        def draw(*segs):
            im = Image.new("L", (200, 60), 0)
            d = ImageDraw.Draw(im)
            for a, b in segs:
                _dashed_axis_line(d, a, b, 255, 2, 5)
            return list(im.getdata())

        one = draw(((10, 30), (190, 30)))
        self.assertEqual(draw(((10, 30), (190, 30)), ((37, 30), (190, 30))), one)        # 시작이 다른 토막이 겹쳐도 한 줄
        self.assertEqual(draw(((190, 30), (10, 30))), one)                                # 방향과 관계없다
        self.assertEqual(draw(((10, 30), (100, 30)), ((90, 30), (190, 30))), one)        # 이어 붙인 토막도 한 줄과 같다
        self.assertGreater(sum(1 for v in one if v), 0)

    def test_dot_style_draws_number_dots_only(self):
        """숫자원 방식(기본)은 번호가 든 색 원만 그린다. 설비 그림은 도면에 넣지 않는다."""
        hex_to_rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            Image.new("RGB", (40, 40), "#00B050").save(Path(tmp) / "eq.png")
            prj = _project()
            for e in prj.equipment:
                e.image = str(Path(tmp) / "eq.png")
            dot = render_layout(prj, _layout(), tmp, scale=2)
            same = render_layout(prj, {**_layout(), "style": "dot"}, tmp, scale=2)
        self.assertEqual(dot.tobytes(), same.tobytes())
        self.assertNotIn((0, 176, 80), {c for _, c in dot.getcolors(maxcolors=1_000_000)})   # 설비 그림이 없다
        # 설비 위치 (250,50)·(50,50) 에 신규 색의 점, 점 바깥과 설비가 없는 (150,150) 은 도면 그대로
        self.assertEqual(dot.getpixel((250 * 2 + 20, 50 * 2)), hex_to_rgb(NEW_COLORS["보라"]))
        self.assertEqual(dot.getpixel((250 * 2 + 30, 50 * 2 + 30)), (192, 192, 192))
        self.assertEqual(dot.getpixel((50 * 2 + 20, 50 * 2)), hex_to_rgb(NEW_COLORS["보라"]))
        self.assertEqual(dot.getpixel((150 * 2, 150 * 2)), (192, 192, 192))

    def test_card_style_draws_card_bent_line_and_anchor(self):
        """카드 방식: 카드(설비 그림, 숫자원)를 cx, cy 에, 위치점(색 사각형)을 x, y 에 그리고 가로·세로 점선으로 잇는다."""
        rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))  # noqa: E731
        purple = rgb(NEW_COLORS["보라"])
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            Image.new("RGB", (40, 40), "#00B050").save(Path(tmp) / "eq.png")
            prj = _project()
            for e in prj.equipment:
                e.image = str(Path(tmp) / "eq.png")
            lay = {"drawing": "drawing.png", "zones": [], "style": "card", "elements": [],
                   "items": [{"eq": "col", "kind": "new", "x": 200, "y": 150, "cx": 60, "cy": 40},     # 꺾는 점: (60,95), (200,95)
                             {"eq": "mon", "kind": "new", "x": 250, "y": 40}]}                          # 카드 미포함: 숫자원만
            im = render_layout(prj, lay, tmp, scale=1)
            dot = render_layout(prj, {**lay, "style": "dot"}, tmp, scale=1)
        colors = {c for _, c in im.getcolors(maxcolors=1_000_000)}
        self.assertIn((0, 176, 80), colors)                                   # 카드에 설비 그림이 들어간다
        self.assertEqual(im.getpixel((200, 150)), purple)                     # 위치점
        self.assertEqual(im.getpixel((60 + 15, 40 + 21)), (255, 255, 255))    # 카드 바탕(그림 바깥 아래쪽)
        line = [im.getpixel((x, 95)) for x in range(90, 180)]                 # 가로 토막(y = 95)의 점선
        self.assertGreater(line.count(purple), 20)
        self.assertLess(line.count(purple), 90)
        self.assertEqual(im.getpixel((130, 60)), (192, 192, 192))             # 꺾인 선은 대각선으로 가로지르지 않는다
        self.assertEqual(dot.getpixel((60, 40)), (192, 192, 192))             # 숫자원 방식에는 카드가 없다
        self.assertEqual(dot.getpixel((200 + 8, 150)), purple)                # 숫자원은 설치 위치에
        self.assertEqual(im.getpixel((250 + 8, 40)), purple)                  # 카드 미포함 설비는 카드 방식에서도 숫자원만
        self.assertEqual(im.getpixel((250 + 18, 40 + 18)), (192, 192, 192))   # 그 자리에 카드는 없다

    def test_photo_style_draws_card_at_install_position_without_leader(self):
        """번호+사진(photo, 2026-11-24 사용자 요청): 모든 설비를 설치 자리(x, y)에 카드로 그리고 지시선·위치점은 없다.
        이전 지시선 방식에서 남은 카드 위치(cx, cy)는 쓰지 않는다."""
        from layout import content_boxes
        purple = tuple(int(NEW_COLORS["보라"][i:i + 2], 16) for i in (1, 3, 5))
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            Image.new("RGB", (40, 40), "#00B050").save(Path(tmp) / "eq.png")
            prj = _project()
            for e in prj.equipment:
                e.image = str(Path(tmp) / "eq.png")
            lay = {"drawing": "drawing.png", "zones": [], "style": "photo", "elements": [],
                   "items": [{"eq": "col", "kind": "new", "x": 200, "y": 150, "cx": 20, "cy": 180},
                             {"eq": "mon", "kind": "new", "x": 80, "y": 60}]}
            im = render_layout(prj, lay, tmp, scale=1)
        self.assertEqual(validate_layout(lay, prj), [])
        self.assertEqual(im.getpixel((200 + 3, 150 + 3)), (0, 176, 80))      # 설치 자리에 카드(설비 그림)
        self.assertEqual(im.getpixel((80 + 3, 60 + 3)), (0, 176, 80))        # 카드 미포함 표시가 없어도 카드로 그린다
        self.assertEqual(im.getpixel((20, 180)), (192, 192, 192))            # 남은 카드 위치(cx, cy)에는 아무것도 없다
        line = [im.getpixel((x, 95)) for x in range(90, 180)]
        self.assertEqual(line.count(purple), 0)                              # 지시선이 없다
        boxes = content_boxes(prj, lay, 300)
        self.assertEqual(len(boxes), 2)                                      # 카드 둘(지시선·위치점 상자 없음)
        self.assertTrue(all(abs((b[0] + b[2]) / 2 - 200) < 3 or abs((b[0] + b[2]) / 2 - 80) < 3 for b in boxes))

    def test_leader_shape_dash_or_solid(self):
        """지시선 모양(2026-11-20 사용자 요청): 정하지 않았으면 점선, solid 이면 끊김 없는 직선. 모르는 값은 거부하거나 지운다."""
        from layout import leader_of
        purple = tuple(int(NEW_COLORS["보라"][i:i + 2], 16) for i in (1, 3, 5))
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            prj = _project()
            lay = {"drawing": "drawing.png", "zones": [], "style": "card", "elements": [],
                   "items": [{"eq": "col", "kind": "new", "x": 200, "y": 150, "cx": 60, "cy": 40}]}    # 가로 토막 y = 95
            dash = render_layout(prj, lay, tmp, scale=1)
            same = render_layout(prj, {**lay, "leader": "dash"}, tmp, scale=1)
            solid = render_layout(prj, {**lay, "leader": "solid"}, tmp, scale=1)
        self.assertEqual(dash.tobytes(), same.tobytes())                       # 기본값은 점선
        row = lambda im: [im.getpixel((x, 95)) for x in range(90, 180)]      # noqa: E731
        self.assertLess(row(dash).count(purple), 90)
        self.assertEqual(row(solid).count(purple), 90)                         # 직선은 끊기지 않는다
        self.assertEqual(solid.getpixel((130, 60)), (192, 192, 192))           # 직선도 가로·세로로만 꺾는다
        self.assertEqual((leader_of({}), leader_of({"leader": "solid"}), leader_of({"leader": "x"})), ("dash", "solid", "dash"))
        self.assertNotIn("leader", upgrade_layout({"items": [], "leader": "wave"}))
        self.assertEqual(validate_layout({**_layout(), "leader": "solid"}, _project()), [])
        self.assertEqual(len(validate_layout({**_layout(), "leader": "wave"}, _project())), 1)

    def test_canvas_grows_to_hold_things_placed_outside_the_drawing(self):
        """도면 밖에 놓은 숫자원·카드·요소가 잘리지 않도록 그림 영역을 넓힌다(넓힌 쪽은 표시 크기의 8/46 만큼 더 둔다)."""
        prj, size = _project(), (300, 200)
        inside = {"drawing": "drawing.png", "zones": [], "elements": [], "items": [{"eq": "col", "kind": "new", "x": 50, "y": 50}]}
        self.assertEqual(canvas_bounds(prj, inside, size), [0, 0, 300, 200])
        self.assertEqual(canvas_bounds(prj, {**inside, "margin": {"top": 30}}, size), [0, -30, 300, 200])
        left = {**inside, "items": [{"eq": "col", "kind": "new", "x": -40, "y": 50}]}          # 숫자원 반지름 13 + 1
        self.assertEqual(canvas_bounds(prj, left, size), [-40 - 14 - 8, 0, 300, 200])
        card = {**inside, "style": "card", "items": [{"eq": "col", "kind": "new", "x": 50, "y": 50, "cx": 50, "cy": -60}]}
        self.assertEqual(canvas_bounds(prj, card, size), [0, -60 - 23 - 2 - 8, 300, 200])        # 카드 위쪽 끝과 숫자원
        self.assertEqual(canvas_bounds(prj, {**card, "style": "dot"}, size), [0, 0, 300, 200])  # 숫자원 방식에는 카드가 없다
        text = {**inside, "elements": [{"type": "text", "x": 280, "y": 10, "size": 20, "text": "오른쪽 밖으로 나가는 제목"}]}
        self.assertGreater(canvas_bounds(prj, text, size)[2], 300)
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", size, "#C0C0C0").save(Path(tmp) / "drawing.png")
            im = render_layout(prj, left, tmp, scale=1)
        self.assertEqual(im.size, (300 + 62, 200))
        self.assertEqual(im.getpixel((62 - 40 + 8, 50)), (NEW_COLORS["보라"] and tuple(int(NEW_COLORS["보라"][i:i + 2], 16) for i in (1, 3, 5))))
        self.assertEqual(im.getpixel((62 + 5, 5)), (192, 192, 192))           # 도면은 넓힌 만큼 오른쪽으로 밀린다
        self.assertEqual(im.getpixel((5, 5)), (255, 255, 255))                # 넓힌 곳은 흰 바탕

    def test_larger_size_draws_larger_dots(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            small = render_layout(_project(), _layout(), tmp, scale=1)
            big = render_layout(_project(), {**_layout(), "card": 92}, tmp, scale=1)
        at = (250 + 20, 50)                                       # 점 가운데에서 오른쪽으로 20: 큰 점(반지름 26) 안, 작은 점(13) 밖
        self.assertEqual(small.getpixel(at), (192, 192, 192))
        self.assertNotEqual(big.getpixel(at), (192, 192, 192))


class TestElementsAndMargin(unittest.TestCase):
    """꾸밈 요소(글자, 색 설명 상자, 설치 장비 목록)와 여백."""
    NEW, OLD = NEW_COLORS["보라"], EXISTING_COLOR

    def test_layout_without_elements_gets_a_key_box(self):
        self.assertEqual(elements_of({}), default_elements(46))
        self.assertEqual(default_elements(92), [{"type": "key", "x": 12, "y": 12, "size": 22}])
        self.assertEqual(elements_of({"elements": []}), [])                 # 지운 것은 지운 대로 둔다
        self.assertEqual(margins({}), (0, 0, 0, 0))
        self.assertEqual(margins({"margin": {"top": 60, "bottom": 90}}), (60, 0, 90, 0))

    def test_text_element_grows_with_text_and_size(self):
        draw = lambda el: draw_element(_project(), el, self.NEW, self.OLD, 1)   # noqa: E731
        key_dot = draw_element(_project(), {"type": "key", "size": 20}, self.NEW, self.OLD, 1)
        key_card = draw_element(_project(), {"type": "key", "size": 20}, self.NEW, self.OLD, 1, style="card")
        self.assertGreater(key_card.width, key_dot.width)                     # 카드 방식의 색 설명은 점선 상자로 표시한다
        short = draw({"type": "text", "size": 20, "text": "위치도"})
        long = draw({"type": "text", "size": 20, "text": "주요 장비 설치 위치도"})
        big = draw({"type": "text", "size": 40, "text": "위치도"})
        self.assertGreater(long.width, short.width)
        self.assertEqual(long.height, short.height)
        self.assertGreater(big.height, short.height)
        self.assertEqual(short.getpixel((0, 0))[3], 0)                       # 바탕은 투명

    def test_key_box_marks_use_colors(self):
        hex_to_rgba = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) + (255,)   # noqa: E731
        dot = draw_element(_project(), {"type": "key", "size": 20}, self.NEW, self.OLD, 1)
        colors = {c for _, c in dot.getcolors(maxcolors=100000)}
        self.assertIn(hex_to_rgba(self.NEW), colors)
        self.assertIn(hex_to_rgba(self.OLD), colors)
        self.assertFalse(any(r > 200 and g < 60 and b < 60 for r, g, b, a in colors if a))

    def test_list_wraps_within_width_and_follows_legend_order(self):
        prj = _project()
        wide = draw_element(prj, {"type": "list", "size": 12, "w": 600}, self.NEW, self.OLD, 1)
        narrow = draw_element(prj, {"type": "list", "size": 12, "w": 120}, self.NEW, self.OLD, 1)
        untitled = draw_element(prj, {"type": "list", "size": 12, "w": 600, "text": ""}, self.NEW, self.OLD, 1)
        self.assertEqual((wide.width, narrow.width), (600, 120))
        self.assertGreater(narrow.height, wide.height)                       # 좁으면 줄이 늘어난다
        self.assertLess(untitled.height, wide.height)                        # 제목을 비우면 제목 줄이 없다

    def test_boxes_keep_signature_when_only_position_changes(self):
        prj = _project()
        lay = {"elements": [{"type": "text", "x": 1, "y": 2, "size": 20, "text": "가"}]}
        a = element_boxes(prj, lay)[0]
        lay["elements"][0].update(x=300, y=-40)
        b = element_boxes(prj, lay)[0]
        lay["elements"][0]["text"] = "가나"
        c = element_boxes(prj, lay)[0]
        self.assertEqual(a, b)
        self.assertNotEqual(a["sig"], c["sig"])
        self.assertGreater(c["w"], a["w"])

    def test_render_includes_margins_and_shifts_drawing(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            lay = {**_layout(), "elements": [], "margin": {"top": 40, "right": 10, "bottom": 60, "left": 20}}
            im = render_layout(_project(), lay, tmp, scale=2)
        self.assertEqual(im.size, ((300 + 30) * 2, (200 + 100) * 2))
        self.assertEqual(im.getpixel((5, 5)), (255, 255, 255))               # 여백은 흰색
        self.assertEqual(im.getpixel((20 * 2 + 4, 40 * 2 + 190 * 2)), (192, 192, 192))   # 도면은 여백만큼 밀린다
        self.assertEqual(im.getpixel((im.width - 5, im.height - 5)), (255, 255, 255))

    def test_render_draws_elements_where_placed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "#C0C0C0").save(Path(tmp) / "drawing.png")
            base = {**_layout(), "items": [], "margin": {"top": 50, "right": 0, "bottom": 0, "left": 0}}
            none = render_layout(_project(), {**base, "elements": []}, tmp, scale=1)
            titled = render_layout(_project(), {**base, "elements": [{"type": "text", "x": 10, "y": -40, "size": 20, "text": "제목"}]}, tmp, scale=1)
        box = (10, 10, 120, 40)                                              # 위 여백 안의 제목 자리
        self.assertEqual(set(none.crop(box).getdata()), {(255, 255, 255)})
        self.assertGreater(len(set(titled.crop(box).getdata())), 1)
        self.assertEqual(titled.crop((0, 50, 300, 250)).tobytes(), none.crop((0, 50, 300, 250)).tobytes())   # 도면 쪽은 같다

    def test_image_at_the_edge_does_not_break_render(self):
        """회귀: 그림 영역 밖으로 조금 나가는 그림(요소, 이전의 설비 그림)을 겹쳐 그리면 실패했다."""
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (300, 200), "white").save(Path(tmp) / "drawing.png")
            Image.new("RGB", (30, 30), "#00B050").save(Path(tmp) / "eq.png")
            prj = _project()
            prj.equipment[0].image = str(Path(tmp) / "eq.png")
            lay = {"drawing": "drawing.png", "zones": [], "items": [{"eq": "col", "kind": "new", "x": 0, "y": 0}],
                   "elements": [{"type": "text", "x": 280, "y": 190, "size": 20, "text": "가장자리"}]}
            im = render_layout(prj, lay, tmp, scale=1)
        self.assertTrue(im.size[0] > 300 and im.size[1] > 200)               # 밖으로 나간 것을 담도록 넓어진다

    def test_validate_rejects_bad_elements_and_margin(self):
        ok = {**_layout(), "margin": {"top": 10}, "elements": [{"type": "list", "x": 0, "y": 0, "size": 12, "w": 300}]}
        self.assertEqual(validate_layout(ok, _project()), [])
        for bad in ({"margin": {"top": -1}}, {"margin": {"top": 99999}}, {"margin": "넓게"},
                    {"elements": [{"type": "star", "x": 0, "y": 0, "size": 12}]},
                    {"elements": [{"type": "text", "x": "가", "y": 0, "size": 12}]},
                    {"elements": [{"type": "text", "x": 0, "y": 0, "size": 9999}]},
                    {"elements": [{"type": "list", "x": 0, "y": 0, "size": 12}]},
                    {"elements": [{"type": "key", "x": 0, "y": 0, "size": 12}] * 31}):
            with self.subTest(bad):
                self.assertTrue(validate_layout({**_layout(), **bad}, _project()))

class TestNotes(unittest.TestCase):
    def test_layout_section_removed_from_picture_note(self):
        from text_sync import PICTURE_NOTE
        notes = [PICTURE_NOTE + ": 2.1 HW 구성도; 2.3 주요 장비 설치 위치도; 2.8 표준연계", "다른 알림"]
        self.assertEqual(_without_layout_section(notes), [PICTURE_NOTE + ": 2.1 HW 구성도; 2.8 표준연계", "다른 알림"])


if __name__ == "__main__":
    unittest.main()
