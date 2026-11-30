# Build a standalone RealMouse.exe (Windows x64).
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
#
# Requires Python 3.10 (mediapipe has no 3.13 wheel), PyInstaller and the runtime
# requirements installed:
#   py -3.10 -m pip install -r requirements.txt pyinstaller
#
# Why this recipe and not `--collect-all mediapipe`:
#   PyInstaller's archive layout makes MediaPipe's `_framework_bindings.pyd` fail
#   with "DLL initialization routine failed". Freezing the app *without* mediapipe
#   and shipping mediapipe as a normal `vendor` directory works, because the
#   extension module then loads from a real folder with its DLLs beside it.
#
# Output: dist\RealMouse\RealMouse.exe  (~340 MB folder, ~140 MB zipped)
#         RealMouse-standalone-win64.zip in the project root.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$py = 'C:\Users\USER\AppData\Local\Programs\Python\Python310\python.exe'
$site = 'C:\Users\USER\AppData\Local\Programs\Python\Python310\lib\site-packages'
$lib = 'C:\Users\USER\AppData\Local\Programs\Python\Python310\Lib'

Write-Host '1/4 freezing the app (mediapipe excluded from the archive)...'
& py -3.10 -m PyInstaller `
    --noconfirm --clean --onedir --name RealMouse --paths . `
    --runtime-hook packaging/rthook_vendor.py `
    --exclude-module mediapipe `
    --collect-all cv2 `
    --hidden-import virtual_mouse --hidden-import virtual_mouse.app `
    scripts/run.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed: $LASTEXITCODE" }

$vendor = Join-Path $root 'dist\RealMouse\_internal\vendor'
New-Item -ItemType Directory -Force -Path $vendor | Out-Null

Write-Host '2/4 vendoring mediapipe and its pure-python dependencies...'
$packages = @(
    'mediapipe', 'matplotlib', 'mpl_toolkits', 'absl', 'attr', 'attrs',
    'flatbuffers', 'google', 'sounddevice', 'pyparsing', 'packaging',
    'cycler', 'dateutil', 'kiwisolver', 'PIL', 'fontTools'
)
foreach ($pkg in $packages) {
    $src = Join-Path $site $pkg
    if (Test-Path $src) { Copy-Item $src (Join-Path $vendor $pkg) -Recurse -Force }
}
if (Test-Path (Join-Path $site 'six.py')) { Copy-Item (Join-Path $site 'six.py') $vendor -Force }

# Stdlib modules that PyInstaller pruned because mediapipe was excluded.
$stdlib = @('uuid.py', 'plistlib.py')
foreach ($mod in $stdlib) {
    $src = Join-Path $lib $mod
    if (Test-Path $src) { Copy-Item $src $vendor -Force }
}
# `importlib` is imported dynamically by vendored packages; the frozen build
# needs the real package on disk.
if (Test-Path (Join-Path $lib 'importlib')) {
    Copy-Item (Join-Path $lib 'importlib') (Join-Path $vendor 'importlib') -Recurse -Force
}

Write-Host '3/4 smoke-testing the binary (camera enumeration)...'
$exe = Join-Path $root 'dist\RealMouse\RealMouse.exe'
$out = & $exe --list-cameras 2>&1 | Out-String
if ($out -notmatch 'cameras:') {
    Write-Host $out
    throw 'the frozen exe could not open the vision stack'
}
Write-Host ("   " + ($out -split "`n" | Where-Object { $_ -match 'cameras:' }))

Write-Host '4/4 zipping...'
$zip = Join-Path $root 'RealMouse-standalone-win64.zip'
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $root 'dist\RealMouse\*') -DestinationPath $zip -CompressionLevel Optimal

$size = [math]::Round((Get-Item $zip).Length / 1MB, 0)
Write-Host "built $exe"
Write-Host "zipped to $zip ($size MB)"
