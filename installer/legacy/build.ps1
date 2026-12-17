param([string]$Compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$stage = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
try {
    Expand-Archive -LiteralPath ../payload.zip -DestinationPath $stage
    $tar = Join-Path $stage 'payload.tar'
    & tar.exe -cf $tar -C $stage NbtXDrive
    if ($LASTEXITCODE) { throw 'tar failed' }
    & $Compiler /nologo /target:exe /out:NbtXDrive-Installer.exe /resource:../remote.sh,remote.sh "/resource:${tar},payload.tar" Installer.cs
    if ($LASTEXITCODE) { throw 'Compilation failed' }
    & .\NbtXDrive-Installer.exe --self-test
    if ($LASTEXITCODE) { throw 'Installer self-test failed' }
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    Pop-Location
}
