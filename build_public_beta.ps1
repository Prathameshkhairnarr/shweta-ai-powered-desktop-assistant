param([switch]$RefreshArchive)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($RefreshArchive) {
    # Recompile PYZ from source after a body-only change whose imports are already
    # in Analysis. The final parity/self-test gates still apply. No source is deleted.
    $cacheRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'build_beta\shweta_beta'))
    foreach ($name in @('PYZ-00.toc', 'PKG-00.toc', 'EXE-00.toc', 'COLLECT-00.toc')) {
        $cacheFile = [IO.Path]::GetFullPath((Join-Path $cacheRoot $name))
        if (-not $cacheFile.StartsWith($cacheRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe build cache path' }
        if (Test-Path -LiteralPath $cacheFile) { Remove-Item -LiteralPath $cacheFile }
    }
}
$python = Join-Path $PSScriptRoot '.beta-python\cpython-3.12.13-windows-x86_64-none\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Install isolated Python 3.12.13 using UV_PYTHON_INSTALL_DIR=.beta-python before building.' }
$site = Join-Path $PSScriptRoot '.venv312\Lib\site-packages'
$env:PYTHONPATH = (@((Join-Path $PSScriptRoot '.beta-tools'), $site, (Join-Path $site 'win32'), (Join-Path $site 'win32\lib'), (Join-Path $site 'Pythonwin')) -join ';')
# PYTHONPATH does not process the old environment's .pth bootstrap. Make its
# Windows extension DLL directory visible to this isolated build and children.
$bootstrap = @'
import os
from pathlib import Path
_win32_dll_path = Path(__file__).resolve().parent.parent / '.venv312/Lib/site-packages/pywin32_system32'
if os.name == 'nt' and _win32_dll_path.is_dir():
    _win32_dll_handle = os.add_dll_directory(str(_win32_dll_path))
'@
$bootstrapPath = Join-Path $PSScriptRoot '.beta-tools\sitecustomize.py'
if (-not (Test-Path -LiteralPath $bootstrapPath) -or [IO.File]::ReadAllText($bootstrapPath) -ne $bootstrap) {
    [IO.File]::WriteAllText($bootstrapPath, $bootstrap)
}
# PyInstaller 6.22.3 imports Qt before Torch while scanning DLLs. The installed
# Torch/Qt combination requires Torch first on Windows (also enforced at startup).
$tool = Join-Path $PSScriptRoot '.beta-tools\PyInstaller\building\build_main.py'
$text = [IO.File]::ReadAllText($tool)
$before = '        import_packages = qt_packages + other_packages'
$after = '        import_packages = [p for p in other_packages if p == "torch"] + qt_packages + [p for p in other_packages if p != "torch"]'
if ($text.Contains($before)) { [IO.File]::WriteAllText($tool, $text.Replace($before, $after)) }
elseif (-not $text.Contains($after)) { throw 'Unexpected PyInstaller version; review DLL ordering before building.' }
& $python -m PyInstaller --noconfirm --distpath dist_beta --workpath build_beta shweta_beta.spec
if ($LASTEXITCODE -ne 0) { throw 'Beta build failed' }
& $python beta_archive_check.py
if ($LASTEXITCODE -ne 0) { throw 'Source changed during build; rebuild before distribution.' }
& $python beta_release_check.py dist_beta/ShwetaBeta --check-owner-env
if ($LASTEXITCODE -ne 0) { throw 'Private data found in release' }
