# Build a SINGLE-FILE RealMouse.exe (Windows x64).
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
#
# Requires Python 3.10 (mediapipe has no 3.13 wheel) + the runtime requirements:
#   py -3.10 -m pip install -r requirements.txt pyinstaller
#
# Why two stages:
#   A one-file PyInstaller build cannot carry MediaPipe -- the extension module
#   fails to initialise both when packed in the archive and when extracted to a
#   temp folder. The *folder* build works. So stage 1 produces the folder build,
#   stage 2 embeds it as a zip inside a small bootstrapper exe, which unpacks to
#   %LOCALAPPDATA%\RealMouse\app on first run and launches it.
#
# Output: dist\RealMouse.exe  (~143 MB, one file) + RealMouse-portable.exe in the root.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$site = 'C:\Users\USER\AppData\Local\Programs\Python\Python310\lib\site-packages'
$lib = 'C:\Users\USER\AppData\Local\Programs\Python\Python310\Lib'

# ---------------------------------------------------------------- vendor tree
$vendorSrc = Join-Path $root 'vendor_src'
if (-not (Test-Path $vendorSrc)) {
    Write-Host '0/5 preparing the vendor tree...'
    New-Item -ItemType Directory -Force -Path $vendorSrc | Out-Null
    $packages = @(
        'mediapipe', 'matplotlib', 'mpl_toolkits', 'absl', 'attr', 'attrs',
        'flatbuffers', 'google', 'sounddevice', 'pyparsing', 'packaging',
        'cycler', 'dateutil', 'kiwisolver', 'PIL', 'fontTools'
    )
    foreach ($pkg in $packages) {
        $src = Join-Path $site $pkg
        if (Test-Path $src) { Copy-Item $src (Join-Path $vendorSrc $pkg) -Recurse -Force }
    }
    if (Test-Path (Join-Path $site 'six.py')) { Copy-Item (Join-Path $site 'six.py') $vendorSrc -Force }
    # stdlib modules PyInstaller prunes once mediapipe is excluded
    foreach ($mod in @('uuid.py', 'plistlib.py')) {
        $src = Join-Path $lib $mod
        if (Test-Path $src) { Copy-Item $src $vendorSrc -Force }
    }
    if (Test-Path (Join-Path $lib 'importlib')) {
        Copy-Item (Join-Path $lib 'importlib') (Join-Path $vendorSrc 'importlib') -Recurse -Force
    }
}

# ------------------------------------------------------- stage 1: folder build
Write-Host '1/5 freezing the folder build (mediapipe excluded)...'
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
& py -3.10 -m PyInstaller `
    --noconfirm --clean --onedir --name RealMouse --paths . `
    --runtime-hook packaging/rthook_vendor.py `
    --exclude-module mediapipe `
    --collect-all cv2 `
    --hidden-import virtual_mouse --hidden-import virtual_mouse.app `
    scripts/run.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller stage 1 failed: $LASTEXITCODE" }

Write-Host '2/5 vendoring mediapipe...'
Copy-Item $vendorSrc (Join-Path $root 'dist\RealMouse\_internal\vendor') -Recurse -Force

Write-Host '3/5 smoke-testing the folder build...'
$folderExe = Join-Path $root 'dist\RealMouse\RealMouse.exe'
$out = & $folderExe --list-cameras 2>&1 | Out-String
if ($out -notmatch 'cameras:') { Write-Host $out; throw 'folder build cannot open the vision stack' }
Write-Host ("   " + (($out -split "`n") | Where-Object { $_ -match 'cameras:' }))

# ------------------------------------------------- stage 2: single-file wrapper
Write-Host '4/5 packing the payload...'
$payload = Join-Path $root 'packaging\RealMouse-portable.zip'
if (Test-Path $payload) { Remove-Item $payload -Force }
Compress-Archive -Path (Join-Path $root 'dist\RealMouse\*') -DestinationPath $payload -CompressionLevel Optimal

Write-Host '5/5 building the single-file exe...'
Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
& py -3.10 -m PyInstaller `
    --noconfirm --onefile --name RealMouse --console `
    --add-data "$payload;." `
    packaging/bootstrap.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller stage 2 failed: $LASTEXITCODE" }

Copy-Item (Join-Path $root 'dist\RealMouse.exe') (Join-Path $root 'RealMouse-portable.exe') -Force

$size = [math]::Round((Get-Item (Join-Path $root 'dist\RealMouse.exe')).Length / 1MB, 0)
Write-Host "built dist\RealMouse.exe ($size MB, single file) and copied it to RealMouse-portable.exe"
Write-Host "first run unpacks to %LOCALAPPDATA%\RealMouse\app; later runs start instantly"
