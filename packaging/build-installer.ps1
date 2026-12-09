# Builds the per-user Windows installer (Inno Setup 6) with the Microsoft Edge WebView2 bootstrapper
# and writes SHA256SUMS.txt for all release files in -Out.
#
#   pwsh packaging/build-installer.ps1 -Dist "packaging/dist/YouDemall Offline" -Out release -Version 0.1.0
param(
    [Parameter(Mandatory)] [string] $Dist,
    [Parameter(Mandatory)] [string] $Out,
    [string] $Version = "1.4.3",
    [switch] $SkipBootstrapper
)
$ErrorActionPreference = "Stop"

$DistPath = (Resolve-Path $Dist).Path
New-Item -ItemType Directory -Force $Out | Out-Null
$OutPath = (Resolve-Path $Out).Path

# Find Inno Setup 6 compiler (preinstalled on GitHub Windows runners)
$iscc = Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $iscc) {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) {
    throw "Inno Setup 6 (ISCC.exe) not found. Install Inno Setup 6 or add ISCC.exe to PATH."
}

$argsList = @(
    "/DAppVersion=$Version",
    "/DDistDir=$DistPath",
    "/DOutDir=$OutPath"
)

if (-not $SkipBootstrapper) {
    $buildDir = Join-Path $PSScriptRoot "build"
    New-Item -ItemType Directory -Force $buildDir | Out-Null
    $bootstrapper = Join-Path $buildDir "MicrosoftEdgeWebview2Setup.exe"
    if (-not (Test-Path $bootstrapper)) {
        Write-Host "Downloading Microsoft Edge WebView2 Evergreen Bootstrapper..."
        $url = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
        Invoke-WebRequest -Uri $url -OutFile $bootstrapper -UseBasicParsing
    }
    $argsList += "/DWebView2Bootstrapper=$bootstrapper"
}

$iss = Join-Path $PSScriptRoot "installer.iss"
Write-Host "Building installer with $iscc ..."
& $iscc @argsList $iss
if ($LASTEXITCODE -ne 0) {
    throw "ISCC.exe failed with exit code $LASTEXITCODE"
}

$installer = Join-Path $OutPath "YouDemall-Offline-$Version-win64-setup.exe"
if (-not (Test-Path $installer)) {
    throw "Expected installer not found at $installer"
}

# Write SHA256SUMS.txt in standard sha256sum format for all .exe and .zip artifacts in $OutPath
$files = Get-ChildItem $OutPath -File | Where-Object { $_.Extension -in ".exe", ".zip" } | Sort-Object Name
$sums = foreach ($file in $files) {
    $hash = (Get-FileHash -Algorithm SHA256 -Path $file.FullName).Hash.ToLowerInvariant()
    "$hash  $($file.Name)"
}
$sumsPath = Join-Path $OutPath "SHA256SUMS.txt"
$sums | Set-Content -Encoding ascii $sumsPath
Write-Host "Built $installer ($([math]::Round((Get-Item $installer).Length / 1MB, 1)) MB)"
Write-Host "Checksums written to $sumsPath"
Get-Content $sumsPath
