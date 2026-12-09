# Erases the whole flash of an ESP32 board and writes the MicroPython firmware (.bin).
#
# This deletes EVERYTHING on the board: Pengy code, config.json, OTA state.
# Make a backup first:  .\tools\mp_backup.ps1 -Port COMx
# After this the board has a clean MicroPython; then copy Pengy with .\tools\mp_upload.ps1
#
#   .\tools\mp_flash_firmware.ps1 -Port COM12 -Chip esp32s3 -Firmware D:\fw\ESP32_GENERIC_S3-SPIRAM_OCT-20251209-v1.27.0.bin
#   .\tools\mp_flash_firmware.ps1 -Port COM5  -Chip esp32   -Firmware D:\fw\ESP32_GENERIC-20251209-v1.27.0.bin
#
# Step-by-step guide (Serbian): docs/UPUTSTVO_PRENOS_MICROPYTHON.md
param(
    [Parameter(Mandatory = $true)][string]$Port,
    [Parameter(Mandatory = $true)][ValidateSet("esp32s3", "esp32", "esp32c3")][string]$Chip,
    [Parameter(Mandatory = $true)][string]$Firmware,
    [int]$Baud = 460800,
    [switch]$Force
)
$ErrorActionPreference = "Stop"

if (-not (Test-Path $Firmware)) {
    throw "Firmware file not found: $Firmware"
}
$Firmware = (Resolve-Path $Firmware).Path
$fileName = Split-Path $Firmware -Leaf

# The classic ESP32 expects the firmware at 0x1000, newer chips at 0x0.
$offset = "0x0"
if ($Chip -eq "esp32") {
    $offset = "0x1000"
}

# Catch the most common mistake: a firmware file downloaded for a different chip.
$expectedPrefix = @{ "esp32s3" = "ESP32_GENERIC_S3"; "esp32" = "ESP32_GENERIC-"; "esp32c3" = "ESP32_C3" }
$warnings = @()
if ($fileName -notlike "$($expectedPrefix[$Chip])*") {
    $warnings += "File name '$fileName' does not start with '$($expectedPrefix[$Chip])' (expected for $Chip)."
}
if ($Chip -eq "esp32s3" -and $fileName -notlike "*SPIRAM_OCT*") {
    $warnings += "ESP32-S3 N16R8 (8 MB octal PSRAM) needs the SPIRAM_OCT variant."
}

# esptool v5 uses "erase-flash"/"write-flash", v4 uses "erase_flash"/"write_flash".
$versionText = python -m esptool version | Out-String
if ($LASTEXITCODE) {
    throw "esptool is not installed. Run: python -m pip install esptool"
}
$major = 4
$versionMatch = [regex]::Match($versionText, "v(\d+)\.")
if ($versionMatch.Success) {
    $major = [int]$versionMatch.Groups[1].Value
}
$eraseCommand = "erase_flash"
$writeCommand = "write_flash"
if ($major -ge 5) {
    $eraseCommand = "erase-flash"
    $writeCommand = "write-flash"
}

Write-Host ""
Write-Host "Board port : $Port"
Write-Host "Chip       : $Chip (firmware offset $offset)"
Write-Host "Firmware   : $Firmware"
Write-Host "esptool    : $($versionText.Trim().Split([Environment]::NewLine)[0])"
foreach ($warning in $warnings) {
    Write-Warning $warning
}
Write-Host ""
Write-Host "This deletes EVERYTHING on the board (Pengy code, config.json, OTA state)." -ForegroundColor Yellow
if (-not $Force) {
    $answer = Read-Host "Type YES to continue"
    if ($answer -ne "YES") {
        Write-Host "Cancelled, nothing was written."
        exit 1
    }
}

Write-Host ""
Write-Host "Step 1/2: erasing the whole flash..." -ForegroundColor Cyan
python -m esptool --chip $Chip --port $Port $eraseCommand
if ($LASTEXITCODE) {
    Write-Host "Erase failed. If it says 'Failed to connect': hold BOOT, press and release RESET (EN/RST), release BOOT, then run the script again." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Step 2/2: writing MicroPython..." -ForegroundColor Cyan
python -m esptool --chip $Chip --port $Port --baud $Baud $writeCommand -z $offset $Firmware
if ($LASTEXITCODE) {
    Write-Host "Write failed. Try again with a lower speed: -Baud 115200" -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "MicroPython is on the board." -ForegroundColor Green
Write-Host "Next: press RESET on the board (or unplug and plug it back), check it with"
Write-Host "  .\tools\mp_repl.ps1 -Port $Port"
Write-Host "and copy Pengy with"
Write-Host "  .\tools\mp_upload.ps1 -Port $Port -Config <path to config.json>"
