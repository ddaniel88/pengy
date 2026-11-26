param(
  [Parameter(Mandatory=$true)]
  [string]$Port,

  [switch]$NoReset
)

# Folders to sync
$folders = @("boards","net","ota","sensors","umqtt","uploader")

# File extensions to sync from repo root
$files = Get-ChildItem -File -Path . |
  Where-Object { $_.Extension -in @(".py",".json",".html") } |
  ForEach-Object { $_.Name }

Write-Host "Uploading to $Port ..."

python -m mpremote connect $Port cp -r $folders :
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m mpremote connect $Port cp $files :
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not $NoReset) {
  Write-Host "Reset device..."
  python -m mpremote connect $Port reset
}

Write-Host "Upload finished."
