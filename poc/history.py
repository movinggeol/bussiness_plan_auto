"""삭제·변경 기록(고객사 폴더의 history.jsonl, docs/layout_tool.md 4.13절).

지우거나 크게 바꾼 작업을 누가(PC 이름, Windows 사용자), 어느 창에서 했는지 한 줄씩 남긴다(2026-12-03, 사용자 점검:
삭제 기록에 누가·어느 창에서 지웠는지가 없었다). 바꾸기 전 사본(backup/)을 남긴 작업은 사본 이름을 함께 적어
관리 창의 '변경 기록'에서 그 직전으로 되돌린다.

창 구분: 화면은 창(탭)마다 정한 식별자를 머리글 X-Client 로 보낸다. 서버는 요청을 받을 때 set_window 로 이 스레드의
창을 정하고, 기록할 때 함께 적는다. 명령(bpa.py)에서 한 작업은 창이 빈 값이다.
"""
from __future__ import annotations

import getpass
import json
import os
import platform
import threading
from datetime import datetime
from pathlib import Path

HISTORY_FILE = "history.jsonl"
BIG_LAYOUT = 5                  # 한 번에 이 수 이상의 도면 표시를 지우면(또는 모두 지우면) 지우기 전 사본을 남긴다

_local = threading.local()


def set_window(window: str) -> None:
    """이 스레드(요청)의 창 식별자를 정한다. 글자·숫자·'-'만 32자까지 받는다."""
    _local.window = "".join(c for c in str(window or "") if c.isalnum() or c == "-")[:32]


def actor() -> dict:
    """{"pc": PC 이름, "user": Windows 사용자, "window": 창 식별자}."""
    try:
        user = getpass.getuser()
    except (OSError, KeyError):
        user = ""
    return {"pc": os.environ.get("COMPUTERNAME") or platform.node(), "user": user, "window": getattr(_local, "window", "")}


def record(pdir: Path, action: str, detail: str = "", count: int | None = None, backup: Path | str | None = None) -> dict:
    """기록 한 줄을 더한다. backup: 이 작업 직전의 사본 폴더(또는 이름). 쓰지 못해도 작업은 막지 않는다."""
    entry = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "action": action, "detail": detail}
    if count is not None:
        entry["count"] = count
    if backup:
        entry["backup"] = Path(backup).name
    entry.update(actor())
    try:
        with open(Path(pdir) / HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return entry


def read(pdir: Path, limit: int = 100) -> list[dict]:
    """기록(새것부터, limit 개까지). 읽지 못한 줄은 건너뛴다."""
    path = Path(pdir) / HISTORY_FILE
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out[::-1][:limit]


def who(entry: dict) -> str:
    """화면·문장에 쓰는 '사용자 @ PC (창 xxxx)'."""
    s = entry.get("user") or "?"
    if entry.get("pc"):
        s += " @ " + entry["pc"]
    if entry.get("window"):
        s += f" (창 {entry['window']})"
    return s
