@echo off
setlocal
set "S=C:\Users\norum\Desktop\robrun-rebase-pretest"
set "R=C:\Users\norum\Desktop\Rob run\rebase"
mkdir "%S%\logs" 2>nul
mkdir "%S%\tools\gh_publish" 2>nul
copy /y "%R%\agent_log.txt" "%S%\logs" >nul
copy /y "%R%\_gh_list.ps1" "%S%\tools\gh_publish" >nul
copy /y "%R%\_gh_fill.cmd" "%S%\tools\gh_publish" >nul
copy /y "%R%\_gh_create.ps1" "%S%\tools\gh_publish" >nul
copy /y "%R%\_gh_stage.cmd" "%S%\tools\gh_publish" >nul
copy /y "%R%\_gh_push.cmd" "%S%\tools\gh_publish" >nul
copy /y "%R%\commit_msg.txt" "%S%\tools\gh_publish" >nul
cd /d "%S%"
git add -A
git commit -F "%R%\commit_msg2.txt"
git push origin main
echo === EXIT=%ERRORLEVEL% ===
git log --oneline
git ls-remote origin refs/heads/main