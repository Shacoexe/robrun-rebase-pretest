@echo off
setlocal
set "S=C:\Users\norum\Desktop\robrun-rebase-pretest"
set "R=C:\Users\norum\Desktop\Rob run"
mkdir "%S%\docs" "%S%\audit" "%S%\headers\pre_rebase" "%S%\headers\post_rebase" "%S%\build\hide_patch" "%S%\tools" "%S%\scratch" 2>nul
copy /y "%R%\rebase\consumer_audit.md" "%S%\docs" >nul
copy /y "%R%\rebase\phase12_checklist.md" "%S%\docs" >nul
copy /y "%R%\rebase\rebase_report.md" "%S%\docs" >nul
copy /y "%R%\rebase\live_test_plan.md" "%S%\docs" >nul
copy /y "%R%\rebase\scratch_manifest.md" "%S%\docs" >nul
copy /y "%R%\rebase\hardening_notes.md" "%S%\docs" >nul
copy /y "%R%\rebase\_verify_headers.py" "%S%\audit" >nul
copy /y "%R%\rebase\_verify_out.txt" "%S%\audit" >nul
copy /y "%R%\rebase\_audit_verify.py" "%S%\audit" >nul
copy /y "%R%\rebase\_audit_verify_out.txt" "%S%\audit" >nul
copy /y "%R%\rebase\backup_headers\*.h" "%S%\headers\pre_rebase" >nul
copy /y "%R%\rebase\backup_headers_prerun\*.h" "%S%\headers\post_rebase" >nul
copy /y "%R%\rebase\build_log.txt" "%S%\build" >nul
copy /y "%R%\rebase\build_log_prehide.txt" "%S%\build" >nul
copy /y "%R%\tools\rebase_offsets.py" "%S%\tools" >nul
copy /y "%R%\tools\smx_probe.py" "%S%\tools" >nul
robocopy "%R%\rebase\hide_patch" "%S%\build\hide_patch" /e /njh /njs /ndl /nc /ns >nul
robocopy "%R%\rebase\scratch" "%S%\scratch" /e /njh /njs /ndl /nc /ns >nul
echo === TREE ===
dir /s /b "%S%"
echo === FILECOUNT ===
dir /s /b /a-d "%S%" | find /c /v ""
echo === STRAY ===
if exist "C:\WINDOWS\system32\%S%" echo STRAY_STILL_THERE || echo STRAY_GONE