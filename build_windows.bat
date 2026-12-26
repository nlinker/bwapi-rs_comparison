@echo off
rem Builds every project the Windows parity gauntlet needs: the C++
rem dumpers (bot_c, fap_c) with MSVC, the Rust ones (bot_rs, bwh) with
rem cargo targeting i686-pc-windows-msvc. After this only
rem `python run_parity_windows.py` is left to run.

setlocal
cd /d "%~dp0"

rem bwapi-rs: the vendored BWAPI tree the C++ bots compile against and
rem the crates bot_rs links by path
if not exist "..\bwapi-rs\crates\bwapi\vendor\bwapi\bwapi\BWAPILIB\Source" (
    echo ERROR: no bwapi-rs checkout at ..\bwapi-rs
    exit /b 1
)
if not exist "..\bwheadless-rs\Cargo.toml" (
    echo ERROR: no bwheadless-rs checkout at ..\bwheadless-rs
    exit /b 1
)

set "MSBUILD=C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe"
if not exist "%MSBUILD%" (
    echo ERROR: no MSBuild at "%MSBUILD%"
    exit /b 1
)
where cargo > nul 2>&1
if errorlevel 1 (
    echo ERROR: cargo not on PATH
    exit /b 1
)

echo [1/4] bot_c (MSVC Win32 Release)
"%MSBUILD%" bot_c\bot_c.vcxproj /p:Configuration=Release /p:Platform=Win32 /m /nologo /v:m
if errorlevel 1 exit /b 1

echo [2/4] fap_c (MSVC Win32 Release)
"%MSBUILD%" fap_c\fap_c.vcxproj /p:Configuration=Release /p:Platform=Win32 /m /nologo /v:m
if errorlevel 1 exit /b 1

echo [3/4] bot_rs (cargo i686-pc-windows-msvc)
pushd bot_rs
rustup target add i686-pc-windows-msvc > nul 2>&1
cargo build --target i686-pc-windows-msvc --release
if errorlevel 1 ( popd & exit /b 1 )
popd

echo [4/4] bwh (cargo i686-pc-windows-msvc)
pushd ..\bwheadless-rs
rustup target add i686-pc-windows-msvc > nul 2>&1
cargo build --target i686-pc-windows-msvc --release
if errorlevel 1 ( popd & exit /b 1 )
popd
copy /y "..\bwheadless-rs\target\i686-pc-windows-msvc\release\bwh.exe" "bwh.exe" > nul

for %%F in ("bot_c\Release\bot_c.dll" "fap_c\Release\fap_c.dll" "bot_rs\target\i686-pc-windows-msvc\release\bot_rs.dll" "bwh.exe" "worker_template\bwapi-data\BWAPI.dll") do (
    if not exist %%F (
        echo ERROR: missing %%F
        exit /b 1
    )
)

echo.
echo All built. Run: python run_parity_windows.py
