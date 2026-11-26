# PowerPoint 로 슬라이드 한 장을 PNG 로 만든다(ppt_import.slide_png, "Claude로 읽기"에서만 쓴다). 출력: OK=1 또는 오류.
param([string]$In, [int]$Index, [string]$Out)
$ErrorActionPreference = "Stop"
$app = New-Object -ComObject PowerPoint.Application
try {
  $p = $app.Presentations.Open($In, $true, $false, $false)
  try { $p.Slides($Index).Export($Out, "PNG", 1600, 900); "OK=1" } finally { $p.Close() }
} finally { $app.Quit() }
