# Opens the board's serial console (REPL) through mpremote: you see what Pengy prints.
#
#   .\tools\mp_repl.ps1 -Port COM12
#
# Keys inside the console:
#   Ctrl+]  or  Ctrl+X   leave the console (Pengy keeps running)
#   Ctrl+C               stop Pengy and get the >>> prompt
#                        (the Pengy watchdog restarts the board about 2 minutes later)
#   Ctrl+D               soft restart: boot.py and main.py run again
param(
    [Parameter(Mandatory = $true)][string]$Port
)

Write-Host "Console on $Port. Leave with Ctrl+] (or Ctrl+X). Ctrl+C stops Pengy, Ctrl+D restarts it." -ForegroundColor Cyan
python -m mpremote connect $Port repl
exit $LASTEXITCODE
