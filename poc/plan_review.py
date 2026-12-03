"""사업계획서 설비 관련 부분 찾기(Claude API)와 고치기 전후 미리 보기, 적용.

사업계획서마다 양식과 목차가 달라 제목으로 찾는 규칙만으로는 설비 관련 부분을 다 찾지 못한다(2026-11-20 사용자 요청).
그래서 사업계획서 PDF(글자와 쪽 그림)와 설비 기준정보를 Claude API에 보내, 설비 관련 부분의 쪽·위치·기준정보와의 차이·
고칠 문장을 받는다. 지침은 review_prompt.md 에 있고 코드와 따로 고칠 수 있다.

흐름(화면의 "설비 부분 찾기" 창)
1. analyze: 버전의 PDF(없으면 한글로 만든다)를 보내 찾은 곳(findings)을 받는다. review/<버전 id>.json 에 저장하고,
   찾은 곳마다 PDF에서 위치를 찾아 강조한 캡처(review/<버전 id>/b_<번호>.png)를 만든다. 같은 버전을 다시 열면 저장한 결과를 쓴다.
2. preview: 사용자가 고른 곳을 고친다. 도구 항목(tables, t16, legend, layout, hw)은 지금의 사업계획서 반영(run_sync)으로,
   설비 값만 바꾸는 문장은 before -> after 로 바꾼다. 결과 PDF에서 같은 곳을 찾아 고친 뒤 캡처(a_<번호>.png)를 만든다.
3. adopt: 미리 본 결과를 새 사업계획서 버전으로 등록한다.

자료를 보내는 범위: 사용자 결정(2026-11-20)으로 PDF의 글자와 쪽 그림을 함께 보낸다(저장소 CLAUDE.md 의 예외).
한글이 없어 PDF 를 만들 수 없는 PC(Q-MES 운영 서버 등, 2026-12-03 사용자 결정)에서는 PDF 대신 HWPX 의 글(문단·표)과 문서 안
그림을 보내고(plan_text.py), 캡처 없이 절·인용 글로 보인다. 미리 보기도 결과 PDF 없이 고친 문서만 만든다(docs/no_office.md).
실행 방식(REVIEW_BACKEND): cli(기본)는 이 PC에 로그인된 Claude Code 를 claude -p 로 불러 구독으로 처리한다(추가 비용 없음).
api 는 API 키로 보내며 크레딧이 차감된다. 모델은 ANTHROPIC_MODEL, 없으면 claude-sonnet-5-5. 설계: docs/plan_review.md
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from equipment import Project, atomic_write

REVIEW_DIR = "review"
PROMPT_FILE = Path(__file__).with_name("review_prompt.md")
MODEL = "claude-sonnet-5-5"                   # 기본 모델(2026-11-23 사용자 결정, 정답표 채점 1위). .env 나 환경변수 ANTHROPIC_MODEL 로 바꾼다
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"   # 저장소 맨 위의 .env (키 값은 코드·기록에 옮기지 않는다)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
EFFORT = "high"
MAX_PDF = 32 * 1024 * 1024                    # 요청 하나의 크기 한도
BACKENDS = ("cli", "api")                     # cli: Claude Code 구독 로그인(추가 비용 없음), api: API 키(크레딧 차감)
# Claude Code 의 Read 도구는 10쪽을 넘는 PDF 를 쪽 범위로만 읽고, 쪽 범위 읽기에는 pdftoppm(poppler)이 있어야 한다.
# 이 PC에는 없으므로(2026-11-20 확인) PDF 를 10쪽 이하 파일로 나눠 통째로 읽게 한다(글자와 그림이 함께 들어간다).
CLI_PAGES = 10
CLI_TIMEOUT = 40 * 60                         # 초
CLI_DROP_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_PID", "CLAUDE_AGENT_SDK_VERSION", "CLAUDE_EFFORT")
CLI_KEEP_ENV = ("CLAUDE_CODE_OAUTH_TOKEN",)   # 서버의 구독 토큰(claude setup-token). CLAUDE_CODE_* 를 빼도 이것은 넘긴다
# 모델별 가격(달러 / 100만 토큰, 2026-11 기준, 캐시는 5분 쓰기·읽기)과 요청에서 쓸 수 있는 기능
MODELS = {
    "claude-opus-5-5": {"price": (4.0, 20.0, 5.0, 0.20), "effort": True, "fallbacks": True, "max_tokens": 64000},
    "claude-fable-5-2": {"price": (8.0, 40.0, 10.0, 0.20), "effort": True, "fallbacks": True, "max_tokens": 64000},
    "claude-sonnet-5-5": {"price": (2.0, 10.0, 2.5, 0.10), "effort": True, "fallbacks": True, "max_tokens": 64000},
    "claude-haiku-5-5": {"price": (0.10, 0.50, 0.125, 0.01), "effort": True, "fallbacks": False, "max_tokens": 64000,
                         "long": (100_000, (0.50, 2.50, 0.625, 0.05))},     # 입력이 10만 토큰을 넘으면 단가가 오른다(캐시 단가는 어림)
    "claude-haiku-4-5": {"price": (1.0, 5.0, 1.25, 0.10), "effort": False, "fallbacks": False, "max_tokens": 64000},
}
PRICE = dict(zip(("input", "output", "cache_write", "cache_read"), MODELS[MODEL]["price"]))   # 기본 모델 가격(문서용)
TOOL_ITEMS = ("tables", "t16", "legend", "layout", "hw", "none")
RELATIONS = ("tool_item", "equipment_value", "needs_rewrite", "reference_only")
HIGHLIGHT = "#ED7D31"                         # 캡처의 강조 테두리(주황, 빨간색은 쓰지 않는다)
SPECIFIC_QUOTE = 15                           # 띄어쓰기를 뺀 글자 수. 인용 전체가 이만큼 길게 맞으면 범위보다 글자를 믿는다

_FINDING = {
    "type": "object",
    "properties": {
        "page": {"type": "integer"}, "printed_page": {"type": "string"}, "section": {"type": "string"},
        "kind": {"type": "string", "enum": ["table", "picture", "text"]}, "topic": {"type": "string"},
        "quote": {"type": "string"}, "region": {"type": "array", "items": {"type": "number"}},
        "owner": {"type": "string", "enum": ["설비", "다른 담당"]},
        "relation": {"type": "string", "enum": list(RELATIONS)},
        "tool_item": {"type": "string", "enum": list(TOOL_ITEMS)},
        "issue": {"type": "string"}, "before": {"type": "string"}, "after": {"type": "string"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["page", "printed_page", "section", "kind", "topic", "quote", "region", "owner", "relation", "tool_item",
                 "issue", "before", "after", "confidence"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}, "findings": {"type": "array", "items": _FINDING}},
    "required": ["summary", "findings"],
    "additionalProperties": False,
}


class ReviewError(ValueError):
    """화면에 그대로 보여 줄 수 있는 오류."""


# ---------- 보낼 자료 ----------
def master_summary(prj: Project, col: dict | None = None) -> dict:
    """Claude 에 보내는 설비 기준정보 요약(원 단위 금액, 열별 수량, 수집 구성의 그룹). 수량의 열은 설치 위치를 정한 고객사면
    설치 위치(2.2 설치 수량 열, 2026-11-25), 아니면 공정이다."""
    by = "설치 위치별" if prj.locations is not None else "공정별"
    eqs = []
    for e in prj.equipment:
        eqs.append({"명칭": e.name, "구분": e.group, "세부 구분": e.subgroup, "비용 구분": e.cost_type,
                    "규격": e.spec, "단가(원)": e.unit_price, f"신규 수량({by})": e.qty_new,
                    f"기존 수량({by})": e.qty_existing, "신규 합계": e.new_total, "기존 합계": e.existing_total})
    out = {"고객사": prj.company, "사업": prj.business, "공정(제조공정도 순서)": prj.processes, "설비": eqs}
    if prj.locations is not None:
        out["설치 위치(2.2 설치 수량 열 순서)"] = prj.locations
    if col and col.get("groups"):
        out["데이터 수집 그룹"] = [{k: v for k, v in g.items() if v not in (None, "", [], {})} for g in col["groups"]]
        if col.get("renamed"):
            out["renamed"] = col["renamed"]
    return out


def plan_pdf(pdir: Path, pid: str, convert=None) -> Path:
    """버전의 PDF(plans/<id>.pdf). 없거나 .hwpx 보다 오래되었으면 한글로 만든다. convert(원본, 결과): 시험에서 바꿔 끼운다."""
    from workspace import plan_hwpx
    src = plan_hwpx(pdir, pid)
    if src is None:
        raise ReviewError("한글 변환을 마친 사업계획서 버전을 선택하십시오.")
    pdf = src.with_suffix(".pdf")
    if not pdf.exists() or pdf.stat().st_mtime < src.stat().st_mtime:
        if convert is None:
            from hwp_auto import hwp_convert
            hwp_convert(src, pdf, "PDF")
        else:
            convert(src, pdf)
    return pdf


def can_pdf(convert=None) -> bool:
    """결과 PDF 를 만들 수 있는가: 시험의 convert 가 있거나 이 PC에 한글이 있다."""
    from hwp_auto import has_hangul
    return convert is not None or has_hangul()


def review_source(pdir: Path, pid: str, convert=None) -> tuple[str, Path]:
    """찾기에 보낼 자료: ("pdf", PDF) 또는 ("text", HWPX). 한글이 없는 PC(서버 등, 2026-12-03 사용자 결정)에서는 이미 만든 PDF 가
    없으면 HWPX 의 글과 그림을 보낸다(plan_text.py)."""
    from workspace import plan_hwpx
    src = plan_hwpx(pdir, pid)
    if src is None:
        raise ReviewError("한글 변환을 마친 사업계획서 버전을 선택하십시오.")
    pdf = src.with_suffix(".pdf")
    if can_pdf(convert) or (pdf.exists() and pdf.stat().st_mtime >= src.stat().st_mtime):
        return "pdf", plan_pdf(pdir, pid, convert)
    return "text", src


def load_env(path: Path | None = None) -> None:
    """저장소 맨 위의 .env(이름=값 줄)를 환경변수로 읽는다. 이미 설정된 환경변수는 바꾸지 않는다.
    실행 파일로 쓸 때는 실행기가 BPA_ENV_FILE 로 사용자 설정 파일(settings.env)을 알려 준다(docs/local_exe.md 6.2절)."""
    p = Path(path or os.environ.get("BPA_ENV_FILE") or ENV_FILE)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def model_name() -> str:
    """쓸 모델: 환경변수(또는 .env)의 ANTHROPIC_MODEL, 없으면 MODEL."""
    load_env()
    return os.environ.get("ANTHROPIC_MODEL") or MODEL


def request_args(model: str) -> dict:
    """모델에 맞는 요청 인자. Haiku 4.5 는 노력(effort)을 받지 않고, Haiku 는 서버 대체 모델(fallbacks)이 없다."""
    cap = MODELS.get(model, MODELS[MODEL])
    out_cfg = {"format": {"type": "json_schema", "schema": SCHEMA}}
    if cap["effort"]:
        out_cfg["effort"] = EFFORT
    args = {"model": model, "max_tokens": cap["max_tokens"], "output_config": out_cfg}
    if cap["fallbacks"]:
        args.update(betas=[FALLBACK_BETA], fallbacks="default")
    return args


def _client():
    """Claude API 클라이언트. 자격 증명이 없으면 무엇을 해야 하는지 알린다(키 값은 보이지 않는다)."""
    import anthropic
    load_env()
    has_env = any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"))
    has_profile = (Path.home() / ".config" / "anthropic").exists()
    if not (has_env or has_profile):
        raise ReviewError("Claude API 키가 없습니다. 저장소 맨 위 .env나 환경변수에 ANTHROPIC_API_KEY를 넣은 뒤 서버(bpa.py layout)를 다시 실행하십시오.")
    return anthropic.Anthropic()


def cost_usd(usage: dict, model: str = MODEL) -> float:
    cap = MODELS.get(model, MODELS[MODEL])
    pin, pout, pw, pr = cap["price"]
    total_in = sum(usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    if cap.get("long") and total_in > cap["long"][0]:
        pin, pout, pw, pr = cap["long"][1]
    return round((usage.get("input_tokens", 0) * pin + usage.get("output_tokens", 0) * pout
                  + usage.get("cache_creation_input_tokens", 0) * pw
                  + usage.get("cache_read_input_tokens", 0) * pr) / 1_000_000, 4)


# ---------- Claude Code CLI(구독) ----------
def backend() -> str:
    """찾기를 실행할 방식. .env 나 환경변수 REVIEW_BACKEND: cli(기본, Claude Code 구독 로그인) 또는 api(API 키, 크레딧 차감)."""
    load_env()
    b = (os.environ.get("REVIEW_BACKEND") or "cli").strip().lower()
    return b if b in BACKENDS else "cli"


def _version_key(p: Path) -> tuple:
    m = re.search(r"claude-code-(\d+(?:\.\d+)*)", str(p))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def find_cli() -> str:
    """Claude Code 실행 파일. CLAUDE_CLI(.env) > PATH 의 claude > VS Code 확장의 최신 버전 > ~/.local/bin/claude.exe."""
    load_env()
    given = os.environ.get("CLAUDE_CLI")
    if given and Path(given).is_file():
        return given
    on_path = shutil.which("claude")
    if on_path:
        return on_path
    ext = sorted((Path.home() / ".vscode" / "extensions").glob("anthropic.claude-code-*/resources/native-binary/claude*.exe"),
                 key=_version_key)
    for p in [*reversed(ext), Path.home() / ".local" / "bin" / "claude.exe"]:
        if p.is_file():
            return str(p)
    raise ReviewError("이 PC에 Claude Code가 없습니다. PowerShell에서 " + INSTALL_CMD + " 로 설치한 뒤 다시 하십시오"
                      "(설치 위치가 다르면 .env에 CLAUDE_CLI=<claude.exe 경로>를 넣습니다).")


def cli_env() -> dict:
    """CLI 에 넘길 환경변수. API 키가 넘어가면 CLI 도 API 로 과금되므로 빼고, 이 도구를 띄운 Claude Code 세션의 정보도 뺀다.
    구독 토큰(CLI_KEEP_ENV)은 넘긴다(서버에서 로그인 대신 쓴다)."""
    load_env()
    env = dict(os.environ)
    for k in list(env):
        if k in CLI_KEEP_ENV:
            continue
        if k in CLI_DROP_ENV or k.startswith(("CLAUDE_CODE_", "CLAUDECODE")):
            env.pop(k)
    return env


# ---------- Claude 로그인(2026-12-01 사용자 요청: 실행 파일을 쓰는 동료는 VS Code·터미널을 쓰지 않는다) ----------
# 각자 PC에 로그인된 자기 Claude 계정으로 처리한다(docs/local_exe.md). 로그인은 정해진 때에 끝나고 써도 늘어나지 않으므로,
# 화면이 Claude 기능을 실행하기 전에 auth_status 를 묻고, 없거나 LOGIN_WARN_DAYS 안에 끝나면 로그인 창을 띄운다.
LOGIN_WARN_DAYS = 7
INSTALL_CMD = "irm https://claude.ai/install.ps1 | iex"   # 공식 설치 명령(PowerShell, 관리자 권한 불필요). docs/local_exe.md 부록 A
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
_login = {"proc": None}


def auth_status(now: datetime | None = None) -> dict:
    """이 PC의 Claude Code 로그인 상태(claude auth status, 1초 안팎).
    logged_in: True·False, 확인하지 못하면 None(화면은 실행해 보고 그 오류를 보인다). ends: 로그인이 끝나는 때(ISO, 모르면 None)."""
    out = {"ok": True, "backend": backend(), "installed": True, "logged_in": None, "method": "", "ends": None, "days_left": None,
           "warn_days": LOGIN_WARN_DAYS, "install_cmd": INSTALL_CMD}
    if out["backend"] != "cli":                                   # API 키 방식은 로그인을 쓰지 않는다
        return out
    try:
        cli = find_cli()
    except ReviewError:
        return {**out, "installed": False, "logged_in": False}
    try:
        p = subprocess.run([cli, "auth", "status"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=cli_env(), timeout=30, creationflags=_NO_WINDOW)
        info = json.loads(p.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, ValueError):       # 이전 판 CLI 등. 막지 않는다
        return out
    if not isinstance(info, dict) or "loggedIn" not in info:
        return out
    out.update(logged_in=bool(info["loggedIn"]), method=str(info.get("authMethod") or ""), ends=info.get("loginExpiresAt"))
    if out["ends"]:
        try:
            end = datetime.fromisoformat(str(out["ends"]).replace("Z", "+00:00"))
            out["days_left"] = round((end - (now or datetime.now(end.tzinfo))).total_seconds() / 86400, 1)
        except ValueError:
            out["ends"] = None
    return out


def start_login() -> dict:
    """claude auth login 을 새 창으로 띄운다(브라우저에서 자기 계정을 승인한다. 승인 코드를 붙여 넣어야 하는 경우를 위해 창을 보인다).
    이미 띄운 로그인이 끝나지 않았으면 다시 띄우지 않는다. 끝났는지는 화면이 auth_status 로 확인한다."""
    if backend() != "cli":
        return {"ok": False, "errors": ["API 키 방식으로 설정되어 있어 로그인이 필요 없습니다."]}
    p = _login["proc"]
    if p is not None and p.poll() is None:
        return {"ok": True, "running": True}
    try:
        cli = find_cli()
        _login["proc"] = subprocess.Popen([cli, "auth", "login", "--claudeai"], env=cli_env(), creationflags=_NEW_CONSOLE)
    except (ReviewError, OSError) as e:
        return {"ok": False, "errors": [str(e)]}
    return {"ok": True, "running": False}


def split_pdf(pdf: Path, folder: Path) -> list[tuple[str, int, int]]:
    """PDF 를 CLI_PAGES 쪽 이하 파일로 나눠 folder 에 둔다. [(파일 이름, 원본 시작 쪽, 끝 쪽)], 쪽은 1부터."""
    import pymupdf
    out = []
    with pymupdf.open(pdf) as d:
        for a in range(0, d.page_count, CLI_PAGES):
            b = min(a + CLI_PAGES, d.page_count) - 1
            name = f"{pdf.stem}_p{a + 1:03d}-{b + 1:03d}.pdf"
            part = pymupdf.open()
            part.insert_pdf(d, from_page=a, to_page=b)
            part.save(folder / name)
            part.close()
            out.append((name, a + 1, b + 1))
    return out


def system_prompt() -> str:
    """시스템 지침(PROMPT_FILE 의 system 절)."""
    return fill_prompt(prompt_parts(PROMPT_FILE)["system"])


def api_texts(summary: dict) -> list[str]:
    """API 방식에서 PDF 다음에 보내는 두 글(기준정보, 요청). 글은 PROMPT_FILE 의 api.summary·api.ask 절."""
    part = prompt_parts(PROMPT_FILE)
    return [fill_prompt(part["api.summary"], summary=json.dumps(summary, ensure_ascii=False, indent=1)),
            fill_prompt(part["api.ask"])]


def _cli_prompt(parts: list[tuple[str, int, int]], summary: dict) -> str:
    """CLI 방식의 요청문. 글은 PROMPT_FILE 의 cli·cli.part 절."""
    part = prompt_parts(PROMPT_FILE)
    lines = "\n".join(fill_prompt(part["cli.part"], name=n, first=a, last=b) for n, a, b in parts)
    return fill_prompt(part["cli"], total=parts[-1][2] if parts else 0, pages=CLI_PAGES, parts=lines,
                       summary=json.dumps(summary, ensure_ascii=False, indent=1))


def _cli_text_prompt(parts: list[tuple[str, int, int]], images: list[str], summary: dict) -> str:
    """CLI 방식에서 PDF 대신 HWPX 의 글과 그림을 보낼 때의 요청문. 글은 PROMPT_FILE 의 cli.text·cli.text.part 절."""
    from plan_text import PART_LINES
    part = prompt_parts(PROMPT_FILE)
    lines = "\n".join(fill_prompt(part["cli.text.part"], name=n, first=a, last=b) for n, a, b in parts)
    return fill_prompt(part["cli.text"], total=parts[-1][2] if parts else 0, lines=PART_LINES, parts=lines,
                       images=len(images), summary=json.dumps(summary, ensure_ascii=False, indent=1))


def _cli_error(text: str) -> str:
    t = (text or "").lower()
    if "login" in t or "log in" in t or "authenticat" in t:
        return ("Claude 로그인이 없거나 끝났습니다. 다시 누르면 나오는 'Claude 로그인' 창에서 로그인하십시오"
                "(서버는 .env 의 CLAUDE_CODE_OAUTH_TOKEN 을 확인하십시오).")
    if "limit" in t:
        return "구독 사용 한도에 걸렸습니다. 한도가 풀린 뒤 다시 하십시오."
    return ""


def cli_step(ev: dict, parts: list[tuple[str, int, int]], seen: set, unit: str = "쪽") -> str | None:
    """stream-json 한 줄(ev)에서 화면에 보일 진행 문구. 바뀔 것이 없으면 None. seen: 읽기 시작한 묶음 번호.
    unit: 묶음의 범위 단위(PDF 는 쪽, HWPX 글은 줄). HWPX 글과 함께 보낸 그림(img_*)을 읽으면 그림을 읽는다고 알린다."""
    if ev.get("type") != "assistant":
        return None
    n = len(parts)
    for c in (ev.get("message") or {}).get("content") or []:
        if not isinstance(c, dict) or c.get("type") != "tool_use":
            continue
        if c.get("name") == "StructuredOutput":
            return "Claude Code가 결과를 쓰는 중"
        if c.get("name") == "Read":
            name = Path(str((c.get("input") or {}).get("file_path", ""))).name
            for k, (part, a, b) in enumerate(parts, start=1):
                if part == name:
                    seen.add(k)
                    return f"Claude Code가 문서를 읽는 중 {len(seen)}/{n}(원본 {a}~{b}{unit})"
            if name.startswith("img_"):
                return f"Claude Code가 문서의 그림을 보는 중({name})"
    if parts and len(seen) >= n:
        return "Claude Code가 기준정보와 비교해 찾은 곳을 정리하는 중"
    return None


PROMPT_NOTE_RE = re.compile(r"<!--.*?-->", re.S)
PROMPT_HEAD_RE = re.compile(r"^## ([A-Za-z][A-Za-z0-9_.]*)[ \t]*$", re.M)   # 키는 영문. '## 할 일' 같은 한글 제목은 글의 일부


def prompt_parts(path: Path) -> dict[str, str]:
    """요청문 파일(review_prompt.md, room_prompt.md, ppt_prompt.md)을 '## 키' 절로 나눠 {키: 글}로 돌려준다.
    <!-- --> 설명은 빼고, 절 앞뒤의 빈 줄은 지운다. 누를 때마다 읽으므로 파일을 고치면 서버를 다시 띄우지 않아도 된다."""
    text = PROMPT_NOTE_RE.sub("", Path(path).read_text(encoding="utf-8"))
    bits = PROMPT_HEAD_RE.split(text)
    return {bits[k]: bits[k + 1].strip("\n") for k in range(1, len(bits) - 1, 2)}


def fill_prompt(template: str, /, **values) -> str:
    """요청문의 $이름 에 값을 넣는다. 값이 빈 $이름 하나만 있는 줄은 뺀다. 값이 빠지면 KeyError."""
    from string import Template
    keep = [ln for ln in template.split("\n")
            if not ((m := re.fullmatch(r"\s*\$(\w+)\s*", ln)) and values.get(m.group(1), None) == "")]
    return Template("\n".join(keep)).substitute({k: str(v) for k, v in values.items()})


def run_cli(cmd: list[str], prompt: str, cwd: str, env: dict, on_event=None, popen=None) -> tuple[dict | None, str]:
    """CLI 를 stream-json 으로 실행해 줄마다 on_event(ev)를 부르고 (마지막 result 줄, stderr 끝부분)을 돌려준다.
    CLI_TIMEOUT 을 넘기면 끝내고 ReviewError. popen: subprocess.Popen 과 같은 함수(시험에서 바꿔 끼운다)."""
    import threading
    proc = (popen or subprocess.Popen)(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       text=True, encoding="utf-8", errors="replace", cwd=cwd, env=env)
    err: list[str] = []
    reader = threading.Thread(target=lambda: err.append(proc.stderr.read() or ""), daemon=True)   # stderr 가 차서 멈추지 않게
    reader.start()
    timed_out = threading.Event()
    timer = threading.Timer(CLI_TIMEOUT, lambda: (timed_out.set(), proc.kill()))
    timer.start()
    final = None
    try:
        proc.stdin.write(prompt)
        proc.stdin.close()
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            if ev.get("type") == "result":
                final = ev
            elif on_event:
                on_event(ev)
        proc.wait()
    finally:
        timer.cancel()
    reader.join(5)
    if timed_out.is_set():
        raise ReviewError(f"Claude Code가 {CLI_TIMEOUT // 60}분 안에 끝나지 않았습니다. 다시 하십시오.")
    return final, "".join(err).strip()[-300:]


def call_claude_cli(pdf: Path, summary: dict, model: str | None = None, popen=None,
                    progress=None, hwpx: Path | None = None) -> tuple[dict, dict, str, float]:
    """Claude Code CLI(claude -p, 구독 로그인)로 찾는다. (결과, 사용량, 답한 모델, API 환산 비용 참고값)을 돌려준다.
    PDF 는 저장소 밖 임시 폴더에 10쪽씩 나눠 두고 그 폴더만 읽게 한다(저장소 CLAUDE.md 를 읽지 않고, 대화 기록도 남기지 않는다).
    hwpx 를 주면 PDF 대신 그 문서의 글과 그림을 같은 임시 폴더에 두고 읽게 한다(한글이 없는 PC, plan_text.export_text).
    출력은 stream-json 으로 받아 몇 번째 묶음을 읽는지 progress(문구)로 알린다.
    popen: subprocess.Popen 과 같은 함수(시험에서 바꿔 끼운다)."""
    model = model or model_name()
    say = progress or (lambda text: None)
    # 지침(PROMPT_FILE 의 system 절)은 PDF 를 둔 작업 폴더 밖의 다른 임시 폴더에 써서 넘긴다
    with tempfile.TemporaryDirectory(prefix="bpa_review_") as tmp, \
            tempfile.TemporaryDirectory(prefix="bpa_guide_") as guide_dir:
        guide = Path(guide_dir) / "system.md"
        guide.write_text(system_prompt(), encoding="utf-8")
        cmd = [find_cli(), "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--tools", "Read",
               "--allowedTools", "Read", "--no-session-persistence", "--append-system-prompt-file", str(guide),
               "--json-schema", json.dumps(SCHEMA)]
        if MODELS.get(model, {}).get("effort", True):
            cmd += ["--effort", EFFORT]
        if hwpx is not None:
            from plan_text import export_text
            parts, images = export_text(hwpx, Path(tmp))
            prompt, unit = _cli_text_prompt(parts, images, summary), "줄"
        else:
            parts = split_pdf(pdf, Path(tmp))
            prompt, unit = _cli_prompt(parts, summary), "쪽"
        seen: set = set()
        last = [""]

        def on_event(ev: dict) -> None:
            text = cli_step(ev, parts, seen, unit)
            if text and text != last[0]:
                last[0] = text
                say(text)

        say("Claude Code를 시작하는 중")
        out, err = run_cli(cmd, prompt, tmp, cli_env(), on_event, popen)
    if not isinstance(out, dict):
        raise ReviewError(f"Claude Code 실행이 실패했습니다({model}). {_cli_error(err)} {err}".strip())
    if out.get("is_error") or out.get("subtype") != "success":
        msg = str(out.get("result") or out.get("subtype") or "")[:300]
        raise ReviewError(f"Claude Code가 답하지 못했습니다({model}). {_cli_error(msg)} {msg}".strip())
    result = out.get("structured_output")
    if result is None:
        try:
            result = json.loads(out.get("result") or "")
        except ValueError as e:
            raise ReviewError("Claude Code의 답을 읽지 못했습니다(JSON 형식 아님).") from e
    if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
        raise ReviewError("Claude Code의 답에 찾은 곳 목록이 없습니다.")
    mu = out.get("modelUsage") or {}
    keys = {"input_tokens": "inputTokens", "output_tokens": "outputTokens",
            "cache_creation_input_tokens": "cacheCreationInputTokens", "cache_read_input_tokens": "cacheReadInputTokens"}
    usage = {k: sum(int(v.get(c, 0) or 0) for v in mu.values()) for k, c in keys.items()}
    used = max(mu, key=lambda m: mu[m].get("outputTokens", 0)) if mu else model
    return result, usage, used, round(float(out.get("total_cost_usd") or 0), 4)


# ---------- 1. 분석 ----------
def _pid(pid) -> str:
    """사업계획서 버전 id(p1 등)만 경로에 쓴다(2026-12-02 전사 점검: 요청의 값을 그대로 붙여 review 폴더 밖 경로가 만들어졌다)."""
    if not isinstance(pid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", pid):
        raise ReviewError("없는 사업계획서 버전입니다.")
    return pid


def review_path(pdir: Path, pid: str) -> Path:
    return Path(pdir) / REVIEW_DIR / f"{_pid(pid)}.json"


def load_review(pdir: Path, pid: str) -> dict | None:
    p = review_path(pdir, pid)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except ValueError:
        return None


def _text_content(hwpx: Path) -> list[dict]:
    """API 방식에서 PDF 대신 보내는 HWPX 의 글(문서 한 개)과 그림(파일 이름 글 다음에 그림)."""
    from plan_text import plan_lines
    from hwpx_doc import HwpxDoc
    media = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif"}
    with tempfile.TemporaryDirectory(prefix="bpa_review_") as tmp:
        lines, images = plan_lines(HwpxDoc(str(hwpx)), Path(tmp))
        content = [{"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": "\n".join(lines)},
                    "title": hwpx.name}]
        for name in images:
            data = (Path(tmp) / name).read_bytes()
            content += [{"type": "text", "text": f"[{name}]"},
                        {"type": "image", "source": {"type": "base64", "media_type": media[Path(name).suffix],
                                                     "data": base64.standard_b64encode(data).decode("ascii")}}]
    if sum(len(json.dumps(c)) for c in content) > MAX_PDF:
        raise ReviewError("사업계획서의 글과 그림이 한 번에 보낼 수 있는 크기(32MB)를 넘습니다.")
    return content


def call_claude(pdf: Path, summary: dict, client=None, model: str | None = None,
                hwpx: Path | None = None) -> tuple[dict, dict, str]:
    """PDF 와 기준정보 요약을 보내 (결과, 사용량, 실제 답한 모델)을 돌려준다. 거절·잘림·형식 오류는 ReviewError.
    model: 없으면 model_name()(ANTHROPIC_MODEL, 없으면 claude-sonnet-5-5).
    hwpx 를 주면 PDF 대신 그 문서의 글과 그림을 보낸다(한글이 없는 PC, 요청문은 PROMPT_FILE 의 api.text.ask 절)."""
    model = model or model_name()
    if hwpx is not None:
        texts = api_texts(summary)
        content = [*_text_content(hwpx), {"type": "text", "text": texts[0]},
                   {"type": "text", "text": fill_prompt(prompt_parts(PROMPT_FILE)["api.text.ask"])}]
    else:
        data = pdf.read_bytes()
        if len(data) > MAX_PDF:
            raise ReviewError(f"PDF가 {len(data) // (1024 * 1024)}MB로 한 번에 보낼 수 있는 크기(32MB)를 넘습니다.")
        content = [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                            "data": base64.standard_b64encode(data).decode("ascii")}, "title": pdf.name},
            *({"type": "text", "text": t} for t in api_texts(summary)),
        ]
    client = client or _client()
    try:
        with client.beta.messages.stream(
            **request_args(model),
            cache_control={"type": "ephemeral"},
            system=system_prompt(),
            messages=[{"role": "user", "content": content}],
        ) as stream:
            msg = stream.get_final_message()
    except Exception as e:                                   # 인증·한도·연결 오류를 화면에 보여 준다
        name = type(e).__name__
        hint = {"AuthenticationError": "API 키가 올바르지 않습니다.", "PermissionDeniedError": "API 키에 권한이 없습니다.",
                "RateLimitError": "요청 한도에 걸렸습니다. 잠시 뒤 다시 하십시오.",
                "APIConnectionError": "인터넷 연결을 확인하십시오."}.get(name, "")
        detail = str(getattr(e, "message", "") or "")[:300]      # API 의 오류 설명(키 값은 들어 있지 않다)
        raise ReviewError(f"Claude API 호출이 실패했습니다({name}, {model}). {hint} {detail}".strip()) from e
    if msg.stop_reason == "refusal":
        raise ReviewError("Claude가 이 요청을 처리하지 않았습니다(refusal). 문서 내용을 확인하십시오.")
    if msg.stop_reason == "max_tokens":
        raise ReviewError("답이 길어 중간에 잘렸습니다. 문서를 나눠 다시 하십시오.")
    text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), "")
    try:
        result = json.loads(text)
    except ValueError as e:
        raise ReviewError("Claude의 답을 읽지 못했습니다(JSON 형식 아님).") from e
    u = msg.usage
    usage = {k: int(getattr(u, k, 0) or 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                                     "cache_read_input_tokens")}
    return result, usage, getattr(msg, "model", model)


BOUNDARY_NOTE = "(설비가 추가·삭제되는 문장이라 자동으로 고치지 않습니다)"


def _names_in(text: str, names: set[str]) -> set[str]:
    key = "".join((text or "").split())
    return {n for n in names if n and n in key}


def guard_boundary(findings: list[dict], equipment_names: list[str]) -> None:
    """담당 경계(저장소 CLAUDE.md): 다른 담당 영역의 문장은 설비 값만 고친다. Claude 가 "설비 값만 바꾸는 문장"으로 낸 것 중
    기준정보 설비명이 before 에 있다가 after 에서 빠지거나, 설비명이 늘면서 나열 항목 수도 늘면 설비 추가·삭제로 보고
    needs_rewrite(확인 필요)로 바꾼다. 실제 실행(2026-11-20, Opus)에서 6.2 설치 하드웨어 목록을 바꾸는 안을 equipment_value 로 냈다.
    설비명의 띄어쓰기만 바꾸는 경우(예: "콩 자동 투입 장치" -> "콩 자동 투입기")는 그대로 둔다."""
    names = {"".join(n.split()) for n in equipment_names}
    items = lambda t: len(re.split(r"[,、·]", t or ""))      # noqa: E731
    for f in findings:
        if f.get("relation") != "equipment_value":
            continue
        b, a = _names_in(f.get("before", ""), names), _names_in(f.get("after", ""), names)
        if (b - a) or ((a - b) and items(f.get("after")) > items(f.get("before"))):
            f["relation"] = "needs_rewrite"
            f["issue"] = f"{f.get('issue', '')} {BOUNDARY_NOTE}".strip()


def analyze(pdir: Path, pid: str, client=None, convert=None, progress=None, model: str | None = None, popen=None) -> dict:
    """버전 pid 의 설비 관련 부분을 찾아 저장하고 돌려준다(review/<pid>.json + 캡처). 걸린 시간(초)도 남긴다.
    실행 방식은 backend(): cli 는 Claude Code 구독(cost_usd 는 API 였다면 든 비용의 참고값), api 는 API 키(실제 비용)."""
    import time
    from collection import load_collection
    say = progress or (lambda text: None)
    pdir = Path(pdir)
    say("PDF를 준비하는 중(한글 변환 1~2분)" if can_pdf(convert) else "사업계획서의 글과 그림을 준비하는 중")
    kind, src = review_source(pdir, pid, convert)
    pdf, hwpx = (src, None) if kind == "pdf" else (None, src)
    prj = Project.load(pdir / "project.json")
    asked = model or model_name()
    mode = backend()
    summary = master_summary(prj, load_collection(pdir))
    t0 = time.monotonic()
    if mode == "cli":
        result, usage, model, cost = call_claude_cli(pdf, summary, asked, popen, say, hwpx=hwpx)
    else:
        say("Claude가 문서를 읽는 중(1~5분)")
        result, usage, model = call_claude(pdf, summary, client, asked, hwpx=hwpx)
        cost = cost_usd(usage, asked)
    seconds = round(time.monotonic() - t0, 1)
    findings = [{**f, "id": f"f{n}"} for n, f in enumerate(result.get("findings", []), start=1)]
    guard_boundary(findings, [e.name for e in prj.equipment])
    if pdf is not None:
        say("캡처를 만드는 중")
        for f in findings:
            f["pdf_page"], f["found"] = make_captures(pdir, pid, pdf, [f], "b")[f["id"]]
    else:                                             # PDF 가 없으면 캡처 없이 절·인용 글로 보인다
        for f in findings:
            f["pdf_page"], f["found"] = None, ""
    out = {"at": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "model": model, "pdf": pdf.name if pdf else "", "source": kind,
           "summary": result.get("summary", ""),
           "usage": usage, "backend": mode, "cost_usd": cost, "seconds": seconds, "findings": findings}
    review_path(pdir, pid).parent.mkdir(parents=True, exist_ok=True)
    atomic_write(review_path(pdir, pid), json.dumps(out, ensure_ascii=False, indent=1))
    return out


# ---------- 캡처 ----------
def _variants(text: str) -> list[str]:
    t = " ".join((text or "").split())
    out = [t, t[:24], t[:12]] if t else []
    return [v for v in dict.fromkeys(out) if len(v) >= 2]


def _word_hits(page, text: str) -> list:
    """띄어쓰기·줄바꿈을 무시하고 쪽의 단어를 이어 text 를 찾는다. 찾은 곳마다 걸친 단어들을 합친 범위.
    표의 좁은 칸처럼 글자가 여러 줄로 나뉘면 search_for 로는 찾지 못한다(2026-11-20 실제 실행에서 확인)."""
    import pymupdf
    key = "".join((text or "").split())
    if len(key) < 2:
        return []
    words = page.get_text("words")
    joined, owner = "", []
    for n, w in enumerate(words):
        joined += w[4]
        owner += [n] * len(w[4])
    out, start = [], joined.find(key)
    while start >= 0:
        idx = sorted(set(owner[start:start + len(key)]))
        r = pymupdf.Rect(words[idx[0]][:4])
        for i in idx[1:]:
            r |= pymupdf.Rect(words[i][:4])
        out.append(r)
        start = joined.find(key, start + len(key))
    return out


def _hits(page, text: str) -> list:
    return page.search_for(text) or _word_hits(page, text)


def page_window(f: dict) -> int:
    """고치기 전 캡처에서 Claude 가 알려 준 쪽에서 몇 쪽까지 글자를 찾을지. 그림·표는 Claude 가 그 쪽을 직접 보았고, 그 안의 글자는
    그림이라 검색되지 않는 일이 많다. 넓게 찾으면 같은 글자가 있는 다른 쪽(제목이 있는 앞쪽, 같은 금액이 있는 사업비 표)을 잡는다
    (2026-11-23 실제 결과 4개 문서에서 10건, 모두 그림·표). 그래서 그림·표는 그 쪽만, 문장은 앞뒤 1쪽까지 찾는다."""
    return 0 if f.get("kind") in ("picture", "table") else 1


def locate(d, f: dict, text: str, window: int | None = None):
    """PDF(fitz 문서)에서 찾은 곳의 (쪽 번호 0부터, 범위 또는 None, 찾은 방법). 쪽은 Claude 가 알려 준 쪽 근처부터 찾는다.
    window: 알려 준 쪽에서 몇 쪽까지 찾을지(None 이면 문서 전체, 고친 뒤 캡처처럼 쪽이 밀릴 수 있을 때)."""
    import pymupdf
    n = d.page_count
    want = min(max(int(f.get("page") or 1) - 1, 0), n - 1)
    order = sorted((i for i in range(n) if window is None or abs(i - want) <= window), key=lambda i: abs(i - want))
    variants = _variants(text)
    for v in variants:
        # 인용 전체가 길게 맞으면 우연히 겹칠 가능성이 낮아 Claude 의 어림 범위보다 글자를 믿는다
        specific = v == variants[0] and len("".join(v.split())) >= SPECIFIC_QUOTE
        for i in order:
            hits = _hits(d[i], v)
            if hits:
                reg = _region_rect(d[i].rect, f) if i == want else None
                if reg is not None:
                    reg = pymupdf.Rect(reg.x0 - 20, reg.y0 - 20, reg.x1 + 20, reg.y1 + 20)
                if reg is not None and len(hits) > 1:     # 같은 글자가 여러 번이면 Claude 가 알려 준 범위에 가까운 것
                    c = (reg.x0 + reg.x1) / 2, (reg.y0 + reg.y1) / 2
                    hits = sorted(hits, key=lambda h: (not h.intersects(reg), abs((h.x0 + h.x1) / 2 - c[0]) + abs(h.y0 - reg.y0)))
                if reg is not None and not specific and not any(h.intersects(reg) for h in hits):
                    return i, _region_rect(d[i].rect, f), "위치"   # 같은 글자가 다른 곳에만 있다: Claude 가 본 범위를 믿는다
                r = hits[0]
                for h in hits[1:]:
                    if abs(h.y0 - r.y1) < 30:
                        r |= h
                return i, r, "글자"
    reg = _region_rect(d[want].rect, f)
    return (want, reg, "위치") if reg is not None else (want, None, "쪽")


def _region_rect(pr, f: dict):
    """Claude 가 알려 준 범위(쪽에 대한 비율)를 쪽 좌표로. 없거나 잘못되었으면 None."""
    import pymupdf as fitz
    reg = f.get("region") or []
    if len(reg) == 4 and all(0 <= v <= 1 for v in reg) and reg[2] > reg[0] and reg[3] > reg[1]:
        return fitz.Rect(reg[0] * pr.width, reg[1] * pr.height, reg[2] * pr.width, reg[3] * pr.height)
    return None


def capture(d, page: int, rect, out_png: Path, kind: str = "text", region=None) -> None:
    """쪽의 그 곳을 강조한 캡처. 범위가 없으면 쪽 전체를 작게 그린다.

    - 문장: 찾은 글자 위아래를 조금 넓혀 자른다.
    - 표·그림: Claude 가 알려 준 범위(region)를, 없으면 찾은 글자(제목)부터 아래로 넓게 자른다.
    - 한 장에 두 쪽이 나란한 PDF(가로가 긴 장)는 그 곳이 있는 쪽 절반만 자른다.
    """
    import pymupdf as fitz
    from PIL import Image, ImageDraw
    pg = d[page]
    pr = pg.rect
    if rect is None and region is None:
        pix = pg.get_pixmap(dpi=70)
        Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(out_png)
        return
    mark = rect if rect is not None else region
    if kind == "text" or (region is None and rect is None):
        pad = pr.height * 0.08
        area = fitz.Rect(mark.x0, mark.y0 - pad, mark.x1, mark.y1 + pad)
    elif region is not None:
        area = fitz.Rect(region) | mark
        area = fitz.Rect(area.x0, area.y0 - pr.height * 0.02, area.x1, area.y1 + pr.height * 0.02)
    else:
        area = fitz.Rect(mark.x0, mark.y0 - pr.height * 0.02, mark.x1, mark.y1 + pr.height * 0.45)
    x0, x1 = pr.x0, pr.x1
    if pr.width > pr.height * 1.2:                      # 두 쪽이 나란한 장: 그 곳이 있는 절반
        mid = (pr.x0 + pr.x1) / 2
        if area.x1 <= mid + 5:
            x1 = mid
        elif area.x0 >= mid - 5:
            x0 = mid
    clip = fitz.Rect(x0, max(pr.y0, area.y0), x1, min(pr.y1, area.y1))
    rect = mark
    dpi = 110
    pix = pg.get_pixmap(dpi=dpi, clip=clip)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    k = dpi / 72
    box = [(rect.x0 - clip.x0) * k - 4, (rect.y0 - clip.y0) * k - 4, (rect.x1 - clip.x0) * k + 4, (rect.y1 - clip.y0) * k + 4]
    ImageDraw.Draw(im).rectangle(box, outline=HIGHLIGHT, width=3)
    im.save(out_png)


def capture_dir(pdir: Path, pid: str) -> Path:
    return Path(pdir) / REVIEW_DIR / _pid(pid)


def make_captures(pdir: Path, pid: str, pdf: Path, findings: list[dict], prefix: str, texts: dict | None = None) -> dict:
    """찾은 곳마다 캡처를 만든다. prefix: b(고치기 전) | a(고친 뒤). texts: {id: 찾을 글자}(없으면 quote).
    돌려주는 값: {id: (PDF 쪽 번호 1부터, 찾은 방법)}."""
    import pymupdf as fitz
    out_dir = capture_dir(pdir, pid)
    out_dir.mkdir(parents=True, exist_ok=True)
    where = {}
    with fitz.open(pdf) as d:
        for f in findings:
            text = (texts or {}).get(f["id"], f.get("quote", ""))
            page, rect, how = locate(d, f, text, page_window(f) if prefix == "b" else None)
            region = _region_rect(d[page].rect, f) if page + 1 == int(f.get("page") or 0) else None   # Claude 가 본 쪽일 때만
            if how == "위치":                             # 글자를 못 찾아 범위로 정한 경우
                rect, region = None, rect
            capture(d, page, rect, out_dir / f"{prefix}_{f['id']}.png", f.get("kind", "text"), region)
            where[f["id"]] = (page + 1, how)
    return where


# ---------- 2. 고치기 ----------
def fixable(f: dict) -> bool:
    """도구가 고칠 수 있는 곳: 도구 항목이거나, 설비 값만 바꾸는 문장(before·after 가 있고 다름)."""
    if f.get("tool_item") in TOOL_ITEMS[:-1]:
        return True
    return f.get("relation") == "equipment_value" and bool(f.get("before")) and bool(f.get("after")) and f["before"] != f["after"]


def only_keys(findings: list[dict], lays, doc=None) -> list[str]:
    """고른 곳에서 사업계획서 반영 항목 키를 만든다(layout 은 그림이 있는 모든 도면). 작성 전 양식이면 양식 초안도 한다."""
    from draft import DRAFT_KEY, is_blank_form
    keys = []
    for f in findings:
        t = f.get("tool_item")
        if t == "layout":
            keys += [f"layout:{m['id']}" for m, _ in lays]
        elif t in ("tables", "t16", "legend", "hw"):
            keys.append(t)
    if keys and doc is not None and is_blank_form(doc):
        keys.insert(0, DRAFT_KEY)
    return list(dict.fromkeys(keys))


def _loose(text: str) -> re.Pattern:
    """띄어쓰기를 무시하고 찾는 정규식(PDF 에서 옮긴 글자와 문서 글자의 띄어쓰기가 다를 수 있다)."""
    chars = [c for c in text if not c.isspace()]
    return re.compile(r"\s*".join(re.escape(c) for c in chars))


def apply_text_fixes(doc, fixes: list[dict], change_cls) -> tuple[list, list[str]]:
    """설비 값만 바꾸는 문장을 고친다. fixes: [{"section", "topic", "before", "after"}].
    before 를 띄어쓰기 무시로 찾아 after 로 바꾼다. 못 찾거나 두 곳 이상이면 고치지 않고 알린다."""
    from hwpx_doc import para_text, replace_in_paragraph
    changes, notes = [], []
    for fx in fixes:
        pat = _loose(fx["before"])
        hits = [p for _, p in doc.iter_paragraphs() if pat.search(para_text(p))]
        if len(hits) != 1:
            why = "찾지 못했습니다" if not hits else f"{len(hits)}곳에 있어 어느 것인지 알 수 없습니다"
            notes.append(f"[확인 필요] 검토한 문장을 {why}: {fx['before'][:40]!r}")
            continue
        done = replace_in_paragraph(hits[0], pat, fx["after"])
        if done:
            changes.append(change_cls(fx.get("section") or "본문", fx.get("topic") or "문장", "문장(검토)", fx["before"], fx["after"]))
    return changes, notes


def preview(pdir: Path, pid: str, ids: list[str], convert=None, progress=None) -> dict:
    """고른 곳(ids)을 고친 결과 문서와 PDF 를 만들고, 고치기 전후 캡처를 돌려준다."""
    from form_config import open_doc
    from sync_run import run_sync
    from workspace import find_plan, layouts, plan_hwpx
    say = progress or (lambda text: None)
    pdir = Path(pdir)
    rev = load_review(pdir, pid)
    if rev is None:
        raise ReviewError("먼저 설비 부분 찾기를 실행하십시오.")
    picked = [f for f in rev["findings"] if f["id"] in set(ids) and fixable(f)]
    # 도구 대조 묶음(chk:t16, chk:tables)도 고를 수 있다. 전후 캡처는 Claude 가 찾은 곳만 만든다
    checked = [i[len(CHECK_PREFIX):] for i in ids if i.startswith(CHECK_PREFIX) and i[len(CHECK_PREFIX):] in ("t16", "tables")]
    if not picked and not checked:
        raise ReviewError("수정할 곳을 하나 이상 선택하십시오(도구가 수정할 수 있는 곳만 선택할 수 있습니다).")
    src = plan_hwpx(pdir, pid)
    lays = [(m, ly) for m, ly in layouts(pdir) if ly.get("items")]
    only = only_keys(picked + [{"tool_item": k} for k in checked], lays, open_doc(src, pdir))
    fixes = [{"section": f["section"], "topic": f["topic"], "before": f["before"], "after": f["after"]}
             for f in picked if f.get("relation") == "equipment_value" and f.get("tool_item") == "none"]
    plan = find_plan(pdir, pid)
    stem = re.sub(r'[<>:"/\\|?*\s]+', "_", plan["version"] if plan else pid)
    out = pdir / "out" / f"{stem}_검토반영.hwpx"
    with_pdf = can_pdf(convert)                       # 한글이 없는 PC 는 결과 PDF 와 고친 뒤 캡처 없이 고친 문서만 만든다
    r = run_sync(pdir, src, out, pdf=with_pdf, only=only, state_key=pid, text_fixes=fixes, progress=say,
                 pdf_convert=convert)
    after = {}
    if with_pdf:
        say("고친 뒤 캡처를 만드는 중")
        texts = {f["id"]: (f["after"] if f.get("tool_item") == "none" and f.get("after") else f.get("quote", "")) for f in picked}
        after = make_captures(pdir, pid, r["files"]["pdf"], picked, "a", texts)
    pairs = [{"id": f["id"], "topic": f["topic"], "section": f["section"], "before_page": f.get("pdf_page"),
              "after_page": after.get(f["id"], (None, ""))[0], "after_found": after.get(f["id"], (None, ""))[1]}
             for f in picked]
    state = {"at": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "ids": [f["id"] for f in picked] + [CHECK_PREFIX + k for k in checked],
             "only": only,
             "hwpx": out.name, "pdf": Path(r["files"]["pdf"]).name if r["files"]["pdf"] else "",
             "report": Path(r["files"]["report"]).name,
             "changes": r["changes"], "notes": r["notes"], "pairs": pairs}
    rev["preview"] = state
    atomic_write(review_path(pdir, pid), json.dumps(rev, ensure_ascii=False, indent=1))
    return state


# ---------- 도구 대조(check) ----------
CHECK_PREFIX = "chk:"                         # 화면에서 도구 대조 묶음을 고를 때의 값(chk:t16, chk:tables)
CHECK_GROUPS = {"t16": "1.6 SW·HW 보유현황 설비 행", "tables": "2.2·4.3·4.4 표", "none": "참고(도구가 고치지 않음)"}


def _sec_no(text: str) -> str:
    m = re.match(r"\s*(\d+(?:\.\d+)+)", text or "")
    return m.group(1) if m else ""


def check_tool(f) -> str:
    """도구 대조 한 건을 고치는 반영 항목. 1.6 설비 행은 t16, 2.2·4.3·4.4 표는 tables, 그 밖(앞부분·1.6 SW 행의 공급기업 표기 등)은 none."""
    no = _sec_no(f.section)
    if f.kind == "구조":                  # 표를 읽지 못함: 고칠 수 없다(docs/form_generalization.md)
        return "none"
    if f.item == "공급기업 표기" and no != "4.3":
        return "none"
    return {"1.6": "t16", "2.2": "tables", "4.3": "tables", "4.4": "tables"}.get(no, "none")


def check_items(pdir: Path, pid: str) -> dict:
    """버전 pid 를 기준정보와 규칙으로 대조한다(명령줄 check, 반영 창의 점검과 같다. 몇 초, 비용 없음).
    {"items": [{"text", "section", "item", "field", "kind", "tool_item"}], "note"}. 작성 전 양식이면 대조하지 않는다."""
    from checker import doc_check
    from draft import is_blank_form
    from form_config import open_doc
    from workspace import plan_hwpx
    src = plan_hwpx(pdir, pid)
    if src is None:
        return {"items": [], "note": "한글 변환을 마친 버전이 아니어서 대조하지 않았습니다."}
    try:
        doc = open_doc(src, pdir)
        if is_blank_form(doc):
            return {"items": [], "note": "작성 전 양식이므로 대조하지 않습니다."}
        found, notes = doc_check(doc, Project.load(Path(pdir) / "project.json"), pdir)
    except Exception as e:                       # 대조를 못 해도 찾기 창은 연다
        return {"items": [], "note": f"대조하지 못했습니다: {type(e).__name__}: {e}"}
    from table_layout import unsupported
    blocked = unsupported(doc)                   # 반영을 지원하지 않는 양식이면 고를 수 있는 묶음이 없다(결정 4)
    items = [{"text": str(f), "section": f.section, "item": f.item, "field": f.field, "kind": f.kind,
              "tool_item": "none" if blocked else check_tool(f)} for f in found]
    items += [{"text": n, "section": "", "item": "", "field": "", "kind": "알림", "tool_item": "none"} for n in notes]
    note = f"표를 반영할 수 없어 도구 대조는 참고로만 보입니다({blocked})." if blocked else ""
    from sync_plan import form_line
    return {"items": items, "note": note, "form": form_line(doc, pdir)}


# 도구 대조 항목의 종류(field)마다 Claude 설명에 있어야 하는 낱말. 위에서부터 처음 맞는 것을 쓴다.
# 설비명만 보면 "식품 물성 측정기는 일치"처럼 차이 없다고 한 설명도 짚은 것으로 잘못 본다(2026-11-23 실제 결과로 확인)
FIELD_WORDS = [("모델명", ("모델명",)), ("제조사", ("제조사",)), ("합계(", ("합계",)), ("단가", ("단가", "만원", "천원")),
               ("금액", ("금액", "만원", "천원", "백만원")), ("규격", ("규격",)), ("신규 도입", ("신규", "도입")),
               ("행", ("없", "누락", "빠", "제외", "기존")), ("", ("신규", "기존", "수량", "공정"))]


def _field_words(field: str) -> tuple:
    return next(words for key, words in FIELD_WORDS if key in field)


def mark_claude(items: list[dict], findings: list[dict]) -> list[dict]:
    """도구 대조 항목마다 Claude 도 같은 곳을 짚었는지(claude: True) 붙인다. 같은 절 번호의 찾은 곳(확인만은 뺀다)의
    설명·주제·원문에 그 설비명(띄어쓰기 무시)과 항목 종류의 낱말(FIELD_WORDS)이 함께 있으면 짚은 것으로 본다."""
    texts = [(_sec_no(f.get("section", "")), "".join(" ".join(str(f.get(k, "")) for k in ("issue", "topic", "before")).split()))
             for f in findings if f.get("relation") != "reference_only"]
    out = []
    for it in items:
        no, name = _sec_no(it["section"]), "".join(it["item"].split())
        words = _field_words(it.get("field", ""))
        hit = bool(no and name) and any(s == no and name in t and any(w in t for w in words) for s, t in texts)
        out.append({**it, "claude": hit})
    return out


# ---------- 3. 적용 ----------
def adopt(pdir: Path, pid: str, version: str, note: str = "") -> dict:
    """미리 본 결과를 새 사업계획서 버전으로 등록한다. 등록한 버전을 돌려준다."""
    from workspace import add_plan
    pdir = Path(pdir)
    rev = load_review(pdir, pid)
    if not rev or not rev.get("preview"):
        raise ReviewError("먼저 고친 결과를 미리 보십시오.")
    f = pdir / "out" / rev["preview"]["hwpx"]
    if not f.exists():
        raise ReviewError("미리 본 결과 파일이 없습니다. 다시 미리 보십시오.")
    return add_plan(pdir, version, f.name, f.read_bytes(), note or f"설비 부분 찾기 결과 적용({rev['preview']['at']})")
