<#
.SYNOPSIS
    Build and package BUPT-SipPhone (Qt 6 + PJSIP 2.18) on Windows x64 (MSVC).

.DESCRIPTION
    1. Clones PJSIP 2.18 (if not already present) into client\third_party\pjproject
    2. Copies client\config\config_site.h into pjproject\pjlib\include\pj\config_site.h
    3. Configures, builds, and installs PJSIP 2.18 static libraries into client\third_party\pjsip-install
    4. Configures and builds BUPT-SipPhone.exe with CMake + MSVC
    5. Runs windeployqt, bundles runtime DLLs, runs --self-test, and produces dist\BUPT-SipPhone-win64\

.EXAMPLE
    .\client\scripts\build_windows.ps1 -QtPrefix "C:\Qt\6.8.3\msvc2022_64" -VcpkgPrefix "C:\vcpkg\installed\x64-windows"
#>

[CmdletBinding()]
param(
    [string]$QtPrefix = $env:Qt6_DIR,
    [string]$VcpkgPrefix = "",
    [string]$OpenH264Prefix = "",
    [string]$Sdl2Prefix = "",
    [string]$BuildType = "Release",
    [string]$Generator = "Visual Studio 17 2022",
    [switch]$SkipPjsipBuild,
    [switch]$Win32Gui
)

$ErrorActionPreference = "Stop"

$ClientDir = Resolve-Path (Join-Path $PSScriptRoot "..")
$ThirdPartyDir = Join-Path $ClientDir "third_party"
$PjSrcDir = Join-Path $ThirdPartyDir "pjproject"
$PjBuildDir = Join-Path $ThirdPartyDir "pjsip-build-win64"
$PjInstallDir = Join-Path $ThirdPartyDir "pjsip-install"
$AppBuildDir = Join-Path $ClientDir "build-win64"
$DistDir = Join-Path $ClientDir "dist\BUPT-SipPhone-win64"
$SiteConfigSrc = Join-Path $ClientDir "config\config_site.h"

Write-Host "=== BUPT-SipPhone Windows x64 Build ===" -ForegroundColor Cyan
Write-Host "ClientDir   : $ClientDir"
Write-Host "BuildType   : $BuildType"
Write-Host "Generator   : $Generator"

# Normalize QtPrefix (allow passing either root C:\Qt\6.x\msvc2022_64 or ...\lib\cmake\Qt6)
if ($QtPrefix -and (Split-Path $QtPrefix -Leaf) -eq "Qt6") {
    $QtPrefix = Resolve-Path (Join-Path $QtPrefix "..\..\..")
}

$PrefixPaths = @()
if ($QtPrefix) { $PrefixPaths += $QtPrefix }
if ($VcpkgPrefix) { $PrefixPaths += $VcpkgPrefix }
if ($OpenH264Prefix) { $PrefixPaths += $OpenH264Prefix }
if ($Sdl2Prefix) { $PrefixPaths += $Sdl2Prefix }

# 1. Ensure PJSIP 2.18 source exists
New-Item -ItemType Directory -Force -Path $ThirdPartyDir | Out-Null
if (-not (Test-Path (Join-Path $PjSrcDir "CMakeLists.txt"))) {
    Write-Host "[1/5] Cloning PJSIP 2.18..." -ForegroundColor Yellow
    git clone --depth 1 --branch 2.18 https://github.com/pjsip/pjproject.git $PjSrcDir
}

# 2. Sync config_site.h
if (Test-Path $SiteConfigSrc) {
    $SiteConfigDst = Join-Path $PjSrcDir "pjlib\include\pj\config_site.h"
    Copy-Item -Force $SiteConfigSrc $SiteConfigDst
    Write-Host "[2/5] Synced config_site.h -> $SiteConfigDst" -ForegroundColor Green
} else {
    throw "Missing $SiteConfigSrc"
}

# 3. Build & install PJSIP 2.18 static libraries
if (-not $SkipPjsipBuild) {
    Write-Host "[3/5] Configuring and building PJSIP 2.18..." -ForegroundColor Yellow
    $PjCmakeArgs = @(
        "-S", $PjSrcDir,
        "-B", $PjBuildDir,
        "-G", $Generator,
        "-DCMAKE_INSTALL_PREFIX=$PjInstallDir",
        "-DBUILD_SHARED_LIBS=OFF",
        "-DPJ_WITH_CXX=ON",
        "-DPJ_BUILD_PJSUA2=OFF",
        "-DPJ_BUILD_APPS=OFF",
        "-DBUILD_TESTING=OFF"
    )
    if ($Generator -like "Visual Studio*") {
        $PjCmakeArgs += @("-A", "x64")
    } else {
        $PjCmakeArgs += "-DCMAKE_BUILD_TYPE=$BuildType"
    }
    if ($PrefixPaths.Count -gt 0) {
        $PjCmakeArgs += "-DCMAKE_PREFIX_PATH=$($PrefixPaths -join ';')"
    }

    & cmake @PjCmakeArgs
    if ($LASTEXITCODE -ne 0) { throw "PJSIP CMake configure failed" }

    & cmake --build $PjBuildDir --config $BuildType --parallel
    if ($LASTEXITCODE -ne 0) { throw "PJSIP build failed" }

    & cmake --install $PjBuildDir --config $BuildType
    if ($LASTEXITCODE -ne 0) { throw "PJSIP install failed" }
}

# 4. Configure and build BUPT-SipPhone
Write-Host "[4/5] Building BUPT-SipPhone..." -ForegroundColor Yellow
$AppPrefixes = @($PjInstallDir) + $PrefixPaths
$AppCmakeArgs = @(
    "-S", $ClientDir,
    "-B", $AppBuildDir,
    "-G", $Generator,
    "-DPJSIP_PREFIX=$PjInstallDir",
    "-DCMAKE_PREFIX_PATH=$($AppPrefixes -join ';')",
    "-DBUPT_WIN32_GUI=$(if ($Win32Gui) { 'ON' } else { 'OFF' })"
)
if ($Generator -like "Visual Studio*") {
    $AppCmakeArgs += @("-A", "x64")
} else {
    $AppCmakeArgs += "-DCMAKE_BUILD_TYPE=$BuildType"
}

& cmake @AppCmakeArgs
if ($LASTEXITCODE -ne 0) { throw "BUPT-SipPhone CMake configure failed" }

& cmake --build $AppBuildDir --config $BuildType --parallel
if ($LASTEXITCODE -ne 0) { throw "BUPT-SipPhone build failed" }

# Locate built executable
$ExeCandidates = @(
    (Join-Path $AppBuildDir "$BuildType\BUPT-SipPhone.exe"),
    (Join-Path $AppBuildDir "BUPT-SipPhone.exe")
)
$BuiltExe = $ExeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $BuiltExe) {
    throw "Could not find built BUPT-SipPhone.exe under $AppBuildDir"
}

# 5. Package portable distribution directory + run self-test
Write-Host "[5/5] Packaging portable Windows bundle -> $DistDir" -ForegroundColor Yellow
if (Test-Path $DistDir) {
    Remove-Item -Recurse -Force $DistDir
}
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
Copy-Item -Force $BuiltExe (Join-Path $DistDir "BUPT-SipPhone.exe")

# Run windeployqt if available
$WinDeployQt = $null
if ($QtPrefix) {
    $Candidate = Join-Path $QtPrefix "bin\windeployqt.exe"
    if (Test-Path $Candidate) { $WinDeployQt = $Candidate }
}
if (-not $WinDeployQt) {
    $Cmd = Get-Command windeployqt.exe -ErrorAction SilentlyContinue
    if ($Cmd) { $WinDeployQt = $Cmd.Source }
}
if ($WinDeployQt) {
    & $WinDeployQt --release --no-translations --no-compiler-runtime (Join-Path $DistDir "BUPT-SipPhone.exe")
    if ($LASTEXITCODE -ne 0) { throw "windeployqt failed" }
} else {
    Write-Warning "windeployqt.exe not found; Qt DLLs were not deployed automatically."
}

# Bundle optional third-party runtime DLLs (SDL2, OpenH264, OpenSSL, VPX) if found in prefixes
foreach ($Prefix in $PrefixPaths) {
    foreach ($Sub in @("bin", "lib")) {
        $Dir = Join-Path $Prefix $Sub
        if (Test-Path $Dir) {
            Get-ChildItem -Path $Dir -Filter "*.dll" -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match "^(SDL2|openh264|libcrypto|libssl|vpx|opus|avcodec|avutil|swscale)" } |
                ForEach-Object { Copy-Item -Force $_.FullName $DistDir }
        }
    }
}

Write-Host "Running Windows self-test..." -ForegroundColor Cyan
& (Join-Path $DistDir "BUPT-SipPhone.exe") --self-test
if ($LASTEXITCODE -ne 0) {
    throw "BUPT-SipPhone.exe --self-test failed with exit code $LASTEXITCODE"
}

Write-Host "=== Build & Self-Test SUCCEEDED: $DistDir ===" -ForegroundColor Green
