param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($PSScriptRoot)
$backup = Join-Path $root '.rollback\public-beta-20261213'
$files = Get-Content -LiteralPath (Join-Path $backup 'manifest.json') -Raw | ConvertFrom-Json
foreach ($file in $files) {
    $target = [IO.Path]::GetFullPath((Join-Path $root $file))
    if (-not $target.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe rollback path' }
    if (-not (Test-Path -LiteralPath (Join-Path $backup $file) -PathType Leaf)) { throw "Missing snapshot: $file" }
}
if ($CheckOnly) { Write-Output "Rollback verified: $($files.Count) original files"; exit 0 }
foreach ($file in $files) {
    $target = Join-Path $root $file
    New-Item -ItemType Directory -Path (Split-Path $target) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $backup $file) -Destination $target -Force
}
Write-Output 'Pre-beta source restored. Restart Shweta to load it. New beta tools and artifacts remain separate.'
