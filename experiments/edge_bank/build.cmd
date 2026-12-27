@echo off
setlocal
call "%ProgramFiles%\Microsoft Visual Studio\18\Community\Common7\Tools\VsDevCmd.bat" -host_arch=x64 -arch=x64
if errorlevel 1 exit /b 1
cd /d "%~dp0"
cl /nologo /LD /EHsc /std:c++17 /O2 /DNDEBUG search.cpp score.cpp /link /out:search.dll
