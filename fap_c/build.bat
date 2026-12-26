@echo off
rem Builds the upstream FAP dump bot and deploys it as
rem D:\scai\scbw\bwapi-data\ai\fap_c.dll
cd /d "%~dp0"
"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe" ^
  fap_c.vcxproj ^
  /p:Configuration=Release /p:Platform=Win32 /m
if errorlevel 1 exit /b 1
copy /y Release\fap_c.dll D:\scai\scbw\bwapi-data\ai\fap_c.dll
