# 각자 PC에서 실행 파일로 쓰기 설계안

작성일: 2026-11-26 / 상태: 1차 구현(실행기·빌드·작업 폴더 설정, 8장 표의 "상태"). 끝내기·준비 상태·판 올리기는 아직 하지 않음
관련: [qmes_integration.md](qmes_integration.md)(서버에 붙이는 안, 이 문서와 비교하는 안), [plan_review.md](plan_review.md) 6장(CLI 방식),
[web_only.md](web_only.md) 7장(바로 가기), [workspace.md](workspace.md)(작업 폴더), [layout_tool.md](layout_tool.md)(화면).

## 1. 목적과 범위

서버에 붙이지 않고, 담당자마다 자기 PC에서 실행 파일(`설비편집.exe`)을 눌러 지금 화면을 쓰게 한다.
Python 설치나 명령 입력 없이, 받은 폴더를 복사하고 실행 파일을 누르면 브라우저에 화면이 열린다.

- 범위: 배포 폴더 구성, 실행기 동작, PC마다 필요한 준비, 자료 위치, 판 올리기, 만드는 방법.
- 범위 밖: 화면 기능의 변경. 서버 운영(그 안은 [qmes_integration.md](qmes_integration.md)).

## 2. 서버 안과 비교

| 항목 | 각자 실행(이 문서) | 서버에 붙이기([qmes_integration.md](qmes_integration.md)) |
|---|---|---|
| 한글 2024 | 각 PC에 이미 있는 한글을 쓴다. 지금과 같다 | 서버에 설치할 수 있는지, 서비스 세션에서 COM 이 되는지 확인해야 한다 |
| Claude(설비 찾기·장소 찾기) | 각자 자기 Claude Code 로그인(자기 구독)으로 처리한다. 공식 문서가 허용하는 사용이다 | 한 사람의 구독 토큰을 여러 사람이 함께 쓴다. 공식 문서상 허용되지 않는 사용으로 읽힌다 |
| 인증 | PC 안에서만 열리므로(`127.0.0.1`) 따로 두지 않는다 | Q-MES 로그인과 메뉴 권한, 그림 요청용 쿠키 예외가 필요하다 |
| 여러 사람 | 각자 따로 돈다. 자료를 함께 쓰려면 5.1절 | 사용자별 작업 상태와 고객사 잠금이 필요하다 |
| 자료 | 각자 PC 또는 NAS(5.1절) | 서버 한 곳에 모인다 |
| 판 올리기 | NAS 배포 폴더에서 실행기가 새 판을 받는다(6.3절). 사람마다 판이 다를 수 있다 | 서버 한 곳만 올리면 된다 |
| Q-MES 자료 연동 | 할 수 없다(파일을 내려받아 넣는다) | 자료관리 제출 파일·사업 방향을 바로 가져올 수 있다(그 설계안 9장 3단계) |
| 바꿀 코드 | 이 저장소만, 적다(8장) | 이 저장소와 Q-MES 두 곳 |
| 서버 작업 | 없다 | Python 패키지, Claude Code, 한글, PM2, 메뉴 DB |

정리: 담당자가 적고 각자 한글이 있으면 이 안이 빠르고 정책 문제도 없다. 여러 부서가 함께 쓰거나 Q-MES 자료와 이어야 하면 서버 안이 맞다.
두 안은 함께 갈 수 있다. 이 안으로 먼저 쓰고, 서버 안은 Q-MES 자료 연동이 필요해질 때 진행해도 된다(바꿀 코드가 겹치므로 버리는 일이 적다).

## 3. 배포 폴더 구성

```
설비편집\                          배포 폴더(NAS 배포본을 PC로 복사, 예: %LOCALAPPDATA%\설비편집)
  설비편집.exe                     실행기(6장)
  version.txt                      판 번호와 만든 날짜
  python\                          개발 PC에 설치된 Python 3.14 사본(표준 라이브러리, python314._pth 로 격리) + 패키지
    Lib\site-packages\             lxml, Pillow, PyMuPDF, openpyxl(+et_xmlfile)
  app\poc\                         poc 의 실행 파일(시험 파일 제외): *.py, layout_ui.html, hwp_com.ps1, ocr_win.ps1,
                                   review_prompt.md, forms\, assets\
  app\samples\templates\           수정전후 대비표 양식, 공고 양식 사본(도입기업 자료는 넣지 않는다)

사용자 자료(배포 폴더 밖, 판을 올려도 그대로)
  작업 폴더                        기본 %USERPROFILE%\Documents\사업계획서 설비 (5.1절)
  %APPDATA%\설비편집\settings.env  사용자 설정(.env 대신, 모델·작업 폴더 등)
  %LOCALAPPDATA%\설비편집\logs\    실행 기록
  %LOCALAPPDATA%\설비편집\run.json 실행 중인 포트와 프로세스 번호
```

- `app\poc`와 `app\samples\templates`의 상대 위치는 지금 저장소와 같게 둔다. 그래서 `layout_server`의 대비표 양식 찾기
  (`Path(__file__).parent.parent / "samples" / "templates"`), `form_config.FORMS_DIR`, `hwp_auto.SCRIPT`는 고치지 않아도 된다.
- `anthropic` 패키지(약 32MB)는 넣지 않는다. 각자 실행은 CLI 방식만 쓰고, `plan_review`는 API 방식일 때만 이 패키지를 읽는다.
- 크기: 1차 빌드(2026-11-26) 결과 배포 폴더 219MB, 압축 파일 143MB. 그중 공고 양식 사본이 90MB이므로,
  공고 양식을 필요한 것만 넣으면 줄어든다(`--no-templates`로 빼고 만들 수 있다).
- `samples/pulip`, `out/`, 시험 파일, `.env`는 넣지 않는다(도입기업 자료와 비밀값).

## 4. PC마다 필요한 준비

| 준비 | 지금 | 실행 파일에서 |
|---|---|---|
| Python과 패키지 | 각자 설치 | 필요 없다(배포 폴더에 들어 있다) |
| 한글 2024(32비트) | 필요 | 필요. 없으면 `.hwp` 변환과 PDF 만들기만 되지 않고 나머지는 된다 |
| 한글 보안 승인 모듈 | 손으로 DLL 복사와 레지스트리 등록 | 실행기가 처음 실행할 때 확인하고, 없으면 묻고 등록한다(`%LOCALAPPDATA%\HwpAutomation`, `HKCU\Software\HNC\HwpAutomation\Modules`, 관리자 권한 불필요). DLL을 배포 폴더에 넣어도 되는지는 배포처(한컴 공식 보관소)의 사용 조건을 확인한다 |
| Claude Code | VS Code 확장 로그인 | 같다. 설비 찾기·장소 찾기에만 쓴다. 없거나 로그인하지 않았으면 그 두 기능만 안내 문구를 보이고 나머지는 된다. `find_cli`가 PATH, VS Code 확장, `~/.local/bin/claude.exe` 순으로 찾는다 |
| NAS 연결 | 라이브러리 사진(`\\RoemKY\기획팀\2. 라이브러리\...`) | 같다. 사내망 밖이면 라이브러리만 쓸 수 없다 |
| Node·Chrome | 화면 점검 시험에만 | 필요 없다(시험은 개발 PC에서만 한다) |

## 5. 결정할 것

### 5.1 작업 폴더(고객사 자료) 위치

| 안 | 내용 | 장점 | 단점 |
|---|---|---|---|
| **가. 각자 PC(추천, 1단계)** | 기본은 `문서\사업계획서 설비`. 다른 사람에게 넘길 때는 고객사 폴더를 NAS로 복사한다(화면에 "고객사 내보내기·가져오기"를 더한다) | 충돌이 없다. 빠르다. 지금 쓰는 방식과 같다 | 같은 고객사를 두 사람이 고치면 서로 다른 사본이 생긴다 |
| 나. NAS 공유 폴더 | 작업 폴더를 NAS의 정한 폴더로 둔다. 고객사를 열 때 `<고객사>\.editing.json`(사용자, PC, 시각)을 만들고, 다른 사람이 열면 "○○ 님이 편집 중, 읽기만"으로 연다. 오래된 잠금(예: 12시간)은 풀 수 있게 한다 | 자료가 한 곳에 모인다. 백업이 쉽다 | 잠금을 새로 만든다. 도면·PDF가 커서 NAS에서 느릴 수 있다. 한글 COM이 네트워크 경로의 파일을 여는지 확인해야 한다. 저장소 CLAUDE.md의 "NAS 원본은 읽기만" 원칙과 구분하기 위해 작업 폴더는 원본과 다른 전용 폴더로 둔다 |

### 5.2 실행 파일을 만드는 방법

| 안 | 내용 | 장점 | 단점 |
|---|---|---|---|
| **가. Python 사본 + 작은 실행기(추천, 1차 구현)** | 개발 PC에 설치된 Python을 복사해 `._pth`로 격리하고 패키지를 넣는다. 실행기는 Windows 기본 C# 컴파일러(`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`, 이 PC에 있음)로 만든다. 처음 안은 python.org 내장형(embeddable) 배포본이었으나, 내려받지 않고 만들 수 있게 설치본 복사로 바꿨다(2026-11-26) | 개발 PC에 새 도구를 설치하지 않고 아무것도 내려받지 않는다(CLAUDE.md "새 패키지 설치 없이"). 코드는 `.py` 그대로라 판 올리기 때 `app\`만 바꾸면 된다. 실행기가 작아 백신 오탐이 적다 | 개발 PC의 Python 판이 그대로 배포된다(판을 바꾸면 패키지도 함께 맞춘다). 폴더가 한 파일로 묶이지 않는다 |
| 나. PyInstaller | `pyinstaller --onedir`로 Python과 코드를 묶는다 | 널리 쓰는 방법이다. 명령 하나로 만든다 | 개발 PC에 PyInstaller 설치가 필요하다(사전 승인). 판 올리기 때 전체를 다시 묶는다. PyInstaller로 만든 실행 파일은 백신 오탐 사례가 많다. `__file__` 기준 경로가 묶음 안 경로로 바뀌어 확인이 필요하다 |

두 안 모두 서명하지 않은 실행 파일은 처음 실행할 때 Windows SmartScreen 경고가 뜬다. 회사 코드 서명 인증서가 있으면 서명하고, 없으면 배포 안내에
"추가 정보 > 실행"을 적는다.

### 5.3 끝내는 방법

| 안 | 내용 |
|---|---|
| **가. 화면의 "끝내기" + 자동 종료(추천)** | 화면 머리줄 밖 메뉴에 "프로그램 끝내기"를 두고(`POST /api/shutdown`), 브라우저 탭이 모두 닫힌 뒤 30분이 지나면 스스로 끝낸다(화면이 1분마다 알림). 반영·설비 찾기가 실행 중이면 끝내지 않는다 |
| 나. 작업 표시줄 알림 영역 아이콘 | 실행기가 알림 영역에 아이콘을 두고 "화면 열기·끝내기"를 준다. 실행기 코드가 늘어난다 |

## 6. 실행기(`설비편집.exe`)

### 6.1 동작 순서

1. `run.json`의 포트로 이미 실행 중인지 확인한다. 실행 중이면 브라우저만 열고 끝난다(두 번 눌러도 하나만 돈다).
2. 판 확인(6.3절). NAS에 닿지 않으면 건너뛴다.
3. 처음 실행이면 준비 확인: 한글 COM 등록(`HKEY_CLASSES_ROOT\HWPFrame.HwpObject`), 보안 승인 모듈, Claude Code 위치. 빠진 것은 화면의
   "준비 상태"에 보인다(실행을 막지 않는다).
4. 8765부터 비어 있는 포트를 고른다.
5. 창 없이 서버를 띄운다: `python\python.exe app\poc\bpa.py layout --port <포트>`를 숨긴 콘솔로 실행한다(`pythonw.exe`를 쓰면
   한글 변환·PowerShell·Claude Code를 부를 때마다 콘솔 창이 깜박이므로 쓰지 않는다). 작업 폴더는 `BPA_WORKSPACE`, 설정 파일은
   `BPA_ENV_FILE`, 기록 파일은 `BPA_LOG_FILE`(`logs\server-YYYYMMDD.log`) 환경변수로 넘긴다.
6. 서버가 답하면(`/api/workspace`, 고객사가 없어도 답한다) `run.json`에 포트와 프로세스 번호를 적고 기본 브라우저로
   `http://127.0.0.1:<포트>`를 연다. 20초 안에 답하지 않거나 서버가 먼저 끝나면 기록 위치(와 끝부분)를 알리는 오류 창을 보인다.
7. 두 번 눌러 동시에 실행되면 뒤의 실행기는 앞의 실행기가 끝날 때까지 기다렸다가 같은 서버를 연다(이름 붙은 Mutex).

1차 구현에서는 2·3번(판 확인, 준비 확인)을 하지 않는다.

### 6.2 설정

`%APPDATA%\설비편집\settings.env`(이름=값 줄, 지금 `.env`와 같은 형식). 처음 실행할 때 만든다.

| 이름 | 기본 | 뜻 |
|---|---|---|
| `BPA_WORKSPACE` | `%USERPROFILE%\Documents\사업계획서 설비` | 작업 폴더 |
| `ANTHROPIC_MODEL` | 비움(코드 기본값) | 설비 찾기 모델 |
| `CLAUDE_CLI` | 비움(자동으로 찾는다) | Claude Code 경로 |
| `BPA_UPDATE_DIR` | NAS 배포 폴더 | 판 확인 위치(판 올리기를 만들 때 넣는다) |

NAS 경로(라이브러리 사진 `library.LIBRARY_DIR`, 설비규격 `master_edit.CATALOG_FILE`)는 개발 PC와 같은 경로를 그대로 쓴다(2026-11-26 사용자 지시).
그래서 라이브러리 위치 설정(처음 안의 `BPA_LIBRARY_DIR`)은 두지 않는다. 실행기가 처음 만드는 설정 파일에는 `BPA_WORKSPACE`와
주석 처리한 `ANTHROPIC_MODEL`·`CLAUDE_CLI`만 넣는다.

API 키는 배포하지 않는다. `REVIEW_BACKEND`는 넣지 않으며 CLI 방식(기본)만 쓴다.

### 6.3 판 올리기

- NAS에 배포 폴더(`BPA_UPDATE_DIR`, 예: `\\RoemKY\기획팀\...\설비편집\배포`)를 두고 `version.txt`와 판별 압축 파일을 둔다. 위치는 정해야 한다.
- 실행기가 시작할 때 NAS의 판이 높으면 "새 판이 있습니다. 바꾸시겠습니까?"를 묻고, 실행 중인 서버가 없을 때 `app\`(필요하면 `python\`도)을
  바꿔 넣는다. 바꾸기 전 판은 `app.이전\`에 하나 남겨 되돌릴 수 있게 한다.
- 화면의 판 번호(`API_VERSION`)와 배포 판(`version.txt`)은 다른 번호다. 배포 판은 날짜 기반(예: `2026.11.26-1`)으로 한다.

## 7. 만드는 방법(개발 PC)

`poc` 폴더에서 `python build/build_dist.py` 한 번으로 배포 폴더와 압축 파일을 만든다(약 30초). 처음 안의 PowerShell 스크립트
대신 Python으로 만들었다(한글 경로와 파일 목록 처리가 쉽다). 선택: `--no-templates`(공고 양식 빼기), `--no-zip`, `--build N`(같은 날 두 번째 빌드).

1. 빌드를 돌린 Python(`sys.base_prefix`)의 `python.exe`, `pythonw.exe`, DLL, `DLLs\`, `Lib\`(시험·IDLE·tkinter·ensurepip·site-packages 제외)를
   `python\`로 복사하고, `python314._pth`에 `Lib`, `DLLs`, `Lib\site-packages`, `..\app\poc`를 적는다. `._pth`가 있으면 Python은
   PYTHONPATH·레지스트리·사용자 패키지를 보지 않고 이 경로만 쓴다(`import site`를 넣지 않으므로 사용자 site-packages도 읽지 않는다).
2. lxml, Pillow, PyMuPDF, openpyxl, et_xmlfile을 설치된 배포판의 파일 목록(`importlib.metadata`)대로 `python\Lib\site-packages`로 복사한다.
   내려받지 않으므로 개발 PC와 같은 판이 들어간다. `anthropic`은 넣지 않는다.
3. `poc`에서 시험 파일(`test_*`, `ui_check.mjs`)과 `build\`를 뺀 `*.py`, `*.ps1`, `layout_ui.html`, `review_prompt.md`, `forms\`, `assets\`를
   `app\poc`로, `samples\templates`를 `app\samples\templates`로 복사한다. 지금 작업 폴더의 파일을 그대로 넣으므로, 배포할 때는 커밋을
   마친 상태에서 만든다.
4. `csc.exe /target:winexe /codepage:65001 /out:설비편집.exe launcher.cs`로 실행기를 만든다(`poc/build/launcher.cs`).
5. `version.txt`(날짜 기반 판 번호, Python·패키지 판)를 쓴다.
6. 배포 폴더의 Python을 `PYTHON*` 환경변수를 뺀 상태로 실행해 패키지와 `layout_server`·`bpa`를 읽는지, `sys.path`가 배포 폴더 밖을
   가리키지 않는지 확인한다. 실패하면 빌드를 멈춘다.
7. 압축한다. 결과는 `out\dist\설비편집\`과 `out\dist\설비편집-<판>.zip`(`out/`은 산출물 폴더이므로 저장소에 넣지 않는다).
8. 만든 배포 폴더를 Python이 없는 PC(또는 Python 경로를 뺀 계정)에서 실행해 확인한다(9장).

## 8. 바꿀 코드(이 저장소)

| 파일 | 내용 | 상태 |
|---|---|---|
| `plan_review.load_env` | 설정 파일 위치를 `BPA_ENV_FILE`(실행기가 `settings.env`를 준다)로 바꿀 수 있게 한다. 없으면 지금처럼 저장소 맨 위 `.env` | 완료 |
| `bpa.py layout` | 작업 폴더를 인자 대신 `BPA_WORKSPACE`로도 받는다. 인자를 빼고 환경변수로 받았을 때만 폴더가 없으면 만든다(인자로 준 폴더가 없으면 지금처럼 오류). `BPA_LOG_FILE`이 있으면 출력과 오류를 그 파일에 남긴다 | 완료 |
| `layout_server` | `POST /api/shutdown`(5.3절, 실행 중인 작업이 있으면 거부), 화면 알림과 자동 종료, "준비 상태"(한글 COM, 보안 모듈, Claude Code, NAS 라이브러리) 응답. 준비 상태는 서버 안의 `/health`와 같은 함수로 만든다. `run.json`은 실행기가 적는다 | 하지 않음 |
| `layout_ui.html` | "프로그램 끝내기", "준비 상태" 창, 1분마다 알림. 5.1 가안이면 "고객사 내보내기·가져오기" | 하지 않음 |
| `poc/build/` | `build_dist.py`, `launcher.cs` | 완료 |
| 시험 | `test_local_exe`(작업 폴더 환경변수, 기록 파일, 실행기 컴파일), `test_review`(`BPA_ENV_FILE`). 끝내기·준비 상태를 만들 때 `test_ui`와 서버 시험을 더한다 | 일부 |
| 문서 | README "사전 준비"에 실행 파일 방식을 더하고, 배포 안내(받는 곳, 처음 실행, SmartScreen, 판 올리기)를 이 문서 부록으로 둔다 | 하지 않음 |

끝내기가 아직 없으므로, 1차 구현에서는 서버가 PC를 끄거나 작업 관리자에서 `python.exe`를 끝낼 때까지 돈다. 실행기를 다시 누르면
새로 띄우지 않고 돌고 있는 서버를 연다.

서버 안과 겹치는 것(준비 상태 함수, 설정 파일 위치, 작업 폴더 환경변수)은 한 번 만들어 두 안에서 같이 쓴다.

## 9. 확인할 것

- Python이 없는 PC에서 배포 폴더만으로 화면 열기, 사업계획서 등록(`.hwp` 변환), 반영과 PDF, 대비표, 설비 찾기까지.
- 내장형 Python에서 `hwp_com.ps1`(32비트 PowerShell)과 `ocr_win.ps1` 호출이 지금처럼 되는지.
- 한 PC에서 실행기를 두 번 눌렀을 때 서버가 하나만 도는지, 다른 사용자 계정이 같은 PC에서 함께 쓸 때 포트가 겹치지 않는지.
- 판 올리기 중 실패했을 때 이전 판으로 실행되는지.
- 백신과 SmartScreen이 실행기를 막는지(사내 PC 기준).

## 10. 확인하지 못한 것

- 한컴 보안 승인 모듈 DLL을 배포 폴더에 넣어 나눠 줄 수 있는지(사용 조건).
- 회사 코드 서명 인증서가 있는지.
- NAS 배포 폴더의 위치와 쓰기 권한.
- 5.1 나안에서 한글 COM이 NAS 경로의 문서를 여는지, NAS 속도가 쓸 만한지.

## 11. 변경 이력

| 날짜 | 내용 |
|---|---|
| 2026-11-26 | 처음 작성(설계안) |
| 2026-11-26 | 1차 구현: `poc/build/launcher.cs`, `poc/build/build_dist.py`, `BPA_ENV_FILE`·`BPA_WORKSPACE`·`BPA_LOG_FILE`, 시험 `test_local_exe`. Python은 내려받지 않고 설치본을 복사하는 방식으로 바꿈. NAS 경로는 개발 PC와 같게 둠 |
