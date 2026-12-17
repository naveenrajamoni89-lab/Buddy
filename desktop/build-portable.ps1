$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & npm.cmd run build
    if ($LASTEXITCODE) { throw 'Renderer build failed.' }
    $exe = & node package-windows.cjs --portable
    if ($LASTEXITCODE) { throw 'Packaging failed.' }
    $appDir = Split-Path $exe
    $distribution = New-Item -ItemType Directory -Path ($appDir + '-installer')
    $archive = Join-Path $distribution.FullName 'Nexus-Windows-x64.zip'
    & tar.exe --format zip --options zip:compression=store -cf $archive -C $appDir .
    if ($LASTEXITCODE) { throw 'Archive creation failed.' }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'install-nexus.ps1') -Destination $distribution.FullName
    $hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -LiteralPath (Join-Path $distribution.FullName 'SHA256SUMS.txt') -Encoding ascii -Value "$hash  Nexus-Windows-x64.zip"
    Write-Output $distribution.FullName
} finally {
    Pop-Location
}
