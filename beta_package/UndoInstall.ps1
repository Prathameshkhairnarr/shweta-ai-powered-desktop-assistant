$ErrorActionPreference = 'Stop'
$state = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'install-state.json') -Raw | ConvertFrom-Json
if ($state.undone) { Write-Output 'This installation was already undone.'; exit 0 }
$target = [IO.Path]::GetFullPath($state.target)
if ((Split-Path $target -Leaf) -ne 'ShwetaBeta') { throw 'Invalid install state' }
$previous = $state.previous
if ($previous) {
    $previous = [IO.Path]::GetFullPath($previous)
    if (-not $previous.StartsWith($target + '.previous-', [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path $previous) -ne (Split-Path $target) -or -not (Test-Path -LiteralPath $previous)) { throw 'Previous installation is unavailable' }
}
foreach ($process in @(Get-Process -Name ShwetaBeta -ErrorAction SilentlyContinue)) {
    if ($process.Path -eq (Join-Path $target 'ShwetaBeta.exe')) { throw 'Close Shweta Beta before undoing installation.' }
}
$removed = $target + '.removed-' + [Guid]::NewGuid().ToString('N')
if (Test-Path -LiteralPath $target) { Move-Item -LiteralPath $target -Destination $removed }
if ($previous) {
    try { Move-Item -LiteralPath $previous -Destination $target }
    catch {
        if (Test-Path -LiteralPath $removed) { Move-Item -LiteralPath $removed -Destination $target }
        throw
    }
}
@{target=$target; previous=$previous; shortcut=$state.shortcut; undone=$true} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'install-state.json') -Encoding UTF8
if (-not $previous -and $state.shortcut) {
    $expected = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Shweta Beta.lnk'
    if ($state.shortcut -eq $expected -and (Test-Path -LiteralPath $expected)) {
        $shell = New-Object -ComObject WScript.Shell
        if ($shell.CreateShortcut($expected).TargetPath -eq (Join-Path $target 'ShwetaBeta.exe')) { Remove-Item -LiteralPath $expected }
    }
}
Write-Output 'Installation undone. User settings and files were preserved.'
