# Builds Postcraft-Setup.exe from scratch:
#   1. interface (React)   frontend/  ->  web/dist
#   2. app (PyInstaller)   ->  dist/Postcraft/Postcraft.exe, Python bundled
#   3. installer (Inno)    ->  packaging/Output/Postcraft-Setup-<version>.exe
#
# Needs: Python with requirements.txt + pyinstaller + pystray, Node 20+,
# and Inno Setup (https://jrsoftware.org/isdl.php).
# Run from the project folder:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "1/3 Building the interface..."
Push-Location frontend
npm install --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
npm run build
if ($LASTEXITCODE -ne 0) { throw "Interface build failed" }
Pop-Location

Write-Host "2/3 Building Postcraft.exe..."
pyinstaller packaging\postcraft.spec --noconfirm --distpath dist --workpath build
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "3/3 Building the installer..."
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 7\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup not found. Install it from https://jrsoftware.org/isdl.php" }
& $iscc packaging\postcraft.iss
if ($LASTEXITCODE -ne 0) { throw "Installer build failed" }

Get-ChildItem packaging\Output\*.exe | ForEach-Object { Write-Host ("Done: {0} ({1:N0} MB)" -f $_.FullName, ($_.Length / 1MB)) }
