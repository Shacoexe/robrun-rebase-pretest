# diag_usn_window.ps1 — tutti i record USN della finestra 21:50-21:59 del 23/12
# (il temp del mapper NON ha estensione .sys, quindi il filtro ".sys" lo nascondeva)
# Elevato:
#   powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\norum\Desktop\Rob run\rebase\diag_usn_window.ps1"
$ErrorActionPreference = 'SilentlyContinue'
$out = "C:\Users\norum\Desktop\Rob run\rebase\diag_usn_window_out.txt"
Set-Content -Path $out -Value "=== USN WINDOW 21:5x $(Get-Date -Format 'HH:mm:ss') ===" -Encoding utf8
$journal = fsutil usn readjournal C: csv
$hits = $journal | Select-String -Pattern "12/23/2026 21:5"
foreach ($line in $hits) {
    Write-Host $line.Line
    Add-Content -Path $out -Value $line.Line -Encoding utf8
}
Add-Content -Path $out -Value ("=== tot: " + @($hits).Count + " ===") -Encoding utf8
Write-Host ("tot righe: " + @($hits).Count)