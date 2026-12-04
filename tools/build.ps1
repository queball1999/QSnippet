param()

$ErrorActionPreference = "Stop"

# Ensure script runs from repo root
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $ScriptDir "..")

# Extract version from config.yaml using Python
# updating dir 12/22/25 to reflect new config path
$VERSION = python -c "import yaml; print(yaml.safe_load(open('config/config.yaml'))['version'])"

$APP_NAME = "QSnippet"

# Define custom paths
$BUILD_DIR = "build"
$DIST_DIR  = "output/windows"

# Everything the bundle contains (icon, name, bundled assets) lives in
# QSnippet.spec so Windows and Linux stay in lockstep. Only the output
# locations are passed on the command line.
$PYINSTALLER_ARGS = @(
    "--noconfirm",
    "--clean",
    "--distpath", $DIST_DIR,
    "--workpath", "$BUILD_DIR/work",
    "QSnippet.spec"
)

Write-Host "Building $APP_NAME v$VERSION..." -ForegroundColor Cyan

# Clean old build artifacts
if (Test-Path $BUILD_DIR) {
    Remove-Item $BUILD_DIR -Recurse -Force
}

# Generate build metadata
# This MUST be done before running PyInstaller
$BUILD_DATE = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$GIT_COMMIT = git rev-parse --short HEAD 2>$null

# Set by CI after the updater is built; QSnippet verifies updater.exe
# against this hash before launching it. See utils/update_utils.py.
$UPDATER_SHA256 = $env:UPDATER_SHA256
if (-not $UPDATER_SHA256) { $UPDATER_SHA256 = "" }

@"
BUILD_VERSION = "$VERSION"
BUILD_DATE = "$BUILD_DATE"
BUILD_COMMIT = "$GIT_COMMIT"
UPDATER_SHA256 = "$UPDATER_SHA256"
"@ | Out-File config/build_info.py -Encoding utf8

Write-Host "Generated build_info.py ($BUILD_DATE, commit $GIT_COMMIT)" -ForegroundColor Cyan

Write-Host "Running PyInstaller..."
# Run through `python -m`, not the pyinstaller.exe launcher. On a mapped
# network drive the launcher resolves its path to \\?\UNC\..., where
# PySide6's Shiboken DLL fails to load ("The parameter is incorrect").
# PyInstaller's Qt hook then silently collects no plugins, and the exe dies
# with "no Qt platform plugin could be initialized".
& python -m PyInstaller @PYINSTALLER_ARGS

# Create portable zip package
Write-Host "Creating portable zip package..." -ForegroundColor Cyan

$exePath     = Join-Path $DIST_DIR "$APP_NAME.exe"
$portableDir = Join-Path $DIST_DIR "QSnippet-$VERSION-windows-portable"
$portableZip = Join-Path $DIST_DIR "$APP_NAME-$VERSION-windows-portable.zip"

# Remove existing portable zip if it exists
if (Test-Path $portableZip) {
    Write-Host "Removing existing portable zip: $portableZip" -ForegroundColor Yellow
    Remove-Item $portableZip -Force
}

# Create temporary directory for packaging
if (Test-Path $portableDir) {
    Remove-Item $portableDir -Recurse -Force
}
New-Item -ItemType Directory -Path $portableDir | Out-Null

# Copy executable directly to portable directory
if (Test-Path $exePath) {
    Copy-Item $exePath (Join-Path $portableDir "$APP_NAME.exe") -Force
} else {
    Write-Error "Expected binary not found: $exePath" -ForegroundColor Yellow
}

# Copy config folder (excluding __pycache__ and build_info.py which are build artifacts)
$configDest = Join-Path $portableDir "config"
Copy-Item "config" $configDest -Recurse -Force
Remove-Item (Join-Path $configDest "__pycache__") -Recurse -Force -ErrorAction SilentlyContinue
$buildInfoPath = Join-Path $configDest "build_info.py"
if (Test-Path $buildInfoPath) {
    Remove-Item $buildInfoPath -Force -ErrorAction SilentlyContinue
}

# Copy the loose asset tree the app prefers over its bundled copy.
# Icons and images only: videos/ is demo media and icons/old is dead art.
$assetsDest = Join-Path $portableDir "assets"
New-Item -ItemType Directory -Path $assetsDest | Out-Null
Copy-Item "assets/icons"  (Join-Path $assetsDest "icons")  -Recurse -Force
Copy-Item "assets/images" (Join-Path $assetsDest "images") -Recurse -Force
Remove-Item (Join-Path $assetsDest "icons/old") -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem $assetsDest -Recurse -Force -Include 'Thumbs.db','.DS_Store' |
    Remove-Item -Force -ErrorAction SilentlyContinue

# Copy notices folder
Copy-Item "notices" (Join-Path $portableDir "notices") -Recurse -Force

# Copy the branded updater so in-app updates work from the portable build too.
$updaterSrc = Join-Path $DIST_DIR "updater.exe"
if (Test-Path $updaterSrc) {
    Copy-Item $updaterSrc (Join-Path $portableDir "updater.exe") -Force
} else {
    Write-Warning "updater.exe not found in $DIST_DIR; portable build will have no in-app updater"
}

# Copy license
Copy-Item "LICENSE" (Join-Path $portableDir "LICENSE") -Force

# Create zip file
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory($portableDir, $portableZip, [System.IO.Compression.CompressionLevel]::Optimal, $false)

Write-Host "Created portable zip: $portableZip" -ForegroundColor Cyan

# Clean up temporary directory
Remove-Item $portableDir -Recurse -Force

Write-Host "Build complete: $DIST_DIR" -ForegroundColor Green
