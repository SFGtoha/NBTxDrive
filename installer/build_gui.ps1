param([string]$Python = "python", [switch]$Qt)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & $Python build_ssh_provider.py
    if ($LASTEXITCODE) { throw 'SSH companion build failed' }
    $frontend = if ($Qt) { 'qt_gui.py' } else { 'gui.py' }
    $layout = if ($Qt) {
        @('--onedir', '--contents-directory', 'Docs', '--icon', 'nbtxdrive.ico', '--add-data', 'nbtxdrive.ico;.')
    } else { @('--onefile') }
    & $Python -m PyInstaller --noconfirm --clean @layout --windowed --name NBTxDrive-Installer-GUI --add-data "version.txt;." --add-data "build/ssh-provider/ssh-provider.sha256;." --add-data "remote.sh;." --add-data "payload.zip;." --add-data "nbt_compare;." --add-data "reboot/nbt_reset;reboot" $frontend
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }
    if ($Qt) {
        # The Widgets interface uses Qt's raster paint engine and needs no Mesa OpenGL fallback.
        $softwareOpenGl = 'dist/NBTxDrive-Installer-GUI/Docs/PySide6/opengl32sw.dll'
        if (Test-Path -LiteralPath $softwareOpenGl) { Remove-Item -LiteralPath $softwareOpenGl }
    }
    $exe = if ($Qt) { 'dist/NBTxDrive-Installer-GUI/NBTxDrive-Installer-GUI.exe' } else { 'dist/NBTxDrive-Installer-GUI.exe' }
    $test = Start-Process -FilePath (Resolve-Path $exe) -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
    if ($test.ExitCode) { throw 'Installer self-test failed' }
} finally { Pop-Location }
