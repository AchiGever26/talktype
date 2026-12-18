$exe = "$env:LOCALAPPDATA\Programs\TalkType\TalkType.exe"
"Installed file version: " + (Get-Item $exe).VersionInfo.FileVersion
$p = Get-Process TalkType -ErrorAction SilentlyContinue
if ($null -eq $p) {
    Start-Process $exe
    Start-Sleep 5
    $p = Get-Process TalkType -ErrorAction SilentlyContinue
    "Was not running - started it now."
}
$p | Select-Object Id, StartTime, Path | Format-List
