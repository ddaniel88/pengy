# Builds the test project (test/) and runs it in the ESP32 QEMU emulator, without a board.
#
#   .\tools\run_tests_qemu.ps1
#
# QEMU is installed once:
#   python $env:IDF_PATH\tools\idf_tools.py install qemu-xtensa
param(
    [int]$TimeoutSec = 90,
    [string]$IdfActivate = "C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1"
)
$ErrorActionPreference = "Stop"

if (-not $env:IDF_PATH) { . $IdfActivate *> $null }
$root = Split-Path $PSScriptRoot -Parent
Set-Location (Join-Path $root "test")

idf.py -B build-esp32 -DIDF_TARGET=esp32 -DSDKCONFIG=build-esp32/sdkconfig build
if ($LASTEXITCODE) { exit $LASTEXITCODE }

Set-Location build-esp32
python -m esptool --chip esp32 merge_bin --fill-flash-size 4MB -o qemu_flash.bin "@flash_args" | Out-Null

$toolsDir = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { "C:\Espressif\tools" }
$qemu = Get-ChildItem $toolsDir -Recurse -Filter "qemu-system-xtensa.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $qemu) { throw "QEMU is not installed: python $env:IDF_PATH\tools\idf_tools.py install qemu-xtensa" }

Remove-Item qemu_out.txt -ErrorAction SilentlyContinue
$qemuArgs = "-nographic -machine esp32 -m 4M -drive file=qemu_flash.bin,if=mtd,format=raw -serial file:qemu_out.txt -monitor none"
$proc = Start-Process $qemu.FullName -ArgumentList $qemuArgs -PassThru -WindowStyle Hidden

$deadline = (Get-Date).AddSeconds($TimeoutSec)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 1
    if ((Test-Path qemu_out.txt) -and (Select-String -Path qemu_out.txt -Pattern "PENGY_TESTS_DONE" -Quiet)) { break }
}
Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue

Select-String -Path qemu_out.txt -Pattern ":PASS|:FAIL|Tests .* Failures|PENGY_TESTS_DONE" | ForEach-Object { $_.Line }
if (Select-String -Path qemu_out.txt -Pattern "PENGY_TESTS_DONE failures=0" -Quiet) {
    Write-Host "ALL TESTS PASS"
    exit 0
}
Write-Host "TESTS FAILED (or did not finish in time) - see test/build-esp32/qemu_out.txt"
exit 1
