# Embed an already verified portable archive. Run from Windows PowerShell or pwsh.
param(
    [string]$Archive = (Join-Path $PSScriptRoot '..\release-windows\BUPT-SipPhone-win64.zip'),
    [string]$Output = (Join-Path $PSScriptRoot '..\release-windows\BUPT-SipPhone.exe'),
    [string]$Manifest = (Join-Path $PSScriptRoot '..\docs\桌面发行校验.json'),
    [string]$Source = (Join-Path $PSScriptRoot 'WindowsSingle.cs')
)
$ErrorActionPreference = 'Stop'
$build = (Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json).windows
$ExpectedSha256 = $build.zipSha256
if ((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ne $ExpectedSha256) { throw 'Unexpected portable ZIP' }
if (Test-Path -LiteralPath $Output) { throw "Output already exists: $Output" }
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $csc)) { throw 'The .NET Framework x64 compiler is required' }
$scratch = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null
try {
    Copy-Item -LiteralPath $Archive -Destination (Join-Path $scratch 'desktop.zip')
    Copy-Item -LiteralPath $Source -Destination (Join-Path $scratch 'WindowsSingle.cs')
    $entries = @($ExpectedSha256) + @($build.files.psobject.Properties | ForEach-Object { "$($_.Value) $($_.Name)" })
    Set-Content -LiteralPath (Join-Path $scratch 'desktop.files') -Encoding UTF8 -Value $entries
    Push-Location -LiteralPath $scratch
    try {
        & $csc /nologo /codepage:65001 /target:winexe /platform:anycpu /optimize+ /out:BUPT-SipPhone.exe /resource:desktop.zip,desktop.zip /resource:desktop.files,desktop.files /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll /reference:System.Windows.Forms.dll WindowsSingle.cs
        if ($LASTEXITCODE -ne 0) { throw 'Launcher compilation failed' }
    } finally { Pop-Location }
    [IO.File]::Copy((Join-Path $scratch 'BUPT-SipPhone.exe'), $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output), $false)
    Get-FileHash -LiteralPath $Output -Algorithm SHA256
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force
}
