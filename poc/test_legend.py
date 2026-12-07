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
from legend import LEGEND_DEFAULTS, detect_legend_style, legend_items, legend_style, normalize_legend_style, render_legend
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


    def test_title_is_bracketed_and_small(self):
        # 2026-12-04 사용자 요청: 제목은 "범례"가 아니라 "[범례]"이고, 글자는 기획팀 문서의 범례처럼 그림 너비의 5% 남짓이다.
        # 전에는 제목 칸 높이의 62%(750 너비에서 글자 높이 54화소, 7%)로 그려 문서에서 절 제목의 두 배 넘게 보였다
        from legend import LEGEND_TITLE
        self.assertEqual(LEGEND_TITLE, "[범례]")
        for w, h in ((750, 646), (1500, 1292)):
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "legend.png"
                render_legend(_project(), str(out), size=(w, h))
                with Image.open(out) as im:
                    box = im.convert("L").crop((0, 0, int(w * 0.4), int(h * 0.14))).point(lambda v: 255 if v < 128 else 0)
                    x0, y0, x1, y1 = box.getbbox()
            self.assertTrue(0.045 * w <= y1 - y0 <= 0.062 * w, (w, y1 - y0))
            self.assertLess(x1 - x0, 0.22 * w, (w, x1 - x0))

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
        self.assertIn("VPN 라우터(신규): 설비 표는 1대인데 설치 위치도에는 0대입니다", check_layout(prj, {"items": []}))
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

    def test_kind_mark_can_be_left_out(self):
        """2026-12-04 사용자 요청: 오른쪽 위 신규·기존 표시(● 신규도입장비 ● 기존 장비)를 넣을지 고른다. 빼면 그 상자를 그리지 않는다."""
        prj = _project()
        self.assertTrue(legend_style(prj)["kind_mark"])                     # 기본은 넣는다
        gray = lambda im: sum(1 for c in im.crop((375, 0, 750, 90)).getdata() if c == (0x7F, 0x7F, 0x7F))   # noqa: E731 상자 테두리
        self.assertGreater(gray(self.render(prj)), 50)
        prj.legend = {"kind_mark": False}
        self.assertEqual(gray(self.render(prj)), 0)
        self.assertEqual(normalize_legend_style({"kind_mark": False}), {"kind_mark": False})
        self.assertEqual(normalize_legend_style({"kind_mark": True}), {})   # 기본값은 적지 않는다

    def test_style_defaults_and_bad_saved_value(self):
        prj = _project()
        prj.legend = {"columns": 3, "header": "빨강", "qty_space": True}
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
                    {"legend": {"header": "#12345"}}, {"legend": {"columns": 3}}):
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


def _plan_hwpx(path: Path, picture: bytes) -> None:
    """범례 그림 하나(설명문의 원본 그림 이름이 '범례.png')만 든 작은 HWPX."""
    import zipfile
    from hwpx_doc import NS
    pic = ('<hp:pic id="1"><hp:shapeComment>원본 그림의 이름: 범례.png</hp:shapeComment>'
           '<hc:img binaryItemIDRef="image1"/></hp:pic>')
    sec = (f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="{NS["hp"]}" xmlns:hc="{NS["hc"]}">'
           f'<hp:p><hp:run>{pic}</hp:run></hp:p></hs:sec>')
    hpf = (f'<opf:package xmlns:opf="{NS["opf"]}"><opf:manifest><opf:item id="image1" href="BinData/image1.png" '
           'media-type="image/png" isEmbeded="1"/></opf:manifest></opf:package>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Contents/content.hpf", hpf)
        z.writestr("Contents/section0.xml", sec)
        z.writestr("BinData/image1.png", picture)


class TestPlanLegendStored(unittest.TestCase):
    """2026-12-04 사용자 요청: 범례 창의 '문서의 범례'는 사업계획서 버전을 등록할 때 찾아 저장해 두고 띄우기만 한다
    (전에는 창을 열 때마다 문서를 열어 그림을 찾고 모양을 짐작해 오래 걸렸다)."""

    def setUp(self):
        from workspace import add_plan
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        prj = _project()
        prj.legend = {"header": "#3D7A3D"}
        with tempfile.TemporaryDirectory() as tmp:
            render_legend(prj, str(Path(tmp) / "l.png"))
            self.png = (Path(tmp) / "l.png").read_bytes()
        src = self.dir / "src.hwpx"
        _plan_hwpx(src, self.png)
        self.pid = add_plan(self.dir, "v1.0", "plan.hwpx", src.read_bytes())["id"]

    def tearDown(self):
        self._tmp.cleanup()

    def test_registered_plan_legend_is_read_without_opening_document(self):
        from unittest import mock
        from layout_server import prepare_plan
        from legend import plan_legend_image, read_plan_legend
        prepare_plan(self.dir, self.pid, False)                            # 등록하면 뒤에서 하는 일
        self.assertTrue((self.dir / "plans" / f"{self.pid}.legend.json").is_file())
        opened = AssertionError("문서를 열었습니다")
        with mock.patch("form_config.open_doc", side_effect=opened), mock.patch("hwpx_doc.HwpxDoc", side_effect=opened):
            got = read_plan_legend(self.dir, self.pid)
            img = plan_legend_image(self.dir, self.pid, "BinData/image1.png")
        self.assertEqual((got["ok"], got["href"], got["how"]), (True, "BinData/image1.png", "원본 이름"))
        self.assertEqual(got["style"]["columns"], 1)
        self.assertEqual(img, self.png)
        self.assertIsNone(plan_legend_image(self.dir, self.pid, "BinData/other.png"))   # 다른 그림은 문서에서 꺼낸다

    def test_made_on_first_open_and_remade_when_document_changes(self):
        from legend import cached_plan_legend, read_plan_legend
        from workspace import delete_plan
        self.assertIsNone(cached_plan_legend(self.dir, self.pid))           # 이 기능 전에 등록한 버전: 처음 열 때 만든다
        self.assertTrue(read_plan_legend(self.dir, self.pid)["ok"])
        self.assertIsNotNone(cached_plan_legend(self.dir, self.pid))
        _plan_hwpx(self.dir / "plans" / f"{self.pid}.hwpx", self.png + b"\0" * 10)   # 문서 파일이 바뀌면 다시 만든다
        self.assertIsNone(cached_plan_legend(self.dir, self.pid))
        self.assertTrue(read_plan_legend(self.dir, self.pid)["ok"])
        delete_plan(self.dir, self.pid)                                    # 버전을 지우면 저장한 범례도 휴지통으로
        self.assertEqual(list((self.dir / "plans").glob(f"{self.pid}.legend.*")), [])

    def test_plan_in_company_folder_without_plans_folder(self):
        """plans.json 이 없으면 고객사 폴더 바로 아래의 .hwpx 를 버전으로 본다(plans 폴더가 없다). 그때도 저장한다(브라우저 점검에서 찾음)."""
        from legend import cached_plan_legend, read_plan_legend
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _plan_hwpx(pdir / "plan_v5.hwpx", self.png)
            self.assertTrue(read_plan_legend(pdir, "p1")["ok"])
            self.assertIsNotNone(cached_plan_legend(pdir, "p1"))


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
