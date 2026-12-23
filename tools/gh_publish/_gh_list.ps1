$ErrorActionPreference = 'Stop'
$req = Join-Path $env:TEMP 'ghreq.txt'
Set-Content -Path $req -Value @('protocol=https', 'host=github.com', '') -Encoding ASCII
$out = & cmd /c ('git credential fill < ' + $req)
$tok = ''
$user = ''
foreach ($l in $out) {
    if ($l -like 'password=*') { $tok = $l.Substring(9) }
    if ($l -like 'username=*') { $user = $l.Substring(9) }
}
if (-not $tok) { throw 'no credential found for github.com' }
Write-Output ('cred user=' + $user + ' token_len=' + $tok.Length)
$h = @{
    Authorization  = 'Bearer ' + $tok
    Accept         = 'application/vnd.github+json'
    'User-Agent'   = 'rob-run-pretest'
    'X-GitHub-Api-Version' = '2022-11-28'
}
$me = Invoke-RestMethod -Uri 'https://api.github.com/user' -Headers $h
Write-Output ('api login=' + $me.login)
$repos = Invoke-RestMethod -Uri 'https://api.github.com/user/repos?per_page=100&affiliation=owner' -Headers $h
foreach ($r in $repos) {
    Write-Output ('repo: ' + $r.name + ' | private=' + $r.private + ' | ' + $r.pushed_at)
}