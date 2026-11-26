# Build a single-file Windows executable.
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
#
# Requires Python 3.10 (mediapipe has no 3.13 wheel) and PyInstaller:
#   py -3.10 -m pip install pyinstaller
#
# Output: dist\RealMouse.exe  (~250-350 MB: it carries MediaPipe + OpenCV)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

py -3.10 -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --name RealMouse `
    --paths . `
    --collect-all mediapipe `
    --collect-all cv2 `
    --hidden-import mediapipe.python.solutions.hands `
    scripts\run.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$exe = Join-Path $root 'dist\RealMouse.exe'
if (-not (Test-Path $exe)) { throw "Expected $exe" }

$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "built $exe ($size MB)"
Write-Host "smoke test: & '$exe' --list-presets"
