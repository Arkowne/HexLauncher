$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Version = if ($env:VERSION) { $env:VERSION } else { "0.1.0" }

if (!(Test-Path ".venv-build\Scripts\python.exe")) {
  python -m venv .venv-build
}
$Py = ".venv-build\Scripts\python.exe"

& $Py -m pip install --upgrade pip
& $Py -m pip install pyinstaller .

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force release | Out-Null
Remove-Item -Force "release\HexLauncher-$Version-windows-x86_64.zip" -ErrorAction SilentlyContinue
Remove-Item -Force "release\HexLauncher-Setup-$Version.exe" -ErrorAction SilentlyContinue

& $Py -m PyInstaller --noconfirm --clean --windowed `
  --name HexLauncher `
  --icon HexLauncher.ico `
  --add-data "patch.py;." `
  --paths . `
  --hidden-import Crypto `
  --collect-submodules Crypto `
  --hidden-import win32crypt `
  --hidden-import requests `
  --hidden-import subprocess `
  --collect-data minecraft_launcher_lib `
  --collect-submodules minecraft_launcher_lib `
  packaging/entry.py

if (!(Test-Path "dist\HexLauncher\HexLauncher.exe")) {
  throw "HexLauncher.exe introuvable apres PyInstaller."
}

Compress-Archive -Path "dist\HexLauncher\*" -DestinationPath "release\HexLauncher-$Version-windows-x86_64.zip" -Force

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $iscc)) {
  $iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
}

if (Test-Path $iscc) {
  & $iscc "/DMyAppVersion=$Version" "packaging\HexLauncher.iss"
  if ($LASTEXITCODE -ne 0) {
    throw "La compilation Inno Setup a echoue."
  }
  if (!(Test-Path "release\HexLauncher-Setup-$Version.exe")) {
    throw "L'installateur n'a pas ete genere."
  }
} else {
  Write-Warning "Inno Setup introuvable : l'installateur Windows n'est pas genere."
}

Write-Host "Build Windows termine :"
Get-ChildItem release