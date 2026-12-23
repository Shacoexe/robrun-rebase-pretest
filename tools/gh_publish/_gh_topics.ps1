$ErrorActionPreference = 'Stop'
$req = Join-Path $env:TEMP 'ghreq.txt'
Set-Content -Path $req -Value @('protocol=https', 'host=github.com', '') -Encoding ASCII
$out = & cmd /c ('git credential fill < ' + $req)
$tok = ''
foreach ($l in $out) {
    if ($l -like 'password=*') { $tok = $l.Substring(9) }
}
if (-not $tok) { throw 'no credential found for github.com' }
$body = @{ names = @('robrun', 'il2cpp', 'offset-rebase', 'gameassembly', 'smx', 'documentation') } | ConvertTo-Json
$h = @{
    Authorization  = 'Bearer ' + $tok
    Accept         = 'application/vnd.github+json'
    'User-Agent'   = 'rob-run-pretest'
    'X-GitHub-Api-Version' = '2022-11-28'
}
$r = Invoke-RestMethod -Uri 'https://api.github.com/repos/Shacoexe/robrun-rebase-pretest/topics' -Method Put -Headers $h -Body $body -ContentType 'application/json'
Write-Output ('topics: ' + ($r.names -join ', '))