param(
    [ValidateSet("doctor", "sync-icons", "check", "test", "build", "bundle", "run")]
    [string]$Action = "doctor",
    [string]$PythonVersion = "3.12.10",
    [switch]$WithPortablePython,
    [switch]$SkipDependencies
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$crate = Join-Path $root "desktop-tauri\src-tauri"

function Resolve-ZhishuPython {
    $candidates = @()
    if ($env:ZHISHU_PYTHON) { $candidates += $env:ZHISHU_PYTHON }
    $candidates += (Join-Path $root "python\python.exe")
    $candidates += (Join-Path $root "desktop-tauri\src-tauri\resources\python\python.exe")
    foreach ($c in $candidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "Python runtime not found. Set ZHISHU_PYTHON or place portable runtime under python\python.exe."
}

if ($Action -eq "doctor") {
    foreach ($x in @("rustc", "cargo")) {
        if (Get-Command $x -ErrorAction SilentlyContinue) {
            & $x --version
        } else {
            Write-Host "$x missing. Install with: winget install Rustlang.Rustup"
        }
    }
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if ((Get-Command cl.exe -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath $vswhere)) {
        Write-Host "MSVC available"
    } else {
        Write-Host "MSVC missing. Install with: winget install Microsoft.VisualStudio.2022.BuildTools"
    }
    $py = Resolve-ZhishuPython
    Write-Host "Python runtime: $py"
    Write-Host "WebView2 Runtime required (host reports 158.0.4370.61)"
    exit 0
}

if ($Action -eq "sync-icons") {
    $py = Resolve-ZhishuPython
    & $py (Join-Path $root "scripts\make_icon.py")
    exit $LASTEXITCODE
}

Push-Location $crate
try {
    switch ($Action) {
        "check"  { cargo check }
        "test"   { cargo test }
        "build"  { cargo build --release }
        "bundle" {
            if ($WithPortablePython) {
                $bundleArgs = @("-PythonVersion", $PythonVersion)
                if ($SkipDependencies) { $bundleArgs += "-SkipDependencies" }
                & (Join-Path $root "scripts\bundle-portable-python.ps1") @bundleArgs
            }
            cargo tauri build
        }
        "run"    { cargo tauri dev }
    }
} finally {
    Pop-Location
}
