"""수집 구성(collection.json)과 그로 그리는 2.1 HW 구성도·2.7.1 데이터 집계 포인트 그림, 문서 대조 테스트.

실행: python -m unittest test_collection   (poc 폴더에서)
통합 테스트는 samples/pulip 의 plan_v5.hwpx, project_fixture.json, collection_fixture.json 이 있을 때만 실행된다.
"""
import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from collection import (CollectionError, check_collection, check_collection_doc, check_input, free_names, group_label,
                        load_collection, missing_parts, normalize, save_collection, save_input, set_picture, validate)
from diagrams import HW_TAG, picture_of, render_hw, render_hw_fit
from equipment import Equipment, Project, is_red
from layout import drop_collect_view, load_layout, validate_layout

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PULIP = SAMPLES / "pulip"
G02X_SPEC = "- 게이트웨이 : cMT-G02X"


def _project(spec: str = G02X_SPEC) -> Project:
    return Project("테스트", "사업", ["침지", "포장"], [
        Equipment("col", "데이터 수집장치", spec=spec, qty_new={"침지": 2}, qty_existing={"침지": 1}),
        Equipment("feeder", "콩 자동 투입기", qty_new={"침지": 1}),
        Equipment("tab", "태블릿 PC", qty_new={"침지": 1}),
        Equipment("mon", "관제 모니터", qty_new={"포장": 1}),
    ])


def _collection() -> dict:
    return normalize({
        "office": ["mon", "Mobile"],
        "groups": [
            {"id": "g1", "collector": "col", "kind": "existing", "process": "침지", "targets": ["침지조"], "plc": True,
             "port": "RS485", "data": ["수온", "침지 시간"]},
            {"id": "g2", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "plc": True,
             "data": ["가동 시간"]},
            {"id": "g3", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지조"], "standard": "OPC-UA",
             "data": ["경도"]},
            {"id": "g4", "collector": "tab", "kind": "new", "link": "무선", "process": "침지", "targets": ["작업자"],
             "manual": True, "data": ["콩 종류"]},
        ]})


def _layout() -> dict:
    return {"drawing": "drawing.png", "zones": [{"process": "침지", "x": 0, "y": 0, "w": 400, "h": 300}], "card": 46,
            "items": [{"eq": "col", "kind": "existing", "x": 60, "y": 150, "group": "g1"},
                      {"eq": "col", "kind": "new", "x": 160, "y": 150, "group": "g2"},
                      {"eq": "feeder", "kind": "new", "x": 220, "y": 150, "group": "g2"},
                      {"eq": "col", "kind": "new", "x": 300, "y": 150, "group": "g3"},
                      {"eq": "tab", "kind": "new", "x": 360, "y": 250, "group": "g4"},
                      {"eq": "mon", "kind": "new", "x": 360, "y": 60}],
            "elements": [{"type": "system", "x": 150, "y": -110, "size": 8}, {"type": "key", "x": 5, "y": 5, "size": 9}],
            "margin": {"top": 120, "right": 0, "bottom": 0, "left": 0}}


def _drawing(pdir: Path, size=(400, 300)) -> None:
    Image.new("RGB", size, "white").save(pdir / "drawing.png")


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "#2E75B6").save(buf, "PNG")
    return buf.getvalue()


def _has_red(im: Image.Image) -> bool:
    small = im.convert("RGB").resize((max(1, im.width // 3), max(1, im.height // 3)))
    return any(is_red("#%02X%02X%02X" % px) for px in set(small.getdata()))


class TestModel(unittest.TestCase):
    def test_normalize_fills_defaults_and_accepts_comma_text(self):
        col = normalize({"groups": [{"id": "g1", "collector": "col", "targets": "침지조, feeder", "data": "수온\n침지 시간\n"}]})
        self.assertEqual(col["upper"], ["AI Server", "MES", "Edge PC"])
        self.assertEqual(col["groups"][0]["targets"], ["침지조", "feeder"])
        self.assertEqual(col["groups"][0]["data"], ["수온", "침지 시간"])
        self.assertEqual((col["groups"][0]["kind"], col["groups"][0]["link"]), ("new", "유선"))

    def test_old_location_is_dropped_on_load_and_save(self):
        """수집 그룹의 설치 위치(location)를 없앴다(2026-12-04 사용자 요청: 그림의 메모로 적는다). 옛 파일의 값은 읽을 때 버리고,
        화면이 값을 보내도 저장하지 않으며, 다음 저장 때 파일에서 없어진다."""
        with tempfile.TemporaryDirectory() as tmp:
            prj = _project()
            prj.save(Path(tmp) / "project.json")
            old = {"columns": "process", "groups": [{"id": "g1", "collector": "col", "kind": "new", "process": "침지",
                                                     "location": "침지실, 세척실", "targets": ["침지조"], "data": ["수온"]}]}
            (Path(tmp) / "collection.json").write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            col = load_collection(tmp)
            self.assertNotIn("location", col["groups"][0])
            self.assertEqual(validate(col, prj), [])
            saved = save_input(tmp, {**col, "groups": [{**col["groups"][0], "location": "입고실"}]}, prj)
            self.assertNotIn("location", saved["groups"][0])
            self.assertNotIn("location", (Path(tmp) / "collection.json").read_text(encoding="utf-8"))

    def test_renamed_is_normalized_and_kept_on_save(self):
        col = normalize({"renamed": {" 침지기 ": "침지조", "PC": "P C", "": "x"}})
        self.assertEqual(col["renamed"], {"침지기": "침지조"})      # 띄어쓰기만 다른 것과 빈 값은 뺀다
        with tempfile.TemporaryDirectory() as tmp:
            prj = _project()
            prj.save(Path(tmp) / "project.json")
            save_collection(tmp, {**_collection(), "renamed": {"침지기": "침지조"}})
            data = {k: v for k, v in _collection().items() if k != "renamed"}   # 화면은 renamed 를 보내지 않는다
            self.assertEqual(save_input(tmp, data, prj)["renamed"], {"침지기": "침지조"})

    def test_validate_reports_bad_values(self):
        prj = _project()
        col = _collection()
        col["groups"][1]["id"] = "g1"                     # 겹치는 식별자
        col["groups"][2]["collector"] = "없는설비"
        col["groups"][3]["process"] = "출하"              # 공정 목록에 없음
        col["groups"][0]["kind"] = "old"
        errs = " / ".join(validate(col, prj))
        for want in ("식별자가 겹칩니다", "집계 장치는 설비 기준정보의 H/W 설비여야", "공정 '출하'", "구분은 new 또는 existing"):
            self.assertIn(want, errs)
        with self.assertRaises(CollectionError):
            check_input(col, prj)
        self.assertEqual(validate(_collection(), prj), [])

    def test_manual_group_without_collector_is_allowed(self):
        """사람이 입력하는 그룹도 집계 장치를 비울 수 있다(2026-12-04 사용자 요청: 집계 장치 칸에서 입력 장치를 고르라고 하지 않는다.
        틀만 두고 태블릿 등은 연결 기기를 끌어 놓는다). 전에는 '집계 장치는 … H/W 설비여야 합니다(비어 있음)'로 저장하지 못했다."""
        from collection import apply_edit, inner_key_ok, manual_box, _column_order
        prj = _project()
        raw = _collection()
        raw["groups"].append({"id": "g5", "collector": "", "manual": True, "process": "포장", "plc": True, "targets": ["침지조"]})
        raw["office_at"] = {"mon": {"host": "g5"}, "Mobile": {"host": "g4"}}
        col = check_input(raw, prj)                              # 알림 없이 통과한다
        g5 = col["groups"][-1]
        self.assertEqual((g5["manual"], g5["collector"], g5["plc"]), (True, "", False))   # 정리한 뒤에도 사람 입력 표시가 남는다. PLC 는 없다
        self.assertEqual((manual_box(g5), manual_box(col["groups"][3])), (False, True))  # 상자를 그리는 것은 집계 장치를 고른 그룹만
        # 틀이 있는 그룹이므로 연결 기기를 붙일 수 있다(상자인 사람 입력 그룹 g4 에는 붙이지 못한다)
        self.assertEqual(col["office_at"], {"mon": {"host": "g5"}})
        self.assertIn("g5", _column_order(col))
        self.assertNotIn("g4", _column_order(col))
        self.assertEqual((inner_key_ok("manual:g5", col), inner_key_ok("manual:g4", col)), (False, True))
        self.assertTrue(inner_key_ok("group:g5/target:침지조", col))
        self.assertIn("침지조", free_names(prj, col))
        with self.assertRaises(CollectionError):                 # 틀이라 붙일 곳이 없다
            apply_edit(col, prj, {"op": "set_host", "id": "g5", "host": "g1"})
        col2 = apply_edit(col, prj, {"op": "set_office_at", "index": 1, "host": "g5"})
        self.assertEqual(col2["office_at"]["Mobile"], {"host": "g5"})
        missing_parts(prj, col)                                  # 열 순서와 같은 기준으로 본다(멈추지 않는다)
        only = check_input({"groups": [{"id": "g1", "collector": "", "manual": True, "process": "포장"}]}, prj)
        self.assertEqual(missing_parts(prj, only), [m for m in missing_parts(prj, only) if "집계 장치가 없습니다" not in m])   # 빈 그룹과 같다
        # 집계 장치를 고른 사람 입력 그룹은 지금처럼 기준정보의 H/W 설비여야 한다
        bad = _collection()
        bad["groups"][3]["collector"] = "없는설비"
        self.assertTrue(any("집계 장치는 설비 기준정보의 H/W 설비여야" in e for e in validate(bad, prj)))

    def test_group_label_and_free_names(self):
        prj, col = _project(), _collection()
        self.assertEqual(group_label(prj, col["groups"][1]), "침지 · 콩 자동 투입기 ← 데이터 수집장치(신규)")
        # 사람 입력 그룹의 '작업자'는 그림 대상이 아니다. 상위 시스템과 PLC 도 그림을 붙일 수 있다(HW 구성도 양식)
        self.assertEqual(free_names(prj, col), ["Mobile", "AI Server", "MES", "Edge PC", "침지조", "PLC"])


class TestCheckCollection(unittest.TestCase):
    def test_consistent_collection_has_no_findings(self):
        self.assertEqual(check_collection(_project(), _collection()), [])

    def test_collector_count_must_match_master(self):
        prj, col = _project(), _collection()
        col["groups"] = [g for g in col["groups"] if g["id"] != "g3"]
        self.assertIn("데이터 수집장치(신규) 1대가 어느 수집 그룹에도 들어 있지 않습니다", check_collection(prj, col))
        col["groups"].append(dict(col["groups"][0], id="g9"))
        self.assertIn("데이터 수집장치(기존): 설비 표에는 1대뿐인데 수집 그룹 2개를 기존으로 정했습니다(신규 1대가 남음)",
                      check_collection(prj, col))

    def test_box_quantity_counts_toward_master(self):
        """상자에 적은 대수로 센다(2026-12-03 사용자 결정). 사람 입력 그룹의 태블릿 PC 4대를 상자 하나로 그리면 그 상자에 4대를 적고,
        적지 않으면 1대로 보아 남는 3대를 알린다(전에는 상자 하나면 기준정보 전체 수량을 붙이고 알리지 않았다, 2026-12-02)."""
        prj = Project("테스트", "사업", ["침지", "포장"], [*(_project().equipment[:2]),
                      Equipment("tab", "태블릿 PC", qty_new={"침지": 4}), _project().equipment[3]])
        col = _collection()
        short = "태블릿 PC(신규) 3대가 어느 수집 그룹에도 들어 있지 않습니다"
        self.assertIn(short, check_collection(prj, col))
        g = next(g for g in col["groups"] if g["collector"] == "tab")
        g["counts"] = {"c:tab": 4}
        self.assertFalse([m for m in check_collection(prj, col) if "태블릿 PC" in m], check_collection(prj, col))
        g["counts"] = {"c:tab": 6}                      # 넘치면 대수로 알린다
        self.assertIn("태블릿 PC(신규): 설비 표에는 4대뿐인데 수집 그룹에 6대를 신규로 정했습니다", check_collection(prj, col))

    def test_collector_kind_overuse_names_the_kind(self):
        """신규 2대·기존 1대인데 세 그룹을 모두 신규로 정한 경우(2026-11-30 사용자 지적): '수집 그룹 3개 / 마스터 2대'로만 알려
        장치를 3대 쓴 것이 잘못인 것처럼 읽혔다. 신규로 정한 그룹이 신규 수량보다 많다는 것과 남는 기존 대수를 한 문구로 알린다.
        고칠 방법은 붙이지 않는다(2026-12-04 사용자 지시: 알림이 길다)."""
        prj, col = _project(), _collection()
        col["groups"][0]["kind"] = "new"                  # g1 을 기존에서 신규로: 신규 그룹 3개, 기존 그룹 0개
        msgs = check_collection(prj, col)
        self.assertIn("데이터 수집장치(신규): 설비 표에는 2대뿐인데 수집 그룹 3개를 신규로 정했습니다(기존 1대가 남음)", msgs)
        self.assertFalse([m for m in msgs if "어느 수집 그룹에도" in m], msgs)   # 남는 기존 장치는 위 문구로 함께 알렸다
        # 남는 장치가 없으면 넘친 것만 알린다
        prj = Project("테스트", "사업", ["침지", "포장"], [
            Equipment("col", "데이터 수집장치", spec=G02X_SPEC, qty_new={"침지": 2}), *_project().equipment[1:]])
        self.assertIn("데이터 수집장치(신규): 설비 표에는 2대뿐인데 수집 그룹 3개를 신규로 정했습니다", check_collection(prj, col))
        # 남는 장치가 넘친 수보다 적어도 남는 대수만 붙인다
        prj = Project("테스트", "사업", ["침지", "포장"], [
            Equipment("col", "데이터 수집장치", spec=G02X_SPEC, qty_new={"침지": 1}, qty_existing={"침지": 1}),
            *_project().equipment[1:]])
        self.assertIn("데이터 수집장치(신규): 설비 표에는 1대뿐인데 수집 그룹 3개를 신규로 정했습니다(기존 1대가 남음)",
                      check_collection(prj, col))

    def test_new_equipment_missing_from_collection_is_reported(self):
        prj, col = _project(), _collection()
        col["office"] = []
        want = "신규 설비 '관제 모니터'이(가) HW 구성도에 없습니다"
        self.assertIn(want, check_collection(prj, col))
        # 상위 시스템이나 구역의 기기로 그린 설비는 HW 구성도에 나온다(2026-12-02 알림 점검: 이것도 없다고 잘못 알렸다)
        self.assertNotIn(want, check_collection(prj, dict(col, upper=["관제 모니터", "MES"])))
        self.assertNotIn(want, check_collection(prj, dict(col, zones=[{"id": "z1", "items": [{"t": "eq", "ref": "mon"}]}])))
        # 구역은 만든 그림에만 그린다. 문서에 넣는 그림(columns)이 아닌 그림의 구역에만 넣은 설비는 문서의 2.1 에 없다(2026-12-02 점검)
        other = [{"id": "z1", "fig": "process", "items": [{"t": "eq", "ref": "mon"}]}]
        self.assertIn(want, check_collection(prj, dict(col, zones=other)))
        self.assertNotIn(want, check_collection(prj, dict(col, columns="process", zones=other)))

    def test_gateway_rule(self):
        col = _collection()
        msgs = check_collection(_project(spec="- 게이트웨이 : cMT-SVR-200"), col)
        self.assertIn("OPC-UA 표준연계를 하는데 집계 장치 '데이터 수집장치' 규격의 게이트웨이가 cMT-G02X가 아닙니다", msgs)
        for g in col["groups"]:
            g["standard"] = ""
        no_std = "'데이터 수집장치' 규격의 게이트웨이가 cMT-G02X(OPC-UA 표준연계용)인데 표준연계가 없습니다"
        self.assertIn(no_std, check_collection(_project(), col))

    def test_gateway_rule_follows_user_standard(self):
        """표준연계를 '표준연계 수정' 창(std)으로 정했으면 OPC-UA 그룹이 없어도 표준연계를 하는 것이다(2.8 그림과 같은 판단).
        2026-12-02 알림 점검: samples/pulip(std 대상 콩 자동 투입기, 그룹의 표준연계는 비움)에 'OPC-UA 표준연계 그룹이 없는데 …
        cMT-G02X' 가 잘못 떴다."""
        col = _collection()
        for g in col["groups"]:
            g["standard"] = ""
        col["std"] = {"chain": [], "targets": ["feeder"]}          # 콩 자동 투입기는 g2(데이터 수집장치) 의 대상
        msgs = check_collection(_project(), col)
        self.assertFalse([m for m in msgs if "게이트웨이" in m], msgs)
        msgs = check_collection(_project(spec="- 게이트웨이 : cMT-SVR-200"), col)
        self.assertTrue(any(m.startswith("OPC-UA 표준연계를 하는데 집계 장치 '데이터 수집장치'") for m in msgs), msgs)
        col["std"] = {"chain": [], "targets": []}                 # 표준연계 수정 창에서 모두 비웠으면 표준연계를 하지 않는다
        self.assertTrue(any("인데 표준연계가 없습니다" in m for m in check_collection(_project(), col)))

    def test_group_findings_use_screen_numbers(self):
        """그룹은 화면의 번호(수집 그룹 목록 순서 + 1)로 가리킨다. 내부 식별자(g3)와 그림의 열 순서는 쓰지 않는다(2026-12-02 알림 점검)."""
        prj, col = _project(), _collection()
        col["groups"][2]["process"] = "출하"
        self.assertIn("그룹 3: 공정 '출하'이(가) 고객사 공정 목록에 없습니다", check_collection(prj, col))
        col = normalize(dict(_collection(), lines=[{"name": "라인1", "groups": ["g3", "g1"]}]))   # 그림의 열 순서는 g3, g1, g2
        col["groups"][2]["plc"], col["groups"][2]["port"] = True, ""
        self.assertIn("그룹 3(데이터 수집장치)의 PLC 통신 방식이 없습니다", missing_parts(prj, col))

    def test_deleted_collector_is_reported_once_by_name(self):
        """삭제한 설비가 집계 장치로 남았으면 이름으로 한 번만 알린다. 식별자로 '기준정보에 없습니다'를 함께 알리지 않는다(2026-12-02 알림 점검)."""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "overrides.json").write_text(json.dumps(
                {"removed_detail": [{"equipment": {"id": "col", "name": "데이터 수집장치"}}]}, ensure_ascii=False), encoding="utf-8")
            prj = _project()
            prj.equipment = [e for e in prj.equipment if e.id != "col"]
            prj.base_dir = Path(tmp)
            msgs = check_collection(prj, _collection())
        self.assertFalse([m for m in msgs if "기준정보에 없습니다" in m], msgs)
        self.assertIn("삭제한 설비 '데이터 수집장치'이(가) 수집 구성(집계 장치)에 남아 있습니다", msgs)

    def test_empty_collection_is_not_checked(self):
        self.assertEqual(check_collection(_project(), normalize({})), [])

    def test_new_customer_starts_with_process_columns(self):
        """수집 구성 파일이 없는 새 고객사는 HW 구성도 열 기준이 공정별이다(Figma 양식, 2026-11-24). 있는 파일은 적힌 대로 읽는다."""
        from collection import empty_collection, load_collection, save_collection
        self.assertEqual(empty_collection()["columns"], "process")
        self.assertNotIn("columns", normalize({}))                              # 값이 없는 이전 파일은 수집 그룹별
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_collection(tmp)["columns"], "process")        # 파일 없음: 새 고객사
            save_collection(tmp, normalize({"groups": []}))                     # 수집 그룹별로 저장한 파일
            self.assertNotIn("columns", load_collection(tmp))
            save_collection(tmp, normalize(load_collection(Path(tmp) / "없음")))  # 처음 값을 그대로 저장하면 공정별이 남는다
            self.assertEqual(load_collection(tmp)["columns"], "process")


class TestCollectViewRemoved(unittest.TestCase):
    def test_old_layout_drops_group_system_and_only(self):
        """데이터 집계(2.7.1) 보기를 없앴다. 이전 자료의 그룹 지정·상위 시스템 상자·only 는 읽을 때 지우고 오류로 거부하지 않는다."""
        lay = _layout()
        lay["elements"].append({"type": "text", "x": 1, "y": 1, "size": 10, "text": "2.7.1 전용", "only": "collect"})
        lay["elements"][1]["only"] = "layout"
        drop_collect_view(lay)
        self.assertFalse(any("group" in it for it in lay["items"]))
        self.assertEqual(lay["elements"], [{"type": "key", "x": 5, "y": 5, "size": 9}])
        self.assertEqual(validate_layout(lay, _project()), [])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
            self.assertEqual([e["type"] for e in load_layout(tmp)["elements"]], ["key"])


class TestRender(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        _drawing(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def test_hw_diagram_has_no_red_and_grows_with_groups(self):
        prj, col = _project(), _collection()
        im = render_hw(prj, col, width=1200)
        self.assertEqual(im.mode, "RGB")
        self.assertFalse(_has_red(im))
        fewer = copy.deepcopy(col)
        fewer["groups"] = [g for g in fewer["groups"] if not g["manual"]]
        self.assertLess(render_hw(prj, fewer, width=1200).height, im.height)    # 사람 입력 칸이 빠진다

    def test_hw_fit_fills_tall_frame(self):
        from diagrams import fit_scale, trim_white
        prj, col = _project(), _collection()
        base = trim_white(render_hw(prj, col))
        fit = render_hw_fit(prj, col, 1.42)               # v5 의 2.1 그림 틀(3153x4487)과 같은 비율
        self.assertLess(abs(fit.height / fit.width - 1.42), abs(base.height / base.width - 1.42))
        self.assertGreaterEqual(fit_scale(fit.size, 1.42), fit_scale(base.size, 1.42))
        flat = render_hw_fit(prj, col, 0.2)               # 틀이 내용보다 납작하면 늘리지 않는다(가장 크게 보이는 칸 수만 고른다)
        self.assertLess(flat.height / flat.width, 1.42)

    def test_hw_fit_uses_frame_ratio_for_layout_and_trims_margins(self):
        """문서 칸 비율 기준 배치와 크기(2026-11-30 시연 회의 조치: 그림이 가로로 길어지면 문서 칸에서 줄어 글자가 안 보였다).
        칸 수를 정하지 않았으면 문서 칸 안에서 가장 크게 보이는 칸 수를 고르고, 둘레의 흰 여백을 잘라 내용이 칸을 채운다."""
        from diagrams import fit_scale, trim_white
        prj, col = _project(), _collection()
        col = copy.deepcopy(col)
        auto = [g for g in col["groups"] if not g["manual"]]
        col["groups"] = auto + [dict(copy.deepcopy(auto[1]), id=f"x{i}") for i in range(2)]   # 자동 그룹 4개: 기본은 한 줄(가로로 긴 그림)
        default = render_hw(prj, col)
        self.assertLess(default.height / default.width, 1.42)
        fit = render_hw_fit(prj, col, 1.42)                # 세로로 긴 칸: 칸 수를 줄여 세로로 쌓고, 그 칸 수에 맞는 너비로 그린다
        self.assertGreater(fit_scale(fit.size, 1.42), fit_scale(default.size, 1.42) * 1.05)  # 글자가 더 크게 보인다
        im = trim_white(default)
        self.assertLess(im.width, default.width)           # 둘레 여백을 잘랐다
        col["per_row"] = 6                                 # 칸 수를 정했으면 그대로(여백만 자른다)
        self.assertEqual(render_hw_fit(prj, col, 1.42).width, trim_white(render_hw(prj, col)).width)

    def test_hw_fit_keeps_board_shape_when_boxes_moved(self):
        """회귀(2026-11-25 풀잎라인): 작업판에서 상자를 옮겼으면 문서 그림을 늘리지 않고 작업판과 같게 그린다.
        옮긴 거리는 늘리지 않은 배치에서 잰 값이라, 늘린 배치에 더하면 TCP-IP 선이 아래 줄 틀을 가로질렀다."""
        from hw_diagram import save_offsets
        prj, col = _project(), _collection()
        prj.base_dir = self.dir
        self.assertGreater(render_hw_fit(prj, col, 1.42).height, render_hw(prj, col).height)   # 옮긴 상자가 없으면 틀을 채운다
        save_offsets(self.dir, {"group:g1/collector": {"dx": 40, "dy": 0}})
        from diagrams import trim_white
        board, fit = trim_white(render_hw(prj, col)), render_hw_fit(prj, col, 1.42)   # 여백만 자른 작업판 그림(2026-11-30)
        self.assertEqual(fit.size, board.size)
        self.assertEqual(fit.tobytes(), board.tobytes())

    def test_free_name_picture_is_saved_and_used(self):
        prj = _project()
        prj.base_dir = self.dir
        save_input(self.dir, _collection(), prj)
        rel = set_picture(self.dir, "침지조", "침지조.png", _png())
        col = load_collection(self.dir)
        self.assertEqual(col["pictures"]["침지조"], rel)
        self.assertTrue(rel.startswith("images/") and (self.dir / rel).exists())
        self.assertEqual(picture_of(prj, col, "침지조"), self.dir / rel)
        self.assertIsNone(picture_of(prj, col, "Mobile"))
        with self.assertRaises(CollectionError):
            set_picture(self.dir, "침지조", "a.gif", _png())
        save_input(self.dir, {"groups": col["groups"], "office": col["office"]}, prj)   # 화면은 pictures 를 보내지 않는다
        self.assertEqual(load_collection(self.dir)["pictures"], {"침지조": rel})

    def test_picture_path_stays_inside_company_folder(self):
        """회귀(2026-12-02 전사 점검): 수집 구성의 그림 경로(pictures)를 검사하지 않아, 저장 요청에 PC 의 아무 경로나 넣으면
        '/img/free/<명칭>'이 그 파일을 돌려주었다. 저장은 파일에 있던 경로만 받고(이름 옮기기는 된다), 정리·그림 찾기는 고객사 폴더 안의
        상대 경로만 쓴다."""
        prj = _project()
        prj.base_dir = self.dir
        save_input(self.dir, _collection(), prj)
        rel = set_picture(self.dir, "침지조", "침지조.png", _png())
        col = load_collection(self.dir)
        secret = self.dir.parent / "secret.txt"
        bad = {"침지조": rel, "X": str(secret), "Y": "../secret.txt", "Z": "images/../../secret.txt", "W": "project.json"}
        save_input(self.dir, {"groups": col["groups"], "office": col["office"], "pictures": bad}, prj)
        self.assertEqual(load_collection(self.dir)["pictures"], {"침지조": rel})            # 새 경로는 버린다
        save_input(self.dir, {"groups": col["groups"], "office": col["office"], "pictures": {"침지기": rel}}, prj)
        self.assertEqual(load_collection(self.dir)["pictures"], {"침지기": rel})            # 이름 옮기기는 된다
        for v in (str(secret), "../secret.txt", "images/../../secret.txt", r"\\host\share\a.png"):
            self.assertNotIn("X", normalize({**col, "pictures": {"X": v}}).get("pictures", {}), v)
            self.assertIsNone(picture_of(prj, {"pictures": {"X": v}}, "X"), v)


@unittest.skipUnless((PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists()
                     and (PULIP / "collection_fixture.json").exists(), "samples/pulip 사본이 없으면 건너뛴다")
class TestDocument(unittest.TestCase):
    """풀잎라인 v5.0 문서와 수집 구성(collection_fixture.json, v5 의 2.1 그림을 옮긴 것) 대조."""

    @classmethod
    def setUpClass(cls):
        from hwpx_doc import HwpxDoc
        cls.HwpxDoc = HwpxDoc
        cls.prj = Project.load(PULIP / "project_fixture.json")
        cls.col = normalize(json.loads((PULIP / "collection_fixture.json").read_text(encoding="utf-8")))
        cls.doc = HwpxDoc(str(PULIP / "plan_v5.hwpx"))

    def test_v5_matches_fixture(self):
        self.assertEqual(check_collection(self.prj, self.col), [])
        self.assertEqual(check_collection_doc(self.doc, self.prj, self.col), [])

    def test_mismatches_are_reported(self):
        col = copy.deepcopy(self.col)
        col["groups"][0]["targets"] = ["침지기"]         # v5 의 2.1 그림 표기(2.7.3 표는 '침지조')
        col["groups"] = [g for g in col["groups"] if g["id"] not in ("g2", "g4")]
        for g in col["groups"]:
            g["standard"] = ""
        msgs = check_collection_doc(self.doc, self.prj, col)
        self.assertIn("[2.7.3] 수집 그룹 '침지 · 침지기 ← 데이터 수집장치(기존)'에 해당하는 행(설비 '침지기', 디바이스 '데이터 수집장치')이 없습니다", msgs)
        self.assertIn("[2.7.3] 표에 있는 '콩 자동 투입기'이(가) 수집 구성에 없습니다", msgs)
        self.assertTrue(any(m.startswith("[2.8] OPC-UA 표준연계를 하지 않는데") for m in msgs))

    def test_user_standard_counts_for_2_8(self):
        """'표준연계 수정'(std)으로 정한 표준연계도 2.8 절을 두는 경우다(2026-12-02 알림 점검: 그룹의 표준연계만 보아 절을 삭제하라고
        잘못 알렸다). 본문 대조는 std 의 대상 설비로 한다."""
        col = copy.deepcopy(self.col)
        for g in col["groups"]:
            g["standard"] = ""
        col["std"] = {"chain": [], "targets": ["없는 설비 이름"]}
        msgs = check_collection_doc(self.doc, self.prj, col)
        self.assertFalse([m for m in msgs if "하지 않는데" in m], msgs)
        self.assertIn("[2.8] 표준연계 본문에 대상 설비가 나오지 않습니다: 없는 설비 이름", msgs)

    def test_goal_table_collect_value(self):
        col = copy.deepcopy(self.col)
        for g in col["groups"]:
            g["manual"] = True
        msgs = check_collection_doc(self.doc, self.prj, col)
        self.assertTrue(any(m.startswith("[1.4] 침지 (품질판정 및 수율예측): 데이터 수집이 '자동'인데") for m in msgs))

    def test_pictures_replaced_and_tagged(self):
        from diagrams import apply_hw
        doc = self.HwpxDoc(str(PULIP / "plan_v5.hwpx"))
        hw = apply_hw(doc, self.prj, self.col)
        self.assertIn("image45", hw)
        self.assertIn("찾은 방법: 위치", hw)
        self.assertIsNotNone(doc.find_picture(HW_TAG))
        with Image.open(io.BytesIO(doc.data["BinData/image45.png"])) as im:
            self.assertEqual(im.size, (3153, 4487))   # 문서의 그림 틀 비율을 지킨다
        self.assertIn("찾은 방법: 표시", apply_hw(doc, self.prj, self.col))   # 두 번째부터는 표시로 찾는다

    def test_hw_in_two_pictures_fills_both(self):
        """회귀(2026-12-04 담꽃 v3.1): 문서가 HW 구성도를 두 그림으로 나눠 두었는데 첫 그림만 바꾸고 둘째 그림(옛 구성도 아래쪽)을
        그대로 두었다. 둘째 그림도 자리로 보고 새 그림을 잘라 차례로 넣으며(표시 bpa:hw#2), 다시 반영하면 표시로 찾는다."""
        from diagrams import apply_hw
        doc = self.HwpxDoc(str(PULIP / "plan_v5.hwpx"))
        first = doc.slot_picture(HW_TAG, "HW 구성도", 0)
        old = doc.data[first[2]]
        doc.add_picture_after(first[0], old, (30000, 30000), "그림입니다.", "원본 그림의 이름: HW구성도2.png")
        second = doc.pictures_in_section("HW 구성도")[1]
        before2 = doc.data[second[2]]
        msg = apply_hw(doc, self.prj, self.col)
        self.assertIn("2장으로 나눠 넣음", msg)
        hit2 = doc.find_picture(HW_TAG + "#2")
        self.assertIsNotNone(hit2)
        self.assertEqual(hit2[2], second[2])
        self.assertNotEqual(doc.data[second[2]], before2)              # 둘째 그림도 바뀐다
        self.assertIn("찾은 방법: 표시, 2장으로 나눠 넣음", apply_hw(doc, self.prj, self.col))

    def test_long_hw_is_split_into_two_pages(self):
        """자리가 하나인데 HW 구성도가 틀보다 아주 길면 가운데에서 둘로 잘라 둘째 장을 바로 뒤 문단에 새 그림으로 넣는다(2026-12-04 사용자 요청)."""
        import figure_upload
        from diagrams import apply_hw
        with tempfile.TemporaryDirectory() as tmp:
            prj = Project.load(PULIP / "project_fixture.json")
            prj.base_dir = Path(tmp)
            tall = Image.new("RGB", (1000, 4000), "white")
            d = ImageDraw.Draw(tall)
            d.rectangle([100, 100, 900, 1900], outline="black", width=8)        # 위 상자
            d.rectangle([100, 2100, 900, 3900], outline="black", width=8)       # 아래 상자(그 사이가 빈 곳)
            buf = io.BytesIO()
            tall.save(buf, "PNG")
            figure_upload.save(Path(tmp), "hw", "긴 구성도.png", buf.getvalue())
            doc = self.HwpxDoc(str(PULIP / "plan_v5.hwpx"))
            n = len(doc.pictures_in_section("HW 구성도"))
            msg = apply_hw(doc, prj, self.col)
            self.assertIn("두 장으로 나눠", msg)
            self.assertEqual(len(doc.pictures_in_section("HW 구성도")), n + 1)
            hit2 = doc.find_picture(HW_TAG + "#2")
            self.assertIsNotNone(hit2)
            with Image.open(io.BytesIO(doc.data[hit2[2]])) as im:
                bottom = im.convert("L")
            self.assertGreater(bottom.height, 1500)                            # 아래 상자 하나(반쯤)
            self.assertLess(bottom.height, 2300)
            # 다시 반영하면 새로 더하지 않고 두 자리에 나눠 넣는다
            self.assertIn("2장으로 나눠 넣음", apply_hw(doc, prj, self.col))
            self.assertEqual(len(doc.pictures_in_section("HW 구성도")), n + 1)

    def test_cut_goes_through_blank_rows(self):
        """자르는 자리는 목표(가운데) 근처에서 그린 것이 가장 적은 줄이다(상자를 가르지 않는다)."""
        from diagrams import cut_rows
        im = Image.new("RGB", (400, 1000), "white")
        d = ImageDraw.Draw(im)
        d.rectangle([20, 20, 380, 560], fill="black")                     # 가운데(500)를 지나는 상자
        d.rectangle([20, 600, 380, 980], fill="black")
        d.line([200, 0, 200, 1000], fill="black", width=3)              # 위아래를 잇는 선은 늘 지난다
        y = cut_rows(im, [1, 1])[0]
        self.assertTrue(560 < y < 600, y)

    def test_run_sync_redraws_collection_pictures(self):
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            shutil.copy2(PULIP / "project_fixture.json", pdir / "project.json")
            col = json.loads((PULIP / "collection_fixture.json").read_text(encoding="utf-8"))
            col["renamed"] = {"침지기": "침지조"}      # 2026-11-18 결정: v5 2.1 그림의 '침지기'를 표의 '침지조'로 통일
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            _drawing(pdir, (825, 535))
            lay = {"drawing": "drawing.png", "zones": [{"process": "침지", "x": 0, "y": 0, "w": 825, "h": 535}],
                   "items": [{"eq": "data_collector", "kind": "new", "x": 300, "y": 300, "group": "g2"}],
                   "elements": [{"type": "system", "x": 300, "y": 20, "size": 12}]}
            (pdir / "layout.json").write_text(json.dumps(lay, ensure_ascii=False), encoding="utf-8")
            prj = Project.load(pdir / "project.json")
            prj.find("콩 자동 투입기").qty_new = {"침지": 2}       # 설비 구성이 바뀌어 '그림을 확인할 절' 알림이 생긴다
            prj.save(pdir / "project.json")
            r = run_sync(pdir, PULIP / "plan_v5.hwpx", pdir / "out" / "결과.hwpx")
            notes = "\n".join(r["notes"])
            self.assertIn("HW 구성도 그림을 다시 그렸습니다", notes)
            renamed = "[표기 통일] 2.1 HW 구성도: 이전 표기 '침지기'을(를) '침지조'(으)로 그렸습니다"
            self.assertIn(renamed, notes)
            self.assertIn(f"  {renamed}", r["lines"])                              # 변경 내역 파일에도 남는다
            self.assertNotIn("이전 표기 '침지기'이(가) 남아 있습니다", notes)       # v5 본문에는 '침지기'가 없다
            # 2.7.1 데이터 집계 포인트 그림도 작성된 사업계획서에 그린다(2026-11-25 사용자 요청, 전에는 바꾸지 않았다)
            self.assertIn("데이터 집계 포인트 그림을 그렸습니다('도면 1' 도면", notes)
            src = self.HwpxDoc(str(PULIP / "plan_v5.hwpx"))
            out = self.HwpxDoc(str(r["files"]["hwpx"]))
            self.assertNotEqual(out.data["BinData/image56.png"], src.data["BinData/image56.png"])
            with Image.open(io.BytesIO(out.data["BinData/image56.png"])) as im:
                self.assertEqual(im.size, (3785, 3506))    # 작성된 문서는 그림 틀 비율을 지킨다
            # 다시 그려 달라진 그림은 변경으로도 남는다(변경 목록과 수정전후 대비표에 그 절이 나온다)
            pics = [c for c in r["changes"] if " | 그림: " in c]
            self.assertIn("2.1 HW 구성도 | HW 구성도 | 그림: '이전 그림' -> '다시 그린 그림'", pics)
            self.assertIn("2.7.1 데이터 집계 포인트 | 데이터 집계 포인트 | 그림: '이전 그림' -> '다시 그린 그림'", pics)
            self.assertIn("2.8 표준연계 | 표준연계 | 그림: '이전 그림' -> '다시 그린 그림'", pics)   # OPC-UA 그룹이 있다(2026-11-25부터)
            pic_note = next(n for n in r["notes"] if "그림에 설비가 있으면 함께 고치십시오" in n)
            # 화면 알림에는 그림 자리 세부(문서 안 그림 이름·크기, 찾은 방법)를 넣지 않고 변경 내역 파일에만 남긴다(2026-12-02 알림 점검)
            self.assertIn("HW 구성도 그림을 다시 그렸습니다", r["notes"])
            self.assertFalse([n for n in r["notes"] if "BinData/" in n or "찾은 방법" in n], r["notes"])
            self.assertTrue(any("HW 구성도 그림을 다시 그렸습니다(image" in x and "찾은 방법" in x for x in r["lines"]))
            self.assertNotIn("2.1 HW 구성도", pic_note)            # 방금 다시 그린 절은 빠진다
            self.assertNotIn("2.7.1 데이터 집계 포인트", pic_note)
            self.assertNotIn("2.8 표준연계", pic_note)
            self.assertIn("□ 솔루션 기능 구성도", pic_note)        # 다른 담당 절(2.9)의 그림도 알린다
            r2 = run_sync(pdir, PULIP / "plan_v5.hwpx", pdir / "out" / "결과2.hwpx", no_collect=True)
            self.assertNotIn("HW 구성도 그림을 다시 그렸습니다", "\n".join(r2["notes"]))
            self.assertNotIn("[표기 통일]", "\n".join(r2["notes"]))                 # 다시 그리지 않으면 알리지 않는다

    def test_renamed_old_label_left_in_text_is_reported(self):
        """본문·표에 이전 표기가 남아 있으면 절과 함께 알린다(고치지 않는다)."""
        col = copy.deepcopy(self.col)
        col["renamed"] = {"침지조": "침지기"}              # 반대 방향으로 통일했다고 가정하면 표의 '침지조'가 남는다
        msgs = [m for m in check_collection_doc(self.doc, self.prj, col) if m.startswith("이전 표기")]
        self.assertEqual(len(msgs), 2)                    # 2.7.2·2.7.3 표의 설비 칸('침지 조건' 같은 본문은 아니다)
        self.assertTrue(msgs[0].startswith("이전 표기 '침지조'이(가) 남아 있습니다('침지기'(으)로 통일):"))
        self.assertIn("2.7.2", msgs[0])
        self.assertIn("2.7.3", msgs[1])

    def test_has_label_word_boundaries(self):
        from collection import has_label
        self.assertTrue(has_label("침지조", "침지조"))
        self.assertTrue(has_label("기존 침지조에서 수온을", "침지조"))           # 뒤에 조사가 붙어도 찾는다
        self.assertTrue(has_label("콩 자동투입기를 도입", "콩 자동 투입기"))     # 띄어쓰기는 무시한다
        self.assertFalse(has_label("최적 조건(침지 조건)을", "침지조"))         # 다른 단어에 걸친 것은 아니다
        self.assertFalse(has_label("기존침지조", "침지조"))                      # 다른 단어의 중간
        self.assertFalse(has_label("침지조", ""))

    def test_renamed_notes(self):
        from collection import renamed_notes
        col = copy.deepcopy(self.col)
        col["renamed"] = {"침지기": "침지조", "세척기": "자동 세척기"}
        self.assertEqual(renamed_notes(self.prj, col), [
            "[표기 통일] 2.1 HW 구성도: 이전 표기 '침지기'을(를) '침지조'(으)로 그렸습니다",
            "[표기 통일] '세척기' → '자동 세척기' 기록은 HW 구성도에 '자동 세척기'이(가) 없어 쓰지 않았습니다"])

    def test_stale_renamed_pair_is_ignored(self):
        """표기 통일 기록의 이전 표기가 지금 기준정보 설비 이름이면 낡은 기록이라 알리지 않는다(2026-12-02 알림 점검: samples/pulip 에
        '침지기 -> 침지조' 기록이 남은 채 '침지기'를 새 설비로 넣자 2.2·4.3 표의 '침지기'를 '침지조'로 통일하라고 잘못 알렸다)."""
        from collection import renamed_notes
        col = copy.deepcopy(self.col)
        col["renamed"] = {"콩 자동 투입기": "콩 투입기"}     # '콩 자동 투입기'는 기준정보 설비 이름이고 v5 의 2.2·4.3 표에 나온다
        self.assertEqual(renamed_notes(self.prj, col), [])
        self.assertFalse([m for m in check_collection_doc(self.doc, self.prj, col) if m.startswith("이전 표기")])

    def test_goal_table_skips_groups_without_process(self):
        """공정을 정하지 않은 자동 수집 그룹이 있으면 1.4 의 '자동인데 자동 수집 그룹이 없다'를 판단하지 않는다(확실한 경우만 알린다).
        2026-12-02 알림 점검: 공정을 비워 둔 samples/pulip 에 이 알림이 떴다."""
        col = copy.deepcopy(self.col)
        for g in col["groups"]:
            g["process"] = ""
        msgs = check_collection_doc(self.doc, self.prj, col)
        self.assertFalse([m for m in msgs if m.startswith("[1.4]") and "'자동'인데" in m], msgs)


class TestImportFromDoc(unittest.TestCase):
    """사업계획서의 수집 표에서 수집 그룹 초안 가져오기(roadmap 5.3 방안 B, milestones M4)."""

    def test_data_items(self):
        from collection import data_items
        self.assertEqual(data_items("급수 시간, 배수 시간, 침지 시간 등 기존 침지 공정 운전 데이터를 LOT 기준으로 수집하고, 정제한 후 활용"),
                         ["급수 시간", "배수 시간", "침지 시간"])
        self.assertEqual(data_items("가동 시간, 비가동 시간, 운전 횟수 데이터를 신규 수집하고, 생산 효율 분석"),
                         ["가동 시간", "비가동 시간", "운전 횟수"])
        self.assertEqual(data_items("세척수 압력"), ["세척수 압력"])
        self.assertEqual(data_items("등급, 중량"), ["등급", "중량"])                # 낱말 안의 '등'은 끝 표지가 아니다

    @unittest.skipUnless((PULIP / "plan_v5.hwpx").exists(), "samples/pulip 문서가 있어야 합니다")
    def test_pulip_table_matches_fixture(self):
        """풀잎라인 v5.0 의 2.7.3 표에서 가져온 그룹이 시험용 구성(collection_fixture.json)의 대상 설비·집계 장치·데이터와 맞는다."""
        from collection import import_from_doc, validate
        from form_config import open_doc
        prj = Project.load(PULIP / "project_fixture.json")
        fx = normalize(json.loads((PULIP / "collection_fixture.json").read_text(encoding="utf-8")))
        groups, notes = import_from_doc(open_doc(PULIP / "plan_v5.hwpx", None), prj, fx)
        auto = {(g["collector"], tuple(g["targets"])): g for g in groups if not g["manual"]}
        for g in (g for g in fx["groups"] if not g["manual"]):
            got = auto[(g["collector"], tuple(g["targets"]))]
            self.assertEqual(got["process"], g["process"])
            self.assertGreaterEqual(len(set(got["data"]) & set(g["data"])), len(g["data"]) // 2, g["id"])
        tablet = [g for g in groups if g["manual"]]
        self.assertEqual([(g["collector"], g["link"]) for g in tablet], [("tablet_pc", "무선")])
        self.assertIn("'온도 센서'의 데이터 항목을 g1(데이터 수집장치)에 합쳤습니다", notes)   # 기준정보에 없는 장치
        self.assertEqual(validate({**fx, "groups": groups, "lines": []}, prj), [])   # 그대로 저장할 수 있다

    @unittest.skipUnless((SAMPLES / "담꽃" / "plans" / "p2.hwpx").exists(), "samples/담꽃 문서가 있어야 합니다")
    def test_location_column_of_jeonbuk_table_is_not_read(self):
        """전북지역특화형 2.5 표에는 '위치' 열이 있지만 읽지 않는다(2026-12-04 사용자 요청: 수집 그룹의 설치 위치를 없앴다.
        2026-11-23 부터는 그 열을 그룹의 설치 위치로 가져왔다). 그룹과 그 밖의 값은 지금처럼 가져온다."""
        from collection import import_from_doc, validate
        from form_config import attach, open_doc, preset_form
        prj = Project.load(SAMPLES / "담꽃" / "project.json")
        prj.processes = ["입고", "가열", "배합(믹싱)", "충진", "내포장", "금속 검출", "출하", "보관"]
        doc = attach(open_doc(SAMPLES / "담꽃" / "plans" / "p2.hwpx", None), preset_form("전북지역특화형_2026"))
        groups, _ = import_from_doc(doc, prj, normalize({}))
        self.assertIn(("가열", "eq_4"), {(g["process"], g["collector"]) for g in groups})
        self.assertTrue(all("location" not in g for g in groups))
        self.assertEqual(validate({**normalize({}), "groups": groups}, prj), [])   # 그대로 저장할 수 있다

    @unittest.skipUnless((PULIP / "plan_v5.hwpx").exists(), "samples/pulip 문서가 있어야 합니다")
    def test_server_import_does_not_save(self):
        from layout_server import App
        from workspace import add_plan
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            Project.load(PULIP / "project_fixture.json").save(pdir / "project.json")
            pid = add_plan(pdir, "v5", "plan_v5.hwpx", (PULIP / "plan_v5.hwpx").read_bytes())["id"]
            r = App(pdir).collection_import(pid)
            self.assertTrue(r["ok"])
            self.assertEqual(len(r["groups"]), 4)
            self.assertFalse((pdir / "collection.json").exists())            # 화면이 확인 뒤 저장한다
            self.assertFalse(App(pdir).collection_import("없음")["ok"])


class TestServer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        _project().save(self.dir / "project.json")
        (self.dir / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
        _drawing(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def test_stale_window_save_is_refused(self):
        """먼저 연 창(A)의 '저장'은 그 뒤 다른 창(B)이 저장한 구성을 지우지 않는다(2026-12-04 기능 점검: 둘째 창의 수량 3이 먼저 연 창의
        저장 뒤 비었다). 창이 보낸 판(_base)이 지금 판과 다르고 마지막에 쓴 창이 그 창이 아니면 거절한다. 자기 창의 바로 저장 뒤에는 받는다."""
        from history import set_window
        from layout_server import App
        app = App(self.dir)
        try:
            set_window("A")
            self.assertTrue(app.save_collection(_collection())["ok"])
            base_a = app.state()["collection_rev"]
            set_window("B")                                           # 다른 창이 같은 판에서 고쳐 저장한다
            other = _collection()
            other["groups"] = other["groups"][:3]
            self.assertTrue(app.save_collection({**other, "_base": base_a})["ok"])
            set_window("A")
            r = app.save_collection({**_collection(), "_base": base_a})
            self.assertTrue(r.get("conflict") and not r["ok"], r)
            self.assertEqual(len(app.state()["collection"]["groups"]), 3)          # B 의 저장이 그대로 남는다
            self.assertTrue(app.save_collection({**_collection(), "_base": app.state()["collection_rev"]})["ok"])   # 다시 맞추면 저장한다
            base_a = app.state()["collection_rev"]
            app.save_collection(other)                                # A 가 스스로 바로 저장(판 없이)한 뒤에는 옛 판이어도 받는다
            self.assertTrue(app.save_collection({**_collection(), "_base": base_a})["ok"])
        finally:
            set_window("")

    def test_save_collection_state_render_and_backup(self):
        from layout_server import App
        from master_edit import list_backups, restore_backup
        app = App(self.dir)
        st = app.state()
        self.assertEqual(st["collection"]["groups"], [])
        self.assertNotIn("collect_geometry", st)
        bad = app.save_collection({"groups": [{"id": "g1", "collector": "없음"}]})
        self.assertFalse(bad["ok"])
        self.assertIn("집계 장치는 설비 기준정보의 H/W 설비여야", bad["errors"][0])
        self.assertTrue(app.save_collection(_collection())["ok"])
        st = app.state()
        self.assertEqual(len(st["collection"]["groups"]), 4)
        self.assertEqual(st["group_labels"]["g2"], "침지 · 콩 자동 투입기 ← 데이터 수집장치(신규)")
        self.assertEqual(st["free_names"], ["Mobile", "AI Server", "MES", "Edge PC", "침지조", "PLC"])
        self.assertEqual(app.render()["ok"], True)
        self.assertTrue((self.dir / "layout.png").exists())
        with Image.open(io.BytesIO(app.hw_png())) as im:
            self.assertEqual(im.format, "PNG")
        saved = app.save_layout(_layout())                # 이전 자료의 그룹 지정·상위 시스템 상자는 빼고 저장한다
        self.assertTrue(saved["ok"])
        self.assertFalse(any("group" in it for it in load_layout(self.dir)["items"]))
        # 수집 구성을 바꾸기 전 사본이 남고, 사본으로 되돌리면 collection.json 도 돌아간다
        fewer = _collection()
        fewer["groups"] = fewer["groups"][:1]
        self.assertTrue(app.save_collection(fewer)["ok"])
        self.assertEqual(len(load_collection(self.dir)["groups"]), 1)
        latest = next(b for b in list_backups(self.dir) if b["reason"] == "수집 구성 변경")
        self.assertIn("collection.json", restore_backup(self.dir, latest["name"]))
        self.assertEqual(len(load_collection(self.dir)["groups"]), 4)

    def test_picture_upload_route(self):
        from layout_server import App
        app = App(self.dir)
        app.save_collection(_collection())
        self.assertTrue(app.collection_picture("침지조", "a.png", _png())["ok"])
        self.assertFalse(app.collection_picture("침지조", "a.txt", b"x")["ok"])
        self.assertTrue(app.image_path("free", "침지조").exists())


if __name__ == "__main__":
    unittest.main()


class TestApplyEdit(unittest.TestCase):
    """작업판 "구성" 모드의 고치기 하나(collection.apply_edit, 2026-11-25)."""

    def setUp(self):
        self.prj, self.col = _project(), _collection()

    def edit(self, col, **op):
        from collection import apply_edit
        return check_input(apply_edit(col, self.prj, op), self.prj)

    def test_collector_and_input_counts(self):
        """집계 장치(c)·입력 장치(i) 상자도 수량을 적는다(2026-12-03 사용자 결정). 1이면 지우고, 집계 장치 없는 그룹은 거부한다."""
        col = self.edit(self.col, op="set_count", id="g4", role="c", n=4)
        self.assertEqual(col["groups"][3]["counts"], {"c:tab": 4})
        col["groups"][0]["inputs"] = [{"ref": "tab", "data": []}]
        col = self.edit(col, op="set_count", id="g1", role="i", index=0, n=2)
        self.assertEqual(col["groups"][0]["counts"], {"i:tab": 2})
        col = self.edit(col, op="set_count", id="g4", role="c", n=1)
        self.assertEqual(col["groups"][3]["counts"], {})
        col["groups"][1]["collector"] = ""
        for bad in ({"id": "g2", "role": "c", "n": 2}, {"id": "g1", "role": "x", "index": 0, "n": 2}):
            with self.subTest(bad), self.assertRaises(CollectionError):
                from collection import apply_edit
                apply_edit(col, self.prj, {"op": "set_count", **bad})

    def test_target_count_defaults_to_one(self):
        """그룹에 넣은 대상 설비는 1대로 들어가고, 수량을 고치면 그 수가 그림 이름 뒤에 붙는다(2026-11-26 사용자 요청: 태블릿 4대가
        한 번에 "x4"로 들어갔다). 옮기면 수량도 함께 가고, 빼면 지운다."""
        from hw_diagram import layout_hw, qty_mark
        prj = _project()
        tab = next(e for e in prj.equipment if e.id == "tab")
        tab.qty_new = {"포장": 4}
        col = self.edit(self.col, op="add_target", id="g2", ref="tab")
        i = col["groups"][1]["targets"].index("tab")
        name = lambda c: next(qty_mark(prj, b, geo["boxes"]) for geo in [layout_hw(prj, c)] for b in geo["boxes"]   # noqa: E731
                              if b["kind"] == "target" and b["ref"] == "tab" and b.get("group") == "g2")
        self.assertEqual(name(col), "")                                        # 기본 1대: 수량을 붙이지 않는다(전에는 " x4")
        col = self.edit(col, op="set_count", id="g2", role="t", index=i, n=3)
        self.assertEqual((col["groups"][1]["counts"], name(col)), ({"t:tab": 3}, " 3"))      # 신규 3대(2026-11-30 표기: 이전 " x3")
        for bad in (0, "셋", 1000):
            with self.subTest(bad), self.assertRaises(CollectionError):
                self.edit(col, op="set_count", id="g2", role="t", index=i, n=bad)
        col2 = self.edit(col, op="move_target", id="g2", index=i, to="g3")
        self.assertEqual((col2["groups"][1]["counts"], col2["groups"][2]["counts"]), ({}, {"t:tab": 3}))
        col3 = self.edit(col, op="set_count", id="g2", role="t", index=i, n=1)  # 1 로 되돌리면 지운다
        self.assertEqual(col3["groups"][1]["counts"], {})
        col4 = self.edit(col, op="remove_target", id="g2", index=i)
        self.assertEqual(col4["groups"][1]["counts"], {})

    def test_add_group_target_plc_data_and_remove(self):
        col = self.edit(self.col, op="add_group", ref="데이터 수집장치", kind="new", process="포장")
        g = col["groups"][-1]
        self.assertEqual((g["id"], g["collector"], g["kind"], g["process"], g["manual"]), ("g5", "col", "new", "포장", False))
        col = self.edit(col, op="add_target", id="g5", ref="콩 자동 투입기")
        col = self.edit(col, op="add_target", id="g5", ref="침지조")            # 기준정보에 없는 설비는 글자 그대로
        self.assertEqual(col["groups"][-1]["targets"], ["feeder", "침지조"])
        with self.assertRaises(CollectionError):                                # 같은 열에 두 번은 넣지 않는다
            self.edit(col, op="add_target", id="g5", ref="feeder")
        col = self.edit(col, op="set_plc", id="g5", on=True)
        self.assertEqual((col["groups"][-1]["plc"], col["groups"][-1]["port"]), (True, "RS485"))   # 통신 방식의 처음 값
        col = self.edit(col, op="set_port", id="g5", text="RS232C")
        col = self.edit(col, op="set_data", id="g5", lines=["가동 시간", " ", "생산 수량"])
        self.assertEqual(col["groups"][-1]["data"], ["가동 시간", "생산 수량"])
        with self.assertRaises(CollectionError):                                # g2 에 이미 있는 설비
            self.edit(col, op="move_target", id="g5", index=0, to="g2")
        col = self.edit(col, op="move_target", id="g5", index=0, to="g1")
        self.assertEqual((col["groups"][-1]["targets"], col["groups"][0]["targets"]), (["침지조"], ["침지조", "feeder"]))
        col = self.edit(col, op="remove_target", id="g5", index=0)
        col = self.edit(col, op="remove_group", id="g5")
        self.assertEqual([g["id"] for g in col["groups"]], ["g1", "g2", "g3", "g4"])

    def test_kind_follows_master_quantity(self):
        # 데이터 수집장치: 신규 2대(g2, g3 가 씀), 기존 1대(g1). 모자라지 않은 쪽을 고른다
        col = self.edit(self.col, op="add_group", ref="col")
        self.assertEqual(col["groups"][-1]["kind"], "existing")
        col = self.edit(self.edit(self.col, op="remove_group", id="g2"), op="add_group", ref="col")
        self.assertEqual(col["groups"][-1]["kind"], "new")

    def test_collector_must_be_master_hw(self):
        from collection import apply_edit
        for op in ({"op": "add_group", "ref": "없는 장치"}, {"op": "add_input", "ref": "없는 장치"},
                   {"op": "set_collector", "id": "g1", "ref": "없는 장치"}, {"op": "모름"}, {"op": "remove_target", "id": "g1", "index": 5},
                   {"op": "remove_group", "id": "없음"}):
            with self.assertRaises(CollectionError, msg=str(op)):
                apply_edit(self.col, self.prj, op)

    def test_input_is_manual_group(self):
        col = self.edit(self.col, op="add_input", ref="tab", process="포장")
        g = col["groups"][-1]
        self.assertEqual((g["collector"], g["manual"], g["process"]), ("tab", True, "포장"))

    def test_upper_and_office_order(self):
        col = self.edit(self.col, op="add_upper", name="클라우드", index=0)
        self.assertEqual(col["upper"][0], "클라우드")
        with self.assertRaises(CollectionError):
            self.edit(col, op="add_upper", name="클 라우드")                      # 띄어쓰기만 다른 같은 이름
        col = self.edit(col, op="move_upper", index=0, to=len(col["upper"]))
        self.assertEqual(col["upper"][-1], "클라우드")
        col = self.edit(col, op="remove_upper", index=len(col["upper"]) - 1)
        self.assertNotIn("클라우드", col["upper"])
        col = self.edit(col, op="add_office", ref="PC - 생산량")
        self.assertEqual(col["office"], ["mon", "Mobile", "PC - 생산량"])
        with self.assertRaises(CollectionError):
            self.edit(col, op="add_office", ref="관제 모니터")                    # 명칭으로 적어도 같은 설비이고, 기준정보 수량(1대)을 이미 놓았다
        col = self.edit(col, op="move_office", index=2, to=0)
        self.assertEqual(col["office"], ["PC - 생산량", "mon", "Mobile"])
        col = self.edit(col, op="remove_office", index=0)
        col = self.edit(col, op="set_link", which="upper", text="MQTT")
        self.assertEqual((col["office"], col["upper_link"]), (["mon", "Mobile"], "MQTT"))
        one = normalize(dict(col, upper=["MES"]))
        with self.assertRaises(CollectionError):                                # 상위 시스템은 하나 이상
            self.edit(one, op="remove_upper", index=0)

    def test_move_group_keeps_line_bundles(self):
        col = normalize(dict(self.col, lines=[{"name": "라인1", "groups": ["g1", "g2"]}]))
        col = self.edit(col, op="move_group", id="g2", before="g1")
        self.assertEqual(col["lines"][0]["groups"], ["g2", "g1"])
        with self.assertRaises(CollectionError):                                # 라인 밖의 열과는 바꾸지 않는다
            self.edit(col, op="move_group", id="g3", before="g2")
        plain = self.edit(self.col, op="move_group", id="g3", before="g1")
        self.assertEqual([g["id"] for g in plain["groups"]], ["g3", "g1", "g2", "g4"])
        plain = self.edit(plain, op="move_group", id="g3", after="g2")
        self.assertEqual([g["id"] for g in plain["groups"]], ["g1", "g2", "g3", "g4"])

    def test_missing_parts(self):
        from collection import apply_edit, missing_parts
        self.assertEqual(missing_parts(self.prj, self.col), ["그룹 2(데이터 수집장치)의 PLC 통신 방식이 없습니다"])
        col = apply_edit(self.col, self.prj, {"op": "set_port", "id": "g2", "text": "RS485"})
        self.assertEqual(missing_parts(self.prj, col), [])
        col = apply_edit(col, self.prj, {"op": "add_group", "ref": "col"})
        col = apply_edit(col, self.prj, {"op": "set_plc", "id": "g5", "on": True})
        col = apply_edit(col, self.prj, {"op": "set_port", "id": "g5", "text": ""})
        got = missing_parts(self.prj, col)
        # 새 그룹은 대상 설비·데이터 항목이 비어 있지만 그럴 수 있으므로 알리지 않는다(2026-12-04 사용자 지시)
        self.assertEqual(got, ["그룹 5(데이터 수집장치)의 PLC 통신 방식이 없습니다"])
        self.assertTrue(missing_parts(self.prj, normalize({"groups": []}))[0].startswith("집계 장치가 없습니다"))


class TestOfficeInstances(unittest.TestCase):
    """같은 연결 기기를 여러 번 놓기(2026-12-04 사용자 요청: 태블릿 PC 를 둘 이상 놓으면 다시 하나로 합쳐졌다. 담꽃 V3.1 2.1 은 공정마다
    태블릿 PC·바코드 스캐너가 있다). 놓은 것마다 열쇠("scan", "scan~2")가 따로이고, 설비·이름은 번호를 떼고 찾는다."""

    def setUp(self):
        self.prj = _project()
        self.prj.equipment.append(Equipment("scan", "바코드 스캐너", qty_new={"침지": 2}, qty_existing={"포장": 1}))
        self.col = _collection()

    def edit(self, col, **op):
        from collection import apply_edit
        return check_input(apply_edit(col, self.prj, op), self.prj)

    def test_same_device_can_be_added_many_times(self):
        from collection import office_base, office_placed
        col = self.edit(self.col, op="add_office", ref="scan")
        col = self.edit(col, op="add_office", ref="scan")                        # 전에는 "이미 연결 기기에 있습니다"
        self.assertEqual(col["office"], ["mon", "Mobile", "scan", "scan~2"])
        col = self.edit(col, op="add_office", ref="바코드 스캐너")                # 명칭으로 적어도 같은 설비의 셋째 것
        self.assertEqual(col["office"][-1], "scan~3")
        self.assertEqual([office_base(k) for k in col["office"]], ["mon", "Mobile", "scan", "scan", "scan"])
        scan = next(x for x in self.prj.equipment if x.id == "scan")
        self.assertEqual(office_placed(self.prj, col, scan), 3)
        with self.assertRaises(CollectionError) as cm:                            # 기준정보 수량(3대)을 모두 놓았으면 까닭을 알린다
            self.edit(col, op="add_office", ref="scan")
        self.assertIn("기준정보 수량 3대", str(cm.exception))
        self.assertNotIn("~", str(cm.exception))
        col = self.edit(col, op="remove_office", index=col["office"].index("scan~2"))   # 하나를 빼면 그것만 빠진다
        self.assertEqual(col["office"], ["mon", "Mobile", "scan", "scan~3"])
        col = self.edit(col, op="add_office", ref="scan")                        # 빈 번호 중 가장 작은 것
        self.assertEqual(col["office"], ["mon", "Mobile", "scan", "scan~3", "scan~2"])
        col = self.edit(col, op="move_office", index=4, to=0)                    # 순서 바꾸기
        self.assertEqual(col["office"][0], "scan~2")

    def test_count_is_the_sum_of_instances(self):
        from collection import office_placed
        scan = next(x for x in self.prj.equipment if x.id == "scan")
        col = self.edit(self.col, op="add_office", ref="scan")
        col = self.edit(col, op="set_office_count", index=2, n=2)
        self.assertEqual(office_placed(self.prj, col, scan), 2)
        col = self.edit(col, op="add_office", ref="scan")                        # 3대 중 2대를 놓았으므로 하나 더
        self.assertEqual((col["office_counts"], office_placed(self.prj, col, scan)), ({"scan": 2}, 3))
        with self.assertRaises(CollectionError):
            self.edit(col, op="add_office", ref="scan")
        # 수집 그룹의 대상 설비로 쓴 대수도 놓은 것으로 센다(화면의 hwQtyLeft 와 같은 셈)
        used = self.edit(self.edit(self.col, op="add_target", id="g1", ref="scan"), op="set_count", id="g1", role="t", index=1, n=2)
        used = self.edit(used, op="add_office", ref="scan")
        with self.assertRaises(CollectionError):
            self.edit(used, op="add_office", ref="scan")

    def test_settings_are_per_instance(self):
        col = self.edit(self.edit(self.col, op="add_office", ref="scan"), op="add_office", ref="scan")
        i1, i2 = col["office"].index("scan"), col["office"].index("scan~2")
        col = self.edit(col, op="set_office_at", index=i2, host="g1")
        col = self.edit(col, op="set_office_side", index=i2, side="left")
        col = self.edit(col, op="set_office_style", index=i2, border="solid")
        col = self.edit(col, op="set_office_side", index=i1, side="top")
        col = self.edit(col, op="add_office_note", index=i2, lines=["작업자", "품목코드"])
        self.assertEqual(col["office_at"], {"scan~2": {"host": "g1"}})
        self.assertEqual(col["office_side"], {"scan~2": "left", "scan": "top"})
        self.assertEqual(col["office_style"], {"scan~2": {"border": "solid"}})
        self.assertEqual(col["office_notes"][0]["office"], "scan~2")
        col = self.edit(col, op="remove_office", index=i1)                       # 첫째 것을 빼도 둘째 것의 값은 남는다
        self.assertEqual(col["office"], ["mon", "Mobile", "scan~2"])
        self.assertEqual((col["office_at"], col["office_side"], col["office_style"]),
                         ({"scan~2": {"host": "g1"}}, {"scan~2": "left"}, {"scan~2": {"border": "solid"}}))
        self.assertEqual(len(col["office_notes"]), 1)

    def test_free_text_device_many_times(self):
        col = self.edit(self.col, op="add_office", ref="Mobile")
        col = self.edit(col, op="add_office", ref="Mo bile")                      # 띄어쓰기만 다르면 같은 기기
        self.assertEqual(col["office"], ["mon", "Mobile", "Mobile~2", "Mobile~3"])
        with self.assertRaises(CollectionError):                                  # 끝의 '~숫자'는 놓은 번호라 이름으로 쓸 수 없다
            self.edit(col, op="add_office", ref="키오스크~2")
        self.assertEqual(free_names(self.prj, col).count("Mobile"), 1)
        self.assertFalse(any("~" in n for n in free_names(self.prj, col)))

    def test_normalize_keeps_keys_and_separates_exact_duplicates(self):
        self.assertEqual(normalize({"office": ["scan~2", "scan", "Mobile"]})["office"], ["scan~2", "scan", "Mobile"])   # 기존 파일은 그대로
        col = normalize({"office": ["scan", "scan", "Mobile", "Mobile", "scan~2"], "office_side": {"scan~2": "top", "scan~3": "left"}})
        self.assertEqual(col["office"], ["scan", "scan~3", "Mobile", "Mobile~2", "scan~2"])   # 글자가 같은 항목은 새 열쇠를 받는다
        self.assertEqual(len(set(col["office"])), 5)
        self.assertEqual(col["office_side"], {"scan~2": "top", "scan~3": "left"})

    def test_names_and_checks_count_instances_once(self):
        from collection import diagram_names, display_name, mentioned_ids, missing_parts, office_base
        col = self.edit(self.edit(self.col, op="add_office", ref="scan"), op="add_office", ref="scan")
        self.assertIn("scan", mentioned_ids(self.prj, col))
        self.assertIn("바코드스캐너", diagram_names(self.prj, col))
        self.assertFalse(any("~" in n for n in diagram_names(self.prj, col)))
        self.assertEqual([display_name(self.prj, office_base(k)) for k in col["office"]][-2:], ["바코드 스캐너", "바코드 스캐너"])
        found = check_collection(self.prj, col) + missing_parts(self.prj, col)
        self.assertFalse(any("~" in m or "바코드 스캐너" in m for m in found), found)   # 두 번 놓았다고 뜨는 알림이 없다
        self.assertIn("신규 설비 '바코드 스캐너'이(가) HW 구성도에 없습니다", check_collection(self.prj, self.col))

    def test_removed_equipment_takes_every_instance_and_restores_them(self):
        from collection import remove_refs, restore_refs
        col = self.edit(self.edit(self.col, op="add_office", ref="scan"), op="add_office", ref="scan")
        col = self.edit(col, op="move_office", index=3, to=0)                    # scan~2, mon, Mobile, scan
        col = self.edit(col, op="set_office_at", index=0, host="g1")
        col = self.edit(col, op="set_office_count", index=3, n=2)
        col = self.edit(col, op="set_office_style", index=0, border="dashed", edge="#7030a0")
        col = self.edit(col, op="add_office_note", index=0, lines=["작업자"])
        pruned, rec = remove_refs(col, "scan")
        self.assertEqual(pruned["office"], ["mon", "Mobile"])                    # 놓은 것 모두 뺀다
        for key in ("office_at", "office_counts", "office_style", "office_notes"):
            self.assertFalse(pruned.get(key), key)
        self.assertEqual(normalize(pruned)["office"], ["mon", "Mobile"])
        back = normalize(restore_refs(pruned, rec, "scan9"))                      # 되살린 설비의 식별자가 달라도 놓은 번호와 값은 그대로
        self.assertEqual(back["office"], ["scan9~2", "mon", "Mobile", "scan9"])
        self.assertEqual(back["office_at"], {"scan9~2": {"host": "g1"}})
        self.assertEqual(back["office_counts"], {"scan9": 2})
        self.assertEqual(back["office_style"], {"scan9~2": {"border": "dashed", "edge": "#7030a0"}})
        self.assertEqual([(n["office"], n["lines"]) for n in back["office_notes"]], [("scan9~2", ["작업자"])])
        old = restore_refs(pruned, {"office": [[0, "scan", {"host": "g1"}]]}, "scan")   # 이 고침 전에 남긴 기록(항목 셋)도 읽는다
        self.assertEqual((old["office"][0], old["office_at"]), ("scan", {"scan": {"host": "g1"}}))
