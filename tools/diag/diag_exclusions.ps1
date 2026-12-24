$ErrorActionPreference = 'SilentlyContinue'
$out = @()
$out += "=== ExclusionPath ==="
$out += (Get-MpPreference).ExclusionPath
$out += "=== ExclusionProcess ==="
$out += (Get-MpPreference).ExclusionProcess
$out += ""
$out += "=== Get-MpThreatDetection (ultime 10) ==="
$td = Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending | Select-Object -First 10
foreach ($t in $td) {
    $out += ("{0}  ->  {1}" -f $t.InitialDetectionTime, ($t.Resources -join '; '))
}
$out += ""
$out += "=== RealTimeProtection ==="
$pref = Get-MpPreference
$out += ("DisableRealtimeMonitoring: {0}" -f $pref.DisableRealtimeMonitoring)
$out += ("DisableBehaviorMonitoring: {0}" -f $pref.DisableBehaviorMonitoring)
$out += ("PUAProtection: {0}" -f $pref.PUAProtection)
$out += ""
$out += "=== Quarantine entries (Count + mtime) ==="
$q = 'C:\ProgramData\Microsoft\Windows Defender\Quarantine\Entries'
$items = Get-ChildItem $q -Force
$out += ("Count: {0}" -f $items.Count)
$items | Sort-Object LastWriteTime -Descending | Select-Object -First 15 | ForEach-Object {
    $out += ("{0}  {1}  {2} B" -f $_.LastWriteTime, $_.Name, $_.Length)
}
$out += ""
$out += "=== HVCI / Memory Integrity ==="
$dg = Get-CimInstance -ClassName Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard
$out += ("VirtualizationBasedSecurityStatus: {0}" -f $dg.VirtualizationBasedSecurityStatus)
$out += ("SecurityServicesRunning: {0}" -f ($dg.SecurityServicesRunning -join ','))
$dg | ForEach-Object {
    $out += ("VBS Status={0} Services={1} Req={2} Available={3}" -f `
        $_.VirtualizationBasedSecurityStatus, ($_.SecurityServicesRunning -join ','), `
        ($_.SecurityServicesConfigured -join ','), ($_.AvailableSecurityServices -join ','))
}
$out += ""
$out += "=== Residui servizio BiosTool ==="
$svc = Get-Service | Where-Object { $_.Name -match 'BiosTool|bios' }
if ($svc) { $svc | ForEach-Object { $out += ("{0}  {1}  {2}" -f $_.Name, $_.Status, $_.DisplayName) } } else { $out += "(nessun servizio BiosTool)" }
$out += ""
$out += "=== .sys random recenti in Temp (ultime 2h) ==="
$cutoff = (Get-Date).AddHours(-2)
foreach ($d in @("$env:TEMP", 'C:\Windows\Temp')) {
    Get-ChildItem $d -Filter *.sys -Force | Where-Object { $_.LastWriteTime -gt $cutoff } | ForEach-Object {
        $out += ("{0}  {1}  {2}  {3}" -f $_.LastWriteTime, $d, $_.Name, $_.Length)
    }
}
$out += ""
$out += "=== bin\RobRunMapper.exe (stato ora) ==="
$exe = Get-Item 'C:\Users\norum\Desktop\Rob run\bin\RobRunMapper.exe'
$out += ("Size: {0}  LastWrite: {1}" -f $exe.Length, $exe.LastWriteTime)
$out += ("SHA256: {0}" -f (Get-FileHash $exe.FullName -Algorithm SHA256).Hash)
$out += ""
$out += "=== Defender status ==="
$mp = Get-MpComputerStatus
$out += ("AMRunningMode: {0}  RealTime: {1}  Antispyware: {2}" -f $mp.AMRunningMode, $mp.RealTimeProtectionEnabled, $mp.AntispywareEnabled)
$out += "=== FINE ==="
$out | Set-Content -Path 'C:\Users\norum\Desktop\Rob run\rebase\diag_exclusions_out.txt' -Encoding UTF8
Write-Host "done"