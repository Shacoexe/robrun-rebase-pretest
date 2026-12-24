$ErrorActionPreference = 'SilentlyContinue'

Write-Output '=== WER SystemErrorReporting (1001) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=1001; ProviderName='Microsoft-Windows-WER-SystemErrorReporting'} -MaxEvents 6 |
    ForEach-Object {
        Write-Output ('=== ' + $_.TimeCreated)
        Write-Output $_.Message
    }

Write-Output '=== Kernel-Power 41 (BugcheckCode) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=41; ProviderName='Microsoft-Windows-Kernel-Power'} -MaxEvents 4 |
    ForEach-Object {
        $x = [xml]$_.ToXml()
        $d = @{}
        foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
        Write-Output ('=== ' + $_.TimeCreated + ' Bugcheck=0x{0:X8} Param1=0x{1:X} Param2=0x{2:X} Param3=0x{3:X} Param4=0x{4:X}' -f `
            [int64]$d.BugcheckCode, [int64]$d.Param1, [int64]$d.Param2, [int64]$d.Param3, [int64]$d.Param4)
    }

Write-Output '=== Minidumps ==='
Get-ChildItem C:\Windows\Minidump | Sort-Object LastWriteTime -Descending | Select-Object -First 8 Name, LastWriteTime, Length | Format-Table -AutoSize | Out-String

Write-Output '=== MEMORY.DMP ==='
Get-Item C:\Windows\MEMORY.DMP | Select-Object Name, LastWriteTime, Length | Format-Table -AutoSize | Out-String

Write-Output '=== Boot times (last 6) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=12; ProviderName='Microsoft-Windows-Kernel-General'} -MaxEvents 6 |
    ForEach-Object { Write-Output ($_.TimeCreated.ToString() + '  boot') }