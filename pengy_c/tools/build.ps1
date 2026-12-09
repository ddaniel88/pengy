# Build / flash / monitor for a single board.
#
#   .\tools\build.ps1 -Target esp32s3                              # build only
#   .\tools\build.ps1 -Target esp32s3 -Port COM12 -Flash            # everything: bootloader, partitions, app, config
#   .\tools\build.ps1 -Target esp32s3 -Port COM12 -Erase -Flash     # first install: wipe the whole chip, then everything
#   .\tools\build.ps1 -Target esp32s3 -Port COM12 -AppOnly          # application only, config stays
#   .\tools\build.ps1 -Target esp32 -Port COM5 -Monitor             # serial log
#
# Step-by-step guide (Serbian): docs/UPUTSTVO_BUILD_I_UPIS.md
# After config/device/config.json is added or deleted, the script runs reconfigure on its own.
param(
    [ValidateSet("esp32s3", "esp32")][string]$Target = "esp32s3",
    [string]$Port,
    [switch]$Flash,
    [switch]$Erase,
    [switch]$AppOnly,
    [switch]$Monitor,
    [switch]$Reconfigure,
    [switch]$Force,
    [int]$Baud = 0,
    [string]$IdfActivate = "C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1"
)
$ErrorActionPreference = "Stop"

if (-not $env:IDF_PATH) {
    if (-not (Test-Path $IdfActivate)) {
        throw "ESP-IDF activation script not found: $IdfActivate (install ESP-IDF or pass -IdfActivate <path>)"
    }
    . $IdfActivate *> $null
}
Set-Location (Split-Path $PSScriptRoot -Parent)

$build = "build-$Target"
$common = @("-B", $build, "-DIDF_TARGET=$Target", "-DSDKCONFIG=$build/sdkconfig")
# Flash speed: default 460800; -Baud 115200 helps with long or poor USB cables.
$speed = @()
if ($Baud -gt 0) {
    $speed = @("-b", "$Baud")
}

if (($Flash -or $AppOnly -or $Monitor -or $Erase) -and -not $Port) {
    throw "Specify -Port COMx (list ports with .\tools\ports.ps1)"
}
if ($Erase -and -not $Flash) {
    throw "-Erase wipes the whole chip and must be used together with -Flash"
}
if ($Flash -and $AppOnly) {
    throw "Use either -Flash (everything) or -AppOnly (application only), not both"
}

# If config/device/config.json was added or removed since the last configuration,
# CMake has to decide again whether to build storage.bin.
$flashArgs = "$build/flash_args"
if (Test-Path $flashArgs) {
    $hasConfig = Test-Path "config/device/config.json"
    $hasStorage = [bool](Select-String -Path $flashArgs -Pattern "storage.bin" -Quiet)
    if ($hasConfig -ne $hasStorage) {
        $Reconfigure = $true
    }
}

if ($Reconfigure) {
    idf.py @common reconfigure
    if ($LASTEXITCODE) {
        exit $LASTEXITCODE
    }
}
idf.py @common build
if ($LASTEXITCODE) {
    exit $LASTEXITCODE
}

if ($Flash -and -not (Test-Path "config/device/config.json")) {
    Write-Warning "No config/device/config.json: flashing firmware WITHOUT configuration."
}

if ($Erase) {
    Write-Host ""
    Write-Host "-Erase deletes EVERYTHING on the board on $Port (MicroPython, files, config, OTA state)." -ForegroundColor Yellow
    if (-not $Force) {
        $answer = Read-Host "Type YES to continue"
        if ($answer -ne "YES") {
            Write-Host "Cancelled, nothing was written."
            exit 1
        }
    }
    idf.py @common -p $Port @speed erase-flash
    if ($LASTEXITCODE) {
        exit $LASTEXITCODE
    }
}

if ($Flash) {
    idf.py @common -p $Port @speed flash
    if ($LASTEXITCODE) {
        exit $LASTEXITCODE
    }
}

if ($AppOnly) {
    # app-flash always writes to ota_0. After an OTA update the board may be running
    # from ota_1, so the OTA selection is cleared first; otherwise the new app would
    # be written but the bootloader would keep starting the old one.
    idf.py @common -p $Port @speed erase-otadata
    if ($LASTEXITCODE) {
        exit $LASTEXITCODE
    }
    idf.py @common -p $Port @speed app-flash
    if ($LASTEXITCODE) {
        exit $LASTEXITCODE
    }
}

if ($Monitor) {
    Write-Host "Serial monitor: press Ctrl+] to exit." -ForegroundColor Cyan
    idf.py @common -p $Port monitor
}
