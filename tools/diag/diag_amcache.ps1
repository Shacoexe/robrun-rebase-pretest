# ============================================================
# diag_amcache.ps1 — diagnostica residue BYOVD (sessione 3d)
# ESEGUIRE ELEVATO (admin):
#   powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\norum\Desktop\Rob run\rebase\diag_amcache.ps1"
# Output: Console + rebase\diag_amcache_out.txt
# Cerca: SHA1/SHA256 del vulnerable driver embeddato (resource::driver)
#        + path Temp\*.sys nei vari cache
# ============================================================
$ErrorActionPreference = 'SilentlyContinue'
$out = "C:\Users\norum\Desktop\Rob run\rebase\diag_amcache_out.txt"
Set-Content -Path $out -Value "=== DIAG AMCACHE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" -Encoding utf8

function Log([string]$s) {
    Write-Host $s
    Add-Content -Path $out -Value $s -Encoding utf8
}

# hash del vulnerable driver estratto da resource.hxx (48352 byte)
$sha1hex   = "30BE6DB62F965C49A6A28F0177C6005D61A27AE0"
$sha256hex = "F0DBADCFE5492092356D5DAB8D54E59043569F39BBC1A737BB864E1D4873D074"
# "emp\" in UTF-16LE come hex string (per ricerca nel dump hex)
$empHex = "65006D00700 5C00".Replace(" ","")

Log ""
Log "=== [1] AMCACHE.HVE ==="
$amc = "C:\Windows\AppCompat\Programs\Amcache.hve"
$fi = Get-Item $amc
Log ("size: " + $fi.Length + "  lastwrite: " + $fi.LastWriteTime)
$bytes = [System.IO.File]::ReadAllBytes($amc)
$hex = [BitConverter]::ToString($bytes).Replace("-","")
$p1 = $hex.IndexOf($sha1hex)
$p2 = $hex.IndexOf($sha256hex)
Log ("SHA1 hit:   " + $(if ($p1 -ge 0) { "SI @hexchar " + $p1 + " (byte " + [int]($p1/2) + ")" } else { "no" }))
Log ("SHA256 hit: " + $(if ($p2 -ge 0) { "SI @hexchar " + $p2 + " (byte " + [int]($p2/2) + ")" } else { "no" }))
# contesto attorno agli hit SHA1
if ($p1 -ge 0) {
    $startByte = [Math]::Max(0, [int]($p1/2) - 256)
    $len = [Math]::Min(640, $bytes.Length - $startByte)
    $seg = New-Object byte[] $len
    [Array]::Copy($bytes, $startByte, $seg, 0, $len)
    $txt = [System.Text.Encoding]::Unicode.GetString($seg) -replace "[^\x20-\x7E]", "|"
    Log ("contesto utf16: " + $txt)
}
# path Temp\*.sys
$pos = 0
$count = 0
while ($count -lt 15) {
    $pos = $hex.IndexOf($empHex, $pos)
    if ($pos -lt 0) { break }
    $startByte = [Math]::Max(0, [int]($pos/2) - 200)
    $len = [Math]::Min(400, $bytes.Length - $startByte)
    $seg = New-Object byte[] $len
    [Array]::Copy($bytes, $startByte, $seg, 0, $len)
    $txt = [System.Text.Encoding]::Unicode.GetString($seg) -replace "[^\x20-\x7E]", "|"
    Log ("TEMP hit @byte " + [int]($pos/2) + ": " + $txt)
    $pos += 2
    $count++
}
Log ("TEMP hits totali (max 15 mostrati): " + $count)

Log ""
Log "=== [2] BAM / HAM (UserSettings) ==="
$bamRoot = "HKLM:\SYSTEM\CurrentControlSet\Services\bam\State\UserSettings"
$users = Get-ChildItem $bamRoot
foreach ($u in $users) {
    $props = Get-ItemProperty $u.PSPath
    foreach ($prop in $props.PSObject.Properties) {
        if ($prop.Name -like "PS*") { continue }
        $val = $prop.Value
        if ($val -is [byte[]] -and $val.Length -gt 4) {
            $txt = [System.Text.Encoding]::Unicode.GetString($val) -replace "[^\x20-\x7E]", ""
            if ($txt -match "\.sys") {
                Log ($u.PSChildName + " :: " + $txt)
            }
        }
    }
}

Log ""
Log "=== [3] USN JOURNAL C: (record .sys) ==="
$journal = fsutil usn readjournal C: csv
$sysLines = $journal | Select-String -Pattern "\.sys" | Select-Object -Last 60
foreach ($line in $sysLines) { Log $line.Line }
Log ("righe .sys totali nel tail: " + @($sysLines).Count)

Log ""
Log "=== [4] PREFETCH (10 più recenti) ==="
Get-ChildItem "C:\Windows\Prefetch" | Sort-Object LastWriteTime -Descending | Select-Object -First 10 | ForEach-Object {
    Log ($_.Name + "  " + $_.LastWriteTime)
}

Log ""
Log "=== [5] SERVICES kernel con ImagePath in Temp ==="
$svc = Get-ChildItem "HKLM:\SYSTEM\CurrentControlSet\Services"
foreach ($s in $svc) {
    $ip = (Get-ItemProperty $s.PSPath).ImagePath
    if ($ip -and $ip -match "Temp") {
        Log ($s.PSChildName + "  ::  " + $ip)
    }
}

Log ""
Log "=== [6] SHIMCACHE (AppCompatCache blob, hex dump prime 4KB) ==="
$sc = Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\AppCompatCache"
if ($sc -and $sc.AppCompatCache) {
    $blob = $sc.AppCompatCache
    Log ("blob size: " + $blob.Length)
    $shex = [BitConverter]::ToString($blob).Replace("-","")
    Log ("SHA1 nel shimcache: " + $(if ($shex.IndexOf($sha1hex) -ge 0) { "SI" } else { "no" }))
    # path utf16 con Temp
    $pos = 0; $c2 = 0
    while ($c2 -lt 10) {
        $pos = $shex.IndexOf($empHex, $pos)
        if ($pos -lt 0) { break }
        $startByte = [Math]::Max(0, [int]($pos/2) - 160)
        $len = [Math]::Min(320, $blob.Length - $startByte)
        $seg = New-Object byte[] $len
        [Array]::Copy($blob, $startByte, $seg, 0, $len)
        $txt = [System.Text.Encoding]::Unicode.GetString($seg) -replace "[^\x20-\x7E]", "|"
        Log ("SHIM TEMP hit: " + $txt)
        $pos += 2
        $c2++
    }
} else { Log "AppCompatCache non leggibile" }

Log ""
Log "=== DONE ==="