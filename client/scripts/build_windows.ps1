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
    [ValidateSet("Release")][string]$BuildType = "Release",
    [string]$Generator = "Visual Studio 17 2022",
    [switch]$SkipPjsipBuild,
    [switch]$ReusePjsipBuild,
    [bool]$Win32Gui = $true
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
$IceUpdate = (Join-Path $ClientDir "config\pj_ice_update.cmake") -replace '\\', '/'

Write-Host "=== BUPT-SipPhone Windows x64 Build ===" -ForegroundColor Cyan
Write-Host "ClientDir   : $ClientDir"
Write-Host "BuildType   : $BuildType"
Write-Host "Generator   : $Generator"

# Normalize QtPrefix (allow passing either root C:\Qt\6.x\msvc2022_64 or ...\lib\cmake\Qt6)
if ($QtPrefix -and (Split-Path $QtPrefix -Leaf) -eq "Qt6") {
    $QtPrefix = Resolve-Path (Join-Path $QtPrefix "..\..\..")
}

if (!$QtPrefix -or !$VcpkgPrefix) { throw "Specify QtPrefix and VcpkgPrefix (installed/x64-windows)" }
$QtPrefix = (Resolve-Path -LiteralPath $QtPrefix).Path -replace '\\', '/'
$VcpkgPrefix = (Resolve-Path -LiteralPath $VcpkgPrefix).Path -replace '\\', '/'
if (!$env:VCToolsRedistDir) { throw "Use the x64 Visual Studio developer PowerShell" }
$IgnorePrefixes = "-DCMAKE_IGNORE_PREFIX_PATH=C:/Strawberry/c;C:/msys64/mingw64;C:/msys64/usr"
$PrefixPaths = @($VcpkgPrefix)
if ($OpenH264Prefix) { $PrefixPaths += ($OpenH264Prefix -replace '\\', '/') }
if ($Sdl2Prefix) { $PrefixPaths += ($Sdl2Prefix -replace '\\', '/') }

# 1. Ensure PJSIP 2.18 source exists
New-Item -ItemType Directory -Force -Path $ThirdPartyDir | Out-Null
if (-not (Test-Path (Join-Path $PjSrcDir "CMakeLists.txt"))) {
    Write-Host "[1/5] Cloning PJSIP 2.18..." -ForegroundColor Yellow
    git clone --depth 1 --branch 2.18 https://github.com/pjsip/pjproject.git $PjSrcDir
    if ($LASTEXITCODE -ne 0) { throw "PJSIP clone failed" }
}
if ((git -C $PjSrcDir rev-parse HEAD) -ne "bd4a7189d83d94237b6f42f3b8274664dbe6ff94") { throw "Expected pjproject tag 2.18" }
git -C $PjSrcDir diff --quiet HEAD --
if ($LASTEXITCODE -ne 0) { throw "Modified pjproject source. Use a clean 2.18 checkout." }

# 2. Sync config_site.h
if (Test-Path $SiteConfigSrc) {
    $SiteConfigDst = Join-Path $PjSrcDir "pjlib\include\pj\config_site.h"
    Copy-Item -Force $SiteConfigSrc $SiteConfigDst
    Write-Host "[2/5] Synced config_site.h -> $SiteConfigDst" -ForegroundColor Green
} else {
    throw "Missing $SiteConfigSrc"
}

# 3. Build & install PJSIP 2.18 static libraries
$stampPath = Join-Path $PjInstallDir "build-inputs.txt"
$inputs = @(
    (git -C $PjSrcDir rev-parse HEAD),
    (Get-FileHash $SiteConfigSrc).Hash,
    (Get-FileHash $IceUpdate).Hash,
    (Get-FileHash $PSCommandPath).Hash,
    (Get-FileHash (Join-Path $VcpkgPrefix "..\vcpkg\status")).Hash,
    $Generator, $BuildType, ($PrefixPaths -join ";"), $env:VCToolsVersion
) -join "|"
$match = (Test-Path -LiteralPath $stampPath) -and
    (Test-Path -LiteralPath (Join-Path $PjInstallDir "lib\cmake\Pj\PjConfig.cmake")) -and
    ((Get-Content -Raw -LiteralPath $stampPath).Trim() -ceq $inputs)
if ($SkipPjsipBuild -and !$match) { throw "PJSIP inputs changed. Omit -SkipPjsipBuild to rebuild." }
if ($match -and ($ReusePjsipBuild -or $SkipPjsipBuild)) {
    Write-Host "[3/5] Reusing PJSIP after checking the toolchain, source and configuration"
} else {
    Remove-Item -LiteralPath $stampPath -ErrorAction SilentlyContinue
    Write-Host "[3/5] Configuring and building PJSIP 2.18..." -ForegroundColor Yellow
    $PjCmakeArgs = @(
        "-S", $PjSrcDir,
        "-B", $PjBuildDir,
        "-G", $Generator,
        "-DCMAKE_PROJECT_pjproject_INCLUDE=$IceUpdate",
        "-DCMAKE_INSTALL_PREFIX=$PjInstallDir",
        "-DBUILD_SHARED_LIBS=OFF",
        "-DPJ_WITH_CXX=ON",
        "-DPJ_BUILD_PJSUA2=ON",
        "-DPJLIB_WITH_SSL=schannel", "-DSRTP_WITH_OPENSSL=OFF",
        "-DPJMEDIA_WITH_VIDEO=ON", "-DPJMEDIA_WITH_FFMPEG=OFF",
        "-DPJMEDIA_WITH_VIDEODEV_DSHOW=ON", "-DPJMEDIA_WITH_VIDEODEV_SDL=ON",
        "-DPJMEDIA_WITH_OPEN_H264_CODEC=ON", "-DPJMEDIA_WITH_VPX_CODEC=ON", "-DPJMEDIA_WITH_OPUS_CODEC=ON",
        $IgnorePrefixes,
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

    & cmake --fresh @PjCmakeArgs
    if ($LASTEXITCODE -ne 0) { throw "PJSIP CMake configure failed" }

    $cache = Get-Content (Join-Path $PjBuildDir "CMakeCache.txt")
    foreach ($feature in @("VIDEO","VIDEODEV_DSHOW","VIDEODEV_SDL","OPEN_H264_CODEC","VPX_CODEC","OPUS_CODEC")) {
        if ($cache -notcontains "PJMEDIA_WITH_$($feature):BOOL=ON") { throw "PJSIP disabled $feature" }
    }
    & cmake --build $PjBuildDir --config $BuildType --parallel
    if ($LASTEXITCODE -ne 0) { throw "PJSIP build failed" }

    & cmake --install $PjBuildDir --config $BuildType
    if ($LASTEXITCODE -ne 0) { throw "PJSIP install failed" }
    Set-Content $stampPath $inputs -Encoding utf8
}

# 4. Configure and build BUPT-SipPhone
Write-Host "[4/5] Building BUPT-SipPhone..." -ForegroundColor Yellow
$AppPrefixes = @(($PjInstallDir -replace '\\', '/'), $QtPrefix) + $PrefixPaths
$AppCmakeArgs = @(
    "-S", $ClientDir,
    "-B", $AppBuildDir,
    "-G", $Generator,
    "-DPJSIP_PREFIX=$PjInstallDir",
    $IgnorePrefixes,
    "-DCMAKE_PREFIX_PATH=$($AppPrefixes -join ';')",
    "-DBUPT_WIN32_GUI=$(if ($Win32Gui) { 'ON' } else { 'OFF' })"
)
if ($Generator -like "Visual Studio*") {
    $AppCmakeArgs += @("-A", "x64")
} else {
    $AppCmakeArgs += "-DCMAKE_BUILD_TYPE=$BuildType"
}

& cmake --fresh @AppCmakeArgs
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

$originalPath = $env:PATH
try {
    $env:PATH = "$QtPrefix\bin;$originalPath"
    ctest --test-dir $AppBuildDir -C $BuildType --output-on-failure
    if ($LASTEXITCODE -ne 0) { throw "Client regression tests failed" }
} finally { $env:PATH = $originalPath }

# 5. Same deployment and isolated self-test as CI, preserving prior packages.
if (Test-Path $DistDir) {
    Move-Item $DistDir "$DistDir.previous-$(Get-Date -Format yyyyMMddHHmmss)"
}
& (Join-Path $PSScriptRoot "package_windows.ps1") -Binary $BuiltExe -QtPrefix $QtPrefix -VcpkgPrefix $VcpkgPrefix -Destination $DistDir
