param(
    [switch] $Gui,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]] $ToolArgs
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $RepoRoot

$VenvPython = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    if (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv --system-site-packages (Join-Path $RepoRoot '.venv')
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.11 -m venv --system-site-packages (Join-Path $RepoRoot '.venv')
    } else {
        Write-Error 'No encontré Python. Instala Python 3.11 o superior y vuelve a ejecutar el lanzador.'
        exit 1
    }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# Reuse packages already installed for the current Python user. This also
# repairs environments created by an earlier launcher version.
$VenvConfig = Join-Path $RepoRoot '.venv\pyvenv.cfg'
if (Test-Path -LiteralPath $VenvConfig) {
    $ConfigText = Get-Content -LiteralPath $VenvConfig -Raw
    if ($ConfigText -match 'include-system-site-packages\s*=\s*false') {
        $ConfigText = [regex]::Replace($ConfigText, 'include-system-site-packages\s*=\s*false', 'include-system-site-packages = true')
        Set-Content -LiteralPath $VenvConfig -Value $ConfigText -NoNewline
    }
}

$PipCheck = & $VenvPython -c "import pip._vendor.packaging" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Reparando pip del entorno virtual...' -ForegroundColor Cyan
    & $VenvPython -m ensurepip --upgrade --default-pip
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$Installed = & $VenvPython -c "import importlib.util, tkinter; print(int(importlib.util.find_spec('bacnet_tool') is not None and importlib.util.find_spec('bacpypes3') is not None and importlib.util.find_spec('httpx') is not None))"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($Installed.Trim() -ne '1') {
    Write-Host 'Instalando dependencias BACnet necesarias...' -ForegroundColor Cyan
    & $VenvPython -m pip install bacpypes3 httpx
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if ($ToolArgs.Count -eq 0) {
    if (-not $Gui) {
        Write-Host 'Ejemplo: .\run-bacnet.cmd --interface 192.168.10.20/24' -ForegroundColor Yellow
        Write-Host 'Para consultar opciones, ejecuta: .\run-bacnet.cmd --help' -ForegroundColor Yellow
        $ToolArgs = @('--help')
    }
}

$env:PYTHONUTF8 = '1'
if ($Gui) {
    & $VenvPython -m bacnet_tool.gui
    exit $LASTEXITCODE
}
& $VenvPython -m bacnet_tool.cli @ToolArgs
exit $LASTEXITCODE
