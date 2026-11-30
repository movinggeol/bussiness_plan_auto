"""견적서 + 보충 입력(overrides.json)으로 설비 마스터(project.json)를 만든다.

사용: python p1_build_master.py <프로젝트 폴더> <설비규격.xlsx>
- overrides.json 의 quotes 를 순서대로 읽고, 같은 설비가 뒤 견적서에 또 나오면 뒤 값으로 덮어쓴다
  (예: 협약변경 견적서가 원가계산 견적서를 덮어씀).
- 공정별 수량·기존 수량·그림·식별자는 견적서에 없으므로 overrides.json 에서 받는다.
- 화면에서 바꾼 명칭(overrides.json 의 equipment 항목 name)이 있으면 그 명칭을 쓰고, 견적서의 명칭은 quote_name 에 적는다.
- 배치 화면에서 삭제한 견적서 설비(overrides.json 의 removed)는 빼고, 화면에서 추가한 설비(added)는 넣는다.
- 화면에서 추가한 설비가 나중에 견적서에도 들어가면(이름은 띄어쓰기 무시로 대조) 하나로 합친다. 모델·규격·단가는 견적서에서,
  식별자(배치가 참조한다)·공정별 수량·그림 등은 화면 입력에서 가져온다. 합친 설비는 견적서 설비가 되므로, 다음에 화면에서
  저장하면 added 에서 빠지고 equipment 에 적힌다(master_edit.save_master).
"""
import json
import re
import sys
from pathlib import Path

from equipment import (DEFAULT_NEW_COLOR, EXISTING_COLOR, MANUAL_SOURCE, Equipment, Project, classify, load_catalog,
                       merge_quotes, quote_label_key)
from hwpx_doc import norm


def build(project_dir: Path, catalog_xlsx: str, say=print) -> Project:
    """say: [합침]·[제외]·[주의] 알림을 받는 함수. 명령은 출력하고, 화면(master_edit.rebuild_master)은 모아서 창에 보인다."""
    ov = json.loads((project_dir / "overrides.json").read_text(encoding="utf-8"))
    catalog = load_catalog(catalog_xlsx)
    # 견적서 품목의 열쇠는 명칭(띄어쓰기 무시), 한 견적서에 같은 명칭이 여럿이면 모델명(없으면 규격)을 붙인 것(merge_quotes)
    merged, dups = merge_quotes(project_dir, ov["quotes"])

    def key_of(m: dict) -> str:                       # 화면에서 추가한 설비의 열쇠(견적서 품목과 같은 규칙)
        return norm(quote_label_key(m["name"], m.get("model", ""), m.get("spec", ""), norm(m["name"]) in dups))
    extra = {norm(k): v for k, v in ov["equipment"].items()}
    for v in ov["equipment"].values():                # 화면에서 바꾼 명칭으로 견적서를 고친 경우에도 같은 설비로 본다
        if v.get("name"):
            extra.setdefault(norm(v["name"]), v)
    removed = {norm(n) for n in ov.get("removed", [])}
    added = {key_of(m): m for m in ov.get("added", [])}
    for key in added.keys() & merged.keys():          # 화면에서 추가한 뒤 견적서에도 넣은 설비: 화면 입력 값을 우선한다
        say(f"[합침] {merged[key]['name']}: 화면에서 추가한 설비를 견적서 품목과 합쳤습니다(식별자 {added[key]['id']})")
        extra[key] = added[key]
    equipment = []
    for key, it in merged.items():
        if key in removed:
            say(f"[제외] {it['name']}: 배치 화면에서 삭제한 설비입니다(overrides.json 의 removed)")
            continue
        x = extra.get(key, {})
        group, sub = classify(it["name"], catalog)
        qty_new = x.get("qty_new") or {}
        if sum(qty_new.values()) != it["qty"]:
            say(f"[주의] {it['name']}: 견적 수량 {it['qty']} 과 공정별 신규 수량 합 {sum(qty_new.values())} 이 다릅니다")
        name = x.get("name") or it["name"]            # 화면에서 바꾼 명칭(문서 표기)이 있으면 그것을 쓴다
        equipment.append(Equipment(
            # 같은 명칭이 여럿인 품목의 식별자는 열쇠에서 파일 이름에 못 쓰는 글자를 뺀 것(images/<식별자> 로 쓴다)
            id=x.get("id", key if norm(it["name"]) not in dups else re.sub(r'[\\/:*?"<>|]', "_", key)),
            name=name, group=x.get("group", group), subgroup=x.get("subgroup", sub),
            model=it["model"], spec=it["spec"], unit_price=it["unit_price"], qty_new=qty_new,
            qty_existing=x.get("qty_existing") or {}, image=x.get("image", ""), source=it["source"],
            maker=x.get("maker", ""), quote_qty=it["qty"], in_legend=x.get("in_legend"), qty_plan=x.get("qty_plan") or {},
            quote_name=it["name"] if name != it["name"] else ""))
    # 배치 화면에서 추가한 설비(견적서에 없음). 출처를 '화면 입력'으로 적어 화면에서 계속 고칠 수 있게 한다.
    for m in ov.get("added", []):
        if key_of(m) in merged:                       # 견적서 품목과 합쳤다
            continue
        equipment.append(Equipment(
            id=m["id"], name=m["name"], group=m.get("group", "자동화 설비"), subgroup=m.get("subgroup", ""),
            model=m.get("model", ""), spec=m.get("spec", ""), unit_price=int(m.get("unit_price", 0)),
            qty_new=m.get("qty_new") or {}, qty_existing=m.get("qty_existing") or {}, image=m.get("image", ""),
            source=MANUAL_SOURCE, maker=m.get("maker", ""), in_legend=m.get("in_legend"), qty_plan=m.get("qty_plan") or {}))
    # N/W 구축비 항목은 정해진 견적 양식이 없어 overrides.json 의 network 목록으로 받는다
    for i, nw in enumerate(ov.get("network", [])):
        equipment.append(Equipment(
            id=nw.get("id", f"nw{i + 1}"), name=nw["name"], group=nw.get("group", "네트워크"), spec=nw.get("spec", ""),
            unit_price=int(nw["unit_price"]), qty_new={"-": int(nw.get("qty", 1))}, maker=nw.get("maker", ""),
            source=nw.get("source", "overrides.json"), cost_type="NW", image=nw.get("image", ""), in_legend=nw.get("in_legend")))
    return Project(company=ov["company"], business=ov["business"], processes=ov["processes"],
                   equipment=equipment, new_color=ov.get("new_color", DEFAULT_NEW_COLOR),
                   existing_color=ov.get("existing_color", EXISTING_COLOR),
                   numbering=list(ov.get("numbering") or []), legend=dict(ov.get("legend") or {}), funding=dict(ov.get("funding") or {}),
                   locations=list(ov["locations"]) if isinstance(ov.get("locations"), list) else None)   # 설치 위치(2026-11-25)


if __name__ == "__main__":
    pdir = Path(sys.argv[1])
    prj = build(pdir, sys.argv[2])
    prj.save(pdir / "project.json")
    for e in prj.equipment:
        print(f"{e.name:10} {e.group}/{e.subgroup or '-':6} 단가 {e.unit_price:>11,}원 신규 {e.qty_new} 기존 {e.qty_existing} 금액 {e.amount:,}원")
    print(f"H/W 합계 {prj.hw_total:,}원 -> project.json 저장")
