# Q-MES-PlanMgr-Cloud에 붙이기 설계안

작성일: 2026-11-26 / 상태: 설계안(5장의 결정 대기, 구현하지 않음)
관련: [plan_review.md](plan_review.md) 6.1절(서버의 CLI 방식), [layout_tool.md](layout_tool.md)(화면), [workspace.md](workspace.md)(작업 폴더),
[web_only.md](web_only.md)(화면만으로 작업하기), [open_issues.md](open_issues.md) 5번(서버로 옮기는 방식),
[local_exe.md](local_exe.md)(서버에 붙이지 않고 각자 실행 파일로 쓰는 안, 두 안의 비교는 그 문서 2장).
대상 저장소: `C:\mes\Q-MES-PlanMgr-Cloud`(아래에서 "Q-MES"). 근거 경로는 그 저장소 기준이다.

## 1. 목적과 범위

이 도구(사업계획서 설비 편집 화면과 반영 기능)를 사내 업무 시스템 Q-MES-PlanMgr-Cloud의 운영 서버에서 쓰게 한다.
직원은 Q-MES에 로그인한 뒤 메뉴에서 이 화면을 연다. 도구는 지금처럼 Python으로 돌고, Q-MES가 인증과 메뉴 권한을 맡는다.

- 범위: 실행 구성(사이드카, 프록시, 메뉴), 인증, 자료 위치, 한글 변환, Claude Code 설치, 단계.
- 범위 밖: 화면 기능 자체의 변경, Q-MES 자료관리(사업 방향 수집)와의 자료 연동(9장 3단계에서 따로 설계한다).
- 결정된 것: "설비 관련 부분 찾기"와 "도면에서 장소 찾기"는 서버에서도 `claude -p`와 구독 토큰으로 처리한다(2026-11-25 사용자 결정,
  [plan_review.md](plan_review.md) 6.1절).

## 2. 지금 도구의 실행 조건

| 항목 | 지금 | 서버에서 걸리는 점 |
|---|---|---|
| 실행 | `python bpa.py layout <작업 폴더> [--port 8765]`, 표준 라이브러리 `ThreadingHTTPServer` | PM2 앱으로 띄워야 한다 |
| 접속 | `127.0.0.1`에만 연다(`layout_server.serve`) | 브라우저가 직접 열 수 없다. Q-MES 백엔드를 거쳐야 한다 |
| 사용자 | 한 사람이 쓰는 전제. 인증이 없고, 서버가 "지금 고객사"(`Studio.current`) 하나를 기억한다 | 요청마다 고객사를 보내므로(`X-Company`·`co`, 2026-12-02) 고객사 선택은 섞이지 않는다. 같은 고객사를 여러 직원이 동시에 고치면 나중에 저장한 쪽이 덮어쓴다 |
| 화면 | Vue 화면(`poc/ui`, 2026-12-02 단일 HTML `layout_ui.html`에서 옮김, [vue_ui.md](vue_ui.md)). 빌드 결과를 서버가 내준다. 주소는 `/api/...`, `/img/...`, `/plans/...`, `/library/...` 같은 절대 경로(약 78곳)이고, 그림은 `<img src>`, 결과 파일은 `window.open`으로 연다 | Q-MES PC 인증은 탭마다 `X-Tab-Session` 머리글로 하므로 `<img src>`·`window.open` 요청에는 실을 수 없다 |
| 자료 | 작업 폴더 아래 고객사 폴더(`project.json`, 도면, 사업계획서, 결과물). 도입기업 자료다 | Q-MES `fileDir()` 아래에 두면 `/api/file` 정적 서빙(로그인 없음)으로 노출될 수 있다 |
| 한글 | `.hwp`→`.hwpx` 변환, 결과 PDF, 수정 전후 대비표의 쪽 그림, 설비 찾기에 보내는 PDF를 한글 2024(32비트) COM으로 만든다(`hwp_auto.py`, `hwp_com.ps1`) | 운영 서버에 한글이 설치되어 있다는 근거가 없다. COM 자동화는 로그온한 데스크톱 세션이 있어야 할 수 있다 |
| Claude | `claude -p`(CLI)를 자식 프로세스로 부른다(`plan_review.call_claude_cli`, `room_find`) | 서버에 Claude Code 설치와 구독 토큰이 필요하다(7장) |
| 패키지 | `lxml`, `Pillow`, `PyMuPDF`, `openpyxl`, `anthropic` | 서버 Python 3.10에 직접 설치해야 한다(Q-MES 배포에는 pip 단계가 없다) |

## 3. Q-MES에서 따를 관례

| 관례 | 내용 | 근거 |
|---|---|---|
| 요청 경로 | 운영 서버는 NCloud Windows 서버(`s1.ezqai.com`, 호스트 이름 `qinnotek-s1`)다. nginx(:443)는 경로를 나누지 않고 모두 vite(:6177, 운영도 vite 개발 서버)로 넘기고, vite 프록시가 `/api/*`를 백엔드(:4004)로 보낸다. 새 경로가 `/api/` 아래면 nginx·vite 설정을 바꾸지 않아도 된다 | `docs/근태관리/20260902_0002_[구조]_출결관리_시스템구조.md` 2절, `vite.config.ts` 54행, `doc/03_운영.md` "운영 배포 (PM2)" |
| Python 사이드카 | 안면인식 사이드카가 선례다. `127.0.0.1:4100`에만 열고 인증·DB·상태 없이 계산만 한다. 브라우저 → Node 백엔드 → 사이드카 순서로 HTTP 프록시한다 | `backend/face-sidecar/main.py` 1~13행, `backend/router/businessCardFaceRouter.js` 26행(`FACE_SIDECAR_URL`) |
| PM2 등록 | `MONITOR_INFO_TB`에 넣지 않고 `pm2-generate.js`의 `if (isPlanMgr)` 블록에 직접 넣는다(모니터링 오탐과 자동 재시작 방지). 인터프리터는 절대 경로(`PYTHON_EXE`), `ecosystem.config.cjs`는 직접 고치지 않는다 | `backend/scripts/pm2-generate.js` 114~134행 |
| 인증·권한 | 라우터 맨 위에 `router.use(verifyToken, requireMenu([...]))`. 메뉴 권한 키는 `top-menu-...` | `businessCardFaceRouter.js` 209행, `config/menuPermission.js` |
| 외부 호출 게이트 | `config/envGate.js`의 `EXTERNAL_API_GATES`에 이름을 넣고 `isGateOn(이름)`으로 확인한다. 값이 비면 운영 호스트(`qinnotek-s1`)에서만 켜진다 | `backend/config/envGate.js` 44~51행 |
| 파일 위치 | `fileDir()`(운영 `FILE_DIR`, 기본 `E:/PlanMgr-File`). 그 아래는 `/api/file`로 로그인 없이 정적 서빙되므로 고객 자료는 가드를 두거나 밖에 둔다 | `backend/api-server.js` 64~74행 |
| 메뉴 | `MENU_TB`가 정본이고 로그인 뒤 `src/router/menuRoutes.ts`가 `src/pages/**`의 화면을 붙인다. 운영 반영은 `backend/scripts/addSubmitMenu.js`처럼 따로 만든 스크립트로 한다 | `backend/config/menuSeed.js`, `doc/페이지정보.md` |
| 화면 위치 | 영업기획 › 사업계획서 › 자료관리(`/sales-plan/submit`)가 같은 업무다 | `menuSeed.js` 33~40행 |
| 설계서 | `docs/영업기획/YYYYMMDD_NNNN_[설계]_설명.md`(한글 이름). 현행 사실은 `doc/` 아래 문서를 함께 고친다 | `docs/README.md` |
| 운영 | 운영 표준은 PM2다. 루트 `Dockerfile`은 보조 경로로, 그대로는 기동되지 않는다. 운영 서버(s1)에 Docker나 WSL이 있다는 근거는 없다 | `doc/03_운영.md` 75~85행 |

## 4. 구성

```
브라우저(직원, Q-MES 로그인)
  │  Q-MES 화면: 영업기획 › 사업계획서 › 설비 편집(Vue 페이지, 안에 이 도구 화면을 같은 출처 iframe 으로)
  ▼
nginx(:443) → vite(:6177, /api/* 프록시)        ← 지금 설정 그대로
  ▼
Q-MES 백엔드(:4004)  /api/bpa/*
  │  verifyToken + requireMenu(["top-menu-sales-plan-bpa"]), 게이트 BPA_ENABLED
  │  요청·응답 본문을 그대로 흘려보낸다(업로드 최대 500MB). 사용자 아이디를 X-BPA-User 로 붙인다
  ▼
설비 편집 사이드카(127.0.0.1:4110, PM2 앱 PlanMgr-BpaSidecar)
  │  python poc/bpa.py layout <BPA_WORKSPACE> --port 4110
  ├─ 작업 폴더 BPA_WORKSPACE(fileDir() 밖, 예: E:/PlanMgr-BPA)
  ├─ claude.exe -p (구독 토큰 CLAUDE_CODE_OAUTH_TOKEN, 7장)
  └─ 한글 변환기(5.4절)
```

- 사이드카는 지금 코드와 같이 `127.0.0.1`에만 연다. 인증은 Q-MES 백엔드만 한다.
- 화면(빌드 결과 `poc/ui/dist`)도 사이드카가 내주고, 백엔드가 `/api/bpa/ui/`로 프록시한다. Vue 페이지는 그 주소를 iframe으로 연다.
  같은 출처라 화면 안의 요청에도 Q-MES 쿠키가 실린다(5.2절).

## 5. 결정할 것

### 5.1 화면을 붙이는 방식

| 안 | 내용 | 장점 | 단점 |
|---|---|---|---|
| 가. Vue로 옮긴다 | `layout_ui.html`을 Vue 화면으로 다시 만든다 | Q-MES 화면 양식과 같아진다. 안면인식 선례와 같다 | 약 5,300줄을 다시 만든다. 이 도구의 화면 점검(`ui_check.mjs`, 41개 항목)을 다시 써야 한다. 두 벌을 같이 고쳐야 한다 |
| **나. 지금 화면을 iframe으로(추천)** | Vue 페이지는 틀만 두고, 지금 화면을 `/api/bpa/ui/`에서 같은 출처 iframe으로 연다 | 화면 코드와 점검을 그대로 쓴다. 이 저장소에서 계속 고치면 서버에 그대로 반영된다 | Q-MES에 iframe 화면 선례가 없다(PDF 미리 보기뿐). 화면 모양이 Q-MES 양식과 다르다 |

추천은 나안이다. 화면 기능이 아직 자주 바뀌고 있어, 옮기는 일은 기능이 안정된 뒤 따로 판단한다.

2026-12-02 사용자 결정: 화면을 Vue 로 옮긴다(가안의 1단계: Vite 빌드, 영역별 .vue 로 나누고 동작은 그대로). 구성과 다음 단계는
[vue_ui.md](vue_ui.md). 서버에 붙일 때 이 화면을 iframe(나안)으로 열지 Q-MES 페이지로 넣을지는 그때 정한다.

### 5.2 그림·파일 요청의 인증

화면은 그림(`<img src>`)과 결과 파일(`window.open`)을 주소로 직접 연다. 이런 요청에는 `X-Tab-Session` 머리글을 실을 수 없어
Q-MES PC 인증(`verifyToken`)을 통과하지 못한다(`doc/06_화면.md` 43행).

| 안 | 내용 | 장점 | 단점 |
|---|---|---|---|
| **가. 경로 한정 쿠키(추천)** | Vue 페이지가 열릴 때 백엔드 `POST /api/bpa/ticket`(탭 세션으로 인증)이 짧은 쿠키(`HttpOnly`, `Path=/api/bpa`, `SameSite=Strict`, 유효 시간은 탭 세션 유휴 시간과 같게)를 준다. `/api/bpa/*`는 탭 머리글 또는 이 쿠키로 통과한다 | 화면 코드를 거의 고치지 않는다 | Q-MES의 PC 탭 단위 정책에 예외를 하나 둔다. Q-MES 담당자 승인이 필요하다 |
| 나. 모든 그림을 fetch로 | 화면의 그림·파일 열기(약 78곳)를 fetch + blob으로 바꾸고 머리글을 붙인다 | Q-MES 정책 그대로다 | 화면 수정이 크고, 로컬 PC 실행과 코드가 갈라진다 |

### 5.3 여러 사람이 함께 쓰기

| 안 | 내용 | 장점 | 단점 |
|---|---|---|---|
| 가. 한 번에 한 사람 | 사이드카가 마지막 사용자(`X-BPA-User`)와 시각을 기억하고, 다른 사람이 열면 "○○ 님이 사용 중"을 보여 준다 | 바꿀 코드가 가장 적다 | 동시에 쓸 수 없다 |
| **나. 사용자별 작업 상태(추천)** | `Studio`(지금 고객사, 도면)를 사용자마다 따로 둔다. 같은 고객사를 두 사람이 고치면 고객사 단위로 잠그고 알린다 | 설비 담당이 여럿이어도 쓸 수 있다 | `layout_server.make_handler`가 요청마다 사용자의 `Studio`를 고르도록 바꿔야 한다. 고객사 잠금을 새로 만든다 |

1단계는 가안으로 열고, 함께 쓰는 사람이 생기면 나안으로 넘어가도 된다. 설비 찾기·장소 찾기는 어느 안이든 서버 전체에서 한 번에
하나만 실행한다(구독 한도를 함께 쓴다, 지금 `_review_lock`은 `Studio`마다 있으므로 나안에서는 서버 전체 잠금으로 바꾼다).

### 5.4 한글 변환

| 안 | 내용 | 장점 | 단점 |
|---|---|---|---|
| **가. 서버에 한글 2024 설치(추천, 확인 필요)** | s1에 한글 2024(32비트)와 보안 승인 모듈을 설치하고 지금 `hwp_auto`를 그대로 쓴다 | 결과 PDF의 쪽 나눔이 실제 제출본과 같다(저장소 CLAUDE.md의 "한글로 PDF를 만들어 확인" 규칙). 코드 변경이 없다 | 서버용 한글 라이선스가 필요하다. PM2가 로그온 세션 없이 돌면 COM 자동화가 되지 않을 수 있다(서버에서 시험해야 한다) |
| 나. LibreOffice + H2Orestart | Q-MES가 자료관리용으로 이미 정한 변환기(`docs/영업기획/20261120_0001` D2-30)로 PDF만 만든다 | 서버 준비를 Q-MES와 함께 쓴다 | `.hwp`→`.hwpx` 저장은 할 수 없어 `.hwpx`만 받아야 한다. 쪽 나눔·글꼴이 한글과 달라 대비표의 쪽 번호와 쪽 그림이 실제와 어긋날 수 있다 |
| 다. 한글이 있는 별도 PC를 변환기로 | 사내 Windows PC 한 대에 한글을 두고 변환만 맡긴다 | 서버에 한글을 두지 않는다 | 자료가 서버와 PC 사이를 오가고, 관리할 기계가 하나 늘어난다 |

코드는 변환 함수를 바꿔 끼울 수 있게 되어 있다(`sync_run`의 `pdf_convert`, `plan_review.plan_pdf`의 `convert`, `workspace.convert_plan`의 `convert`).
나안·다안을 고르면 설정(`BPA_CONVERTER=hancom|libreoffice|remote`)으로 고르게 한다.

### 5.5 자료 위치

작업 폴더는 `fileDir()` 밖(예: `E:/PlanMgr-BPA`)에 두고 사이드카 환경변수 `BPA_WORKSPACE`로 준다. 사이드카만 읽고 쓰며, 브라우저에는
`/api/bpa/*`(인증)으로만 나간다. 백업은 Q-MES 파일 백업 범위에 이 폴더를 더한다. 지금 이 PC의 고객사 폴더는 그대로 복사해 옮길 수 있다.

## 6. 세부 구성

### 6.1 사이드카(이 저장소)

| 항목 | 내용 |
|---|---|
| PM2 앱 | `pm2-generate.js`의 `if (isPlanMgr)` 블록에 `PlanMgr-BpaSidecar`를 더한다. `script`는 `poc/bpa.py`, `args`는 `layout <BPA_WORKSPACE> --port 4110`, `interpreter`는 `PYTHON_EXE`, `cwd`는 이 저장소의 `poc`, 로그는 `D:/log/pm2/PlanMgr-BpaSidecar-*.log` |
| 배치 위치 | 이 저장소를 서버의 별도 폴더(예: `F:/q-mes-cloud/bpa`)에 둔다. Q-MES 저장소 안에 넣지 않는다(두 저장소의 커밋을 섞지 않는다). `samples/`, `out/`은 서버에 두지 않는다 |
| 헬스 | `GET /health`(준비 여부, Claude Code 경로와 토큰 설정 여부, 한글 변환기 확인)를 더한다. 실패해도 프로세스는 끝내지 않는다(안면인식 선례, PM2 무한 재시작 방지) |
| 사용자 | 백엔드가 붙인 `X-BPA-User`를 기록과 5.3절에 쓴다. 사이드카는 이 값을 믿으므로 `127.0.0.1` 바인딩을 바꾸지 않는다 |
| 주소 앞부분 | 화면의 절대 경로(`/api/...` 등)를 화면이 열린 주소 기준으로 바꾼다(앞부분 상수 하나). 로컬 PC에서 그대로 열어도 같게 동작해야 한다 |
| 패키지 | `poc/requirements.txt`를 새로 두고 서버에서 수동 설치한다(Q-MES 배포에는 pip 단계가 없다) |
| 갱신 | Q-MES의 [업데이트] 버튼은 사이드카를 다시 시작하지 않는다. 코드를 바꾸면 `pm2 restart PlanMgr-BpaSidecar`를 한다 |

### 6.2 백엔드 프록시(Q-MES 저장소)

| 항목 | 내용 |
|---|---|
| 파일 | `backend/router/bpaRouter.js`, `api-server.js`에서 `/api/bpa`로 마운트한다. 업로드 본문을 흘려보내야 하므로 `express.json`보다 앞에 둔다 |
| 인증 | `verifyToken`(탭 머리글) 또는 5.2절 쿠키, 그리고 `requireMenu(["top-menu-sales-plan-bpa"])` |
| 게이트 | `envGate.js`에 `BPA_ENABLED`(사이드카 호출)를 더한다. 꺼져 있으면 503과 안내 문구 |
| 전달 | 방법·경로·본문을 그대로 `BPA_SIDECAR_URL`(기본 `http://127.0.0.1:4110`)로 보낸다. 브라우저 쿠키와 인증 머리글은 빼고 `X-BPA-User: <req.user.id>`를 붙인다. 응답(그림, 내려받기 파일)도 그대로 돌려준다 |
| 시간 한도 | 일반 요청 2분. 설비 찾기·반영처럼 오래 걸리는 일은 지금도 사이드카가 작업을 따로 돌리고 화면이 진행 상태를 주기적으로 묻는다(`/api/review` 상태 등). 그래서 프록시는 긴 연결을 붙잡지 않는다 |
| 오류 문구 | 새 4xx·5xx 문구는 `node backend/errorMessages/generate.js`로 등록한다(`doc/05_백엔드.md` 129행) |

### 6.3 화면과 메뉴(Q-MES 저장소)

- `src/pages/SalesPlan/BpaStudio.vue`: 화면 높이 전체의 iframe(`/api/bpa/ui/`). 열릴 때 5.2절 쿠키를 받는다. 사이드카가 꺼져 있으면 안내를 보인다.
- 메뉴: 영업기획 › 사업계획서 아래 "설비 편집"(권한 키 `top-menu-sales-plan-bpa`). `menuSeed.js`에 한 줄, 운영 반영은 `addBpaMenu.js`(`addSubmitMenu.js` 방식).
- 문서: `doc/페이지정보.md`, `doc/05_백엔드.md`(마운트 표), `doc/08_외부연동.md`(게이트), `doc/03_운영.md`(PM2 앱)를 같은 커밋에서 고친다.
- 설계서: 구현할 때 이 문서를 바탕으로 `docs/영업기획/<날짜>_0001_[설계]_사업계획서_설비편집_연동.md`를 Q-MES에 둔다.

## 7. 서버의 Claude Code

### 7.1 설치 방식

| 안 | 내용 | 판단 |
|---|---|---|
| **가. 서버에 바로 설치(추천)** | PM2 실행 계정으로 Windows 설치 프로그램을 버전을 정해 실행한다: `& ([scriptblock]::Create((irm https://claude.ai/install.ps1))) <버전>`. 관리자 권한은 필요 없다. 설치 위치는 그 계정의 `%USERPROFILE%\.local\bin\claude.exe`이며 이 경로를 사이드카 `.env`의 `CLAUDE_CLI`에 절대 경로로 적는다 | 운영 표준(PM2, 사이드카)과 같다. 서버에 새 기반이 필요 없다 |
| 나. 컨테이너 | 공식 방법은 Linux 개발 컨테이너(Dev Container Feature `ghcr.io/anthropics/devcontainer-features/claude-code`, 참조 구성 `anthropics/claude-code`의 `.devcontainer/`)다. 버전 고정은 Dockerfile에서 `npm install -g @anthropic-ai/claude-code@<버전>`(Node 22 이상) | s1에는 Docker·WSL이 있다는 근거가 없고 운영 표준이 PM2라, 서버 담당자에게 새 기반(Docker 또는 WSL2) 설치를 요청하는 일이 된다. 한글 변환(COM)은 Linux 컨테이너에 넣을 수 없어 도구 전체가 아니라 Claude 호출만 컨테이너로 떼어 내야 하고, 이를 위해 사이드카와 컨테이너 사이에 PDF를 넘기는 통로를 새로 만들어야 한다 |

컨테이너가 주는 것(버전 고정, 설정 격리, 자동 업데이트 없음)은 가안에서도 아래 설정으로 얻는다.

| 설정 | 값 | 이유 |
|---|---|---|
| 버전 | 설치 명령에 버전을 준다 | 시험한 판으로 고정한다 |
| `DISABLE_UPDATES` | `1` | 자동·수동 업데이트를 모두 막고, 판을 올릴 때는 시험한 뒤 설치 명령으로 올린다 |
| `CLAUDE_CONFIG_DIR` | 전용 폴더(예: `E:/PlanMgr-BPA/.claude`) | 실행 계정의 다른 설정(hook, MCP, CLAUDE.md)을 읽지 않게 한다. `--bare`는 구독 토큰을 읽지 않아 쓸 수 없으므로 이 방법으로 격리한다 |
| `CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token`으로 만든 토큰 | 서버 `.env`에만 둔다. 유효기간 1년이라 만료 전에 다시 만든다 |
| `ANTHROPIC_API_KEY` | 사이드카 환경에 두지 않는다 | 있으면 구독 토큰보다 먼저 쓰여 API로 과금된다(`cli_env`가 빼지만 Q-MES `.env`와 섞지 않는다) |
| `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING` | `1`(선택) | 서버에서 나가는 연결을 줄인다 |

위 환경변수는 `cli_env()`가 그대로 넘긴다(`CLAUDE_CODE_OAUTH_TOKEN`은 `CLI_KEEP_ENV`로 넘기고, 나머지는 빼는 이름에 해당하지 않는다).

### 7.2 네트워크

서버에서 `api.anthropic.com`, `claude.ai`, `platform.claude.com`(토큰 확인), 설치·판 올리기 때 `downloads.claude.ai`로 나갈 수 있어야 한다.
프록시가 있으면 `HTTPS_PROXY`·`NO_PROXY`를 사이드카 환경에 둔다(SOCKS는 지원하지 않는다). 사내 인증서는 `NODE_EXTRA_CA_CERTS`.
출처: Claude Code 문서 setup, devcontainer, env-vars, network-config, authentication(2026-11-26 확인).

### 7.3 정책

공식 문서(Legal and compliance)는 여러 사용자의 요청을 한 사람의 Free·Pro·Max·Ultra 구독으로 처리하는 것을 허용하지 않는다고 적고 있다.
이 점을 알고 정한 방식이며([plan_review.md](plan_review.md) 6.1절), 계약 확인 결과가 다르면 사이드카 `.env`의 `REVIEW_BACKEND=api`로 바꾼다.
그 경우 Q-MES의 `ANTHROPIC_ENABLED` 게이트를 함께 따르게 한다.

## 8. 바꿀 것 목록

| 저장소 | 내용 | 단계 |
|---|---|---|
| 이 저장소 | `/health`, `X-BPA-User` 기록, 화면 주소 앞부분 상수, `poc/requirements.txt`, 한 번에 한 사람(5.3 가) | 1 |
| 이 저장소 | 사용자별 `Studio`와 고객사 잠금, 서버 전체 Claude 실행 잠금(5.3 나) | 2 |
| 이 저장소 | 한글 변환기 설정 `BPA_CONVERTER`(5.4절에서 나·다안을 고른 경우) | 1 또는 2 |
| Q-MES | `bpaRouter.js`, `api-server.js` 마운트, `envGate.js`의 `BPA_ENABLED`, `pm2-generate.js` 사이드카 항목, `.env.example` 키 | 1 |
| Q-MES | `BpaStudio.vue`, `menuSeed.js`, `addBpaMenu.js`, 5.2절 쿠키, `doc/` 4개 문서, `docs/영업기획/` 설계서 | 1 |
| 서버 | Python 패키지, Claude Code(7.1절), 토큰, 작업 폴더, 한글 2024 또는 대체 변환기, PM2 재생성 후 `pm2 start`·`pm2 save`(`--restart`는 전체 재시작이므로 쓰지 않는다) | 1 |

DB 표는 1단계에 만들지 않는다(자료는 작업 폴더의 파일로 둔다). 메뉴 행 추가(`MENU_TB`)만 운영 DB를 바꾼다.

## 9. 단계

1. **서버에서 열기**: 사이드카, 프록시, 메뉴, 한 번에 한 사람. 한 고객사 사본으로 등록부터 반영, PDF, 설비 찾기까지 서버에서 확인한다.
2. **함께 쓰기**: 사용자별 작업 상태, 고객사 잠금.
3. **Q-MES 자료와 연결**: 고객사 목록을 Q-MES 기업정보와 맞추고, 자료관리의 제출 파일(견적서, 도면)과 사업 방향 확정본을 가져온다.
   사업 방향 수집 설계서가 "생성 모듈이 확정본을 읽는 API"를 1차에서 뺐으므로(`docs/영업기획/20261124_0001` 1절), 그 API를 정할 때 함께 설계한다.

## 10. 확인하지 못한 것

- s1에 한글 2024를 설치할 수 있는지(라이선스), PM2가 어느 계정·세션으로 도는지, 그 세션에서 한글 COM이 되는지.
- s1에서 Anthropic 주소(7.2절)로 나갈 수 있는지, 사내 프록시가 있는지.
- 서버 Python 3.10에서의 실제 실행. 이 PC는 Python 3.14이며 `poc/*.py`는 3.10 문법 검사만 통과했다(라이브러리 판 차이는 확인하지 않았다).
- 같은 출처 iframe 안에서 화면이 Q-MES 쿠키와 함께 정상 동작하는지(5.1 나안, 5.2 가안). Q-MES에 선례가 없다.
- 5.2 가안(경로 한정 쿠키)을 Q-MES 담당자가 받아들일지.
- 큰 파일 업로드가 nginx·vite 프록시를 지나는지. Q-MES는 61MB까지 통과를 실측했다(`docs/영업기획/20261120_0001` D2-27). 이 도구의 한도는 500MB다.
- 서버의 실제 상태(PM2 실행 계정, 디스크, 설치된 프로그램). 이 PC(개발 PC)에서는 s1에 접속하지 않았다. 부록 A의 명령을 서버에서 실행해 채운다.

## 부록 A. 서버 확인 명령(읽기 전용)

s1에서 PowerShell로 실행한다. 아무것도 바꾸지 않는다. 결과는 10장 항목을 채우는 데 쓴다.

```powershell
# 1. OS (Claude Code: Windows Server 2019 이상)
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version
# 2. PM2 데몬의 실행 계정과 세션(0 이면 서비스 세션: 데스크톱이 없어 한글 COM 이 되지 않을 수 있다)
Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -match 'pm2' -and $_.CommandLine -match 'Daemon' } |
  ForEach-Object { $o = Invoke-CimMethod -InputObject $_ -MethodName GetOwner; "$($o.Domain)\$($o.User) session=$($_.SessionId) pid=$($_.ProcessId)" }
# 3. PM2 가 부팅 때 어떻게 뜨는지(서비스, 예약 작업)
Get-Service | Where-Object { $_.Name -match 'pm2' -or $_.DisplayName -match 'pm2' }
Get-ScheduledTask | Where-Object { $_.TaskName -match 'pm2' } | Select-Object TaskName, State
pm2 ls
# 4. Python 과 패키지
& "C:/Program Files/Python310/python.exe" --version
& "C:/Program Files/Python310/python.exe" -m pip list 2>$null | Select-String -Pattern 'lxml|Pillow|PyMuPDF|openpyxl|anthropic'
# 5. 한글(COM 등록 여부, 설치 목록)
Test-Path "Registry::HKEY_CLASSES_ROOT\HWPFrame.HwpObject"
Get-ItemProperty HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*, HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\* |
  Where-Object { $_.DisplayName -match 'Hancom|HWP|Hangul|LibreOffice|Java|Temurin' } | Select-Object DisplayName, DisplayVersion
# 6. Docker, WSL
Get-Command docker -ErrorAction SilentlyContinue; wsl --status 2>$null
# 7. Anthropic 주소로 나갈 수 있는지, 시스템 프록시
'api.anthropic.com','claude.ai','platform.claude.com','downloads.claude.ai' |
  ForEach-Object { $r = Test-NetConnection $_ -Port 443 -WarningAction SilentlyContinue; "$_ $($r.TcpTestSucceeded)" }
netsh winhttp show proxy
# 8. 사이드카 포트(4110)가 비어 있는지, 디스크 여유
Get-NetTCPConnection -LocalPort 4110 -ErrorAction SilentlyContinue
Get-PSDrive C,D,E,F -ErrorAction SilentlyContinue | Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}
```
- 구독 계약(Team·Enterprise 여부)과 상업 약관의 허용 범위.
