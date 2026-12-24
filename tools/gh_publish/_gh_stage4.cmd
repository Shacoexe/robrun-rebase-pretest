@echo off
setlocal
set "S=C:\Users\norum\Desktop\robrun-rebase-pretest"
set "R=C:\Users\norum\Desktop\Rob run"
set "L=%S%\logs\stage4_log.txt"
set GCM_INTERACTIVE=never
set "PATH=C:\Program Files\Git\cmd;%PATH%"
mkdir "%S%\docs" "%S%\logs" "%S%\src" "%S%\tools\diag" 2>nul
copy /y "%R%\rebase\agent_log.md" "%S%\docs\" >nul
copy /y "%R%\rebase\agent_log.txt" "%S%\docs\" >nul
copy /y "%R%\rebase\SESSION_3F_SCAN.md" "%S%\docs\" >nul
copy /y "%R%\rebase\mapper_build.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_build2.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_build3.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_build4.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_run_3c.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_run_3cA.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_run_3cD.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\mapper_scan_3d.txt" "%S%\logs\" >nul
copy /y "%R%\rebase\diag_amcache.ps1" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\diag_defender.ps1" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\diag_exclusions.ps1" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\diag_usn_window.ps1" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\diag_amcache_out.txt" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\diag_exclusions_out.txt" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\diag_usn_window_out.txt" "%S%\tools\diag\" >nul
copy /y "%R%\rebase\scratch\_parse_dump.py" "%S%\scratch\" >nul
copy /y "%R%\rebase\scratch\_bugcheck_diag.ps1" "%S%\scratch\" >nul
copy /y "%R%\rebase\scratch\_build_3f.bat" "%S%\scratch\" >nul
copy /y "%R%\rebase\scratch\_build_3f.log" "%S%\scratch\" >nul
copy /y "%R%\rebase\scratch\vuln_driver_extracted.sys" "%S%\scratch\" >nul
copy /y "%R%\src\mapper\workspace\intel\driver\driver.cxx" "%S%\src\" >nul
copy /y "%R%\src\mapper\kernel_mapper.cxx" "%S%\src\" >nul
copy /y "%R%\src\mapper\impl\include.hxx" "%S%\src\" >nul
copy /y "%R%\rebase\_gh_stage4.cmd" "%S%\tools\gh_publish\" >nul
copy /y "%R%\rebase\commit_msg4.txt" "%S%\tools\gh_publish\" >nul
cd /d "%S%"
"C:\Program Files\Git\cmd\git.exe" add -A >nul 2>&1
echo === stage4 %DATE% %TIME% === > "%L%"
"C:\Program Files\Git\cmd\git.exe" commit -F "%R%\rebase\commit_msg4.txt" >> "%L%" 2>&1
"C:\Program Files\Git\cmd\git.exe" push origin main >> "%L%" 2>&1
echo === PUSH_EXIT=%ERRORLEVEL% >> "%L%"
"C:\Program Files\Git\cmd\git.exe" log --oneline -5 >> "%L%" 2>&1
"C:\Program Files\Git\cmd\git.exe" ls-remote origin refs/heads/main >> "%L%" 2>&1