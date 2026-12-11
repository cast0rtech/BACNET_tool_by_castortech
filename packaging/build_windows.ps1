param([string] $Python = "", [switch] $SkipAppBuild)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

if (-not $Python) {
    $Candidate = Join-Path $RepoRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $Candidate) { $Python = $Candidate }
    else { throw 'Create the project virtual environment first and install PyInstaller, bacpypes3, and httpx.' }
}

$BuildDist = Join-Path $RepoRoot 'build\dist'
$AppDir = Join-Path $BuildDist 'Bacnet_CT_Tool'
$SetupWork = Join-Path $RepoRoot 'build\installer-pyinstaller'
$SpecDir = Join-Path $RepoRoot 'build\spec-installer'
$InstallerDir = Join-Path $RepoRoot 'dist'
New-Item -ItemType Directory -Force -Path $InstallerDir | Out-Null

if (-not $SkipAppBuild) {
    $AppArgs = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed',
        '--name', 'Bacnet_CT_Tool', '--distpath', $BuildDist,
        '--workpath', (Join-Path $RepoRoot 'build\pyinstaller'), '--specpath', (Join-Path $RepoRoot 'build\spec'),
        '--collect-all', 'bacpypes3', '--collect-all', 'httpx', '--collect-all', 'certifi',
        '--hidden-import', 'bacnet_tool.discovery', '--hidden-import', 'bacnet_tool.vendor_intel',
        '--hidden-import', 'bacnet_tool.object_browser', '--hidden-import', 'bacnet_tool.realtime_reader',
        'bacnet_tool/windows_app.py')
    & $Python @AppArgs
    if ($LASTEXITCODE -ne 0) { throw "Application packaging failed with exit code $LASTEXITCODE" }
}
if (-not (Test-Path -LiteralPath (Join-Path $AppDir 'Bacnet_CT_Tool.exe'))) {
    throw "The packaged application was not found in $AppDir. Run without -SkipAppBuild."
}

foreach ($file in @('README.md', 'GUIA.md', 'SECURITY.md', 'SECURITY_ASSESSMENT.md')) {
    Copy-Item -LiteralPath (Join-Path $RepoRoot $file) -Destination $AppDir -Force
}
Copy-Item -LiteralPath (Join-Path $RepoRoot 'LICENSE') -Destination (Join-Path $AppDir 'LICENSE.txt') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'uninstall.vbs') -Destination (Join-Path $AppDir 'uninstall.vbs') -Force
& $Python (Join-Path $PSScriptRoot 'create_sbom.py') --output (Join-Path $AppDir 'SBOM.spdx.json') --version '0.1.0'
if ($LASTEXITCODE -ne 0) { throw "SBOM generation failed with exit code $LASTEXITCODE" }

$PayloadDir = Join-Path $RepoRoot 'build\installer'
New-Item -ItemType Directory -Force -Path $PayloadDir | Out-Null
$PayloadZip = Join-Path $PayloadDir 'Bacnet_CT_Tool.zip'
Compress-Archive -Path (Join-Path $AppDir '*') -DestinationPath $PayloadZip -CompressionLevel Optimal -Force

$SetupArgs = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
    '--name', 'Bacnet_CT_Tool_Setup', '--distpath', $InstallerDir,
    '--workpath', $SetupWork, '--specpath', $SpecDir,
    '--add-data', "$PayloadZip;payload", 'packaging/installer_app.py')
& $Python @SetupArgs
if ($LASTEXITCODE -ne 0) { throw "Installer packaging failed with exit code $LASTEXITCODE" }

$Installer = Join-Path $InstallerDir 'Bacnet_CT_Tool_Setup.exe'
$Hash = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath (Join-Path $InstallerDir 'Bacnet_CT_Tool_Setup.exe.sha256') -Value "$Hash  Bacnet_CT_Tool_Setup.exe" -Encoding ascii
Write-Host "Created $Installer"
Write-Host "SHA-256: $Hash"
