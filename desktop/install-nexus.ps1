param(
    [string]$Destination = (Join-Path $env:LOCALAPPDATA 'Programs\Nexus AI'),
    [switch]$NoShortcut
)
$ErrorActionPreference = 'Stop'
$archive = Join-Path $PSScriptRoot 'Nexus-Windows-x64.zip'
if (!(Test-Path -LiteralPath $archive -PathType Leaf)) { throw "Place the Nexus ZIP beside this installer." }
$directory = New-Item -ItemType Directory -Path $Destination -ErrorAction Stop
& tar.exe -xf $archive -C $directory.FullName
if ($LASTEXITCODE) { throw "Extraction failed in $directory." }
$executable = Join-Path $directory.FullName 'Nexus AI.exe'
if (!(Test-Path -LiteralPath $executable -PathType Leaf)) { throw 'The archive is missing Nexus AI.exe.' }
if (!$NoShortcut) {
    $menu = [Environment]::GetFolderPath('Programs')
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $menu 'Nexus AI.lnk'))
    $link.TargetPath = $executable
    $link.WorkingDirectory = $directory.FullName
    $link.Save()
}
Write-Output $executable
