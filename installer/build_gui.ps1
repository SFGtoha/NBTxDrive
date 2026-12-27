param([string]$Python = "python")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & $Python build_ssh_provider.py
    if ($LASTEXITCODE) { throw 'SSH companion build failed' }
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name NBTxDrive-Installer-GUI --add-data "version.txt;." --add-data "build/ssh-provider/ssh-provider.sha256;." --add-data "remote.sh;." --add-data "payload.zip;." --add-data "nbt_compare;." --add-data "reboot/nbt_reset;reboot" gui.py
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }
    $test = Start-Process -FilePath (Resolve-Path 'dist/NBTxDrive-Installer-GUI.exe') -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
    if ($test.ExitCode) { throw 'Installer self-test failed' }
} finally { Pop-Location }
