# 화면을 Vue 로 옮기기

작성일: 2026-12-02 / 상태: 1단계 구현(영역별 .vue 파일로 나누어 옮김, 동작 그대로). 2단계(Vue 방식 전환)는 화면별로 이후에 한다
관련: [qmes_integration.md](qmes_integration.md) 5.1절(화면을 붙이는 방식), [layout_tool.md](layout_tool.md)(화면 동작),
[ui_guide.md](ui_guide.md)(화면 규격), [local_exe.md](local_exe.md)(실행 파일 배포), [diagram_editor_design.md](diagram_editor_design.md)(그림 편집 시안)

## 1. 목적과 결정

설비 편집 화면(`poc/layout_ui.html`, 약 10,600줄 한 파일)과 그림 편집 시안(`docs/prototypes/diagram_editor/*.html`)을 Vue 단일 파일
컴포넌트(.vue)로 옮긴다. Q-MES(Vue 3 + Vite) 화면 양식으로 옮겨 갈 바탕을 만든다.

2026-12-02 사용자 결정:

| 항목 | 결정 |
|---|---|
| 실행 방식 | Vite 로 빌드한다. 패키지는 `vue`, `vite`, `@vitejs/plugin-vue`(판 고정, `poc/ui/package-lock.json`) |
| 옮기는 깊이 | 영역별로 나누어 옮긴다. 요소 id 와 동작은 그대로 둔다(1단계). Vue 반응형 방식으로 바꾸는 것은 이후 화면별로 한다(2단계) |
| 범위 | 설비 편집 화면과 그림 편집 시안 |
| 시점 | 다른 세션이 고치던 `layout_ui.html`의 변경이 커밋된 뒤 그 판을 옮긴다 |

[qmes_integration.md](qmes_integration.md) 5.1절의 가안(Vue 로 옮긴다)에 해당한다. 서버에 붙이는 방식(사이드카, iframe 여부)은 그 문서에서 따로 정한다.

## 2. 구성

```
poc/ui/                          설비 편집 화면(Vite 프로젝트)
  package.json, package-lock.json  패키지 판(npm ci 로 설치한다)
  vite.config.js                   빌드 설정(설비 편집 화면)
  vite.prototypes.config.js        빌드 설정(그림 편집 시안, 6장)
  legacy-scripts.js                기존 스크립트 묶음 플러그인(3장, 두 설정이 함께 쓴다)
  index.html                       진입 HTML(빈 틀. 제목과 main.js 만)
  src/main.js                      Vue 앱을 body 에 붙이고, 그 뒤 기존 스크립트 묶음을 읽는다
  src/busy_buttons.js              주 실행 단추의 처리 중 표시(단추의 click 처리기를 감싸므로 묶음보다 먼저 읽는다, ui_guide.md 3장 '처리 중')
  src/App.vue                      화면 틀: 머리줄, 안내 띠, main(왼쪽·가운데·오른쪽), 검증 결과 팝업, 창 모음
  src/styles/base.css              공용 양식(색·간격 변수, 단추, 머리줄, 화면 틀)
  src/components/AppHeader.vue     머리줄
  src/components/WorkspacePanel.vue  왼쪽 칸(고객사, 사업계획서, 도면, HW 구성도) + 그 양식
  src/components/StageBox.vue      가운데 작업판(도구 줄, 그림) + 그 양식
  src/components/SidePanel.vue     오른쪽 칸(설비 표, 선택 항목, 검증 결과) + 그 양식
  src/components/CheckPopup.vue    검증 결과 팝업
  src/components/dialogs/AppDialogs.vue  창 모음 + 창들의 양식
  src/components/dialogs/*Dialog.vue     창 하나씩(파일 이름은 창 id 에서: colorDlg → ColorDialog.vue)
  src/legacy/NN_*.js               기존 스크립트를 기능별로 나눈 파일(3장). 번호가 이어 붙이는 순서다
  node_modules/, dist/             설치한 패키지, 빌드 결과(저장소에 넣지 않는다)
poc/ui_build.py                  빌드 결과 찾기와 다시 빌드하기(4장)
```

- 양식(CSS)은 원래 순서를 그대로 지키려고 이어진 구간 단위로 나눴다: 공용 → 왼쪽 → 가운데 → 오른쪽 → 창. 같은 우선순위의 규칙은
  뒤에 온 것이 이기므로, 구간을 다른 컴포넌트로 옮기거나 컴포넌트 import 순서(`App.vue`)를 바꾸면 화면이 달라질 수 있다.
  창마다 양식을 나누지 않은 것도 이 때문이다(창 양식의 구간이 서로 섞여 있다).
- `scoped` 양식은 쓰지 않는다. 기존 스크립트가 만드는 요소에도 같은 규칙이 걸려야 하기 때문이다.
- 템플릿 공백은 HTML 과 같게 둔다(`whitespace: "preserve"`). Vue 기본값(condense)은 줄바꿈이 든 요소 사이 공백을 지워 글자 간격이 달라질 수 있다.
- Vue 앱은 감싸는 요소 없이 `body`에 붙인다. 양식이 `body > header`, `body > main`, `body.empty` 같은 규칙을 쓴다.

## 3. 기존 스크립트 묶음(src/legacy)

원래 `<script>` 하나(약 8,750줄, 최상위 함수 467개, 변수 245개)를 내용 그대로 기능별 파일 32개로 나눴다. 빌드할 때
`legacy-scripts.js`가 이 파일들을 이름 순서로 이어 붙여 모듈 하나(`virtual:bpa-legacy`)로 만들므로, 파일끼리 import 없이 서로의
함수·변수를 쓴다(원래와 같은 한 스코프).

- ES 모듈로 서로 import 하게 나누지 않은 까닭: 최상위 변수 53개가 선언한 파일과 다른 파일의 169곳에서 다시 대입된다(예: `hwSel` 32곳,
  `selected` 11곳). import 한 변수는 대입할 수 없으므로 그 169곳을 고쳐야 하고, 이는 "동작 그대로"(1단계)와 맞지 않는다.
- 실행 시점: `main.js`가 Vue 앱을 붙이고 양식 파일을 읽은 뒤 묶음을 읽는다. 원래 body 끝의 `<script>`와 같이, 화면 요소가 모두 있을 때 실행된다.
- 전역 이름: 원래 최상위 함수·변수는 전역이어서 점검 스크립트(`ui_check.mjs`)와 개발자 도구가 `S`, `HW`, `api()` 같은 이름을 바로 썼다.
  모듈에서는 전역이 아니므로 묶음 끝에서 최상위 이름마다 `window`에 읽기(const 가 아니면 쓰기도) 통로를 단다(`globalBridge`).
  새 최상위 함수·변수도 빌드할 때 자동으로 연결된다.
- 정적 템플릿: 1단계의 .vue 는 표시 내용만 가진다. 요소를 찾고 이벤트를 다는 일은 기존 스크립트가 id 로 한다. 반응형 상태가 없으므로
  Vue 는 처음 한 번만 그리고 다시 그리지 않는다. **기존 스크립트가 다루는 요소에 반응형 바인딩(`{{ }}`, `v-if`, `:class` 등)을 넣지 않는다.**
  Vue 가 다시 그리면 스크립트가 바꾼 내용과 단 이벤트가 사라진다. 바꾸려면 2단계로 그 영역의 스크립트를 함께 옮긴다.
- 개발 서버(`npm run dev`)에서는 .vue 나 묶음 파일을 고치면 부분 교체(HMR) 대신 화면 전체를 다시 읽는다.

| 파일 | 내용 |
|---|---|
| 01_state.js | 상수, 서버 상태와 화면 상태 변수, 작업 영역 계산 |
| 02_api.js | 서버 호출, 파일 올리기, 그림 받기, 상태 받기 |
| 03_equipment_table.js | 설비 표(번호 고치기, 순서 바꾸기, 수량 칸), 공용 끌어서 순서 바꾸기(`dragReorder`, `moveInList`) |
| 04_drawing.js | 도면 위 설비·지시선·요소 그리기, 누르기로 배치 |
| 05_move_leaders.js | 설비 옮기기, 꺾이는 점, 지시선 토막, 맞춤·간격 |
| 06_check_targets.js | 확인 필요 항목에서 고칠 곳으로 가기 |
| 07_history_save.js | 실행 취소·다시 실행, 저장, 프로그램 끝내기 |
| 08_zoom_stage.js | 확대·축소, 표시 방식, 꾸밈 요소, 목록에서 끌어 놓기 |
| 09_frames.js | 도면 여러 장을 한 화면에 |
| 10_select_drag.js | 고르기, 범위 고르기, 끌기, 맞춰 붙이기 |
| 11_colors.js | 설비 색상 |
| 12_export_ppt.js | 그림 만들기, 묶음 단추, PPT 내보내기·올리기, 그림 버전 |
| 13_drawing_upload.js | 도면 올리기 |
| 14_equipment_dialog.js | 설비 정보 창, 자주 쓰는 설비, 라이브러리 사진 |
| 15_locations.js | 설치 위치 창, 도면 읽기, 공정 창 |
| 16_auto_place_full.js | 자동 배치, 자세히 창과 그 도면 |
| 17_sync_job.js | 사업계획서 반영 진행, 결과물 저장 |
| 18_sync_dialog.js | 반영 전 점검, 반영 창, 항목 미리 보기(가운데 칸), 재원 |
| 19_import_review.js | 사업계획서 값 가져오기, 설비 부분 찾기, 도구 대조 |
| 20_manage_claude.js | 관리 창, Claude 로그인 |
| 21_collection_dialog.js | 데이터 수집 구성 창(입력) |
| 22_collection_preview.js | 데이터 수집 구성 창(미리 보기, 구성 고치기) |
| 23_legend_dialog.js | 범례 창 |
| 24_left_panel.js | 파일 끌어 놓기, 창 옮기기, 왼쪽 칸 |
| 25_boards.js | 가운데 작업판 전환, 보기 필터, 수집 그룹 번호 |
| 26_hw_zones.js | HW 구성도 구성 탭(구역 편집), 상자 옮기기 |
| 27_upper_system_std.js | 상위 시스템 창, 표준연계 |
| 28_hw_view_edit.js | HW 구성도 확대·이동, 실행 취소, 방향키, 끌어 놓기 |
| 29_collect_circles.js | 집계 원, 메모 형태 |
| 30_hw_toolbar.js | 구성 단추, 도구줄 묶음, 작은 고르기 창 |
| 31_company_plans_drawings.js | 고객사 등록, 사업계획서 버전, 도면 |
| 32_summary_start.js | 한눈 요약, 처음 실행 |

## 4. 빌드와 실행

| 경우 | 하는 일 |
|---|---|
| 처음 한 번(개발 PC) | Node.js 22 이상을 두고 `poc/ui`에서 `npm ci` |
| 화면 쓰기 | 지금처럼 `python bpa.py layout <작업 폴더>`. 화면(`/`)을 열 때 `ui_build.ensure_built()`가 원본의 지문(파일 이름·크기·수정 시각)을 빌드 때 적어 둔 지문(`dist/build-stamp.txt`)과 비교해 다르면 다시 빌드한다(약 5초). 고친 뒤 서버를 다시 띄우지 않고 새로 고침만 하면 된다 |
| 빌드 오류 | 화면 대신 빌드 도구의 오류 문구를 보인다(500). 앞의 빌드 결과는 그대로 둔다 |
| 개발 서버 | `poc/ui`에서 `npm run dev`. 화면 서버(8765)를 먼저 띄워 두면 `/api` 등은 그쪽으로 넘긴다. 화면 서버는 다른 주소에서 온 요청을 거절하므로 환경변수 `BPA_ALLOWED_HOSTS=localhost:5173`을 주고 띄운다([layout_tool.md](layout_tool.md) 6장 "요청 주소·출처 확인"). 프록시에서 Origin 을 바꿔 넘기지 않는다(그 검사를 우회하게 된다) |
| 실행 파일 배포 | `build/build_dist.py`가 꺼낸 코드에서 빌드해 `app/poc/ui/dist`만 넣는다(원본·node_modules 는 넣지 않는다). 배포본에는 원본이 없으므로 다시 빌드하지 않는다 |

- 서버 주소: `/`는 `dist/index.html`, `/ui/<파일>`은 빌드한 스크립트·양식이다(`layout_server.py`). `/ui/` 밖을 가리키는 주소는 404.
- 여러 프로세스(시험, 다른 세션의 서버)가 같은 폴더를 쓰므로 빌드는 잠금 파일(`poc/ui/.build.lock`)로 하나씩 한다. 임시 폴더
  (`dist.tmp-<프로세스>`)에 만든 뒤 바꿔 넣어, 빌드하는 동안 다른 서버가 반쯤 지워진 결과를 내주지 않게 한다. 5분이 넘은 잠금은 끝나지 못한 빌드가 남긴 것으로 보고 지운다.
- 빌드 결과는 줄이지 않는다(`minify: false`). 로컬 도구라 크기보다 오류 위치를 읽기 쉬운 편이 낫다.
- 기존 스크립트 묶음은 빌드해도 원본과 같아야 한다. 그래서 문법을 바꾸지 않고(`target: "esnext"`, 최신 Chrome·Edge 에서 쓴다)
  쓰지 않는 것으로 보이는 코드도 지우지 않는다(묶음만 `no-treeshake`). Rollup 의 기본 트리 셰이킹은 읽지 않는 객체 속성과
  변수를 지웠다(시험에서 3곳). `test_ui_build`의 `TestRealBuild`가 실제로 빌드해 묶음과 원본이 줄 단위로 같은지 확인한다.
- 서버와 화면의 자료 판(`API_VERSION`)은 `src/legacy/01_state.js`에 있다.

## 5. 고칠 때(작업 지침)

| 고칠 것 | 위치 |
|---|---|
| 화면에 처음부터 있는 요소(단추, 칸, 창의 틀) | 해당 영역의 .vue 템플릿. id 를 바꾸면 스크립트와 `ui_check.mjs`도 함께 고친다 |
| 공용 규격(색·간격·단추 높이) | `src/styles/base.css`의 `:root`([ui_guide.md](ui_guide.md)) |
| 영역·창의 양식 | 그 영역 .vue 의 `<style>`. 구간 안에서의 순서를 지킨다(2장) |
| 동작 | `src/legacy/NN_*.js`. 새 기능은 가까운 파일에 넣는다. 새 파일을 만들면 번호로 순서를 정한다(최상위에서 바로 실행하는 문장은 순서가 중요하다) |

2단계(Vue 방식 전환)는 화면 하나(예: 창 하나)씩 한다: 그 창의 스크립트를 묶음에서 빼내 .vue 의 `<script setup>`으로 옮기고
상태를 반응형으로 바꾼다. 묶음에 남은 함수·변수가 필요하면 그때 묶음에서 내보내는 방법을 정한다(이 문서에 적는다).

## 6. 그림 편집 시안(docs/prototypes/diagram_editor)

| 파일 | 내용 |
|---|---|
| `index.html`, `main.js` | 진입 파일. 주소의 `?p=`로 시안을 고른다(없으면 시안 목록) |
| `pages/IndexPage.vue` | 시안 목록(원래 `index.html`) |
| `pages/SmokePage.vue` | 그리기 확인(원래 `_smoke.html`) |
| `pages/ASlotsPage.vue` 등 5개 | 가안~마안(원래 `a_slots.html` 등). 시안의 양식을 가지고 화면 틀(`ProtoFrame.vue`)을 쓴다 |
| `ProtoFrame.vue`, `frame.js` | 화면 틀(원래 `shared.js`의 `P.page`가 `body.innerHTML`에 넣던 문자열). `P.page(cfg)`가 `mountFrame(cfg)`로 붙인다 |
| `pages/*.js` | 원래 HTML 의 인라인 스크립트. `shared.js`(와 `a_core.js`) 뒤에 이어 붙여 시안마다 한 모듈로 묶는다(`vite.prototypes.config.js`의 `SCRIPTS`) |

- 보기: `poc/ui`에서 `npm run proto` 후 나오는 주소. 시안 화면의 주소는 `?p=a_slots`처럼 원래 파일 이름에서 `.html`을 뺀 것이다.
- 점검: 이 폴더에서 `node check.mjs "<브라우저 실행 파일>"`. 먼저 빌드하고(`poc/ui/dist-proto`) 이 PC 안의 주소로 연다.
  모듈 스크립트는 파일 주소(`file://`)로 열리지 않으므로 예전처럼 HTML 파일을 바로 열 수는 없다.
- 바꾼 동작: 시안 화면의 "← 시안 목록"과 시안 목록의 "열기" 링크가 `?p=` 주소를 쓴다. 그 밖의 화면과 동작은 같다(7장).

## 7. 옮긴 방법과 확인

변환은 스크립트로 했다(내용을 손으로 옮기지 않았다). 나눈 조각을 이어 붙이면 원래와 같은지 변환할 때 확인했다.

| 확인 | 결과 |
|---|---|
| 스크립트 | 32개 조각을 이어 붙이면 원래 `<script>`와 글자까지 같다. 경계는 모두 최상위 문장 사이다. 빌드한 묶음도 빈 줄을 빼면 원본과 줄 단위로 같다(8,722줄) |
| 양식 | 빌드한 CSS 에서 공백·주석을 빼면 원래 `<style>`과 같다(87,014자, 순서 포함) |
| 화면 요소 | 기존 스크립트를 실행하지 않은 상태에서 body 아래 요소 924개의 태그·속성·글자·입력 상태(값, 체크, 선택, 숨김 등)가 원래와 같다. 다른 점은 `style` 속성 끝의 세미콜론 하나(`#upPic`)다 |
| 브라우저 점검 | `test_ui`(Chrome·Edge, 점검 항목 전체)를 옮기기 전(원래 HTML, 커밋 `7ab9cb6`)과 옮긴 뒤에 돌려 둘 다 모두 통과했다(2026-12-02). 다른 세션의 브라우저 점검과 겹쳐 돌린 회차에서는 회차마다 다른 시간 초과 실패(1~2개)가 났고, 단독으로 다시 돌리면 통과했다 |
| 단위 시험·배포본 | README 의 시험 703개 통과(건너뜀 2: `samples/티니호박` 자료 없음). `build_dist.py --worktree`로 만든 배포본에서 화면과 스크립트·양식이 내려온다(2026-12-02) |
| 시안 화면 요소 | 7개 화면 모두 스크립트 실행 뒤의 body 아래 요소가 원래와 같다. 다른 점은 시안 목록의 안내 문장에서 `poc/layout_ui.html`을 `poc/ui 화면`으로 고친 곳이다 |
| 시안 점검 | `check.mjs`: 다섯 시안 모두 해 볼 일 10가지를 Chrome·Edge 에서 끝냈고 조작 횟수가 원래와 같다(가 16, 나 24, 다 19, 라 29, 마 16) |

## 8. 확인하지 못한 것

- Q-MES 저장소에 그대로 넣어 빌드해 보지 않았다(Q-MES 는 Vite 4, 이 화면은 Vite 7 로 빌드한다. .vue 파일은 판과 상관없이 같다).
- 2단계(Vue 방식 전환)의 묶음 내보내기 방법은 정하지 않았다(5장).
