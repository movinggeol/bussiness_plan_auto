<!-- 창(dialog) 모음. 창들의 양식도 여기 둔다(원래 순서를 지키려고 창마다 나누지 않았다). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<script setup>
import ColorDialog from "./ColorDialog.vue";
import LegendDialog from "./LegendDialog.vue";
import FitDialog from "./FitDialog.vue";
import CoDialog from "./CoDialog.vue";
import CopyDialog from "./CopyDialog.vue";
import PlanDialog from "./PlanDialog.vue";
import GrpDialog from "./GrpDialog.vue";
import MemDialog from "./MemDialog.vue";
import DrDialog from "./DrDialog.vue";
import SyncDialog from "./SyncDialog.vue";
import ImpDialog from "./ImpDialog.vue";
import ReviewDialog from "./ReviewDialog.vue";
import ManageDialog from "./ManageDialog.vue";
import ClaudeDialog from "./ClaudeDialog.vue";
import UpDialog from "./UpDialog.vue";
import PptDialog from "./PptDialog.vue";
import VerDialog from "./VerDialog.vue";
import LocDialog from "./LocDialog.vue";
import EqFullDialog from "./EqFullDialog.vue";
import NoteMgrDialog from "./NoteMgrDialog.vue";
import ProcDialog from "./ProcDialog.vue";
import QuoteDialog from "./QuoteDialog.vue";
import ColDialog from "./ColDialog.vue";
import PicDialog from "./PicDialog.vue";
import StdDialog from "./StdDialog.vue";
import CgDialog from "./CgDialog.vue";
import EqDialog from "./EqDialog.vue";
import AskDialog from "./AskDialog.vue";
</script>

<template>
<ColorDialog />
<LegendDialog />
<FitDialog />
<CoDialog />
<CopyDialog />
<PlanDialog />
<GrpDialog />
<MemDialog />
<DrDialog />
<SyncDialog />
<ImpDialog />
<ReviewDialog />
<ManageDialog />
<ClaudeDialog />
<UpDialog />
<PptDialog />
<VerDialog />
<LocDialog />
<EqFullDialog />
<NoteMgrDialog />
<ProcDialog />
<QuoteDialog />
<ColDialog />
<PicDialog />
<StdDialog />
<CgDialog />
<EqDialog />
<AskDialog />
</template>

<style>
  /* ---- 창(dialog): 머리글과 아래 단추 줄은 고정하고 가운데 내용만 스크롤한다 ---- */
  dialog { width:620px; max-width:calc(100vw - 24px); max-height:calc(100vh - 24px); padding:0; border:0; border-radius:var(--r-lg); color:var(--ink); box-shadow:var(--sh-3); overflow:auto; }
  dialog[open] { display:flex; flex-direction:column; }
  dialog::backdrop { background:var(--scrim); }
  dialog > h2 { flex:none; font-size:var(--fs-lg); margin:0; padding:var(--sp-4) var(--sp-6); border-bottom:1px solid var(--line2); background:var(--panel); }
  dialog > h2 small { margin-left:var(--sp-5); color:var(--sub); font-size:var(--fs-sm); font-weight:normal; }
  dialog h2.dlgHead { cursor:move; user-select:none; touch-action:none; }   /* 머리글을 끌어 창을 옮긴다(dialogDrag) */
  /* 창 크기 조정(2026-12-02 사용자 요청): 오른쪽 아래 모서리를 끌어 크기를 바꾼다. 바꾼 크기는 이 브라우저에 창마다 기억한다(dialogDrag) */
  dialog[open] { min-width:280px; min-height:120px; }
  /* 크기 조정(2026-12-02 사용자 요청: 보통 창처럼 네 변·네 모서리 어디서나, dialogDrag). 가장자리에서는 안쪽 요소의 커서보다 방향 화살표가 앞선다 */
  dialog[data-edge="n"], dialog[data-edge="n"] *, dialog[data-edge="n"]::backdrop,
  dialog[data-edge="s"], dialog[data-edge="s"] *, dialog[data-edge="s"]::backdrop { cursor:ns-resize !important; }
  dialog[data-edge="e"], dialog[data-edge="e"] *, dialog[data-edge="e"]::backdrop,
  dialog[data-edge="w"], dialog[data-edge="w"] *, dialog[data-edge="w"]::backdrop { cursor:ew-resize !important; }
  dialog[data-edge="ne"], dialog[data-edge="ne"] *, dialog[data-edge="ne"]::backdrop,
  dialog[data-edge="sw"], dialog[data-edge="sw"] *, dialog[data-edge="sw"]::backdrop { cursor:nesw-resize !important; }
  dialog[data-edge="nw"], dialog[data-edge="nw"] *, dialog[data-edge="nw"]::backdrop,
  dialog[data-edge="se"], dialog[data-edge="se"] *, dialog[data-edge="se"]::backdrop { cursor:nwse-resize !important; }
  dialog > .qbody, dialog > .dbody, dialog > .lbody, dialog > .colWrap, dialog > .syncCols { flex:1 1 auto; min-height:0; overflow:auto; }
  #askDlg { width:440px; }                        /* 확인 창(ask): 문장만 보인다 */
  #askText { white-space:pre-line; }
  #cpDlg { width:min(560px, calc(100vw - 24px)); }  /* 다른 고객사에서 복사 */
  #mgHistory { max-height:220px; overflow-y:auto; }   /* 관리 창의 변경 기록: 길어지면 목록 안에서 넘긴다 */
  .foot { flex:none; display:flex; align-items:center; gap:var(--sp-4); padding:var(--sp-4) var(--sp-6); border-top:1px solid var(--line2); background:var(--panel2); }
  .foot > span:first-child, .msgtxt { flex:1; min-width:0; color:var(--warn); font-size:var(--fs-md); }   /* 안내 글자가 남는 너비를 차지해 단추는 오른쪽에 모인다 */
  .foot > span.bad, #colPrevNote.bad { color:var(--bad); font-weight:bold; }   /* 실패 알림(failText, 2026-12-03) */
  .foot .fill { flex:1; }
  .qbody { padding:var(--sp-4) var(--sp-6); }
  .qbody p { margin:0 0 var(--sp-4); line-height:1.45; }
  .qbody p.sub { color:var(--sub); font-size:var(--fs-sm); margin:var(--sp-4) 0 0; }
  .qbody > p.sub:first-child, .qbody > p:first-child + p.sub { margin:0 0 var(--sp-4); }
  .csh .hint, #colZoneBox > .hint { padding:0; }                     /* 묶음 머리줄의 설명은 들여 쓰지 않는다 */
  .qbody ul { border:1px solid var(--line2); border-radius:var(--r-sm); max-height:260px; overflow:auto; margin-bottom:var(--sp-4); }
  .qbody ul li:last-child { border-bottom:0; }
  .qbody ul li.held { color:var(--sub); }
  #fitWarn { color:var(--warn); font-weight:bold; }
  .qbody .row { display:flex; align-items:center; gap:var(--sp-4); margin-bottom:var(--sp-4); }
  .qbody .row select { flex:1; min-width:0; }
  .qbody .row input { flex:1; min-width:0; height:var(--h-sm); padding:0 var(--sp-4); }
  .qbody label.chk { display:flex; align-items:flex-start; gap:var(--sp-3); margin-bottom:var(--sp-2); line-height:1.4; }
  .qbody label.chk input { margin-top:var(--sp-2); flex:none; }
  .qbody h3 { font-size:var(--fs-md); margin:var(--sp-4) 0 var(--sp-2); }
  .qbody h3:first-child { margin-top:0; }
  .mgrid1 { display:grid; gap:var(--sp-3); }
  .mgrid1 label { display:grid; grid-template-columns:64px 1fr; align-items:center; gap:var(--sp-4); color:var(--sub); font-size:var(--fs-md); }
  .mgrid1 input { height:var(--h-sm); padding:0 var(--sp-4); min-width:0; color:var(--ink); font-size:var(--fs); }
  .bizRow { display:flex; gap:var(--sp-2); min-width:0; }
  .bizRow input { flex:1; }
  .bizRow button { flex:none; height:var(--h-sm); }
  #coBizBox { margin-left:calc(64px + var(--sp-4)); border:1px solid var(--line); border-radius:var(--r); background:var(--panel); padding:var(--sp-3); }
  #coBizFind { width:100%; box-sizing:border-box; margin-bottom:var(--sp-2); }
  #coBizItems { list-style:none; margin:0; padding:0; max-height:260px; overflow:auto; }
  #coBizItems li { padding:var(--sp-2) var(--sp-3); border-radius:var(--r-sm); cursor:pointer; font-size:var(--fs-md); color:var(--ink); }
  #coBizItems li:hover, #coBizItems li.on { background:var(--hover); }
  #coBizItems li small { margin-left:var(--sp-3); color:var(--sub); font-size:var(--fs-sm); }
  #coBizItems li.yr { cursor:default; padding-top:var(--sp-3); color:var(--sub); font-size:var(--fs-sm); font-weight:bold; }
  #coBizItems li.yr:hover { background:none; }
  #coBizNote { display:block; color:var(--sub); font-size:var(--fs-sm); margin-top:var(--sp-2); }
  #coForms { display:grid; grid-template-columns:64px 1fr; gap:var(--sp-4); align-items:start; color:var(--sub); font-size:var(--fs-md); }
  #coForms[hidden] { display:none; }
  #coFormList { display:flex; flex-direction:column; gap:var(--sp-2); color:var(--ink); }
  #coFormList .fr { display:flex; align-items:center; gap:var(--sp-3); }
  #coFormList .fr span { flex:1; min-width:0; overflow-wrap:anywhere; font-size:var(--fs-sm); }
  #coFormList a.btn { flex:none; height:var(--h-sm); line-height:calc(var(--h-sm) - 2px); padding:0 var(--sp-4); font-size:var(--fs-sm); text-decoration:none; }
  .mgrid1 input[type=file] { height:auto; padding:var(--sp-2); border:1px solid var(--line); border-radius:var(--r-sm); }
  ul.rows li { display:flex; align-items:center; gap:var(--sp-4); }
  ul.rows li span { flex:1; min-width:0; }
  ul.rows li small { color:var(--sub); }
  ul.rows li button { height:var(--h-xs); padding:0 var(--sp-4); font-size:var(--fs-sm); flex:none; border-radius:var(--r-sm); }
  /* 설비 색상 창 */
  .cbody { flex:none; display:flex; gap:var(--sp-6); padding:var(--sp-5) var(--sp-6); background:var(--panel2); }
  .cbody > div { background:var(--panel); border:1px solid var(--line2); border-radius:var(--r); padding:var(--sp-5); }
  #swatches { display:grid; grid-template-columns:repeat(12, 20px); gap:1px; }
  button.sw { width:20px; height:20px; padding:0; border:1px solid rgba(0,0,0,0.12); border-radius:0; }
  button.sw.on { outline:2px solid #000; outline-offset:1px; position:relative; z-index:1; }
  #presets { display:flex; gap:var(--sp-3); flex-wrap:wrap; margin-top:var(--sp-4); }
  #presets button { height:var(--h-xs); padding:0 var(--sp-4); display:inline-flex; align-items:center; gap:var(--sp-2); font-size:var(--fs-sm); border-radius:var(--r-sm); }
  #presets i { width:12px; height:12px; display:inline-block; border:1px solid rgba(0,0,0,0.2); }
  .cbody > #targets { flex:1; min-width:0; }
  #targets p { margin:var(--sp-2) 0 0; color:var(--sub); font-size:var(--fs-sm); line-height:1.5; }
  #targets { flex:none; padding:var(--sp-4) var(--sp-6); display:flex; flex-direction:column; gap:var(--sp-4); }
  .target { display:flex; align-items:center; gap:var(--sp-4); cursor:pointer; }
  .target span { width:34px; }
  .target i { width:110px; height:var(--h-xs); border:1px solid var(--line); border-radius:var(--r-sm); display:inline-block; }
  .target input[type=text] { width:92px; height:var(--h-xs); padding:0 var(--sp-3); font:var(--fs-md) Consolas,monospace; }
  /* 설비 부분 찾기 창 */
  #reviewDlg { width:980px; }
  #reviewDlg .qbody ul.rv { list-style:none; padding:0; max-height:52vh; }
  .rv li { padding:var(--sp-2) var(--sp-4); border-bottom:1px solid var(--line2); font-size:var(--fs-md); }
  .rv li .where { color:var(--sub); font-size:var(--fs-sm); }
  .rv li .issue { margin:var(--sp-1) 0 var(--sp-1) var(--indent); }
  .rv li .fix { margin:0 0 var(--sp-2) var(--indent); font-size:var(--fs-sm); }
  .rv li .fix del { color:var(--sub); }
  .rv li img { display:block; max-width:100%; max-height:220px; margin:var(--sp-2) 0 0 var(--indent); border:1px solid var(--line); cursor:zoom-in; }
  .rv .pair { display:grid; grid-template-columns:1fr 1fr; gap:var(--sp-4); margin-left:var(--indent); }
  .rv .pair img { margin:var(--sp-1) 0 0; max-height:260px; }
  .rv .pair small { color:var(--sub); }
  .qbody .rv li ul.chk { margin:var(--sp-1) 0 0 var(--indent); padding:0; list-style:none; border:0; max-height:none; overflow:visible; }
  .rv li ul.chk li { padding:var(--sp-1) 0; border:0; font-size:var(--fs-sm); }
  .rv li ul.chk .only { color:var(--warn); font-weight:bold; }
  .rv li ul.chk .both { color:var(--sub); }
  .formLine { margin:var(--sp-2) 0 var(--sp-4); font-size:var(--fs-md); }
  .formLine .advice { color:var(--warn); }
  .formLine details { font-size:var(--fs-sm); color:var(--sub); }
  .formLine summary { cursor:pointer; width:fit-content; border-radius:var(--r-sm); }
  .qbody .formLine ul { border:0; max-height:none; overflow:visible; margin:var(--sp-1) 0 0 var(--sp-6); padding:0; }
  /* 사업계획서 값 가져오기 창 */
  #impDlg { width:820px; }
  #impDlg .qbody ul.rv { list-style:none; padding:0; max-height:56vh; overflow:auto; border:1px solid var(--line2); border-radius:var(--r-sm); }

  /* ---- 사업계획서 반영 창: 위에 단계 요약(문서와 양식, 반영 항목, 선택 사항, 결과), 왼쪽에 1~3단계, 오른쪽에 결과 ---- */
  #syncDlg { width:calc(100vw - 24px); }   /* 세 칸(2026-12-04 사용자 요청: 가로로 길게). 기억한 너비가 좁으면 data-min-width 까지 넓힌다 */
  ol.steps { flex:none; display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); margin:0; padding:0; list-style:none; background:var(--panel2); border-bottom:1px solid var(--line2); }
  .steps li { display:flex; align-items:center; gap:var(--sp-4); min-width:0; padding:var(--sp-2) var(--sp-5); border-left:1px solid var(--line2); }
  .steps li:first-child { border-left:0; padding-left:var(--sp-6); }
  .steps li > i, .stepHead > i { flex:none; width:18px; height:18px; border-radius:50%; background:var(--accent); color:var(--on-accent); font-style:normal; font-weight:bold; font-size:var(--fs-xs); line-height:18px; text-align:center; }
  .steps li > span { display:flex; align-items:baseline; gap:var(--sp-3); min-width:0; }
  .steps li b { flex:none; font-size:var(--fs-md); }
  .steps li small { min-width:0; color:var(--sub); font-size:var(--fs-sm); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  /* 결과 단계의 상태: 실행 전(회색), 실행 중(강조), 끝남(초록), 실패(빨강) */
  #syncDlg[data-sync="ready"] .steps li[data-step="4"] > i, #syncDlg[data-sync="ready"] .syncOut .stepHead > i { background:var(--mute); }
  #syncDlg[data-sync="done"] .steps li[data-step="4"] > i, #syncDlg[data-sync="done"] .syncOut .stepHead > i { background:var(--ok); }
  #syncDlg[data-sync="done"] .steps li[data-step="4"] small { color:var(--ok); font-weight:bold; }
  #syncDlg[data-sync="done"].need .steps li[data-step="4"] small { color:var(--warn); }
  #syncDlg[data-sync="fail"] .steps li[data-step="4"] > i, #syncDlg[data-sync="fail"] .syncOut .stepHead > i { background:var(--bad); }
  #syncDlg[data-sync="fail"] .steps li[data-step="4"] small { color:var(--bad); font-weight:bold; }
  #syncDlg[data-sync="run"] .steps li[data-step="4"] { background:var(--accent-bg); }
  #syncDlg[data-sync="fail"] #syncMsg { color:var(--bad); font-weight:bold; }   /* 실패한 까닭은 오류 색으로 보인다 */
  .syncCols { display:grid; grid-template-columns:minmax(0, 1fr) minmax(0, 1.45fr) minmax(0, 0.95fr); grid-template-rows:minmax(0, 1fr); }
  .syncPrev { border-left:1px solid var(--line2); }
  .syncPrev .stepHead small { color:var(--sub); font-weight:normal; font-size:var(--fs-sm); margin-left:var(--sp-3); }
  #syncPrevBody h4 { margin:var(--sp-4) 0 var(--sp-2); font-size:var(--fs-md); }
  #syncPrevBody .pvPair { display:flex; flex-direction:column; gap:var(--sp-2); margin-bottom:var(--sp-5); }
  #syncPrevBody .pvSide { border:1px solid var(--line2); border-radius:var(--r-sm); background:var(--panel); }
  #syncPrevBody .pvSide > b { display:block; padding:var(--sp-1) var(--sp-4); background:var(--panel2); border-bottom:1px solid var(--line2); font-size:var(--fs-sm); }
  #syncPrevBody .pvSide.after > b { color:var(--accent); }
  #syncPrevBody .pvSide > div { padding:var(--sp-2); overflow:auto; max-height:60vh; }
  #syncPrevBody .pvSide img { display:block; max-width:100%; height:auto; margin:0 auto; }
  #syncPrevBody table.pvTbl { border-collapse:collapse; font-size:var(--fs-sm); }
  #syncPrevBody table.pvTbl td { border:1px solid var(--line); padding:2px var(--sp-2); vertical-align:top; white-space:pre-wrap; }
  #syncPrevBody .pvSide.before td.chg { background:var(--panel2); text-decoration:line-through; color:var(--sub); }
  #syncPrevBody .pvSide.after td.chg { background:var(--warn-bg); font-weight:bold; }
  #syncPrevBody ul.pvChg { margin:0; padding-left:var(--sp-6); font-size:var(--fs-sm); }
  #syncItems li.pv > label { background:var(--accent-bg); }
  #syncItems li > label { cursor:pointer; }
  dialog > .syncCols { overflow:hidden; }
  .syncCols > .qbody { overflow:auto; min-height:0; }
  .syncOut { border-left:1px solid var(--line2); background:var(--panel2); }
  .step { margin:0 0 var(--sp-3); padding:var(--sp-3) var(--sp-5); border:1px solid var(--line2); border-radius:var(--r); background:var(--panel); }
  .step:last-child { margin-bottom:0; }
  .qbody h3.stepHead { display:flex; align-items:center; gap:var(--sp-4); margin:0 0 var(--sp-2); font-size:var(--fs-md); }
  .step .row label { color:var(--sub); font-size:var(--fs-md); flex:none; }
  .step .formLine { margin-bottom:0; }
  .step p.sub { margin:0 0 var(--sp-3); }
  #syncItems { list-style:none; margin:0 0 var(--sp-4); padding:0; border:1px solid var(--line2); border-radius:var(--r-sm); max-height:none; overflow:visible; }
  #syncItems li { padding:var(--sp-2) var(--sp-4); border-bottom:1px solid var(--line2); font-size:var(--fs-md); }
  #syncItems li:last-child { border-bottom:none; }
  #syncItems li label { display:inline-flex; align-items:flex-start; gap:var(--sp-2); cursor:pointer; line-height:1.4; }
  #syncItems li label input { margin:var(--sp-2) var(--sp-1) 0 0; flex:none; }
  #syncItems li:has(input:disabled) label { cursor:default; color:var(--sub); }
  #syncItems small { color:var(--sub); }
  #syncItems:empty:not(.loading) { display:none; }                  /* 고를 문서가 없을 때는 빈 목록의 테두리를 보이지 않는다 */
  #syncItems.loading { border-style:dashed; }
  #syncItems.loading::before { content:"반영할 항목을 읽는 중입니다."; display:block; padding:var(--sp-4); color:var(--sub); font-size:var(--fs-md); }
  #syncItems .picnote { display:inline-block; color:var(--warn); font-size:var(--fs-sm); margin-left:var(--sp-4); }
  #syncItems img { display:block; max-height:90px; max-width:60%; margin:0 0 var(--sp-1) var(--indent); border:1px solid var(--line); }
  .qbody h3#syncCheckHead { margin:var(--sp-4) 0 var(--sp-2); color:var(--sub); font-size:var(--fs-sm); }
  #syncCheckHead:empty { display:none; }
  #syncCheck { border:1px solid var(--line2); border-radius:var(--r-sm); max-height:min(180px, 24vh); overflow:auto; margin-bottom:0; }
  #syncCheck li { font-size:var(--fs-sm); padding:var(--sp-2) var(--sp-4); }
  #syncImport { margin:var(--sp-4) 0 0; padding:var(--sp-3) var(--sp-4); border:1px solid var(--warn-line); border-radius:var(--r-sm); background:var(--warn-bg); color:var(--warn); font-size:var(--fs-md); }
  #syncImport button { margin-left:var(--sp-3); height:var(--h-sm); font-size:var(--fs-md); color:var(--ink); }
  #syncStep { margin:0 0 var(--sp-4); color:var(--accent2); font-weight:bold; }
  #syncStep:empty { display:none; }
  #syncStep::before { content:""; display:inline-block; width:12px; height:12px; margin-right:var(--sp-4); border:2px solid var(--accent-off); border-top-color:var(--accent); border-radius:50%; vertical-align:-1px; animation:spin 0.9s linear infinite; }
  @keyframes spin { to { transform:rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { #syncStep::before { animation:none; } }
  #syncEmpty { margin:var(--sp-3) 0 0; padding:var(--sp-5); border:1px dashed var(--line); border-radius:var(--r); color:var(--sub); font-size:var(--fs-md); text-align:center; background:var(--panel); }
  #syncDlg[data-sync="run"] #syncEmpty, #syncDlg[data-sync="done"] #syncEmpty { display:none; }
  /* 결과 요약: 반영한 항목, 변경, 확인 필요, 그 밖의 알림 */
  #syncSum { display:grid; grid-auto-flow:column; grid-auto-columns:minmax(0, 1fr); gap:var(--sp-4); margin:0 0 var(--sp-5); }
  #syncSum .tile { --tile:var(--panel); display:flex; flex-direction:column; gap:0; min-width:0; height:auto; padding:var(--sp-2) var(--sp-4); border:1px solid var(--line2); border-radius:var(--r); background:var(--tile); text-align:left; font:inherit; color:var(--ink); cursor:default; }
  #syncSum button.tile { cursor:pointer; }
  #syncSum button.tile:hover { border-color:var(--accent); background:var(--tile); }
  #syncSum .tile small { color:var(--sub); font-size:var(--fs-sm); white-space:nowrap; }
  #syncSum .tile b { font-size:var(--fs-2xl); line-height:1.2; font-variant-numeric:tabular-nums; }
  #syncSum .tile b span { font-size:var(--fs-md); font-weight:normal; margin-left:var(--sp-1); }
  #syncSum .tile[data-st="warn"] { --tile:var(--warn-bg); border-color:var(--warn-line); }
  #syncSum .tile[data-st="warn"] b { color:var(--warn); }
  #syncSum .tile[data-st="ok"] b { color:var(--ok); }
  #syncFiles { display:flex; gap:var(--sp-3); flex-wrap:wrap; margin:0 0 var(--sp-4); }
  #syncFiles a.btn:first-child { background:var(--accent); border-color:var(--accent); color:var(--on-accent); font-weight:bold; }
  #syncFiles a.btn:first-child:hover { background:var(--accent2); border-color:var(--accent2); }
  #nasList { max-height:180px; }
  #nasList li { font-size:var(--fs-sm); padding:var(--sp-2) var(--sp-4); }
  #nasList li.skip { color:var(--sub); }
  #nasList li label { display:flex; align-items:flex-start; gap:var(--sp-3); }
  #nasCats { display:grid; grid-template-columns:repeat(auto-fill, minmax(140px, 1fr)); column-gap:var(--sp-4); }
  .nasPaths { display:grid; grid-template-columns:auto minmax(0, 1fr) auto; align-items:center; gap:var(--sp-2) var(--sp-3); margin:var(--sp-2) 0 var(--sp-3); }
  .nasPaths input { width:100%; height:var(--h-sm); box-sizing:border-box; }
  .nasPaths button { height:var(--h-sm); }
  .nasAct { display:flex; align-items:center; gap:var(--sp-3); margin:var(--sp-3) 0 var(--sp-4); }
  .nasPaths .nasAct { margin:0; }
  #syncBudget { border-collapse:collapse; width:100%; font-size:var(--fs-md); background:var(--panel); }
  #syncBudget tr.chg td { font-weight:bold; }
  #syncBudget tr.chg td:last-child { color:var(--accent2); }
  .syncOut ul.msg { background:var(--panel); }
  #syncChanges { max-height:220px; }
  #syncChanges li, #syncNotes li { font-size:var(--fs-sm); padding:var(--sp-2) var(--sp-4); }
  /* 알림은 "[확인 필요]"와 그 밖을 나눠 보인다(순서와 머리글은 화면에서만 바꾼다) */
  #syncNotes { max-height:none; overflow:visible; display:flex; flex-direction:column; border-bottom:0; }
  #syncNotes li { border-bottom:1px solid var(--line2); }
  #syncNotes li.need { order:1; border-left:var(--bar-w) solid var(--warn-line); padding-left:calc(var(--sp-4) - var(--bar-w)); }
  #syncNotes li.info { order:2; border-left:var(--bar-w) solid var(--line); padding-left:calc(var(--sp-4) - var(--bar-w)); }
  #syncNotes li.gfirst::before { content:attr(data-g); display:block; margin:0 calc(-1 * var(--sp-4)) var(--sp-2) calc(var(--bar-w) - var(--sp-4)); padding:var(--sp-2) var(--sp-4) var(--sp-2) calc(var(--sp-4) - var(--bar-w)); font-weight:bold; border-bottom:1px solid var(--line2); }
  #syncNotes li.need.gfirst::before { background:var(--warn-bg); color:var(--warn); }
  #syncNotes li.info.gfirst::before { background:var(--panel2); color:var(--sub); }
  #syncNotes li.gfirst { padding-top:0; }
  @media (max-width:900px) {
    .syncCols { grid-template-columns:minmax(0, 1fr); grid-template-rows:none; overflow:auto; }
    dialog > .syncCols { overflow:auto; }
    .syncCols > .qbody { overflow:visible; }
    .syncOut, .syncPrev { border-left:0; border-top:1px solid var(--line2); }
    .steps li small { display:none; }
  }

  /* ---- 범례 창: 왼쪽 칸에 번호 순서와 모양, 가운데 문서의 범례, 오른쪽 미리 보기(2026-11-30 빈 곳을 줄임, 2026-12-04 사용자 요청으로 두 그림 자리를 바꿈) ---- */
  #legendDlg { width:min(1240px, 96vw); }
  #legendDlg .lbody { display:grid; grid-template-columns:minmax(280px, 340px) minmax(0, 1fr) minmax(0, 1fr); gap:var(--sp-5); padding:var(--sp-5) var(--sp-6); align-items:start; }
  #legendDlg h3 { font-size:var(--fs-md); margin:0 0 var(--sp-3); }
  #legendDlg .lgNote { font-size:var(--fs-sm); color:var(--sub); margin:var(--sp-2) 0 var(--sp-5); }
  #lgList { list-style:none; margin:0; padding:0; border:1px solid var(--line2); border-radius:var(--r-sm); }
  #lgList li { display:grid; grid-template-columns:18px 30px 1fr auto; align-items:center; gap:var(--sp-3); padding:var(--sp-2) var(--sp-3); border-bottom:1px solid var(--line2); font-size:var(--fs-md); }
  #lgList li .grip { color:var(--sub); text-align:center; cursor:grab; user-select:none; }      /* 손잡이를 끌어서 순서를 바꾼다(2026-11-24 ▲▼ 대신, 2026-11-26 손잡이로만) */
  #lgList li.dragging { opacity:0.4; }
  #lgList li.over-top { box-shadow:inset 0 2px 0 var(--accent); }
  #lgList li.over-bottom { box-shadow:inset 0 -2px 0 var(--accent); }
  #lgList li:last-child { border-bottom:none; }
  #lgList li.off { color:var(--sub); }
  #lgList li button { height:var(--h-xs); padding:0 var(--sp-3); }
  #lgList .n { font-weight:bold; text-align:center; }
  #lgList { max-height:42vh; overflow:auto; }
  .lgform { display:grid; grid-template-columns:72px minmax(0, 1fr); gap:var(--sp-3) var(--sp-4); align-items:center; font-size:var(--fs-md); }
  .lgform select { width:100%; }
  .lgform .lgBadgeRow { display:flex; gap:var(--sp-3); align-items:center; }
  .lgform .lgBadgeRow select { flex:1 1 auto; width:auto; min-width:0; }
  .lgform .lgCheck { display:flex; align-items:center; gap:var(--sp-2); }
  .lgform input[type=color] { width:56px; height:26px; padding:0; border:1px solid var(--line); flex:none; }
  .lgform > span { display:flex; gap:var(--sp-3); align-items:center; min-width:0; }
  .lgform .hexIn { height:26px; }
  .lgpic { margin:0; border:1px solid var(--line2); border-radius:var(--r-sm); padding:var(--sp-3); }
  .lgpic figcaption { font-size:var(--fs-sm); color:var(--sub); margin-bottom:var(--sp-2); display:flex; gap:var(--sp-3); align-items:center; flex-wrap:wrap; min-height:var(--h-sm); }
  .lgpic figcaption select, .lgpic figcaption button { height:var(--h-sm); font-size:var(--fs-md); }
  .lgpic img { max-width:100%; max-height:calc(100vh - 240px); object-fit:contain; display:block; margin:0 auto; }
  @media (max-width:900px) { #legendDlg .lbody { grid-template-columns:minmax(0, 1fr); } }
  /* 설치 위치 창, 공정 창 */
  #locList, #procList { list-style:none; margin:0 0 var(--sp-4); padding:0; border:1px solid var(--line2); border-radius:var(--r-sm); }
  #locList li, #procList li { display:grid; grid-template-columns:18px 1fr auto; align-items:center; gap:var(--sp-3); padding:var(--sp-2) var(--sp-3); border-bottom:1px solid var(--line2); }
  #locList li:last-child, #procList li:last-child { border-bottom:none; }
  #locList li .grip, #procList li .grip { color:var(--sub); text-align:center; cursor:grab; user-select:none; }
  #locList li.over-top, #procList li.over-top { box-shadow:inset 0 2px 0 var(--accent); }     /* 끌어 놓을 자리(dragReorder) */
  #locList li.over-bottom, #procList li.over-bottom { box-shadow:inset 0 -2px 0 var(--accent); }
  #locList li input, #procList li input { height:var(--h-sm); padding:0 var(--sp-3); min-width:0; }
  #locList li button, #procList li button { height:var(--h-sm); font-size:var(--fs-md); }
  /* 행 폭(2026-12-02 사용자 요청: 행이 너무 길다): 이름 칸은 좁게 두고, 남는 폭에 그 위치에 나눈 수량과 읽은 장소 맞춤(locInfo) */
  #locList li { grid-template-columns:18px 200px minmax(0, 1fr) auto; }
  #locList .locInfo { display:flex; align-items:center; gap:var(--sp-4); min-width:0; overflow:hidden; color:var(--sub); font-size:var(--fs-sm); white-space:nowrap; }
  #locList li.dup input.locName { border-color:var(--bad); }                   /* 다른 줄과 같은 위치(2026-12-04, locDups) */
  #locList .locInfo .bad { color:var(--bad); }
  #lpMsg button.link { height:auto; min-width:0; padding:0; border:0; background:none; color:var(--accent2); font-size:inherit; text-decoration:underline; }   /* 자동 배치 결과 옆 '되돌리기' */
  #locList .locInfo .locSim { height:auto; min-width:0; padding:0; border:0; background:none; color:var(--accent2); font-size:var(--fs-sm); text-decoration:underline;
                              overflow:hidden; text-overflow:ellipsis; }
  /* 도면에서 읽은 장소 고르기(2026-12-02 사용자 요청: 글을 치면 맞는 장소만 남는 목록). 읽은 장소가 있으면 이름 칸에 펼침 표시(▾)를 둔다 */
  #locList.rooms input.locName { padding-right:22px; background:var(--panel) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%2356606f' stroke-width='1.5'/%3E%3C/svg%3E") no-repeat right 8px center; }
  .locDrop { position:fixed; z-index:50; margin:0; padding:var(--sp-1); list-style:none; max-height:280px; overflow:auto; background:var(--panel);
             border:1px solid var(--line); border-radius:var(--r); box-shadow:var(--sh-2); }
  .locDrop[hidden] { display:none; }
  .locDrop li { padding:var(--sp-2) var(--sp-4); border-radius:var(--r-sm); cursor:pointer; white-space:nowrap; font-size:var(--fs-md); }
  .locDrop li:hover, .locDrop li.at { background:var(--hover); }
  .locDrop li[aria-selected="true"] { color:var(--accent2); font-weight:600; }
  #locReadRow { margin-bottom:var(--sp-3); }
  /* PPT 올리기·버전(docs/ppt_roundtrip.md) */
  #pptDlg { width:720px; }
  #verDlg { width:620px; }
  #pptBody h3 { margin:var(--sp-4) 0 var(--sp-2); font-size:var(--fs-md); }
  #pptBody table, #verTable { width:100%; border-collapse:collapse; font-size:var(--fs-sm); }
  #pptBody td, #pptBody th, #verTable td, #verTable th { border-bottom:1px solid var(--line2); padding:var(--sp-1) var(--sp-2); text-align:left; vertical-align:top; }
  #pptBody td.ck, #verTable td.act { width:1%; white-space:nowrap; }
  #fundTbl th, #fundTbl td { border:1px solid var(--line2); padding:var(--sp-1) var(--sp-3); text-align:left; }
  #fundTbl th { background:var(--panel2); font-weight:normal; color:var(--sub); }

  /* ---- 설비 정보 창 ---- */
  /* 합계 옆 '!': 숫자는 다른 칸처럼 칸 가운데에 두고, '!'는 숫자 오른쪽에 글줄 가운데로 붙인다(2026-12-02 사용자 지적: '!'가 들어가 숫자가
     왼쪽으로 밀리고 '!'가 아래로 처졌다) */
  .sumMark { position:relative; display:inline-block; }
  .sumMark .warnMark { position:absolute; left:100%; top:50%; transform:translateY(-50%); }
  /* 견적서·도면 수량 비교 툴팁(합계 옆 '!'): 두 칸(견적서, 도면)에 신규·기존, 맨 아래 한 줄 */
  .qcmp { display:grid; grid-template-columns:repeat(2, max-content); column-gap:calc(2 * var(--sp-7)); row-gap:var(--sp-1); }
  .qcmp .qd { grid-column:1 / -1; margin-top:var(--sp-2); color:var(--warn); font-weight:bold; }
  .ebody { display:flex; gap:var(--sp-6); padding:var(--sp-4) var(--sp-6); }
  /* 도면의 설치 위치 경계(2026-12-02): 도면이 있으면 창을 넓혀 왼쪽에 도면, 오른쪽에 지금 내용 */
  #eqDlg.withMap { width:min(1180px, calc(100vw - 24px)); }
  .eqWrap { display:flex; min-height:0; }
  .eqMain { flex:1 1 560px; min-width:0; }
  #eqMapBox { flex:1 1 46%; min-width:0; display:flex; flex-direction:column; padding:var(--sp-4) var(--sp-4) var(--sp-3) var(--sp-6); border-right:1px solid var(--line2); }
  #eqMapBox[hidden] { display:none; }
  #eqMapBox .mapBar { display:flex; gap:var(--sp-3); align-items:center; font-size:var(--fs-md); margin-bottom:var(--sp-2); min-height:var(--h-sm); }
  #eqMapBox .mapBar select { height:var(--h-sm); }
  #eqMapName { color:var(--sub); font-size:var(--fs-sm); }
  #eqMap { position:relative; flex:1 1 auto; min-height:340px; overflow:hidden; border:1px solid var(--line2); border-radius:var(--r); background:var(--paper); cursor:grab; touch-action:none; }
  #eqMap.pan { cursor:grabbing; }
  #eqMapIn { position:absolute; left:0; top:0; transform-origin:0 0; }
  #eqMapIn img { display:block; user-select:none; }
  #eqMapSvg { position:absolute; left:0; top:0; overflow:visible; }
  #eqMapSvg .rg { fill:rgba(127,127,127,0.04); stroke:#7f7f7f; stroke-width:1.5; stroke-dasharray:6 4; vector-effect:non-scaling-stroke; cursor:pointer; }
  #eqMapSvg .rg.has { fill:rgba(46,117,182,0.12); stroke:var(--accent); stroke-dasharray:none; stroke-width:2; }
  #eqMapSvg .rg.hot { fill:rgba(46,117,182,0.26); stroke:var(--accent2); stroke-width:3; stroke-dasharray:none; }
  #eqMapNote { margin:var(--sp-2) 0 0; font-size:var(--fs-sm); color:var(--sub); }
  /* 이 설비의 자리(2026-12-03): 배치된 표시는 채운 점, 저장 전·미배치 수량의 자동 배치 자리는 점선 테두리. 색은 신규·기존 색 */
  #eqMapSvg .pt { stroke:#fff; stroke-width:1.5; vector-effect:non-scaling-stroke; pointer-events:none; }
  #eqMapSvg .pt.plan { fill-opacity:0.35; stroke-width:2; stroke-dasharray:3 2; }
  #eqMapSvg .pt.hot { stroke:var(--accent2); stroke-width:3; }
  #eqMapKey { display:flex; align-items:center; gap:var(--sp-2); margin:var(--sp-2) 0 0; font-size:var(--fs-sm); color:var(--sub); }
  #eqMapKey[hidden] { display:none; }
  #eqMapKey .k { width:10px; height:10px; border-radius:50%; background:var(--sub); flex:none; }
  #eqMapKey .k.plan { margin-left:var(--sp-3); background:transparent; border:1.5px dashed var(--sub); }
  #eqMapGone { margin-left:var(--sp-3); color:var(--warn); }      /* 저장하면 지울 표시 수(줄인 위치, 2026-12-03) */
  #eqQty tr.hot td { background:var(--accent-bg); }
  .epic { width:118px; flex:none; display:flex; flex-direction:column; gap:var(--sp-2); align-items:stretch; }
  .epic .btn, .epic button { height:var(--h-sm); font-size:var(--fs-md); }
  #eqPic { width:118px; height:104px; border:1px solid var(--line2); border-radius:var(--r); display:flex; align-items:center; justify-content:center; color:var(--sub); font-size:var(--fs-sm); background:var(--panel2); }
  #eqPic img { max-width:100%; max-height:100%; }
  #eqLib { margin:0 var(--sp-6) var(--sp-4); }
  #picLib { margin:var(--sp-3) 0 0; }                                    /* 설비 이미지 창의 이미지 선택(2026-12-03) */
  #eqLib .libBar, #eqLib .libAdd, #picLib .libBar { display:flex; align-items:center; gap:var(--sp-3); margin:0 0 var(--sp-3); font-size:var(--fs-sm); }
  #eqLib .libAdd { margin:var(--sp-3) 0 0; }
  #eqLibFind { width:180px; flex:none; }
  #eqLibName { width:160px; flex:none; }
  #eqLibNote, #eqLibMsg { color:var(--sub); }
  #eqLibList, #picLibList { display:grid; grid-template-columns:repeat(auto-fill, minmax(80px, 1fr)); gap:var(--sp-2); max-height:200px; overflow:auto; }
  #eqLibList button, #picLibList button { height:auto; padding:var(--sp-2); display:flex; flex-direction:column; align-items:center; gap:var(--sp-1); font-size:var(--fs-xs); white-space:normal; }
  #eqLibList button.hit, #picLibList button.hit { border-color:var(--accent); }
  #eqLibList img, #picLibList img { width:64px; height:46px; object-fit:contain; }
  #eqLibList small.co, #picLibList small.co { color:var(--sub); }                  /* 다른 고객사 설비 그림의 고객사명(2026-12-02) */
  .epic .btn, .epic button { justify-content:center; }
  .eform { flex:1; min-width:0; display:grid; grid-template-columns:56px 1fr; gap:var(--sp-2) var(--sp-4); align-items:center; align-content:start; }
  .eform label { color:var(--sub); font-size:var(--fs-md); }
  .eform input, .eform select, .eform textarea { width:100%; height:var(--h-sm); padding:0 var(--sp-3); border:1px solid var(--line); border-radius:var(--r-sm); font:inherit; }
  .eform textarea { height:62px; padding:var(--sp-2) var(--sp-3); resize:vertical; }
  .eform :disabled { background:var(--panel2); color:var(--sub); }
  .eform p, .epic p { grid-column:1 / -1; margin:0; color:var(--sub); font-size:var(--fs-sm); line-height:1.4; }
  #eqQty { border-collapse:collapse; margin:0 var(--sp-6) var(--sp-3); width:calc(100% - 2 * var(--sp-6)); font-size:var(--fs-sm); }
  #eqQty th, #eqQty td, #syncBudget th, #syncBudget td { border:1px solid var(--line2); padding:1px var(--sp-4); text-align:center; }
  #eqQty th, #syncBudget th { background:var(--panel2); font-weight:normal; color:var(--sub); }
  #eqQty td:first-child, #eqQty th:first-child, #syncBudget td:first-child, #syncBudget th:first-child { text-align:left; }
  #eqQty input { width:64px; height:20px; padding:0 var(--sp-2); text-align:right; }

  /* ---- 데이터 수집 구성 창(2026-11-24 사용자 요청): 넓게 열고 왼쪽 입력, 오른쪽 HW 구성도 미리 보기(저장 전 내용으로 그린다) ---- */
  #colDlg { width:min(1500px, calc(100vw - 24px)); }
  /* 높이를 화면에 맞춰 고정한다(2026-11-27 사용자 요청: 미리 보기를 칸보다 작게 줄일 수 없었다). 높이가 그림에 따라 늘면 "칸에 맞춤"이
     그림 높이를 칸 높이로 잡아 세로로 긴 그림(데이터 집계 포인트)이 가로 폭 가득 커졌다 */
  #colDlg[open] { height:calc(100vh - 24px); }
  #colDlg .colWrap { flex:1 1 auto; min-height:0; }
  #eqFullDlg { width:min(1840px, calc(100vw - 24px)); }
  /* 자세히 창 왼쪽의 도면(2026-11-27 시연 회의): 도면을 보면서 설치 위치를 더하고 자리를 정한다 */
  #eqFullWrap { display:grid; grid-template-columns:minmax(300px, 34%) minmax(0, 1fr); gap:var(--sp-6); align-items:start; }
  #eqFullWrap.noMap { grid-template-columns:minmax(0, 1fr); }
  #eqFullWrap.noMap #locPane { display:none; }
  #eqFullRight { min-width:0; }
  #eqFullRight > .sub { margin-top:0; }
  #locPane { display:flex; flex-direction:column; gap:var(--sp-3); min-width:0; }
  #locPane .lpHead { display:flex; align-items:baseline; gap:var(--sp-3); flex-wrap:wrap; }
  #locPane .lpHead small { color:var(--sub); }
  #lpMap { position:relative; border:1px solid var(--line2); border-radius:var(--r); overflow:auto; max-height:calc(100vh - 340px); background:var(--paper); }
  #lpMap img { display:block; width:100%; height:auto; user-select:none; }   /* 크기는 eqFullFit 이 설비 15개 높이에 맞춰 정한다 */
  #lpDots { position:absolute; left:0; top:0; width:100%; pointer-events:none; }
  /* 도면을 읽어 둔 방(투명, 글씨 없음): 마우스를 대면 그 방과 표의 그 설치 위치 열을 함께 강조한다(2026-12-02 사용자 요청) */
  #lpRooms { position:absolute; left:0; top:0; overflow:visible; pointer-events:none; }
  #lpRooms .rg { fill:transparent; stroke:none; pointer-events:all; }
  #lpRooms .rg.hot { fill:rgba(46,117,182,0.22); stroke:var(--accent2); stroke-width:2; vector-effect:non-scaling-stroke; }
  #eqFull .eqTable [data-loc].colHot { background:rgba(46,117,182,0.14); }
  #eqFull .eqTable th[data-loc].colHot { color:var(--accent2); }
  #lpDots i { position:absolute; width:7px; height:7px; margin:-3.5px 0 0 -3.5px; border-radius:50%; opacity:0.75; }
  #lpMsg { color:var(--sub); font-size:var(--fs-sm); }
  @media (max-width:1100px) { #eqFullWrap { grid-template-columns:minmax(0, 1fr); } }
  #eqFull { overflow:auto; max-height:calc(100vh - 220px); border:1px solid var(--line2); border-radius:var(--r-sm); }
  #eqFull tr[hidden] { display:none; }                              /* 쪽 넘기기: 지금 쪽 밖의 설비 행 */
  #eqFullPager { display:flex; align-items:center; justify-content:flex-end; gap:var(--sp-4); margin-top:var(--sp-3); font-size:var(--fs-sm); }
  #eqFullPager[hidden] { display:none; }
  #eqFullPager button { height:var(--h-sm); padding:0 var(--sp-4); }
  #eqFull .eqTable { width:100%; }
  #eqFull .eqTable thead tr:first-child th:last-child, #eqFull .eqTable tbody td:last-child, #eqFull .eqTable tfoot td:last-child { display:none; }   /* 놓기는 오른쪽 표에서 */
  #eqFull .eq .nmc { white-space:nowrap; }                           /* 설비 이름은 한 줄로(왼쪽에 붙인 열이 높아지지 않게) */
  #eqFullDlg h2 small { font-weight:normal; color:var(--sub); margin-left:var(--sp-3); }
  /* 오른쪽 설비 표(slim): No.·설비·놓기만. 나머지 칸은 같은 표에 두되 보이지 않는다(자세히 창에서 고친다) */
  .eqTable.slim { width:100%; }
  .eqTable.slim thead tr:nth-child(2), .eqTable.slim tfoot { display:none; }
  .eqTable.slim thead tr:first-child th:not(:nth-child(-n+2)):not(:last-child),
  .eqTable.slim tbody td:not(:nth-child(-n+2)):not(:last-child) { display:none; }
  .eqTable.slim .nmc { white-space:normal; width:99%; }
  .eqTable.slim tbody td { padding-top:1px; padding-bottom:1px; }
  /* 미리 보기를 크게(2026-11-27 사용자 요청: 실제로는 오른쪽 미리 보기를 봐야 하는데 작다). 왼쪽 입력은 이전의 절반 정도(약 1/4),
     오른쪽은 그만큼 넓힌다. 왼쪽 안의 이름표 폭·글자·여백·단추도 같은 비율로 줄인다 */
  #colDlg .colWrap { display:grid; grid-template-columns:minmax(340px, 1fr) minmax(0, 3fr); grid-template-rows:minmax(0, 1fr); gap:0; overflow:hidden; }
  #colDlg .qbody { min-height:0; overflow:auto; padding:var(--sp-4) var(--sp-5); font-size:var(--fs-md); }
  #colDlg .qbody > p { font-size:var(--fs-sm); color:var(--sub); margin:0 0 var(--sp-4); }
  #colDlg .qbody .csec { padding:var(--sp-3) var(--sp-4); margin-bottom:var(--sp-4); }
  #colDlg .qbody .csh { margin-bottom:var(--sp-3); gap:var(--sp-2) var(--sp-3); }
  #colDlg .qbody .csh .hint { flex-basis:100%; font-size:var(--fs-xs); }
  #colDlg .qbody .csh .acts { flex-wrap:wrap; justify-content:flex-end; gap:var(--sp-2); }
  #colDlg .qbody .csh .acts button, #colDlg .qbody .csh .acts select { height:var(--h-xs); padding:0 var(--sp-3); font-size:var(--fs-sm); }
  #colDlg .qbody .csh .acts select { max-width:110px; }
  #colDlg .qbody .cgrid { grid-template-columns:72px minmax(0, 1fr); gap:var(--sp-2) var(--sp-3); }
  #colDlg .qbody .cgrid > label { font-size:var(--fs-sm); }
  #colDlg .qbody .cgrid input, #colDlg .qbody .cgrid select { height:var(--h-xs); font-size:var(--fs-sm); }
  #colDlg .qbody .cgrid .combo select { min-width:0; flex:1 1 auto; }
  #colDlg .qbody .cgrid .chips .tag { font-size:var(--fs-sm); line-height:20px; }
  #colDlg .qbody .cgrid .chips select, #colDlg .qbody .cgrid .chips input { min-width:90px; }
  #colDlg .qbody #colGroups.cards { grid-template-columns:minmax(0, 1fr); }      /* 좁은 칸: 카드는 한 줄에 하나 */
  #colDlg .colRight { border-left:1px solid var(--line2); padding:var(--sp-5) var(--sp-6); min-height:0; overflow:auto; background:var(--panel2);
    display:flex; flex-direction:column; }                       /* 위치 다듬기 그림이 아래쪽 단추 줄 바로 위까지 차게(2026-11-27 사용자 요청) */
  #colDlg .colRight > * { flex:none; }
  #colDlg .colRight h3 { display:flex; align-items:center; gap:var(--sp-4); margin:0 0 var(--sp-4); font-size:var(--fs-md); }
  #colDlg .colRight h3 small { font-weight:normal; color:var(--sub); }
  #colPrev { width:100%; border:1px solid var(--line2); background:var(--paper); display:block; }
  #colPrev:not([src]) { visibility:hidden; }      /* 첫 그림을 받기 전에는 빈 칸(깨진 그림 표시 없이, 2026-12-03) */
  /* 그룹을 고치는 동안 미리 보기에서 바뀌는 상자 강조(2026-11-26 사용자 요청). "그룹 반영"·"취소"를 누르면 없어진다 */
  #colPrevBox { position:relative; }
  #colDlg .colRight > #colPrevBox { flex:1 1 0; min-height:240px; overflow:auto; border:1px solid var(--line2); background:var(--paper); }   /* 구성 탭도 아래 단추 줄 위까지(그림 크기와 상관없이) */
  #colDlg .colRight > #colPrevBox[hidden] { display:none; }
  #colPrevInner { position:relative; margin:0 auto; }
  /* 수정 전 보기(2026-12-02 사용자 지시): '수정 전'을 누르면 켜지고 다시 누르면 꺼진다. 창을 열었을 때의 그림을 지금 그림 왼쪽에 같은 배율로 나란히 둔다
     (작업판 칸과 저장 전 미리 보기 칸을 가로로 놓고, 둘 다 들어가게 배율을 줄인다) */
  #colBeforeView { position:relative; flex:none; align-self:flex-start; background:var(--paper); outline:2px dashed var(--accent); pointer-events:none; }
  #hwStage.cmp { flex-direction:row; align-items:flex-start; }
  #colDlg .colRight > #colPrevBox.cmp:not([hidden]) { display:flex; align-items:flex-start; }
  #colBeforeBtn[aria-pressed="true"], #colAutoAll[aria-pressed="true"] { background:var(--pick); border-color:var(--accent); }
  #hwStage.revertPick #hwSvg .hb { cursor:pointer; }
  #hwStage.revertPick #hwSvg .hb.on { fill:var(--accent); fill-opacity:0.15; }   /* 원복할 상자 */
  #colBeforeView[hidden] { display:none; }
  #colBeforeView img { display:block; width:100%; height:100%; }
  #colBeforeView span { position:absolute; left:6px; top:6px; padding:1px var(--sp-3); border-radius:var(--r-sm); background:var(--accent); color:var(--on-accent); font-size:var(--fs-sm); }   /* 칸보다 작으면 가운데 */
  /* 저장 전 미리 보기는 누르면 저장하고 작업판 그림으로 돌아간다. 손 모양 커서는 흰 그림 위에서 외곽선이 잘 보이지 않아 기본 화살표로(2026-12-01 사용자 요청) */
  #colDlg .colRight > #colPrevBox { cursor:default; }
  body.hwBoard #stageBox #hwStage, body.hwBoard #stageBox #hwSvg .hb { cursor:grab; }   /* 보기 전용 HW 작업판: 끌어 화면 이동 */
  #hwStage.ro { cursor:grab; }                                     /* 보기 전용 데이터 집계 포인트 작업판(2026-11-27): 끌어 화면 이동 */
  #hwStage.ro #hwSvg .hi, #hwStage.ro #hwSvg .hb { pointer-events:none; }   /* 설비·원에 커서를 대거나 눌러도 표시가 없다 */
  #colDlg .colRight #colPrev { border:0; }               /* 그림과 손잡이(colPrevMark)는 그림 크기만큼(늘린 바깥 칸에 맞춰 늘지 않게) */
  #colPrevMark { position:absolute; left:0; top:0; width:100%; height:100%; pointer-events:none; overflow:visible; }
  #colPrevMark rect, #colPrevMark ellipse { fill:rgba(46,117,182,0.14); stroke:#2e75b6; stroke-width:6; vector-effect:non-scaling-stroke; }
  #colPrevMark rect { animation:colMarkBlink 1.2s ease-in-out infinite alternate; }
  #colPrevMark ellipse { animation:colMarkBlink 1.2s ease-in-out infinite alternate; }
  @keyframes colMarkBlink { from { stroke-opacity:1; } to { stroke-opacity:0.35; } }
  #colPrevNote.mark { color:var(--accent2); font-weight:bold; }
  /* 그룹 강조(2026-12-04 사용자 요청): 미리 보기의 그룹과 왼쪽 그룹 카드 중 한쪽에 마우스를 두면 둘 다 강조 */
  #hwSvg .ghl rect, #colPrevMark .ghl rect { fill:rgba(46,117,182,0.08); stroke:var(--accent); stroke-width:3; vector-effect:non-scaling-stroke; animation:none; }
  #colGroups.cards li.hov { box-shadow:0 0 0 2px var(--accent); background:var(--accent-bg); }   /* 공정 카드의 왼쪽 분홍 띠는 그대로 */
  /* 집계 장치 후보(2026-11-26 사용자 요청): 도면에 놓인 그 설비마다 점선 원. 누르면 그 설비가 이 그룹의 집계 장치가 된다(지금 것은 진한 원) */
  #colPrevMark .cand { fill:rgba(255,255,255,0.01); stroke:#2e75b6; stroke-width:3; stroke-dasharray:6 4; vector-effect:non-scaling-stroke; pointer-events:auto; cursor:pointer; }
  #colPrevMark .cand:hover { fill:rgba(46,117,182,0.14); }
  #colPrevMark .cand.cur { stroke-width:5; stroke-dasharray:none; fill:rgba(46,117,182,0.2); }
  #colPrevMark text.candNo { fill:#2e75b6; font-weight:bold; pointer-events:none; }
  /* 수집 그룹 카드 */
  /* 수정 창의 묶음: 테두리 상자, 머리줄(제목 · 설명 · 오른쪽 끝 단추), 안쪽 하위 묶음은 점선으로 나눈다 */
  #colDlg .csec { border:1px solid var(--line2); border-radius:var(--r-lg); padding:var(--sp-4) var(--sp-5); margin:0 0 var(--sp-5); background:var(--panel); }
  #colDlg .csh { display:flex; align-items:center; flex-wrap:wrap; gap:var(--sp-3) var(--sp-4); margin:0 0 var(--sp-4); }
  #colDlg .csh h3, #colDlg .csh h4 { margin:0; font-size:var(--fs-md); }
  #colDlg .csh h4 { color:var(--sub); }
  #colDlg .csh .hint { color:var(--sub); font-size:var(--fs-sm); }
  #colDlg .csh .acts { display:flex; align-items:center; gap:var(--sp-3); margin-left:auto; }
  #colDlg .csub { margin-top:var(--sp-4); padding-top:var(--sp-4); border-top:1px dashed var(--line2); }
  #colDlg .cgrid { margin-bottom:0; }
  #colGroups.cards li.phd { grid-column:1 / -1; display:flex; align-items:center; gap:var(--sp-4); border:0; border-radius:var(--r-sm); padding:var(--sp-3) var(--sp-5); margin-top:var(--sp-5); background:var(--process-band); color:var(--ink); font-weight:bold; font-size:var(--fs-lg); }
  #colGroups.cards li.phd:first-child { margin-top:0; }
  #colGroups.cards li.phd .n { color:var(--ink2); font-weight:normal; font-size:var(--fs-sm); flex:1 1 auto; }
  #colGroups.cards li.inp { border-left:var(--bar-w) solid var(--process-band); margin-left:var(--sp-5); }   /* 공정 안의 카드(2026-12-03) */
  #colGroups.cards li .gp { font-size:var(--fs-xs); padding:0 var(--sp-3); border-radius:var(--r-lg); background:var(--process-band); color:var(--ink); white-space:nowrap; }
  /* 설비 이미지 창: 가벼운 목록(옅은 줄 구분선, 글자 단추. 2026-11-27 사용자 요청: 테두리 상자와 단추가 투박하다) */
  #picDlg { width:min(560px, calc(100vw - 24px)); }
  /* 표준연계 창(2026-11-30): 왼쪽 목록 1, 오른쪽 미리 보기 2. 목록은 한 행에 하나(사진, 명칭, 표시, 빼기) */
  #stdDlg { width:min(1280px, calc(100vw - 24px)); height:calc(100vh - 24px); }
  #stdDlg .stdWrap { flex:1 1 auto; min-height:0; display:grid; grid-template-columns:minmax(320px, 1fr) 2fr; }
  #stdDlg .stdLeft { overflow:auto; padding:var(--sp-5) var(--sp-6); border-right:1px solid var(--line2); }
  #stdDlg .csh { display:flex; align-items:center; flex-wrap:wrap; gap:var(--sp-2) var(--sp-3); margin:var(--sp-4) 0 var(--sp-3); }
  #stdDlg .csh h3 { margin:0; font-size:var(--fs-md); }
  #stdDlg .csh .acts { margin-left:auto; }
  #stdDlg .csh .acts button { height:var(--h-xs); padding:0 var(--sp-3); font-size:var(--fs-sm); }
  #stdDlg .csh .hint { flex-basis:100%; color:var(--sub); font-size:var(--fs-sm); }
  .stdRows { list-style:none; margin:0; padding:0; }
  .stdRows li { display:flex; align-items:center; gap:var(--sp-3); padding:var(--sp-2) var(--sp-2); border-bottom:1px solid var(--line2); background:var(--panel); }
  .stdRows li.over-top { box-shadow:inset 0 2px 0 var(--accent); }                          /* 끌어 놓을 자리(dragReorder) */
  .stdRows li.over-bottom { box-shadow:inset 0 -2px 0 var(--accent); }
  .stdRows li .uth { width:32px; height:22px; object-fit:contain; flex:none; }
  /* 사진이 없을 때 글자: 사진과 같은 크기의 칸 안에 한 줄로(2026-11-30: 글자가 세로로 넘쳐 다음 줄과 겹쳤다) */
  .stdRows li .uth.none { display:inline-flex; align-items:center; justify-content:center; width:32px; height:22px; box-sizing:border-box; overflow:hidden;
    white-space:nowrap; font-size:10px; color:var(--mute); border:1px dashed var(--line2); border-radius:var(--r-sm); background:var(--panel2); }
  .stdRows li .nm { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  #stdChain li { cursor:grab; }
  #stdChain li .nm { cursor:pointer; color:var(--accent); }
  .stdRows li select { height:var(--h-xs); font-size:var(--fs-sm); flex:none; }
  .stdRows li button { height:var(--h-xs); border:0; background:none; color:var(--sub); padding:0 var(--sp-2); flex:none; }
  .stdRows li button:hover { background:var(--hover); }
  .stdRows li.empty { color:var(--mute); cursor:default; }
  #stdDlg .stdRight { display:flex; min-height:0; padding:var(--sp-4); background:var(--bg); }
  #stdPrevBox { flex:1 1 auto; overflow:auto; background:#fff; border:1px solid var(--line2); border-radius:var(--r-sm); cursor:grab; display:flex; }
  #stdPrevBox.panning { cursor:grabbing; }
  #stdPrev { margin:auto; flex:none; user-select:none; }
  #picDlg #colPics { margin:0; padding:0; border:0; max-height:60vh; overflow:auto; }
  #picDlg #colPics li { display:flex; align-items:center; gap:var(--sp-4); padding:var(--sp-3) var(--sp-2); border:0; border-bottom:1px solid var(--line2); background:none; }
  #picDlg #colPics li:last-child { border-bottom:0; }
  #picDlg #colPics li.cat { padding:var(--sp-4) var(--sp-2) var(--sp-2); border-bottom:2px solid var(--line2); font-weight:bold; color:var(--sub); font-size:var(--fs-sm); }
  #picDlg #colPics li > span { flex:1 1 auto; }
  #picDlg #colPics li small { color:var(--sub); font-size:var(--fs-sm); }
  #picDlg #colPics li.nopic small { color:var(--mute); }
  #picDlg #colPics li .thumb.none { display:block; flex:0 0 auto; width:72px; height:48px; border:1px dashed var(--line); border-radius:var(--r-sm); }
  #picDlg #colPics li img.thumb { width:72px; height:48px; object-fit:contain; background:var(--paper); border:1px solid var(--line2); border-radius:var(--r-sm); }
  #picDlg #colPics li button { height:var(--h-sm); border:0; background:none; color:var(--accent); padding:0 var(--sp-3); }
  #picDlg #colPics li button:hover { background:var(--hover); }
  #colGroups.cards { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:var(--sp-3); padding:var(--sp-2) 0; }
  #colGroups.cards li { display:block; border:1px solid var(--line2); border-radius:var(--r-sm); padding:var(--sp-2) var(--sp-3); background:var(--panel); }
  #colGroups.cards li .gt { font-weight:600; font-size:var(--fs-md); display:flex; align-items:center; gap:var(--sp-2); line-height:1.35; }
  #colGroups.cards li .gt > span:nth-child(3) { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
  #colGroups.cards li span { flex:0 0 auto; }                 /* 목록(ul.rows)의 늘어나는 span 규칙을 끈다 */
  #colGroups.cards li .gt > span:nth-child(3) { flex:1 1 auto; }   /* 제목이 남는 폭을 쓰고 수정·삭제는 오른쪽 끝 */
  /* HW 구성도의 그룹 카드: 첫 줄 그룹 번호·신규/기존, 아래에 든 설비를 한 줄에 하나씩 작은 글씨로(2026-12-02) */
  #colGroups.cards li .geqs { margin:var(--sp-1) 0 0 var(--sp-2); font-size:var(--fs-sm); line-height:1.4; }
  #colGroups.cards li .geqs > div { overflow-wrap:anywhere; }
  #colGroups.cards li .gn { font-size:var(--fs-xs); padding:0 var(--sp-3); border-radius:var(--r-lg); background:var(--ink); color:var(--on-ink); font-weight:700; white-space:nowrap; }
  #colGroups.cards li .gk { font-size:var(--fs-xs); padding:0 var(--sp-3); border-radius:var(--r-lg); color:var(--on-accent); }
  #colGroups.cards li .gl { font-size:var(--fs-xs); color:var(--sub); margin:var(--sp-1) 0 0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  #colGroups.cards li .ga { display:flex; gap:0; margin-left:auto; flex:none; }
  #colGroups.cards li .ga button { height:var(--h-xs); padding:0 var(--sp-3); border:0; background:none; color:var(--accent); font-size:var(--fs-sm); font-weight:normal; }
  #colGroups.cards li .ga button.danger { color:var(--bad, #b42318); }
  #colGroups.cards li .ga button:hover { background:var(--hover); }
  .cgrid .chips .tag[draggable=true] { cursor:grab; }
  .cgrid .chips .tag.over-top { box-shadow:inset 0 2px 0 var(--accent); }                   /* 끌어 놓을 자리(dragReorder) */
  .cgrid .chips .tag.over-bottom { box-shadow:inset 0 -2px 0 var(--accent); }
  .cgrid .chips .tag.over-left { box-shadow:inset 2px 0 0 var(--accent); }
  .cgrid .chips .tag.over-right { box-shadow:inset -2px 0 0 var(--accent); }
  .cgrid .chips .tag.dragging, .stdRows li.dragging, #locList li.dragging, #procList li.dragging { opacity:0.4; }
  /* 상위 시스템: 한 행에 하나(사진·이름·×), 끝에 추가 칸(2026-11-30) */
  /* 연결 기기도 한 행에 하나(사진, 명칭, 붙일 곳, 빼기). 2026-11-30: 붙일 곳을 단추 글자에 붙이니 한 줄을 넘어 가로 스크롤이 생겼다 */
  #colUpperChips, #colOfficeChips { flex-direction:column; align-items:stretch; flex-wrap:nowrap; }
  #colUpperChips .tag, #colOfficeChips .tag { display:flex; align-items:center; gap:var(--sp-3); line-height:22px; border-radius:var(--r-sm); padding:0 var(--sp-2) 0 var(--sp-2); cursor:pointer; min-width:0; }
  #colUpperChips .tag .uth, #colOfficeChips .tag .uth { order:-1; flex:none; width:30px; height:20px; object-fit:contain; background:var(--panel); border-radius:var(--r-sm); }
  #colOfficeChips .tag { white-space:nowrap; }      /* 명칭은 한 줄(붙일 곳이 길면 붙일 곳을 줄여 보인다) */
  #colOfficeChips .tag .where { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--sub); font-size:var(--fs-sm); }
  #colUpperChips .tag button, #colOfficeChips .tag button { margin-left:auto; flex:none; }
  #colUpperChips select, #colUpperChips input, #colOfficeChips select, #colOfficeChips input { width:100%; }
  .cgrid { display:grid; grid-template-columns:110px 1fr; gap:var(--sp-3) var(--sp-4); align-items:center; margin-bottom:var(--sp-4); }
  .cgrid > label { color:var(--sub); font-size:var(--fs-md); }
  .cgrid input, .cgrid select, .cgrid textarea { width:100%; height:var(--h-sm); padding:0 var(--sp-3); border:1px solid var(--line); border-radius:var(--r-sm); font:inherit; }
  .cgrid textarea { height:130px; padding:var(--sp-3); resize:vertical; }
  .cgrid .ticks { display:flex; flex-wrap:wrap; gap:var(--sp-2) var(--sp-5); }
  .cgrid .ticks label { display:inline-flex; align-items:center; gap:var(--sp-2); font-size:var(--fs-md); }
  /* 선택 상자 + 직접 입력(combo), 골라서 더하는 목록(chips)(2026-11-24 사용자 요청) */
  .cgrid .combo { display:flex; gap:var(--sp-3); }
  .cgrid .combo select { width:auto; min-width:140px; flex:0 0 auto; }
  .cgrid .chips { display:flex; flex-wrap:wrap; align-items:center; gap:var(--sp-2) var(--sp-3); }
  .cgrid .chips .tag { display:inline-flex; align-items:center; gap:var(--sp-1); padding:0 var(--sp-2) 0 var(--sp-4); line-height:22px; border:1px solid var(--line); border-radius:var(--r-pill); font-size:var(--fs-md); background:var(--panel2); }
  .cgrid .chips .tag { flex:0 0 auto; }
  .cgrid .chips .tag button { border:0; background:none; padding:0 var(--sp-2); height:20px; min-width:0; width:auto; cursor:pointer; color:var(--sub); }
  .cgrid .chips select, .cgrid .chips input { width:auto; min-width:120px; }
  .cgrid .ticks input { width:auto; height:auto; }
  #colForm { border:1px solid var(--line2); border-radius:var(--r); padding:var(--sp-4); margin:var(--sp-4) 0; background:var(--panel2); }
  #cgDlg { width:min(600px, calc(100vw - 24px)); margin:auto auto auto 32px; }      /* 왼쪽에 띄워 오른쪽 미리 보기가 보이게 */
  #cgDlg::backdrop { background:rgba(0,0,0,0.06); }
  #cgDlg #colForm { border:0; margin:0; padding:0; background:none; }
  #cgDlg .cgrid .pair { display:flex; gap:var(--sp-3); }
  #cgDlg .cgrid .pair select:first-child { flex:1 1 auto; min-width:0; }
  /* 그룹 칸 너비 맞춤(2026-12-01 사용자 요청: 칸 너비가 제각각이었다). 선택 상자와 직접 입력 칸은 반씩, 직접 입력 칸이 숨으면 선택 상자가 줄 전체.
     대상 설비의 '추가…'는 항목 단추 뒤 남은 너비를 채운다 */
  #cgDlg .cgrid .combo select, #cgDlg .cgrid .combo input { flex:1 1 0; min-width:0; width:auto; }
  #cgDlg .cgrid .chips select { flex:1 1 160px; }
  #cgDlg .cgrid .pair #cgKind { flex:0 0 96px; width:96px; }
  #cgDlg .cgrid .plcRow { display:grid; grid-template-columns:auto minmax(0, 1fr) minmax(0, 1fr); gap:var(--sp-3); align-items:center; }   /* PLC 한 줄 세 칸(2026-12-03) */
  #cgDlg .cgrid .plcRow .sub { display:flex; align-items:center; gap:var(--sp-2); min-width:0; }
  #cgDlg .cgrid .plcRow .sub > span { flex:none; color:var(--sub); font-size:var(--fs-sm); white-space:nowrap; }
  #cgDlg .cgrid .plcRow .sub .combo { display:flex; flex:1 1 auto; min-width:0; gap:var(--sp-2); }
  #colForm .foot { padding:var(--sp-4) 0 0; border-top:0; background:none; }

  /* ---- 작은 화면(1366×768 등): 패널을 좁히고 요약 줄의 덧붙임 글자를 줄인다 ---- */
  @media (max-width:1500px) {
    :root { --w-left:232px; --w-side:304px; }
    ul.rows2 li { padding-inline:var(--sp-4); }                      /* 좁아진 왼쪽 패널에서도 목록 안 단추가 한 줄에 들어가게 */
    ul.rows2 .acts button, ul.rows2 .acts a.btn, ul.rows2 .acts label.btn { padding:0 var(--sp-2); }
    .stat { padding:0 var(--sp-4); }
    .stat .d { display:none; }
    #tools { column-gap:var(--sp-2); }
    #tools button { padding:0 var(--sp-3); }
    #tools label.rng input { width:72px; }
    #style, #addEl, #stdBtn { margin-left:0; }
  }
  @media (max-width:1200px) {
    .sumCo span, .stat svg { display:none; }
  }
  @media (max-height:720px) {
    :root { --bar-h:36px; }
    #listBox > .hint { display:none; }
  }
</style>
