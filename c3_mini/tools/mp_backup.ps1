# Copies every file from a MicroPython board to a local folder (backup).
# Nothing on the board is changed. At the end the board is restarted so Pengy runs again.
#
#   .\tools\mp_backup.ps1 -Port COM12
#   .\tools\mp_backup.ps1 -Port COM12 -Destination D:\backup\rico
#   .\tools\mp_backup.ps1 -Port COM12 -NoReset
#
# Default destination: deploy\backup_<port>_<date>_<time>  (deploy\ is ignored by Git).
# The backup contains config.json with Wi-Fi and MQTT passwords: do not share or commit it.
#
# Step-by-step guide (Serbian): docs/UPUTSTVO_PRENOS_MICROPYTHON.md
param(
    [Parameter(Mandatory = $true)][string]$Port,
    [string]$Destination,
    [switch]$NoReset
)
$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
if (-not $Destination) {
    $stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
    $Destination = Join-Path $root "deploy\backup_$($Port.ToUpper())_$stamp"
}
New-Item -ItemType Directory -Force $Destination | Out-Null
$Destination = (Resolve-Path $Destination).Path

# Small helper programs that run ON THE BOARD (mpremote "run" sends them over USB).
# Pengy's watchdog restarts the board if it is not fed for 120 s; while mpremote
# holds the board, Pengy does not feed it, so the helpers feed it between steps.
$helperDir = Join-Path $env:TEMP "pengy_mp_tools"
New-Item -ItemType Directory -Force $helperDir | Out-Null
$feedScript = Join-Path $helperDir "wdt_feed.py"
$listScript = Join-Path $helperDir "list_files.py"
@(
    "import machine",
    "machine.WDT(timeout=120000).feed()"
) | Set-Content -Encoding ascii $feedScript
@(
    "import os",
    "import machine",
    "machine.WDT(timeout=120000).feed()",
    "",
    "def walk(path):",
    "    for entry in os.ilistdir(path):",
    "        full = path.rstrip('/') + '/' + entry[0]",
    "        if entry[1] & 0x4000:",
    "            walk(full)",
    "        else:",
    "            print('PENGY_FILE:' + full)",
    "",
    "walk('/')",
    "print('PENGY_LIST_DONE')"
) | Set-Content -Encoding ascii $listScript

Write-Host "Reading the file list from the board on $Port ..." -ForegroundColor Cyan
# "resume" = do not soft-reset the board first (a soft reset would run boot.py).
$output = python -m mpremote connect $Port resume run $listScript
if ($LASTEXITCODE) {
    throw "mpremote could not talk to the board on $Port (wrong port, port busy, or not MicroPython?)"
}
if (-not ($output -match "PENGY_LIST_DONE")) {
    throw "The file list did not finish. Output was:`n$($output -join "`n")"
}
$files = @($output | Where-Object { $_ -like "PENGY_FILE:*" } | ForEach-Object { $_.Substring(11).Trim() })
Write-Host "Files on the board: $($files.Count)"

# One mpremote session for all files, with a watchdog feed every 10 files.
$mpArgs = @("-m", "mpremote", "connect", $Port, "resume", "run", $feedScript)
$count = 0
foreach ($remote in $files) {
    $local = Join-Path $Destination ($remote.TrimStart("/") -replace "/", "\")
    $localDir = Split-Path $local -Parent
    if (-not (Test-Path $localDir)) {
        New-Item -ItemType Directory -Force $localDir | Out-Null
    }
    $mpArgs += @("+", "cp", ":$remote", $local)
    $count++
    if ($count % 10 -eq 0) {
        $mpArgs += @("+", "run", $feedScript)
    }
}
if (-not $NoReset) {
    $mpArgs += @("+", "reset")
}

Write-Host "Copying to $Destination ..." -ForegroundColor Cyan
& python @mpArgs
if ($LASTEXITCODE) {
    throw "Copying failed (exit code $LASTEXITCODE). Run the script again; it starts a fresh backup folder."
}

$copied = @(Get-ChildItem -Recurse -File $Destination).Count
if ($copied -ne $files.Count) {
    throw "Only $copied of $($files.Count) files arrived in $Destination"
}
Write-Host ""
Write-Host "Backup OK: $copied files in $Destination" -ForegroundColor Green
Write-Host "It contains config.json with passwords: keep it private, do not commit it."
if ($NoReset) {
    Write-Host "The board was not restarted. Pengy is stopped; its watchdog restarts the board in about 2 minutes."
}
