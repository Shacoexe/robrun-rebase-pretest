@echo off
set LOG="C:\Users\norum\Desktop\Rob run\rebase\scratch\_build_3f.log"
echo === build 3f start %DATE% %TIME% > %LOG%
"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\MSBuild\Current\Bin\MSBuild.exe" "C:\Users\norum\Desktop\Rob run\projects\RobRunMapper.vcxproj" /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v145 /m /v:m >> %LOG% 2>&1
echo === EXITCODE=%ERRORLEVEL% %DATE% %TIME% >> %LOG%