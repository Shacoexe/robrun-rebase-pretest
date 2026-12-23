$ErrorActionPreference = 'Stop'
$req = Join-Path $env:TEMP 'ghreq.txt'
Set-Content -Path $req -Value @('protocol=https', 'host=github.com', '') -Encoding ASCII
$out = & cmd /c ('git credential fill < ' + $req)
$tok = ''
foreach ($l in $out) {
    if ($l -like 'password=*') { $tok = $l.Substring(9) }
}
if (-not $tok) { throw 'no credential found for github.com' }
Write-Output ('token_len=' + $tok.Length)
$h = @{
    Authorization  = 'Bearer ' + $tok
    Accept         = 'application/vnd.github+json'
    'User-Agent'   = 'rob-run-pretest'
    'X-GitHub-Api-Version' = '2022-11-28'
}
$body = @{
    name        = 'robrun-rebase-pretest'
    description = 'Rob Run IL2CPP offset rebase (build 27598886): consumer audit, checklist Fase 1/2, evidenze byte, hardening notes'
    private     = $true
    has_issues  = $true
    has_wiki    = $false
} | ConvertTo-Json
$repo = Invoke-RestMethod -Uri 'https://api.github.com/user/repos' -Method Post -Headers $h -Body $body -ContentType 'application/json'
Write-Output ('created: ' + $repo.full_name + ' | private=' + $repo.private)
Write-Output ('url: ' + $repo.html_url)