"""오래 걸리는 작업의 진행률(%) 어림(2026-11-26 사용자 요청: 작업이 걸릴 때 몇 % 됐는지 띄운다).

대상: 설비 부분 찾기(analyze), 고친 결과 보기(preview), 사업계획서 반영(sync), 도면에서 장소 찾기(rooms), PPT 새 도형 Claude 읽기(pptx).
이 작업들은 대부분의 시간이 한글 PDF 변환과 Claude 응답 대기라 실제 진척을 셀 수 없다. 그래서 경과 시간을 이 고객사에서 같은 작업이
최근 걸린 시간(없으면 기본값)과 견줘 어림하고, 끝나기 전에는 CAP(95%)를 넘지 않는다. 설비 부분 찾기의 진행 문구에 "k/n"(Claude 가
읽은 묶음 수)이 있으면 그만큼은 넘는다(15 + 60 x k/n %). 끝나면 100% 이다.

걸린 시간은 고객사 폴더 out/job_times.json 에 작업마다 최근 KEEP 번을 둔다(다시 만들 수 있는 실행 기록, 성공한 실행만).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from equipment import atomic_write

DEFAULT_SECONDS = {"analyze": 240, "preview": 150, "sync": 120, "rooms": 90, "pptx": 90}
KEEP = 3
CAP = 95
TIMES_FILE = Path("out") / "job_times.json"


def _load(pdir) -> dict:
    p = Path(pdir) / TIMES_FILE
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def expected_seconds(pdir, kind: str) -> float:
    """이 작업이 보통 걸리는 초: 최근 KEEP 번의 평균, 기록이 없으면 DEFAULT_SECONDS."""
    got = [s for s in _load(pdir).get(kind, []) if isinstance(s, (int, float)) and s > 0]
    return sum(got) / len(got) if got else DEFAULT_SECONDS.get(kind, 120)


def record(pdir, kind: str, seconds: float) -> None:
    """성공한 실행의 걸린 시간을 남긴다(최근 KEEP 번). 기록하지 못해도 작업 결과에는 영향이 없다."""
    data = _load(pdir)
    data[kind] = ([s for s in data.get(kind, []) if isinstance(s, (int, float))] + [round(float(seconds), 1)])[-KEEP:]
    try:
        p = Path(pdir) / TIMES_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(p, json.dumps(data, ensure_ascii=False, indent=2))
    except OSError:
        pass


def estimate(kind: str, elapsed: float, expected: float, step: str = "") -> int:
    """진행률(0~CAP). 경과 시간 / 보통 걸리는 시간, 설비 부분 찾기는 읽은 묶음 수 k/n 만큼은 넘는다."""
    pct = min(CAP, int(100 * max(0.0, elapsed) / max(1.0, expected)))
    m = re.search(r"(\d+)\s*/\s*(\d+)", step or "") if kind == "analyze" else None
    if m and int(m.group(2)) > 0:
        pct = max(pct, min(CAP, 15 + int(60 * int(m.group(1)) / int(m.group(2)))))
    return pct
