"""각자 PC에서 쓰는 실행 파일(설비편집.exe)의 배포본을 만들고 NAS 배포 폴더에 올린다(docs/local_exe.md 7장).

    python build/build_dist.py                 out/dist/설비편집 에 시험용 배포 폴더를 만든다(커밋된 코드 기준)
    python build/build_dist.py --publish       위와 같이 만든 뒤 NAS 배포 폴더(DEFAULT_UPDATE_DIR)에 새 판으로 올린다
    선택: --worktree(커밋하지 않은 작업 폴더의 코드로 만든다, 올리기와 함께 쓸 수 없다), --no-templates, --zip, --build N

- 코드(poc)는 기본으로 git HEAD 에서 꺼낸다. 여러 세션이 같은 작업 폴더를 고치므로, 커밋하지 않은 코드가 배포되지 않게 한다.
  공고 양식(samples/templates)은 저장소에 넣지 않는 자료라 작업 폴더의 것을 쓴다.
- Python 은 이 PC에 설치된 Python(같은 판)을 복사해 넣는다. 새로 내려받거나 설치하지 않는다.
  python.exe 옆에 pythonNN._pth 를 두어 PC의 다른 Python·PYTHONPATH·사용자 패키지를 읽지 않게 한다.
- 패키지는 설치된 배포판의 파일 목록(importlib.metadata)대로 복사한다. anthropic 은 넣지 않는다(CLI 방식만 쓴다).
- 화면(poc/ui, Vue)은 꺼낸 코드에서 빌드해 빌드 결과(ui/dist)만 넣는다. 빌드 도구(node_modules)는 작업 폴더의 것을 복사해
  쓰므로 이 PC에 Node.js 와 poc/ui 의 npm ci 가 필요하다(docs/vue_ui.md 4장).
- 실행기는 Windows 기본 C# 컴파일러(csc.exe)로 만든다.
- 부품(python, poc, templates)은 내용 해시를 이름에 넣은 압축 파일로 만든다. NAS 에는 같은 이름이 없을 때만 올리므로
  바뀐 부품만 올라가고, 실행기도 바뀐 부품만 받는다.
- NAS 에는 새 폴더와 새 파일만 만든다. 기존 파일은 덮어쓰거나 지우지 않는다(2026-11-30 사용자 결정, 저장소 CLAUDE.md 자료 취급 절).

NAS 배포 폴더 구성
    <배포 폴더>\\읽어 주십시오.txt          처음 쓰는 사람을 위한 안내(없을 때만 만든다)
    <배포 폴더>\\_files\\<부품>-<해시>.zip   부품 압축 파일. launcher-<해시>.exe 는 같은 원본으로 만든 실행기
    <배포 폴더>\\<판>\\설비편집.exe          그 판의 실행기(처음 쓰는 사람은 가장 높은 판의 것을 복사한다)
    <배포 폴더>\\<판>\\바뀐 내용.txt         지난 판 이후의 커밋 목록
    <배포 폴더>\\<판>\\release.txt          판 번호, 커밋, 부품 이름, 실행기 해시(마지막에 만든다. 실행기는 이 파일이 있는 판만 본다)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import zipfile
from importlib import metadata
from pathlib import Path

APP_NAME = "설비편집"
HERE = Path(__file__).resolve().parent          # poc/build
POC = HERE.parent
REPO = POC.parent
PACKAGES = ("lxml", "pillow", "pymupdf", "openpyxl", "et_xmlfile")
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"
CSC_REFS = ("System.Windows.Forms.dll", "System.Drawing.dll", "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll")
DEFAULT_UPDATE_DIR = r"\\RoemKY\기획팀\2. 라이브러리\ㅎ.자동화 프로그램 파일\모델"   # launcher.cs 의 DefaultUpdateDir 와 같게 둔다
FILES_DIR = "_files"
VERSION_RE = re.compile(r"^(\d{4}\.\d{2}\.\d{2})-(\d+)$")
# (release.txt 의 키, 배포 폴더 안의 위치). launcher.cs 의 Parts 와 같게 둔다
PARTS = (("python", "python"), ("poc", "app/poc"), ("templates", "app/samples/templates"))

# 표준 라이브러리에서 빼는 것(시험·편집기·GUI·설치 도구). 이 도구는 쓰지 않는다
LIB_SKIP = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "__pycache__"}
# poc 에서 넣는 자료(파이썬 파일 밖). 시험 파일(test_*, ui_check.mjs)과 build/ 는 넣지 않는다. 화면은 build_ui 의 빌드 결과를 넣는다
POC_FILES = ("review_prompt.md", "room_prompt.md", "ppt_prompt.md")
POC_GLOBS = ("*.py", "*.ps1")
POC_DIRS = ("forms", "assets")

README_TEXT = """설비편집(사업계획서 설비 편집 화면) 받는 방법

1. 이 폴더에서 이름이 가장 큰(가장 최근) 판 폴더를 엽니다(예: 2026.11.30-1).
2. 그 안의 설비편집.exe 를 바탕화면 등 내 PC 의 원하는 곳에 복사합니다.
3. 복사한 설비편집.exe 를 실행합니다. 처음에는 프로그램 파일을 받느라 1~2분 걸립니다.
   Windows 가 "PC 보호" 창을 보이면 "추가 정보" > "실행"을 누릅니다.
4. 브라우저에 화면이 열립니다. 다음부터는 실행할 때 새 판이 있으면 바꿀지 묻습니다.

필요한 것: 한글 2024(문서 변환·PDF), 자기 Claude 계정(설비 찾기·장소 찾기·PPT 읽기). 없어도 나머지 기능은 됩니다.
Claude 기능을 처음 누르면 "Claude 로그인" 창이 나옵니다. Claude Code가 없으면 창에 나온 설치 명령을 복사해 PowerShell 에 붙여 넣어 설치하고,
"로그인"을 눌러 브라우저에서 자기 계정을 승인합니다. 로그인은 정해진 때에 끝나므로, 끝나기 7일 전부터 같은 창이 다시 로그인하라고 알립니다.
설정 파일: %APPDATA%\\설비편집\\settings.env (작업 폴더 등)
"""


def _ignore_cache(_dir, names):
    return [n for n in names if n == "__pycache__" or n.endswith(".pyc")]


def copy_python(dst: Path) -> None:
    """설치된 Python 을 dst 로 복사하고 ._pth 로 격리한다."""
    base = Path(sys.base_prefix)
    dst.mkdir(parents=True)
    ver = f"{sys.version_info.major}{sys.version_info.minor}"
    for name in ("python.exe", "pythonw.exe", "python3.dll", f"python{ver}.dll", "vcruntime140.dll", "vcruntime140_1.dll",
                 "LICENSE.txt"):
        if (base / name).is_file():
            shutil.copy2(base / name, dst / name)
    shutil.copytree(base / "DLLs", dst / "DLLs", ignore=_ignore_cache)
    lib = dst / "Lib"
    lib.mkdir()
    for p in (base / "Lib").iterdir():
        if p.name in LIB_SKIP:
            continue
        if p.is_dir():
            shutil.copytree(p, lib / p.name, ignore=_ignore_cache)
        else:
            shutil.copy2(p, lib / p.name)
    # ._pth 가 있으면 PYTHONPATH·레지스트리·사용자 패키지를 보지 않고 여기 적은 경로만 쓴다(site 도 읽지 않는다)
    (dst / f"python{ver}._pth").write_text("Lib\nDLLs\nLib\\site-packages\n..\\app\\poc\n", encoding="utf-8")


def copy_packages(site: Path) -> list[str]:
    """PACKAGES 를 설치된 파일 목록대로 site 로 복사한다. 돌려주는 값: '이름 판' 목록."""
    site.mkdir(parents=True, exist_ok=True)
    out = []
    for name in PACKAGES:
        d = metadata.distribution(name)
        root = Path(d.locate_file(""))
        for f in d.files or []:
            if f.parts[0] == ".." or "__pycache__" in f.parts or f.suffix == ".pyc":
                continue   # Scripts\ 의 명령 파일과 캐시는 넣지 않는다
            src = root / f
            if src.is_file():
                (site / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, site / f)
        out.append(f"{d.metadata['Name']} {d.version}")
    return out


def git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"git {' '.join(args)} 실패:\n{r.stderr}")
    return r.stdout.strip()


def export_head(dst: Path) -> Path:
    """git HEAD 의 poc 폴더를 dst 아래로 꺼낸다. 돌려주는 값: 꺼낸 poc 폴더."""
    r = subprocess.run(["git", "-C", str(REPO), "archive", "--format=zip", "HEAD", "poc"], capture_output=True)
    if r.returncode != 0:
        sys.exit("git archive 실패:\n" + r.stderr.decode("utf-8", "replace"))
    if dst.exists():
        shutil.rmtree(dst)
    with zipfile.ZipFile(io.BytesIO(r.stdout)) as z:
        z.extractall(dst)
    return dst / "poc"


def copy_app(app: Path, templates: bool, src_poc: Path = POC) -> None:
    """poc 의 실행 파일과 대비표·공고 양식을 저장소와 같은 상대 위치로 복사한다."""
    poc = app / "poc"
    poc.mkdir(parents=True)
    for pat in POC_GLOBS:
        for p in src_poc.glob(pat):
            if not p.name.startswith("test_"):
                shutil.copy2(p, poc / p.name)
    for name in POC_FILES:
        shutil.copy2(src_poc / name, poc / name)
    for name in POC_DIRS:
        shutil.copytree(src_poc / name, poc / name, ignore=_ignore_cache)
    shutil.copytree(src_poc / "ui" / "dist", poc / "ui" / "dist")   # 화면은 빌드 결과만(원본과 node_modules 는 넣지 않는다)
    if templates:
        shutil.copytree(REPO / "samples" / "templates", app / "samples" / "templates", ignore=_ignore_cache)


def build_ui(src_poc: Path) -> Path:
    """src_poc 의 화면(ui)을 빌드하고 빌드 결과 폴더를 돌려준다. git archive 로 꺼낸 코드에는 node_modules 가 없으므로
    작업 폴더의 것을 복사해 쓴다(네트워크 없이). 두 곳의 package-lock.json 이 다르면 판이 다를 수 있어 멈춘다."""
    ui, here = src_poc / "ui", POC / "ui"
    if not (ui / "node_modules").is_dir():
        if not (here / "node_modules").is_dir():
            sys.exit(f"화면 빌드 도구가 없습니다. {here} 에서 npm ci 를 먼저 실행하십시오.")
        if (ui / "package-lock.json").read_bytes() != (here / "package-lock.json").read_bytes():
            sys.exit(f"화면 패키지 목록(package-lock.json)이 커밋과 작업 폴더에서 다릅니다. {here} 에서 npm ci 를 다시 실행하십시오.")
        shutil.copytree(here / "node_modules", ui / "node_modules")
    # 꺼낸 코드의 ui_build 로 빌드한다(그 코드의 UI_DIR = src_poc/ui)
    r = subprocess.run([sys.executable, "-c", "import ui_build; print(ui_build.ensure_built())"], cwd=str(src_poc),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit("화면 빌드 실패:\n" + (r.stdout + r.stderr)[-3000:])
    return ui / "dist"


def build_launcher(exe: Path, source: Path = HERE / "launcher.cs") -> None:
    if not CSC.is_file():
        sys.exit(f"C# 컴파일러가 없습니다: {CSC}")
    r = subprocess.run([str(CSC), "/nologo", "/target:winexe", "/codepage:65001", "/optimize+",
                        *[f"/r:{ref}" for ref in CSC_REFS], f"/out:{exe}", str(source)],
                       capture_output=True, text=True, encoding="cp949", errors="replace")
    if r.returncode != 0:
        sys.exit("실행기를 만들지 못했습니다.\n" + r.stdout + r.stderr)


def smoke_test(dist: Path) -> str:
    """복사한 Python 이 이 PC의 Python 없이 패키지와 화면 서버 모듈을 읽고, 화면 파일(빌드 결과)이 들어 있는지 확인한다."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    code = ("import sys, lxml, PIL, pymupdf, openpyxl, layout_server, bpa, ui_build; ui_build.ensure_built();"
            "bad=[p for p in sys.path if not p.lower().startswith(sys.argv[1].lower())];"
            "print('밖 경로:', bad) if bad else print('ok', sys.version.split()[0])")
    r = subprocess.run([str(dist / "python" / "python.exe"), "-c", code, str(dist)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, cwd=str(dist / "app" / "poc"))
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or not out.startswith("ok"):
        sys.exit("배포 폴더의 Python 확인 실패:\n" + out)
    return out


def tree_hash(folder: Path) -> str:
    """폴더 내용의 해시(상대 경로와 파일 내용, __pycache__ 제외). 같은 내용이면 같은 값이다."""
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*"), key=lambda q: q.relative_to(folder).as_posix()):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(p.relative_to(folder).as_posix().encode("utf-8") + b"\0")
            h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()[:12]


def file_sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def zip_tree(folder: Path, zip_path: Path, prefix: str = "") -> None:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, (Path(prefix) / p.relative_to(folder)).as_posix() if prefix else p.relative_to(folder).as_posix())


def make_parts(dist: Path, files: Path) -> dict[str, str]:
    """배포 폴더의 부품을 <부품>-<해시>.zip 으로 files 에 만든다(이미 있으면 그대로 쓴다). 돌려주는 값: {키: 파일 이름}."""
    files.mkdir(parents=True, exist_ok=True)
    out = {}
    for key, rel in PARTS:
        folder = dist / rel
        if not folder.is_dir():
            sys.exit(f"부품 폴더가 없습니다: {folder} (--no-templates 로 만든 것은 올릴 수 없습니다)")
        name = f"{key}-{tree_hash(folder)}.zip"
        if not (files / name).is_file():
            tmp = files / (name + ".tmp")
            zip_tree(folder, tmp)
            tmp.replace(files / name)
        out[key] = name
    return out


def releases(update_dir: Path) -> list[str]:
    """배포 폴더의 판 이름들(release.txt 가 있는 것), 낮은 것부터."""
    found = [d.name for d in update_dir.iterdir() if d.is_dir() and VERSION_RE.match(d.name) and (d / "release.txt").is_file()]
    return sorted(found, key=lambda v: (VERSION_RE.match(v)[1], int(VERSION_RE.match(v)[2])))


def next_version(update_dir: Path | None, today: dt.date, build: int) -> str:
    """오늘 날짜의 판 번호. 배포 폴더가 있으면 그 안의 오늘 판(release.txt 가 없는 폴더 포함) 다음 번호."""
    day = f"{today:%Y.%m.%d}"
    if update_dir is None:
        return f"{day}-{build}"
    used = [int(m[2]) for d in update_dir.iterdir() if d.is_dir() and (m := VERSION_RE.match(d.name)) and m[1] == day]
    return f"{day}-{max(used, default=0) + 1}"


def read_kv(p: Path) -> dict[str, str]:
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _new_file(dest: Path, data: bytes) -> None:
    """dest 가 없을 때만 만든다. 있으면 멈춘다(NAS 의 기존 파일을 덮어쓰지 않는다)."""
    with open(dest, "xb") as f:
        f.write(data)


def _copy_if_absent(src: Path, dest: Path) -> bool:
    """dest 가 없으면 복사하고 True. 있으면(내용 해시가 이름에 있으므로 같은 내용) 그대로 두고 False."""
    if dest.exists():
        return False
    tmp = dest.with_name(dest.name + f".{os.getpid()}.tmp")
    with open(src, "rb") as fi, open(tmp, "xb") as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    try:
        tmp.rename(dest)            # 다른 사람이 그사이 같은 이름을 만들었으면 실패한다(같은 내용이므로 임시 파일만 치운다)
    except FileExistsError:
        tmp.unlink()
        return False
    return True


def publish(dist: Path, parts: dict[str, str], files: Path, update_dir: Path, version: str, commit: str,
            launcher_src: Path = HERE / "launcher.cs") -> Path:
    """부품, 실행기, 판 폴더를 NAS 배포 폴더에 새로 만든다. 돌려주는 값: 판 폴더."""
    nas_files = update_dir / FILES_DIR
    nas_files.mkdir(exist_ok=True)
    readme = update_dir / "읽어 주십시오.txt"
    if not readme.exists():
        _new_file(readme, README_TEXT.replace("\n", "\r\n").encode("utf-8"))
    uploaded = [name for name in parts.values() if _copy_if_absent(files / name, nas_files / name)]

    # 실행기: 원본(launcher.cs)이 같으면 NAS 에 있는 것을 그대로 쓴다. csc 는 만들 때마다 다른 파일을 내므로,
    # 원본 해시로 이름을 붙여야 원본이 바뀌지 않은 판에서 각 PC 의 실행기가 바뀌지 않는다
    src_hash = hashlib.sha256(launcher_src.read_bytes()).hexdigest()[:12]
    launcher = nas_files / f"launcher-{src_hash}.exe"
    if _copy_if_absent(dist / f"{APP_NAME}.exe", launcher):
        uploaded.append(launcher.name)

    old = releases(update_dir)
    prev_commit = read_kv(update_dir / old[-1] / "release.txt").get("commit") if old else None
    rel_dir = update_dir / version
    rel_dir.mkdir()                 # 같은 판 폴더가 있으면 멈춘다
    _new_file(rel_dir / f"{APP_NAME}.exe", launcher.read_bytes())
    if prev_commit:
        r = subprocess.run(["git", "-C", str(REPO), "log", "--date=short", "--format=%h %ad %s", f"{prev_commit}..{commit}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        log = r.stdout.strip() if r.returncode == 0 else f"(지난 판의 커밋 {prev_commit} 을 이 저장소에서 찾지 못했습니다)"
        notes = f"{old[-1]} 이후 바뀐 내용({version})\n\n" + (log or "(커밋 없음, 공고 양식이나 Python 만 바뀜)")
    else:
        notes = f"처음 판({version})\n"
    _new_file(rel_dir / "바뀐 내용.txt", (notes.replace("\n", "\r\n") + "\r\n").encode("utf-8"))
    lines = [f"version={version}", f"built={dt.datetime.now():%Y-%m-%d %H:%M}", f"commit={commit}",
             *[f"{k}={v}" for k, v in parts.items()], f"launcher={file_sha256(launcher)}"]
    tmp = rel_dir / "release.txt.tmp"
    _new_file(tmp, ("\r\n".join(lines) + "\r\n").encode("utf-8"))
    tmp.rename(rel_dir / "release.txt")     # 마지막에 이름을 바꿔, 다 올린 판만 실행기에 보이게 한다
    print("올린 부품:", ", ".join(uploaded) or "(모두 이미 있음)")
    return rel_dir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(REPO / "out" / "dist"), help="결과 폴더(기본 out/dist)")
    ap.add_argument("--publish", nargs="?", const=DEFAULT_UPDATE_DIR, metavar="배포 폴더",
                    help=f"NAS 배포 폴더에 새 판으로 올린다(기본 {DEFAULT_UPDATE_DIR})")
    ap.add_argument("--worktree", action="store_true", help="커밋하지 않은 작업 폴더의 코드로 만든다(시험용, 올리지 못함)")
    ap.add_argument("--no-templates", action="store_true", help="대비표·공고 양식(약 90MB)을 넣지 않는다(시험용, 올리지 못함)")
    ap.add_argument("--zip", action="store_true", help="배포 폴더 전체를 압축 파일 하나로도 만든다")
    ap.add_argument("--build", type=int, default=1, help="올리지 않을 때의 판 번호 끝자리(올릴 때는 NAS 를 보고 정한다)")
    a = ap.parse_args(argv)
    if a.publish and (a.worktree or a.no_templates):
        ap.error("--publish 는 --worktree, --no-templates 와 함께 쓸 수 없습니다")
    update_dir = Path(a.publish) if a.publish else None
    if update_dir and not update_dir.is_dir():
        sys.exit(f"NAS 배포 폴더에 닿지 않습니다: {update_dir}")

    out = Path(a.out).resolve()
    dist = out / APP_NAME
    if dist.exists():
        shutil.rmtree(dist)   # 지난 빌드 결과(out/ 산출물)만 지운다
    out.mkdir(parents=True, exist_ok=True)
    version = next_version(update_dir, dt.date.today(), a.build)
    commit = git("rev-parse", "--short", "HEAD")
    src_poc = POC if a.worktree else export_head(out / "_src")
    print("코드:", "작업 폴더(커밋하지 않은 변경 포함)" if a.worktree else f"커밋 {commit}")
    print("화면 빌드:", build_ui(src_poc))

    print("Python 복사:", sys.base_prefix)
    copy_python(dist / "python")
    pkgs = copy_packages(dist / "python" / "Lib" / "site-packages")
    print("패키지:", ", ".join(pkgs))
    copy_app(dist / "app", not a.no_templates, src_poc)
    launcher_src = src_poc / "build" / "launcher.cs"      # 코드와 같은 기준(HEAD 또는 작업 폴더)의 실행기 원본
    build_launcher(dist / f"{APP_NAME}.exe", launcher_src)
    (dist / "version.txt").write_text(f"{version}\n커밋 {commit}{' + 작업 폴더' if a.worktree else ''}\nPython {sys.version.split()[0]}\n"
                                      + "\n".join(pkgs) + "\n", encoding="utf-8")
    print("확인:", smoke_test(dist))
    size = sum(p.stat().st_size for p in dist.rglob("*") if p.is_file())
    print(f"배포 폴더: {dist} ({size / 1e6:.0f}MB, 판 {version})")
    if a.zip:
        zip_path = out / f"{APP_NAME}-{version}.zip"
        zip_tree(dist, zip_path, APP_NAME)
        print(f"압축 파일: {zip_path} ({zip_path.stat().st_size / 1e6:.0f}MB)")
    if update_dir:
        parts = make_parts(dist, out / FILES_DIR)
        rel = publish(dist, parts, out / FILES_DIR, update_dir, version, commit, launcher_src)
        print(f"올린 판: {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
