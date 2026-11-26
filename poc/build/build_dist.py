"""각자 PC에서 쓰는 실행 파일(설비편집.exe) 배포 폴더를 만든다(docs/local_exe.md 7장).

    python build/build_dist.py [--out ../out/dist] [--no-templates] [--no-zip] [--build 1]

- Python 은 이 PC에 설치된 Python(같은 판)을 복사해 넣는다. 새로 내려받거나 설치하지 않는다.
  python.exe 옆에 pythonNN._pth 를 두어 PC의 다른 Python·PYTHONPATH·사용자 패키지를 읽지 않게 한다.
- 패키지는 설치된 배포판의 파일 목록(importlib.metadata)대로 복사한다. anthropic 은 넣지 않는다(CLI 방식만 쓴다).
- 실행기는 Windows 기본 C# 컴파일러(csc.exe)로 만든다.
- 결과는 out/dist/설비편집 과 압축 파일. out/ 은 산출물 폴더라 저장소에 넣지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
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

# 표준 라이브러리에서 빼는 것(시험·편집기·GUI·설치 도구). 이 도구는 쓰지 않는다
LIB_SKIP = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "__pycache__"}
# poc 에서 넣는 자료(파이썬 파일 밖). 시험 파일(test_*, ui_check.mjs)과 build/ 는 넣지 않는다
POC_FILES = ("layout_ui.html", "review_prompt.md")
POC_GLOBS = ("*.py", "*.ps1")
POC_DIRS = ("forms", "assets")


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


def copy_app(app: Path, templates: bool) -> None:
    """poc 의 실행 파일과 대비표·공고 양식을 저장소와 같은 상대 위치로 복사한다."""
    poc = app / "poc"
    poc.mkdir(parents=True)
    for pat in POC_GLOBS:
        for p in POC.glob(pat):
            if not p.name.startswith("test_"):
                shutil.copy2(p, poc / p.name)
    for name in POC_FILES:
        shutil.copy2(POC / name, poc / name)
    for name in POC_DIRS:
        shutil.copytree(POC / name, poc / name, ignore=_ignore_cache)
    if templates:
        shutil.copytree(REPO / "samples" / "templates", app / "samples" / "templates", ignore=_ignore_cache)


def build_launcher(exe: Path) -> None:
    if not CSC.is_file():
        sys.exit(f"C# 컴파일러가 없습니다: {CSC}")
    r = subprocess.run([str(CSC), "/nologo", "/target:winexe", "/codepage:65001", "/optimize+",
                        "/r:System.Windows.Forms.dll", f"/out:{exe}", str(HERE / "launcher.cs")],
                       capture_output=True, text=True, encoding="cp949", errors="replace")
    if r.returncode != 0:
        sys.exit("실행기를 만들지 못했습니다.\n" + r.stdout + r.stderr)


def smoke_test(dist: Path) -> str:
    """복사한 Python 이 이 PC의 Python 없이 패키지와 화면 서버 모듈을 읽는지 확인한다."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    code = ("import sys, lxml, PIL, pymupdf, openpyxl, layout_server, bpa;"
            "bad=[p for p in sys.path if not p.lower().startswith(sys.argv[1].lower())];"
            "print('밖 경로:', bad) if bad else print('ok', sys.version.split()[0])")
    r = subprocess.run([str(dist / "python" / "python.exe"), "-c", code, str(dist)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, cwd=str(dist / "app" / "poc"))
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or not out.startswith("ok"):
        sys.exit("배포 폴더의 Python 확인 실패:\n" + out)
    return out


def make_zip(dist: Path, zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dist.rglob("*")):
            if p.is_file():
                z.write(p, Path(dist.name) / p.relative_to(dist))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(REPO / "out" / "dist"), help="결과 폴더(기본 out/dist)")
    ap.add_argument("--no-templates", action="store_true", help="대비표·공고 양식(약 90MB)을 넣지 않는다")
    ap.add_argument("--no-zip", action="store_true", help="압축 파일을 만들지 않는다")
    ap.add_argument("--build", type=int, default=1, help="같은 날 여러 번 만들 때의 번호(판 번호 끝자리)")
    a = ap.parse_args(argv)

    out = Path(a.out).resolve()
    dist = out / APP_NAME
    if dist.exists():
        shutil.rmtree(dist)   # 지난 빌드 결과(out/ 산출물)만 지운다
    out.mkdir(parents=True, exist_ok=True)
    version = f"{dt.date.today():%Y.%m.%d}-{a.build}"

    print("Python 복사:", sys.base_prefix)
    copy_python(dist / "python")
    pkgs = copy_packages(dist / "python" / "Lib" / "site-packages")
    print("패키지:", ", ".join(pkgs))
    copy_app(dist / "app", not a.no_templates)
    build_launcher(dist / f"{APP_NAME}.exe")
    (dist / "version.txt").write_text(f"{version}\nPython {sys.version.split()[0]}\n" + "\n".join(pkgs) + "\n",
                                      encoding="utf-8")
    print("확인:", smoke_test(dist))
    size = sum(p.stat().st_size for p in dist.rglob("*") if p.is_file())
    print(f"배포 폴더: {dist} ({size / 1e6:.0f}MB, 판 {version})")
    if not a.no_zip:
        zip_path = out / f"{APP_NAME}-{version}.zip"
        make_zip(dist, zip_path)
        print(f"압축 파일: {zip_path} ({zip_path.stat().st_size / 1e6:.0f}MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
