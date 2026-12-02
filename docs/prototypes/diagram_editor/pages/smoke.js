// 그리기 확인(원래 _smoke.html 의 인라인 스크립트). 함께 묶는 순서: shared.js, 이 파일
const q = new URLSearchParams(location.search);
const S = q.get("blank") ? P.blank() : P.sample();
P.S = S;
const geo = q.get("b") === "collect" ? P.layoutCollect(S, { slots: !!q.get("edit") }) : P.layoutHW(S, { slots: !!q.get("edit") });
const svg = document.getElementById("a");
(q.get("b") === "collect" ? P.drawCollect : P.drawHW)(svg, geo, { edit: !!q.get("edit") });
svg.setAttribute("width", q.get("w") || 760); svg.setAttribute("height", (q.get("w") || 760) * geo.h / geo.w);
P.svg = svg; window.GEO = geo;
