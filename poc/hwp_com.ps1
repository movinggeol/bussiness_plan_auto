# Hancom HWP COM helper (run with 32-bit PowerShell: C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe)
# Kept ASCII-only because Windows PowerShell 5.1 reads BOM-less scripts as ANSI.
# Usage:
#   convert : -Action convert -In <src> -Out <dst> -Format HWPX|PDF|HWP
#   fields  : -Action fields  -In <src>            (prints field list and values)
#   mkfield : -Action mkfield -In <dummy> -Out <dst.hwpx>  (new doc with one click-here field)
param(
    [Parameter(Mandatory=$true)][string]$Action,
    [Parameter(Mandatory=$true)][string]$In,
    [string]$Out,
    [string]$Format = "HWPX"
)
$ErrorActionPreference = "Stop"
$hwp = New-Object -ComObject HWPFrame.HwpObject
try {
    # Security approval module: value name under HKCU\Software\HNC\HwpAutomation\Modules
    $reg = $hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModuleExample")
    Write-Output "REGISTER=$reg"
    if (-not $reg) { exit 5 }
    try { $hwp.XHwpWindows.Item(0).Visible = $false } catch {}
    if ($Action -eq "mkfield") {
        $act = $hwp.CreateAction("InsertText"); $set = $act.CreateSet(); $act.GetDefault($set)
        $set.SetItem("Text", "unit price: "); $act.Execute($set) | Out-Null
        $mk = $hwp.CreateField("click here", "eq memo", "eq.collector.price")
        $hwp.PutFieldText("eq.collector.price", "2,500")
        $set.SetItem("Text", " (thousand won)"); $act.Execute($set) | Out-Null
        Write-Output "CREATE=$mk FIELDS=$($hwp.GetFieldList(0,0))"
        $saved = $hwp.SaveAs($Out, "HWPX", "")
        Write-Output "SAVE=$saved"
        exit 0
    }
    $srcFmt = if ($In.ToLower().EndsWith(".hwpx")) { "HWPX" } else { "HWP" }
    $opened = $hwp.Open($In, $srcFmt, "forceopen:true;suspendpassword:true")
    Write-Output "OPEN=$opened PAGES=$($hwp.PageCount)"
    if (-not $opened) { exit 2 }
    switch ($Action) {
        "convert" {
            $saved = $hwp.SaveAs($Out, $Format, "")
            Write-Output "SAVE=$saved"
            if (-not $saved) { exit 3 }
        }
        "fields" {
            $list = $hwp.GetFieldList(0, 0)
            Write-Output "FIELDS=$list"
            if ($list) {
                foreach ($f in ($list -split [char]2)) {
                    Write-Output ("FIELD[" + $f + "]=" + $hwp.GetFieldText($f))
                }
            }
        }
        default { Write-Output "unknown action"; exit 4 }
    }
}
finally {
    try { $hwp.Clear(1) } catch {}
    try { $hwp.Quit() } catch {}
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($hwp) | Out-Null
}
