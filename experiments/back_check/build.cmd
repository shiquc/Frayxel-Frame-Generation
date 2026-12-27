@echo off
setlocal
call "%ProgramFiles%\Microsoft Visual Studio\18\Community\Common7\Tools\VsDevCmd.bat" -host_arch=x64 -arch=x64
if errorlevel 1 exit /b 1
cd /d "%~dp0"
cl /nologo /LD /O2 /EHsc /std:c++17 back.cpp /link /out:back.dll
