$ErrorActionPreference = 'Stop'
$demoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $demoRoot
$freebuffExe = Join-Path $env:USERPROFILE '.config\manicode\freebuff.exe'
if (-not (Test-Path -LiteralPath $freebuffExe)) {
    $freebuffExe = (Get-Command freebuff -ErrorAction Stop).Source
}
& $freebuffExe
