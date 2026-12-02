"""업체 단위 설비 번호(범례 순서), 범례 포함 여부, 범례 모양 테스트.

실행: python -m unittest test_legend   (poc 폴더에서)
설계: docs/hw_diagram_legend_plan.md 4장
"""
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import Equipment, Project, is_red
from layout import check_layout, validate_layout
from legend import LEGEND_DEFAULTS, detect_legend_style, legend_items, legend_style, render_legend
from master_edit import MasterError, list_backups, set_legend

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _project() -> Project:
    return Project("테스트", "사업", ["침지"], [
        Equipment("col", "데이터 수집장치", qty_new={"침지": 2}, qty_existing={"침지": 1}),
        Equipment("pc", "PC", qty_existing={"침지": 3}),                       # 기존만
        Equipment("tab", "태블릿 PC", qty_new={"침지": 1}),
        Equipment("zero", "수량 없는 설비"),
        Equipment("vpn", "VPN 라우터", qty_new={"-": 1}, cost_type="NW"),
        Equipment("lan", "LAN 배선 공사", qty_new={"-": 1}, cost_type="NW"),
    ])


def _ids(prj: Project) -> list[str]:
    return [e.id for e in legend_items(prj)]


class TestLegendScale(unittest.TestCase):
    def test_text_grows_with_picture_size(self):
        # 문서의 범례 그림이 크면(토백이젓갈 1482, 서광테크 3850 화소) 글자 크기 상한이 고정값이라 글자가 아주 작게 그려졌다
        # (2026-11-24 한글 PDF 확인). 그림을 4배로 키우면 설비명 칸의 글자 화소도 넓이에 비례해(16배 안팎) 늘어야 한다
        def ink(scale: int) -> int:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "legend.png"
                render_legend(_project(), str(out), size=(750 * scale, 646 * scale))
                with Image.open(out) as im:
                    box = im.convert("L").crop((int(750 * scale * 0.14), int(646 * scale * 0.24), int(750 * scale * 0.48), 646 * scale))
                    return sum(1 for v in box.getdata() if v < 80)
        small, big = ink(1), ink(4)
        self.assertGreater(small, 0)
        self.assertGreater(big / small, 10, (small, big))


    def test_long_name_stays_in_its_column(self):
        # 2단 범례에서 긴 설비명("스마트 대용량 충진기")이 번호 칸으로 넘쳐 번호 원과 겹쳤다(2026-11-24 토백이젓갈, 한글 PDF 확인)
        prj = _project()
        prj.find("데이터 수집장치").name = "스마트 대용량 충진기 스마트 대용량 충진기"
        prj.legend = {"columns": 2}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "legend.png"
            render_legend(prj, str(out), size=(750, 646))
            with Image.open(out) as im:
                part_w = (750 - int(750 * 0.03)) / 2
                box = im.convert("RGB").crop((0, int(646 * 0.24), int(part_w * 0.15) - 2, 646))     # 왼쪽 표의 NO. 칸(번호 원은 보라·파랑)
                self.assertLess(sum(1 for r, g, b in box.getdata() if max(r, g, b) < 40), 5)     # 고치기 전에는 글자 획이 수백 화소 들어왔다


class TestNumbering(unittest.TestCase):
    def test_default_order_is_master_order_without_new_first(self):
        # 신규·기존을 나누지 않고 기준정보 순서다(2026-11-20 사용자 결정). 기존만 있는 pc 가 신규 tab 보다 앞이다.
        self.assertEqual(_ids(_project()), ["col", "pc", "tab"])          # N/W 항목과 수량 없는 설비는 넣지 않는다

    def test_numbering_order_comes_first_and_rest_follow(self):
        prj = _project()
        prj.numbering = ["pc", "tab"]
        self.assertEqual(_ids(prj), ["pc", "tab", "col"])

    def test_in_legend_adds_network_item_and_drops_hw_item(self):
        prj = _project()
        prj.find("VPN 라우터").in_legend = True
        prj.find("태블릿 PC").in_legend = False
        self.assertEqual(_ids(prj), ["col", "pc", "vpn"])

    def test_layout_follows_legend(self):
        prj = _project()
        item = {"eq": "vpn", "kind": "new", "x": 1, "y": 1}
        self.assertTrue(validate_layout({"items": [item]}, prj))          # 범례에 없는 N/W 항목은 놓을 수 없다
        prj.find("VPN 라우터").in_legend = True
        self.assertEqual(validate_layout({"items": [item]}, prj), [])
        self.assertIn("VPN 라우터(신규): 설비 표는 1대인데 설치 위치도에는 0대입니다. 1대를 더 배치하십시오", check_layout(prj, {"items": []}))
        self.assertFalse(any("LAN" in m for m in check_layout(prj, {"items": []})))


class TestLegendPicture(unittest.TestCase):
    def render(self, prj: Project) -> Image.Image:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "l.png"
            render_legend(prj, str(out))
            with Image.open(out) as im:
                return im.convert("RGB")

    def test_qty_space_and_labels(self):
        e = _project().find("데이터 수집장치")
        self.assertEqual((e.qty_label(), e.qty_label(True)), ("2(1)", "2 (1)"))
        self.assertEqual(_project().find("PC").qty_label(True), "(3)")

    def test_detect_reads_back_header_color_and_columns(self):
        """기본 모양과 2단·하늘색 모양을 그린 뒤 그림에서 머리줄 색과 단 수를 다시 읽는다(업체 양식을 따르는 제안값)."""
        prj = _project()
        buf = io.BytesIO()
        self.render(prj).save(buf, "PNG")
        self.assertEqual(detect_legend_style(buf.getvalue())["columns"], 1)
        prj.legend = {"columns": 2, "header": "#5B9BD5", "badge": "single"}
        im = self.render(prj)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        got = detect_legend_style(buf.getvalue())
        self.assertEqual(got["columns"], 2)
        self.assertTrue(all(abs(int(got["header"][i:i + 2], 16) - int("5B9BD5"[i - 1:i + 1], 16)) <= 12 for i in (1, 3, 5)), got)
        self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in set(im.resize((150, 130)).getdata())))

    def test_detect_transparent_document_legend_takes_frame(self):
        """문서 범례(투명 바탕, 초록 머리줄, 회색 줄 두 가지, 열 구분선)의 모양을 그대로 가져온다. 투명 바탕을 검정으로 읽어
        머리줄을 #040404 로 잡던 문제의 회귀 시험(풀잎라인 v5.0, 2026-11-24)."""
        from PIL import ImageDraw
        im = Image.new("RGBA", (750, 646), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.text((25, 20), "범례", fill="#000000")
        d.rectangle([25, 108, 724, 159], fill="#3D7A3D")
        for i in range(5):
            y0 = 160 + i * 92
            d.rectangle([25, y0, 724, y0 + 91], fill="#C8C8C8" if i % 2 == 0 else "#DCDCDC")
            d.ellipse([60, y0 + 30, 90, y0 + 60], fill="#E00000")                   # 문서의 빨간 번호 원(가져오지 않는다)
        for x in (120, 350, 438):
            d.line([x, 108, x, 619], fill="#949494", width=1)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        got = detect_legend_style(buf.getvalue())
        self.assertEqual((got["columns"], got["header"]), (1, "#3D7A3D"))
        fr = got["frame"]
        self.assertEqual((fr["rows"], fr["line"]), (["#C8C8C8", "#DCDCDC"], "#949494"))
        for a, b in zip(fr["cols"], ((120 - 25) / 700, (350 - 25) / 700, (438 - 25) / 700)):
            self.assertAlmostEqual(a, b, delta=0.01)
        self.assertAlmostEqual(fr["box"][1], 108 / 646, delta=0.01)
        prj = _project()
        prj.legend = {"header": got["header"], "frame": fr}
        out = self.render(prj)
        self.assertEqual(out.getpixel((700, 130)), (0x3D, 0x7A, 0x3D))                # 같은 자리에 같은 머리줄 색
        self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in set(out.resize((150, 130)).getdata())))

    def test_style_defaults_and_bad_saved_value(self):
        prj = _project()
        prj.legend = {"columns": 3, "header": "#FF0000", "qty_space": True}
        st = legend_style(prj)                                             # 잘못된 값은 기본값을 쓴다
        self.assertEqual((st["columns"], st["header"], st["qty_space"]), (1, LEGEND_DEFAULTS["header"], True))


class TestSetLegend(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        _project().save(self.dir / "project.json")
        (self.dir / "overrides.json").write_text(json.dumps({
            "company": "테스트", "business": "사업", "processes": ["침지"], "quotes": [],
            "equipment": {}, "network": [{"id": "vpn", "name": "VPN 라우터", "unit_price": 1},
                                         {"id": "lan", "name": "LAN 배선 공사", "unit_price": 1}]}, ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [],
                                                          "items": [{"eq": "tab", "kind": "new", "x": 1, "y": 1}]}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_saved_to_master_and_overrides_with_backup(self):
        set_legend(self.dir, {"numbering": ["vpn", "pc"], "in_legend": {"vpn": True, "col": True},
                              "legend": {"columns": 2, "header": "#5B9BD5", "qty_space": False}})
        prj = Project.load(self.dir / "project.json")
        self.assertEqual(_ids(prj), ["vpn", "pc", "col", "tab"])
        self.assertEqual((prj.find("VPN 라우터").in_legend, prj.find("데이터 수집장치").in_legend), (True, None))   # 기본값은 적지 않는다
        self.assertEqual(prj.legend, {"columns": 2, "header": "#5B9BD5"})
        ov = json.loads((self.dir / "overrides.json").read_text(encoding="utf-8"))
        self.assertEqual((ov["numbering"], ov["legend"], ov["network"][0]["in_legend"]), (["vpn", "pc"], prj.legend, True))
        self.assertNotIn("in_legend", ov["network"][1])
        self.assertEqual(list_backups(self.dir)[0]["reason"], "범례 설정")

    def test_rejects_bad_input_and_placed_item(self):
        for bad in ({"numbering": ["없음"]}, {"numbering": ["pc", "pc"]}, {"in_legend": {"pc": "예"}},
                    {"legend": {"header": "#FF0000"}}, {"legend": {"columns": 3}}):
            with self.assertRaises(MasterError):
                set_legend(self.dir, bad)
        with self.assertRaisesRegex(MasterError, "도면에 배치된 설비는 범례에서 제외할 수 없습니다"):
            set_legend(self.dir, {"in_legend": {"tab": False}})

    @unittest.skipUnless((SAMPLES / "catalog_equipment_spec.xlsx").exists(), "설비규격 파일이 없으면 건너뛴다")
    def test_master_rebuild_keeps_legend_settings(self):
        from p1_build_master import build
        ov = json.loads((self.dir / "overrides.json").read_text(encoding="utf-8"))
        ov["added"] = [{"id": "eq_1", "name": "바코드 스캐너", "qty_new": {"침지": 1}, "in_legend": False}]
        ov["network"][0]["in_legend"] = True
        ov["numbering"], ov["legend"] = ["vpn"], {"qty_space": True}
        (self.dir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
        prj = build(self.dir, str(SAMPLES / "catalog_equipment_spec.xlsx"))
        self.assertEqual(_ids(prj), ["vpn"])                               # 바코드 스캐너는 범례에서 뺐다
        self.assertEqual(prj.legend, {"qty_space": True})


class TestServer(TestSetLegend):
    def test_state_order_preview_and_errors(self):
        from layout_server import App
        app = App(self.dir)
        self.assertTrue(app.save_legend({"numbering": ["pc"]})["ok"])
        st = app.state()
        self.assertEqual([e["id"] for e in st["equipment"]][:3], ["pc", "col", "tab"])   # 목록은 번호 순서다
        self.assertEqual([e["number"] for e in st["equipment"]][:3], [1, 2, 3])
        self.assertIn({"id": "vpn", "name": "VPN 라우터", "nw": True, "in_legend": False, "qty": "1", "number": None}, st["legend_all"])
        with Image.open(io.BytesIO(app.legend_png({"legend": {"columns": 2}}))) as im:
            self.assertEqual(im.format, "PNG")
        bad = app.save_legend({"in_legend": {"tab": False}})
        self.assertFalse(bad["ok"])
        self.assertIn("도면에 배치된 설비", bad["errors"][0])


PULIP = SAMPLES / "pulip"


@unittest.skipUnless((PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists(),
                     "samples/pulip 의 풀잎라인 v5.0 사업계획서가 있어야 합니다")
class TestLegendSharedPicture(unittest.TestCase):
    def test_cropped_legend_copy_in_271_shows_whole_legend(self):
        """회귀(2026-11-30 풀잎라인 v5.0 반영 결과 한글 PDF 41쪽): 2.7.1 의 범례는 2.3 범례와 같은 그림 파일을 쓰고 위쪽을 잘라
        보이게 해 두었다. 범례를 다시 그리면 2.7.1 에서 '범례' 제목 윗부분이 잘렸다. 그 틀도 그림 전체를 비율대로 보인다."""
        from hwpx_doc import NS, HwpxDoc
        from legend import apply_legend, find_legend_picture
        doc = HwpxDoc(str(PULIP / "plan_v5.hwpx"))
        _, _, href, _ = find_legend_picture(doc)
        copy_ = doc.pictures_in_section("2.7.1")[1][0]
        self.assertEqual(doc.pictures_in_section("2.7.1")[1][2], href)      # 2.3 범례와 같은 그림 파일
        old_w, old_h = (int(copy_.find("hp:sz", NS).get(k)) for k in ("width", "height"))
        self.assertNotEqual(copy_.find("hp:imgClip", NS).get("top"), "0")   # 문서 작성자가 위쪽을 잘라 두었다
        apply_legend(doc, Project.load(PULIP / "project_fixture.json"))
        with Image.open(io.BytesIO(doc.data[href])) as im:
            px_w, px_h = im.size
        clip, dim = copy_.find("hp:imgClip", NS), copy_.find("hp:imgDim", NS)
        self.assertEqual((clip.get("left"), clip.get("top")), ("0", "0"))
        self.assertEqual((clip.get("right"), clip.get("bottom")), (dim.get("dimwidth"), dim.get("dimheight")))
        w, h = (int(copy_.find("hp:sz", NS).get(k)) for k in ("width", "height"))
        self.assertAlmostEqual(h / w, px_h / px_w, places=3)
        self.assertLessEqual(w, old_w)                                      # 원래 자리 안(같은 쪽에 남는다)
        self.assertLessEqual(h, old_h)


if __name__ == "__main__":
    unittest.main()
