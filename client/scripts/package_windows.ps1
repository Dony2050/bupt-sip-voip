# Shared by local Release builds and the Windows runner. Use an x64 MSVC shell.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Binary,
    [Parameter(Mandatory)][string]$QtPrefix,
    [Parameter(Mandatory)][string]$VcpkgPrefix,
    [Parameter(Mandatory)][string]$Destination
)
$ErrorActionPreference = "Stop"
if (!(Test-Path -LiteralPath $Binary -PathType Leaf)) { throw "Missing binary $Binary" }
if (Test-Path -LiteralPath $Destination) { throw "Use a new package directory: $Destination" }
$pkg = (New-Item -ItemType Directory -Path $Destination).FullName
$exe = Join-Path $pkg "BUPT-SipPhone.exe"
Copy-Item -LiteralPath $Binary -Destination $exe
$deploy = Join-Path $QtPrefix "bin\windeployqt.exe"
if (!(Test-Path $deploy)) { throw "windeployqt not found in $QtPrefix" }
& $deploy --release --no-translations --no-compiler-runtime $exe
if ($LASTEXITCODE -ne 0) { throw "windeployqt failed" }

# The vcpkg prefix contains x64 Release DLLs only. Never deploy debug DLLs.
Get-ChildItem (Join-Path $VcpkgPrefix "bin") -Filter "*.dll" |
    Where-Object { $_.Name -match "^(lib)?(SDL2|openh264|vpx|opus)" } |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $pkg -Force }
if (!$env:VCToolsRedistDir) { throw "Start in a Visual Studio x64 developer shell" }
$crt = Get-ChildItem (Join-Path $env:VCToolsRedistDir "x64") -Directory -Filter "Microsoft.VC*.CRT" |
    Select-Object -First 1
if (!$crt) { throw "Missing x64 Visual C++ redistributable" }
Get-ChildItem $crt.FullName -Filter "*.dll" | Copy-Item -Destination $pkg -Force
foreach ($file in @("Qt6Core.dll","Qt6Gui.dll","Qt6Network.dll","Qt6Widgets.dll",
                     "platforms\qwindows.dll","vcruntime140.dll","msvcp140.dll")) {
    if (!(Test-Path (Join-Path $pkg $file))) { throw "Missing required runtime $file" }
}
Copy-Item (Join-Path $PSScriptRoot "README_Windows.txt") $pkg
$stamp = & git -C $PSScriptRoot rev-parse HEAD 2>$null
if ($LASTEXITCODE -eq 0) { Set-Content (Join-Path $pkg "SOURCE_COMMIT.txt") $stamp -Encoding ascii }
$originalPath = $env:PATH
$originalPlugins = $env:QT_PLUGIN_PATH
$log = Join-Path ([IO.Path]::GetTempPath()) ([IO.Path]::GetRandomFileName())
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:QT_PLUGIN_PATH = ""
    $process = Start-Process -FilePath $exe -WorkingDirectory $pkg -ArgumentList "--self-test","--null-audio" -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    $output = Get-Content -Raw -Encoding utf8 $log
    Write-Host $output
    Get-Content "$log.err"
    if ($process.ExitCode -ne 0) { throw "Self-test exit code $($process.ExitCode)" }
    foreach ($required in @("Self-Test completed cleanly", "VIDEO: H264/", "VIDEO: VP8/", "AUDIO: opus/", "AUDIO: PCMU/", "AUDIO: PCMA/", "BUPT Studio Cam", "QtSink Renderer")) {
        if (!$output -or $output -notmatch [regex]::Escape($required)) { throw "Missing codec or device: $required" }
    }
} finally {
    $env:PATH = $originalPath
    $env:QT_PLUGIN_PATH = $originalPlugins
    Remove-Item -LiteralPath $log,"$log.err" -ErrorAction SilentlyContinue
}
Write-Host "Portable package tested: $pkg"
