$ErrorActionPreference = 'SilentlyContinue'
Write-Output '=== MAPPER FILE STATE ==='
Get-Item 'C:\Users\norum\Desktop\Rob run\bin\RobRunMapper.exe' | Format-List FullName, Length, LastWriteTime, CreationTime

Write-Output '=== DEFENDER THREAT DETECTIONS (last 10) ==='
$dets = Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending | Select-Object -First 10
foreach ($d in $dets) {
    Write-Output ("{0} | {1} | resources: {2}" -f $d.InitialDetectionTime, $d.ProcessName, ($d.Resources -join ' | '))
}

Write-Output '=== DEFENDER THREATS ==='
foreach ($t in Get-MpThreat) {
    Write-Output ("{0} | category: {1} | sev: {2}" -f $t.ThreatName, $t.CategoryName, $t.SeverityName)
}

Write-Output '=== QUARANTINE DIR ==='
Get-ChildItem 'C:\ProgramData\Microsoft\Windows Defender\Quarantine' -Recurse -File | ForEach-Object {
    Write-Output ("{0} | {1} B | {2}" -f $_.FullName, $_.Length, $_.LastWriteTime)
}

Write-Output '=== TEMP / WINTEMP RANDOM-NAMED FILES ==='
foreach ($dir in @($env:TEMP, 'C:\Windows\Temp')) {
    Get-ChildItem $dir -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^[a-zA-Z0-9]{8,25}$' } | ForEach-Object {
        Write-Output ("{0}\{1} | {2} B | {3}" -f $dir, $_.Name, $_.Length, $_.LastWriteTime)
    }
}

Write-Output '=== SERVICES pointing to TEMP (stale) ==='
$svc = 'HKLM:\SYSTEM\CurrentControlSet\Services'
Get-ChildItem $svc | ForEach-Object {
    $p = (Get-ItemProperty $_.PSPath).ImagePath
    if ($p -and $p -match 'Temp') {
        Write-Output ("{0} | {1}" -f $_.PSChildName, $p)
    }
}

Write-Output '=== KERNEL / OS BUILD ==='
cmd /c ver
Write-Output '=== DEFENDER REALTIME STATE ==='
(Get-MpComputerStatus).AMServiceEnabled
(Get-MpComputerStatus).RealTimeProtectionEnabled