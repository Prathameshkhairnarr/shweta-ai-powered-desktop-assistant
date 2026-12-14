$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$exe = Join-Path $PSScriptRoot 'dist_beta\ShwetaBeta\ShwetaBeta.exe'
$reportPath = Join-Path $PSScriptRoot 'logs\beta-packaged-final-self-test.json'
if (Test-Path -LiteralPath $reportPath) { Remove-Item -LiteralPath $reportPath }
$testDirectory = Join-Path $PSScriptRoot ('logs\offline-test-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testDirectory | Out-Null
$oldPythonPath = $env:PYTHONPATH
$oldPythonHome = $env:PYTHONHOME
$oldLocalData = $env:LOCALAPPDATA
try {
    $env:PYTHONPATH = ''
    $env:PYTHONHOME = ''
    $env:LOCALAPPDATA = $testDirectory
    $process = Start-Process -FilePath $exe -ArgumentList @('--self-test', '--self-test-output', ('"' + $reportPath + '"')) -WorkingDirectory $testDirectory -WindowStyle Hidden -PassThru
} finally {
    $env:PYTHONPATH = $oldPythonPath
    $env:PYTHONHOME = $oldPythonHome
    $env:LOCALAPPDATA = $oldLocalData
}
if (-not $process.WaitForExit(120000)) { $process.Kill(); throw 'Offline self-test timed out.' }
if (-not (Test-Path -LiteralPath $reportPath)) { throw 'Offline self-test did not produce a report.' }
$report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
$stream = [IO.File]::OpenRead($exe)
$algorithm = [Security.Cryptography.SHA256]::Create()
try { $hash = [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
finally { $stream.Dispose(); $algorithm.Dispose() }
$report | Add-Member -NotePropertyName exe_sha256 -NotePropertyValue $hash -Force
$report | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $reportPath -Encoding UTF8
if ($process.ExitCode -ne 0 -or $report.errors.Count -ne 0) { throw 'Offline self-test failed. See logs/beta-packaged-final-self-test.json.' }
Write-Output 'Packaged offline self-test passed. No assistant UI, microphone or desktop actions were started.'
