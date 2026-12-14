$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backup = Join-Path $root '.rollback\security-fix-20261213'
$files = Get-Content -LiteralPath (Join-Path $backup 'manifest.json') -Raw | ConvertFrom-Json
foreach ($file in $files) {
    $source = Join-Path $backup $file
    $destination = Join-Path $root $file
    if (-not (Test-Path -LiteralPath $source)) { throw "Missing backup: $file" }
    Copy-Item -LiteralPath $source -Destination $destination -Force
}
Write-Output 'Security-fix files restored to their pre-fix state.'
