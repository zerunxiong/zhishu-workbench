[CmdletBinding()]
param(
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$PythonVersion = "3.12.10",
    [string]$TargetDir = "desktop-tauri\src-tauri\resources",
    [switch]$VerifyOnly,
    [switch]$SkipDependencies
)

$ErrorActionPreference = "Stop"
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$resourcesDir = if ([IO.Path]::IsPathRooted($TargetDir)) {
    [IO.Path]::GetFullPath($TargetDir)
} else {
    [IO.Path]::GetFullPath((Join-Path $repoRoot $TargetDir))
}
$pythonDir = Join-Path $resourcesDir "python"
$pythonExe = Join-Path $pythonDir "python.exe"
$appDir = Join-Path $resourcesDir "app"
$versionParts = $PythonVersion.Split('.')
$pthPath = Join-Path $pythonDir ("python{0}{1}._pth" -f $versionParts[0], $versionParts[1])
$cacheDir = Join-Path ([IO.Path]::GetTempPath()) "zhishu-portable-python"
$utf8NoBom = New-Object System.Text.UTF8Encoding -ArgumentList $false

function Test-PortableApp {
    param([switch]$WithDependencies)

    foreach ($required in @($pythonExe, $pthPath, (Join-Path $appDir "khub_main.py"), (Join-Path $appDir "khub\__init__.py"))) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
            throw "Portable runtime is incomplete; missing: $required"
        }
    }
    $pthText = [IO.File]::ReadAllText($pthPath)
    if ($pthText -notmatch '(?m)^\s*import site\s*$') {
        throw "Portable Python site imports are not enabled in $pthPath"
    }

    Push-Location $appDir
    try {
        & $pythonExe -B -X utf8 -c "import khub; print('Portable khub import: OK')"
        if ($LASTEXITCODE -ne 0) {
            throw "Embedded Python could not import khub (exit code $LASTEXITCODE)."
        }
        if ($WithDependencies) {
            & $pythonExe -B -X utf8 -c "import cv2, numpy; from PIL import Image, ImageOps, features; import khub; print('Portable desktop dependency imports: OK (OpenCV {0}, NumPy {1})'.format(cv2.__version__, numpy.__version__))"
            if ($LASTEXITCODE -ne 0) {
                throw "Embedded Python could not import the desktop core (exit code $LASTEXITCODE)."
            }
        }
    } finally {
        Pop-Location
    }
}

if ($VerifyOnly) {
    Test-PortableApp -WithDependencies:(-not $SkipDependencies)
    Write-Host "Portable Python verification passed: $resourcesDir"
    return
}

New-Item -ItemType Directory -Force -Path $resourcesDir, $pythonDir, $cacheDir | Out-Null
$archiveName = "python-$PythonVersion-embed-amd64.zip"
$archivePath = Join-Path $cacheDir $archiveName
$archiveUrl = "https://www.python.org/ftp/python/$PythonVersion/$archiveName"

if (-not (Test-Path -LiteralPath $archivePath -PathType Leaf)) {
    Write-Host "Downloading official embeddable Python $PythonVersion (Windows x64)..."
    Invoke-WebRequest -UseBasicParsing -Uri $archiveUrl -OutFile $archivePath
} else {
    Write-Host "Using cached download: $archivePath"
}

if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
    Expand-Archive -LiteralPath $archivePath -DestinationPath $pythonDir -Force
} else {
    Write-Host "Using existing portable interpreter: $pythonExe"
}

if (-not (Test-Path -LiteralPath $pthPath -PathType Leaf)) {
    throw "Expected embedded Python path configuration was not found: $pthPath"
}
$pthLines = @([IO.File]::ReadAllLines($pthPath) | ForEach-Object {
    if ($_ -match '^\s*#\s*import site\s*$') { "import site" } else { $_ }
})
foreach ($entry in @("Lib/site-packages", "..", "../app")) {
    if ($pthLines -notcontains $entry) {
        $pthLines += $entry
    }
}
if ($pthLines -notcontains "import site") {
    $pthLines += "import site"
}
[IO.File]::WriteAllLines($pthPath, [string[]]$pthLines, $utf8NoBom)

$sitePackages = Join-Path $pythonDir "Lib\site-packages"
New-Item -ItemType Directory -Force -Path $sitePackages | Out-Null
if (-not $SkipDependencies) {
    # Execute a pinned pip wheel directly: no get-pip and no pip files in the shipped runtime.
    $pipRelease = Invoke-RestMethod -UseBasicParsing -Uri "https://pypi.org/pypi/pip/25.3/json"
    $pipWheel = @($pipRelease.urls | Where-Object {
        $_.packagetype -eq "bdist_wheel" -and $_.filename -like "*-py3-none-any.whl"
    })[0]
    if ($null -eq $pipWheel) {
        throw "Could not resolve the pinned pip wheel from PyPI."
    }
    $pipWheelPath = Join-Path $cacheDir $pipWheel.filename
    if (-not (Test-Path -LiteralPath $pipWheelPath -PathType Leaf)) {
        Write-Host "Downloading pinned pip wheel for dependency assembly..."
        Invoke-WebRequest -UseBasicParsing -Uri $pipWheel.url -OutFile $pipWheelPath
    }
    $actualWheelHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $pipWheelPath).Hash.ToLowerInvariant()
    if ($actualWheelHash -ne $pipWheel.digests.sha256.ToLowerInvariant()) {
        throw "pip wheel SHA-256 mismatch: $pipWheelPath"
    }

    $requirements = Join-Path $repoRoot "requirements-bundle.txt"
    & $pythonExe -X utf8 -c "import sys; sys.path.insert(0, sys.argv.pop(1)); from pip._internal.cli.main import main; sys.exit(main(sys.argv[1:]))" $pipWheelPath install --disable-pip-version-check --no-cache-dir --upgrade --only-binary=:all: --target $sitePackages --requirement $requirements
    if ($LASTEXITCODE -ne 0) {
        throw "Bundle dependency installation failed with exit code $LASTEXITCODE."
    }
}

# Only remove the known generated app directory, never an arbitrary caller path.
$appParent = [IO.Path]::GetFullPath((Join-Path $appDir ".."))
if (-not [String]::Equals($appParent, $resourcesDir, [StringComparison]::OrdinalIgnoreCase) -or
    -not [String]::Equals((Split-Path $appDir -Leaf), "app", [StringComparison]::Ordinal)) {
    throw "Refusing to clean unexpected application directory: $appDir"
}
if (Test-Path -LiteralPath $appDir) {
    Remove-Item -LiteralPath $appDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $appDir | Out-Null
Copy-Item -LiteralPath (Join-Path $repoRoot "khub_main.py") -Destination (Join-Path $appDir "khub_main.py")

$sourcePackage = [IO.Path]::GetFullPath((Join-Path $repoRoot "khub")).TrimEnd('\')
Get-ChildItem -LiteralPath $sourcePackage -Recurse -File | ForEach-Object {
    $relative = $_.FullName.Substring($sourcePackage.Length).TrimStart([char[]]@('\', '/'))
    $segments = $relative -split '[\\/]'
    $excluded = $false
    foreach ($segment in $segments) {
        if ($segment -in @("__pycache__", "tests", "data")) {
            $excluded = $true
            break
        }
    }
    if ($excluded -or $_.Extension -in @(".pyc", ".pyo")) {
        return
    }
    $destination = Join-Path (Join-Path $appDir "khub") $relative
    New-Item -ItemType Directory -Force -Path (Split-Path $destination -Parent) | Out-Null
    Copy-Item -LiteralPath $_.FullName -Destination $destination
}

Test-PortableApp -WithDependencies:(-not $SkipDependencies)
Write-Host "Portable Python and application are ready: $resourcesDir"
