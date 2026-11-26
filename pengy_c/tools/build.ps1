# Build / flash / monitor for a single board.
#
#   .\tools\build.ps1 -Target esp32s3                       # build only
#   .\tools\build.ps1 -Target esp32s3 -Port COM12 -Flash     # everything: bootloader, partitions, app, config
#   .\tools\build.ps1 -Target esp32s3 -Port COM12 -AppOnly   # application only, config stays
#   .\tools\build.ps1 -Target esp32 -Port COM5 -Monitor      # serial log
#
# After config/device/config.json is added or deleted, the script runs reconfigure on its own.
param(
    [ValidateSet("esp32s3", "esp32")][string]$Target = "esp32s3",
    [string]$Port,
    [switch]$Flash,
    [switch]$AppOnly,
    [switch]$Monitor,
    [switch]$Reconfigure,
    [string]$IdfActivate = "C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1"
)
$ErrorActionPreference = "Stop"

if (-not $env:IDF_PATH) { . $IdfActivate *> $null }
Set-Location (Split-Path $PSScriptRoot -Parent)

$build = "build-$Target"
$common = @("-B", $build, "-DIDF_TARGET=$Target", "-DSDKCONFIG=$build/sdkconfig")

if (($Flash -or $AppOnly -or $Monitor) -and -not $Port) { throw "Specify -Port COMx" }

# If config/device/config.json was added or removed since the last configuration,
# CMake has to decide again whether to build storage.bin.
$flashArgs = "$build/flash_args"
if (Test-Path $flashArgs) {
    $hasConfig = Test-Path "config/device/config.json"
    $hasStorage = [bool](Select-String -Path $flashArgs -Pattern "storage.bin" -Quiet)
    if ($hasConfig -ne $hasStorage) { $Reconfigure = $true }
}

if ($Reconfigure) { idf.py @common reconfigure; if ($LASTEXITCODE) { exit $LASTEXITCODE } }
idf.py @common build
if ($LASTEXITCODE) { exit $LASTEXITCODE }

if ($Flash -and -not (Test-Path "config/device/config.json")) {
    Write-Warning "No config/device/config.json: flashing firmware WITHOUT configuration."
}
if ($Flash) { idf.py @common -p $Port flash; if ($LASTEXITCODE) { exit $LASTEXITCODE } }
if ($AppOnly) { idf.py @common -p $Port app-flash; if ($LASTEXITCODE) { exit $LASTEXITCODE } }
if ($Monitor) { idf.py @common -p $Port monitor }
