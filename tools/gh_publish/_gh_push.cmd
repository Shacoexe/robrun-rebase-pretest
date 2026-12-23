@echo off
cd /d "C:\Users\norum\Desktop\robrun-rebase-pretest"
git init -b main
git add -A
git commit -F "C:\Users\norum\Desktop\Rob run\rebase\commit_msg.txt"
git remote add origin https://github.com/Shacoexe/robrun-rebase-pretest.git
git push -u origin main
echo === PUSH_EXIT=%ERRORLEVEL% ===
git log --oneline -1
git ls-remote origin refs/heads/main