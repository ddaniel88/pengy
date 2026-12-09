# Lists serial (COM) ports and marks the ones that look like an ESP32 board.
#
#   .\tools\mp_ports.ps1
#
# Tip: run it once with the board unplugged and once plugged in; the new line is your board.
$ErrorActionPreference = "Stop"

# USB vendor IDs of the USB chips found on ESP32 boards.
$knownVendors = @{
    "303A" = "Espressif built-in USB (ESP32-S3 / C3)"
    "10C4" = "Silicon Labs CP210x USB-UART"
    "1A86" = "WCH CH340 / CH343 USB-UART"
    "0403" = "FTDI USB-UART"
}

$devices = @(Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match "\(COM\d+\)" })
if ($devices.Count -eq 0) {
    Write-Host "No COM ports found. Check the USB cable (it must be a data cable) and the driver."
    exit 1
}

$rows = foreach ($device in $devices) {
    $port = [regex]::Match($device.Name, "\((COM\d+)\)").Groups[1].Value
    $vid = ""
    $match = [regex]::Match([string]$device.DeviceID, "VID_([0-9A-Fa-f]{4})")
    if ($match.Success) {
        $vid = $match.Groups[1].Value.ToUpper()
    }
    $hint = ""
    if ($vid -and $knownVendors.ContainsKey($vid)) {
        $hint = "ESP32 board? " + $knownVendors[$vid]
    }
    elseif ([string]$device.DeviceID -like "BTHENUM*") {
        $hint = "Bluetooth, not a board"
    }
    [pscustomobject]@{ Port = $port; Name = $device.Name; Hint = $hint }
}

$rows | Sort-Object { [int]($_.Port -replace "COM", "") } | Format-Table -AutoSize
