@echo off
rem Builds the BWEM+BWEB golden dump bot and deploys it as
rem D:\scai\scbw\bwapi-data\ai\bot_c.dll
cd /d "%~dp0"
"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe" ^
  bot_c.vcxproj ^
  /p:Configuration=Release /p:Platform=Win32 /m
if errorlevel 1 exit /b 1
copy /y Release\bot_c.dll D:\scai\scbw\bwapi-data\ai\bot_c.dll
