# Copies the Pengy MicroPython code (this c3_mini folder) to a board that already has MicroPython.
#
# Copied:                    root *.py and *.html files, *.py files from boards, net, ota,
#                            sensors, umqtt, uploader.
# Copied only with -Config:  config.json (device settings and passwords), from the file you name.
# Never copied:              ota_state.json, ota_manifest.json (OTA state of the board),
#                            the repository's own config.json, tests, tools, docs, deploy.
#
#   .\tools\mp_upload.ps1 -Port COM12                                         # code only, config on the board stays
#   .\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json          # code + this config
#   .\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json -ConfigOnly
#   .\tools\mp_upload.ps1 -Port COM12 -NoReset                                # do not restart at the end
#
# Unlike tools/upload.ps1 this script does not overwrite config.json, ota_state.json
# and ota_manifest.json on the board with the files from the repository.
#
# Step-by-step guide (Serbian): docs/UPUTSTVO_PRENOS_MICROPYTHON.md
param(
    [Parameter(Mandatory = $true)][string]$Port,
    [string]$Config,
    [switch]$ConfigOnly,
    [switch]$NoReset,
    [int]$FilesPerStep = 8
)
$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

$folders = @("boards", "net", "ota", "sensors", "umqtt", "uploader")

if ($ConfigOnly -and -not $Config) {
    throw "-ConfigOnly needs -Config <path to config.json>"
}

# Check the config before touching the board: a JSON syntax error would leave
# the board without a working configuration.
if ($Config) {
    if (-not (Test-Path $Config)) {
        throw "Config file not found: $Config"
    }
    $Config = (Resolve-Path $Config).Path
    try {
        $parsed = Get-Content $Config -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    catch {
        throw "Config file is not valid JSON: $Config`n$($_.Exception.Message)"
    }
    $uid = $parsed.device.uid
    $ssid = $parsed.wifi.ssid
    if (-not $uid) {
        throw "Config has no device.uid: $Config"
    }
    Write-Host "Config      : $Config"
    Write-Host "  device.uid: $uid"
    Write-Host "  wifi.ssid : $ssid"
}

# Small helper programs that run ON THE BOARD (mpremote "run" sends them over USB).
# Pengy's watchdog restarts the board if it is not fed for 120 s; while mpremote
# holds the board, Pengy does not feed it, so the helpers feed it between steps.
$helperDir = Join-Path $env:TEMP "pengy_mp_tools"
New-Item -ItemType Directory -Force $helperDir | Out-Null
$feedScript = Join-Path $helperDir "wdt_feed.py"
$prepareScript = Join-Path $helperDir "prepare_dirs.py"
@(
    "import machine",
    "machine.WDT(timeout=120000).feed()"
) | Set-Content -Encoding ascii $feedScript
$folderList = ($folders | ForEach-Object { "'$_'" }) -join ", "
@(
    "import os",
    "import machine",
    "machine.WDT(timeout=120000).feed()",
    "for name in ($folderList):",
    "    try:",
    "        os.mkdir(name)",
    "    except OSError:",
    "        pass"
) | Set-Content -Encoding ascii $prepareScript

# Steps: each step copies files that go into the same folder on the board.
$steps = @()
if (-not $ConfigOnly) {
    foreach ($folder in $folders) {
        $sources = @(Get-ChildItem -File -Path $folder -Filter "*.py" | Sort-Object Name | ForEach-Object { "$folder/$($_.Name)" })
        for ($i = 0; $i -lt $sources.Count; $i += $FilesPerStep) {
            $last = [Math]::Min($i + $FilesPerStep, $sources.Count) - 1
            $steps += , @{ Target = ":$folder/"; Sources = @($sources[$i..$last]) }
        }
    }
    # Root files last, boot.py and main.py at the very end: if the copy stops halfway,
    # the board still starts the old main program with mostly new modules.
    $rootFiles = @(Get-ChildItem -File -Path . | Where-Object { $_.Extension -in @(".py", ".html") } | ForEach-Object { $_.Name })
    $startFiles = @(@("boot.py", "main.py") | Where-Object { $rootFiles -contains $_ })
    $otherFiles = @($rootFiles | Where-Object { $startFiles -notcontains $_ } | Sort-Object)
    for ($i = 0; $i -lt $otherFiles.Count; $i += $FilesPerStep) {
        $last = [Math]::Min($i + $FilesPerStep, $otherFiles.Count) - 1
        $steps += , @{ Target = ":"; Sources = @($otherFiles[$i..$last]) }
    }
    if ($startFiles.Count -gt 0) {
        $steps += , @{ Target = ":"; Sources = $startFiles }
    }
}

$fileCount = 0
foreach ($step in $steps) {
    $fileCount += $step.Sources.Count
}

# One mpremote session: prepare folders, then copy step by step with a watchdog feed before each step.
# "resume" = do not soft-reset the board first (a soft reset would run boot.py).
$mpArgs = @("-m", "mpremote", "connect", $Port, "resume", "run", $prepareScript)
foreach ($step in $steps) {
    $mpArgs += @("+", "run", $feedScript, "+", "cp") + $step.Sources + @($step.Target)
}
if ($Config) {
    $mpArgs += @("+", "run", $feedScript, "+", "cp", $Config, ":config.json")
}
if (-not $NoReset) {
    $mpArgs += @("+", "reset")
}

Write-Host ""
if ($ConfigOnly) {
    Write-Host "Copying only config.json to the board on $Port ..." -ForegroundColor Cyan
}
else {
    Write-Host "Copying $fileCount code files to the board on $Port ..." -ForegroundColor Cyan
    if (-not $Config) {
        Write-Host "config.json on the board is NOT changed."
    }
}
& python @mpArgs
if ($LASTEXITCODE) {
    Write-Host ""
    Write-Host "Copying failed (exit code $LASTEXITCODE). It is safe to run the script again." -ForegroundColor Red
    Write-Host "If it keeps failing: check the port with .\tools\mp_ports.ps1, close other programs that use it (Thonny, monitor)."
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Upload finished." -ForegroundColor Green
if ($NoReset) {
    Write-Host "The board was not restarted. Restart it with RESET or: python -m mpremote connect $Port reset"
}
else {
    Write-Host "The board is restarting. Watch the log with: .\tools\mp_repl.ps1 -Port $Port"
}
