"""설비 편집 화면(Vue, poc/ui)의 빌드 결과를 찾고, 원본이 바뀌었으면 다시 빌드한다(docs/vue_ui.md 4장).

화면 원본은 poc/ui 의 index.html, src(.vue, src/legacy 스크립트)이고, 브라우저에는 빌드 결과(poc/ui/dist)를 내준다.
- 개발 PC: 화면(/)을 열 때마다 원본의 지문(파일 이름·크기·수정 시각)을 빌드 때 적어 둔 지문과 비교해, 다르면 다시 빌드한다.
  그래서 .vue 나 스크립트를 고친 뒤 서버를 다시 띄우지 않고 새로 고침만 해도 된다.
- 실행 파일 배포본: 원본 없이 빌드 결과만 들어 있으므로 빌드하지 않는다(build/build_dist.py 가 넣는다).
여러 프로세스(시험, 다른 세션의 서버)가 같은 폴더를 쓰므로 빌드는 잠금 파일로 하나씩 하고, 임시 폴더에 만든 뒤 바꿔 넣는다.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

UI_DIR = Path(__file__).resolve().parent / "ui"
SOURCES = ("index.html", "vite.config.js", "legacy-scripts.js", "package.json", "package-lock.json", "src")
STAMP = "build-stamp.txt"          # 빌드한 원본의 지문(dist 안)
LOCK = ".build.lock"
LOCK_WAIT = 300                    # 다른 프로세스의 빌드를 기다리는 최대 시간(초). 이보다 오래된 잠금은 끝나지 못한 빌드가 남긴 것으로 본다
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
         ".json": "application/json", ".map": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
         ".woff2": "font/woff2"}


class UiBuildError(RuntimeError):
    """화면을 빌드하지 못했다(Node.js·패키지가 없거나 원본에 오류가 있다)."""


def dist_dir(ui_dir: Path = UI_DIR) -> Path:
    return ui_dir / "dist"


def fingerprint(ui_dir: Path = UI_DIR) -> str | None:
    """원본 파일들의 지문. 원본이 없으면(배포본) None."""
    rows = []
    for name in SOURCES:
        p = ui_dir / name
        files = [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file()) if p.is_dir() else []
        for f in files:
            st = f.stat()
            rows.append(f"{f.relative_to(ui_dir).as_posix()}\t{st.st_size}\t{st.st_mtime_ns}")
    if not rows:
        return None
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


def _stamp(dist: Path) -> str | None:
    try:
        return (dist / STAMP).read_text(encoding="utf-8").strip() if (dist / "index.html").is_file() else None
    except OSError:
        return None


@contextmanager
def _lock(ui_dir: Path, wait: float = LOCK_WAIT):
    path = ui_dir / LOCK
    end = time.monotonic() + wait
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > wait:
                    path.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > end:
                raise UiBuildError(f"다른 프로그램이 화면을 빌드하고 있습니다({path}). 잠시 뒤 다시 여십시오.") from None
            time.sleep(0.2)
    try:
        yield
    finally:
        os.close(fd)
        path.unlink(missing_ok=True)


def _replace(dst: Path, new: Path) -> None:
    """new 폴더를 dst 자리에 넣는다. 다른 프로세스가 dst 의 파일을 읽는 순간이면 잠깐 기다렸다 다시 한다."""
    old = dst.with_name(f"{dst.name}.old-{os.getpid()}")
    for attempt in range(20):
        try:
            if dst.exists():
                dst.rename(old)
            new.rename(dst)
            break
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)
    shutil.rmtree(old, ignore_errors=True)


def build(ui_dir: Path = UI_DIR, run=subprocess.run) -> Path:
    """빌드해 dist 를 바꿔 넣는다. 돌려주는 값: dist 폴더."""
    node = shutil.which("node")
    vite = ui_dir / "node_modules" / "vite" / "bin" / "vite.js"
    if not node:
        raise UiBuildError("화면을 빌드하려면 Node.js 가 필요합니다. 설치한 뒤 다시 여십시오.")
    if not vite.is_file():
        raise UiBuildError(f"화면 빌드 도구가 없습니다. {ui_dir} 에서 npm ci 를 먼저 실행하십시오.")
    fp = fingerprint(ui_dir)
    tmp = ui_dir / f"dist.tmp-{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    # 실행기(창 없는 pythonw)로 띄운 서버에서 빌드할 때 콘솔 창이 뜨지 않게 한다
    r = run([node, str(vite), "build", "--outDir", str(tmp), "--emptyOutDir", "--logLevel", "warn"], cwd=str(ui_dir),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not (tmp / "index.html").is_file():
        shutil.rmtree(tmp, ignore_errors=True)
        raise UiBuildError("화면 빌드에 실패했습니다.\n" + ((r.stdout or "") + (r.stderr or ""))[-3000:])
    (tmp / STAMP).write_text(fp or "", encoding="utf-8")
    _replace(dist_dir(ui_dir), tmp)
    return dist_dir(ui_dir)


def ensure_built(ui_dir: Path = UI_DIR, run=subprocess.run) -> Path:
    """빌드 결과 폴더를 돌려준다. 원본이 바뀌었으면 먼저 빌드한다. 화면 파일이 없거나 빌드하지 못하면 UiBuildError."""
    dist = dist_dir(ui_dir)
    fp = fingerprint(ui_dir)
    if fp is None:                                   # 배포본: 빌드 결과만 있다
        if not (dist / "index.html").is_file():
            raise UiBuildError(f"화면 파일이 없습니다({dist / 'index.html'}).")
        return dist
    if _stamp(dist) == fp:
        return dist
    with _lock(ui_dir):
        if _stamp(dist) == fingerprint(ui_dir):      # 기다리는 사이 다른 프로세스가 빌드했다
            return dist
        return build(ui_dir, run)


def asset(rel: str, ui_dir: Path = UI_DIR) -> tuple[Path, str] | None:
    """빌드 결과의 ui/ 아래 파일과 그 형식. 없거나 폴더 밖을 가리키면 None."""
    base = (dist_dir(ui_dir) / "ui").resolve()
    f = (base / rel).resolve()
    if base not in f.parents or not f.is_file():
        return None
    return f, TYPES.get(f.suffix.lower(), "application/octet-stream")
