param([string]$Destination = '', [switch]$NoShortcut)
$ErrorActionPreference = 'Stop'
$package = $PSScriptRoot
$source = [IO.Path]::GetFullPath((Join-Path $package 'app'))
if (-not $Destination) { $Destination = Join-Path $env:LOCALAPPDATA 'Programs\ShwetaBeta' }
$target = [IO.Path]::GetFullPath($Destination)
if ((Split-Path $target -Leaf) -ne 'ShwetaBeta' -or $target.StartsWith($source, [StringComparison]::OrdinalIgnoreCase) -or
    $package.StartsWith($target + '\', [StringComparison]::OrdinalIgnoreCase) -or $package -eq $target) { throw 'Invalid install directory' }
$manifest = Get-Content -LiteralPath (Join-Path $package 'checksums.json') -Raw | ConvertFrom-Json
if (-not ($manifest.path -contains 'ShwetaBeta.exe')) { throw 'Application missing from manifest' }
foreach ($item in $manifest) {
    $path = [IO.Path]::GetFullPath((Join-Path $source $item.path))
    if (-not $path.StartsWith($source + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe package path' }
    $stream = [IO.File]::OpenRead($path)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { $hash = [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $algorithm.Dispose() }
    if ($hash -ne $item.sha256) { throw "Damaged package file: $($item.path)" }
}
foreach ($process in @(Get-Process -Name ShwetaBeta -ErrorAction SilentlyContinue)) {
    if ($process.Path -eq (Join-Path $target 'ShwetaBeta.exe')) { throw 'Close Shweta Beta before installing an update.' }
}
$suffix = [Guid]::NewGuid().ToString('N')
$incoming = $target + '.incoming-' + $suffix
$previous = ''
New-Item -ItemType Directory -Path $incoming -Force | Out-Null
foreach ($item in $manifest) {
    $path = Join-Path $incoming $item.path
    New-Item -ItemType Directory -Path (Split-Path $path) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $source $item.path) -Destination $path
}
if (Test-Path -LiteralPath $target) {
    $previous = $target + '.previous-' + $suffix
    Move-Item -LiteralPath $target -Destination $previous
}
try {
    Move-Item -LiteralPath $incoming -Destination $target
} catch {
    if ($previous -and (Test-Path -LiteralPath $previous)) { Move-Item -LiteralPath $previous -Destination $target }
    throw
}
$shortcut = ''
@{target=$target; previous=$previous; shortcut=$shortcut} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $package 'install-state.json') -Encoding UTF8
if (-not $NoShortcut) {
    try {
        $shortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Shweta Beta.lnk'
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($shortcut)
        $link.TargetPath = Join-Path $target 'ShwetaBeta.exe'
        $link.WorkingDirectory = $target
        $link.Save()
    } catch { Write-Warning 'Installed successfully, but desktop shortcut could not be created.'; $shortcut = '' }
}
@{target=$target; previous=$previous; shortcut=$shortcut} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $package 'install-state.json') -Encoding UTF8
Write-Output 'Shweta Beta installed. Use the desktop shortcut to connect. UNDO_INSTALL.cmd restores the previous installation.'
