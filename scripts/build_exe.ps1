# Build RealMouse.exe (Windows launcher).
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
#
# Requires Python 3.10 (mediapipe has no 3.13 wheel) and PyInstaller:
#   py -3.10 -m pip install pyinstaller
#
# Output: dist\RealMouse.exe, copied to the project root.
#
# Why a launcher and not a fully bundled binary: PyInstaller cannot initialise
# MediaPipe's native module on Windows ("DLL load failed while importing
# _framework_bindings"), and that reproduces with a three-line probe. A bundled
# build is ~310 MB and fails to start, so the launcher starts the installed
# Python 3.10 environment instead.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

py -3.10 -m PyInstaller `
    --noconfirm `
    --onefile `
    --name RealMouse `
    --paths packaging `
    packaging\launcher.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$exe = Join-Path $root 'dist\RealMouse.exe'
if (-not (Test-Path $exe)) { throw "Expected $exe" }

Copy-Item $exe (Join-Path $root 'RealMouse.exe') -Force
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "built $exe ($size MB) and copied it to the project root"
Write-Host "smoke test: & '.\RealMouse.exe' --list-presets"
