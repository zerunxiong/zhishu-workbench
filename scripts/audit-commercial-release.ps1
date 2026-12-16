[CmdletBinding()]
param(
    [switch]$SkipRust,
    [switch]$SkipPython,
    [switch]$Json
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$results = New-Object System.Collections.ArrayList

function Add-CheckResult {
    param(
        [string]$Id,
        [string]$Name,
        [bool]$Passed,
        [string]$Detail,
        [string[]]$Errors = @(),
        [bool]$Skipped = $false,
        [double]$DurationMs = 0
    )
    $item = [ordered]@{
        id          = $Id
        name        = $Name
        status      = if ($Passed) { "PASS" } else { "FAIL" }
        skipped     = $Skipped
        duration_ms = [math]::Round($DurationMs, 2)
        detail      = $Detail
        errors      = @($Errors)
    }
    [void]$results.Add($item)
}

function Invoke-ExternalCommand {
    param(
        [string]$FilePath,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory = $repoRoot,
        [hashtable]$EnvOverrides = @{}
    )
    $savedEnv = @{}
    foreach ($k in $EnvOverrides.Keys) {
        $savedEnv[$k] = [System.Environment]::GetEnvironmentVariable($k, "Process")
        [System.Environment]::SetEnvironmentVariable($k, [string]$EnvOverrides[$k], "Process")
    }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    Push-Location -LiteralPath $WorkingDirectory
    try {
        $rawOut = & $FilePath @Arguments 2>&1
        $code = $LASTEXITCODE
        $lines = @()
        if ($null -ne $rawOut) {
            foreach ($entry in @($rawOut)) {
                if ($entry -is [System.Management.Automation.ErrorRecord]) {
                    $lines += $entry.ToString()
                } else {
                    $lines += [string]$entry
                }
            }
        }
        return [ordered]@{
            exit_code = if ($null -eq $code) { 0 } else { [int]$code }
            output    = ($lines -join "`n")
            lines     = $lines
        }
    } finally {
        Pop-Location
        $ErrorActionPreference = $prevEap
        foreach ($k in $savedEnv.Keys) {
            [System.Environment]::SetEnvironmentVariable($k, $savedEnv[$k], "Process")
        }
    }
}

function Resolve-ZhishuPython {
    $candidates = New-Object System.Collections.ArrayList
    if ($env:ZHISHU_PYTHON) {
        [void]$candidates.Add($env:ZHISHU_PYTHON)
    }
    [void]$candidates.Add((Join-Path $repoRoot "python\python.exe"))
    [void]$candidates.Add((Join-Path $repoRoot "desktop-tauri\src-tauri\resources\python\python.exe"))

    # Support git worktrees whose primary checkout hosts portable python\python.exe
    $gitCommon = Invoke-ExternalCommand -FilePath "git" -Arguments @("-C", $repoRoot, "rev-parse", "--git-common-dir")
    if ($gitCommon.exit_code -eq 0 -and $gitCommon.output.Trim()) {
        $commonDirRaw = $gitCommon.output.Trim()
        $commonDir = if ([System.IO.Path]::IsPathRooted($commonDirRaw)) {
            [System.IO.Path]::GetFullPath($commonDirRaw)
        } else {
            [System.IO.Path]::GetFullPath((Join-Path $repoRoot $commonDirRaw))
        }
        if ((Split-Path $commonDir -Leaf) -ieq ".git") {
            $primaryRoot = Split-Path $commonDir -Parent
            if ($primaryRoot) {
                [void]$candidates.Add((Join-Path $primaryRoot "python\python.exe"))
                [void]$candidates.Add((Join-Path $primaryRoot "desktop-tauri\src-tauri\resources\python\python.exe"))
            }
        }
    }

    foreach ($cand in $candidates) {
        if ($cand -and (Test-Path -LiteralPath $cand -PathType Leaf)) {
            return [System.IO.Path]::GetFullPath($cand)
        }
    }

    foreach ($cmdName in @("python.exe", "python")) {
        $cmd = Get-Command $cmdName -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source -PathType Leaf)) {
            return $cmd.Source
        }
    }
    return $null
}

# ------------------------------------------------------------------
# Check 1: Privacy & Secret Leak Scan
# ------------------------------------------------------------------
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $ls = Invoke-ExternalCommand -FilePath "git" -Arguments @("-C", $repoRoot, "ls-files")
    if ($ls.exit_code -ne 0) {
        throw "git ls-files failed (exit $($ls.exit_code)): $($ls.output)"
    }
    $tracked = @($ls.lines | Where-Object { $_ -and $_.Trim().Length -gt 0 })
    $violations = New-Object System.Collections.ArrayList

    $forbiddenExtRegex = '(?i)\.(key|pem|pfx|p12|exe|msi|apk|jks|keystore)$'
    $binarySkipRegex = '(?i)\.(png|ico|jpg|jpeg|webp|gif|bmp|svgz|woff|woff2|ttf|otf|eot|pdf|zip|gz|tar|7z|rar|db|sqlite|sqlite3|jar|class|so|dll|pyd|dylib|mp3|mp4|wav|m4a|bin|dat)$'

    # Generic documentation/test placeholder usernames allowed in examples
    $allowedPlaceholders = @(
        "user", "alice", "bob", "demo", "example", "test", "username",
        "yourname", "your_name", "your-name", "admin", "runner",
        "public", "default", "you", ([string][char]0x4F60)
    )
    $currentUser = if ($env:USERNAME) { $env:USERNAME.Trim().ToLowerInvariant() } else { "" }

    # Dynamically construct legacy external project token so this script stays clean
    $legacyProjectToken = "Douyin" + "FavStudy"
    $selfRel = "scripts/audit-commercial-release.ps1"

    $winUserPathRegex = [regex]::new('(?i)[A-Za-z]:\\+Users\\+([A-Za-z0-9._\-\u4e00-\u9fff]+)')
    $pemBodyRegex = [regex]::new('-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----\s*[A-Za-z0-9+/=]{16,}')

    foreach ($rel in $tracked) {
        $normRel = $rel.Replace('\', '/')
        if ($normRel -match $forbiddenExtRegex) {
            [void]$violations.Add("Forbidden artifact tracked in git: $normRel")
            continue
        }
        if ($normRel -match $binarySkipRegex) {
            continue
        }
        $fullPath = Join-Path $repoRoot $rel
        if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
            continue
        }
        $text = [System.IO.File]::ReadAllText($fullPath, [System.Text.Encoding]::UTF8)

        # 1a) Check for personal absolute Windows user profile paths
        foreach ($m in $winUserPathRegex.Matches($text)) {
            $uname = $m.Groups[1].Value.Trim().ToLowerInvariant()
            $isPlaceholder = ($allowedPlaceholders -contains $uname)
            if (-not $isPlaceholder -or ($currentUser -and $uname -eq $currentUser -and -not ($allowedPlaceholders -contains $currentUser))) {
                [void]$violations.Add("Personal user path in ${normRel}: $($m.Value)")
            }
        }

        # 1b) Check for unredacted legacy external project path outside docs/
        if (($normRel -ine $selfRel) -and (-not $normRel.StartsWith("docs/", [System.StringComparison]::OrdinalIgnoreCase))) {
            if ($text.IndexOf($legacyProjectToken, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
                [void]$violations.Add("Hardcoded external legacy project reference in non-docs file: $normRel")
            }
        }

        # 1c) Check for embedded PEM private key material
        if ($pemBodyRegex.IsMatch($text)) {
            [void]$violations.Add("Embedded private key material detected in: $normRel")
        }
    }

    $sw.Stop()
    if ($violations.Count -eq 0) {
        Add-CheckResult -Id "privacy_and_secrets" -Name "Privacy & Secret Leak Scan" -Passed $true `
            -Detail "Scanned $($tracked.Count) tracked files: 0 forbidden binaries/keys, 0 personal paths, 0 legacy refs" `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    } else {
        Add-CheckResult -Id "privacy_and_secrets" -Name "Privacy & Secret Leak Scan" -Passed $false `
            -Detail "Found $($violations.Count) privacy/secret violation(s)" `
            -Errors @($violations) -DurationMs $sw.Elapsed.TotalMilliseconds
    }
} catch {
    $sw.Stop()
    Add-CheckResult -Id "privacy_and_secrets" -Name "Privacy & Secret Leak Scan" -Passed $false `
        -Detail "Scan failed: $($_.Exception.Message)" -Errors @($_.Exception.Message) `
        -DurationMs $sw.Elapsed.TotalMilliseconds
}

# ------------------------------------------------------------------
# Check 2: Version & Updater Pubkey Consistency
# ------------------------------------------------------------------
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $cargoPath = Join-Path $repoRoot "desktop-tauri\src-tauri\Cargo.toml"
    $tauriPath = Join-Path $repoRoot "desktop-tauri\src-tauri\tauri.conf.json"
    $errs = New-Object System.Collections.ArrayList

    if (-not (Test-Path -LiteralPath $cargoPath -PathType Leaf)) {
        [void]$errs.Add("Missing file: $cargoPath")
    }
    if (-not (Test-Path -LiteralPath $tauriPath -PathType Leaf)) {
        [void]$errs.Add("Missing file: $tauriPath")
    }

    $cargoVersion = ""
    $tauriVersion = ""
    $pubkey = ""

    if ($errs.Count -eq 0) {
        $inPackage = $false
        foreach ($line in [System.IO.File]::ReadAllLines($cargoPath, [System.Text.Encoding]::UTF8)) {
            $trimmed = $line.Trim()
            if ($trimmed -match '^\[(.+)\]$') {
                $inPackage = ($Matches[1].Trim() -eq "package")
                continue
            }
            if ($inPackage -and $trimmed -match '^version\s*=\s*"([^"]+)"') {
                $cargoVersion = $Matches[1].Trim()
                break
            }
        }
        if (-not $cargoVersion) {
            [void]$errs.Add("Could not parse [package].version from Cargo.toml")
        }

        $tauriObj = [System.IO.File]::ReadAllText($tauriPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($null -ne $tauriObj.version) {
            $tauriVersion = [string]$tauriObj.version
        }
        if (-not $tauriVersion) {
            [void]$errs.Add("Missing or empty version in tauri.conf.json")
        }
        if ($cargoVersion -and $tauriVersion -and ($cargoVersion -ne $tauriVersion)) {
            [void]$errs.Add("Version mismatch: Cargo.toml=$cargoVersion vs tauri.conf.json=$tauriVersion")
        }

        if ($null -ne $tauriObj.plugins -and $null -ne $tauriObj.plugins.updater -and $null -ne $tauriObj.plugins.updater.pubkey) {
            $pubkey = ([string]$tauriObj.plugins.updater.pubkey).Trim()
        }
        if (-not $pubkey) {
            [void]$errs.Add("tauri.conf.json plugins.updater.pubkey is missing or empty")
        }
    }

    $sw.Stop()
    if ($errs.Count -eq 0) {
        Add-CheckResult -Id "version_consistency" -Name "Version & Updater Pubkey Check" -Passed $true `
            -Detail "Cargo.toml=$cargoVersion, tauri.conf.json=$tauriVersion, updater.pubkey present ($($pubkey.Length) chars)" `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    } else {
        Add-CheckResult -Id "version_consistency" -Name "Version & Updater Pubkey Check" -Passed $false `
            -Detail "Version/updater consistency check failed" -Errors @($errs) `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    }
} catch {
    $sw.Stop()
    Add-CheckResult -Id "version_consistency" -Name "Version & Updater Pubkey Check" -Passed $false `
        -Detail "Check failed: $($_.Exception.Message)" -Errors @($_.Exception.Message) `
        -DurationMs $sw.Elapsed.TotalMilliseconds
}

# ------------------------------------------------------------------
# Check 3: PowerShell Script Syntax Check (scripts/*.ps1)
# ------------------------------------------------------------------
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $psFiles = @(Get-ChildItem -LiteralPath (Join-Path $repoRoot "scripts") -Filter "*.ps1" -File | Sort-Object Name)
    if ($psFiles.Count -eq 0) {
        throw "No scripts/*.ps1 files found"
    }
    $syntaxErrors = New-Object System.Collections.ArrayList
    $utf8Fallbacks = New-Object System.Collections.ArrayList
    $strictUtf8 = New-Object System.Text.UTF8Encoding -ArgumentList $false, $true

    foreach ($file in $psFiles) {
        $tokens = $null
        $parseErrors = $null
        [void][System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$parseErrors)

        if ($null -ne $parseErrors -and @($parseErrors).Count -gt 0) {
            $resolvedViaUtf8 = $false
            if ($PSVersionTable.PSVersion.Major -lt 6) {
                $rawBytes = [System.IO.File]::ReadAllBytes($file.FullName)
                $hasBom = ($rawBytes.Length -ge 3 -and $rawBytes[0] -eq 0xEF -and $rawBytes[1] -eq 0xBB -and $rawBytes[2] -eq 0xBF)
                $hasNonAscii = $false
                foreach ($b in $rawBytes) {
                    if ($b -gt 127) { $hasNonAscii = $true; break }
                }
                if ((-not $hasBom) -and $hasNonAscii) {
                    try {
                        $utf8Text = $strictUtf8.GetString($rawBytes)
                        $tokens2 = $null
                        $parseErrors2 = $null
                        [void][System.Management.Automation.Language.Parser]::ParseInput($utf8Text, $file.FullName, [ref]$tokens2, [ref]$parseErrors2)
                        if ($null -eq $parseErrors2 -or @($parseErrors2).Count -eq 0) {
                            $resolvedViaUtf8 = $true
                            [void]$utf8Fallbacks.Add($file.Name)
                        } else {
                            $parseErrors = $parseErrors2
                        }
                    } catch {
                        # Keep original parseErrors if file is not valid UTF-8
                    }
                }
            }
            if (-not $resolvedViaUtf8) {
                foreach ($pe in $parseErrors) {
                    [void]$syntaxErrors.Add("$($file.Name):$($pe.Extent.StartLineNumber):$($pe.Extent.StartColumnNumber) $($pe.Message)")
                }
            }
        }
    }

    $sw.Stop()
    if ($syntaxErrors.Count -eq 0) {
        $note = if ($utf8Fallbacks.Count -gt 0) {
            " (PS 5.1 UTF-8 no-BOM fallback verified: $($utf8Fallbacks -join ', '))"
        } else {
            ""
        }
        Add-CheckResult -Id "powershell_syntax" -Name "PowerShell Script Syntax Check" -Passed $true `
            -Detail "Parsed $($psFiles.Count) scripts/*.ps1 files with 0 syntax errors$note" `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    } else {
        Add-CheckResult -Id "powershell_syntax" -Name "PowerShell Script Syntax Check" -Passed $false `
            -Detail "Found $($syntaxErrors.Count) PowerShell syntax error(s)" `
            -Errors @($syntaxErrors) -DurationMs $sw.Elapsed.TotalMilliseconds
    }
} catch {
    $sw.Stop()
    Add-CheckResult -Id "powershell_syntax" -Name "PowerShell Script Syntax Check" -Passed $false `
        -Detail "Syntax check failed: $($_.Exception.Message)" -Errors @($_.Exception.Message) `
        -DurationMs $sw.Elapsed.TotalMilliseconds
}

# ------------------------------------------------------------------
# Check 4: Frontend JS Syntax Check (khub/static/*.js)
# ------------------------------------------------------------------
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $staticDir = Join-Path $repoRoot "khub\static"
    $jsFiles = @(if (Test-Path -LiteralPath $staticDir -PathType Container) {
        Get-ChildItem -LiteralPath $staticDir -Filter "*.js" -File | Sort-Object Name
    })
    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    if ($null -eq $nodeCmd) {
        $sw.Stop()
        Add-CheckResult -Id "frontend_js_syntax" -Name "Frontend JS Syntax Check" -Passed $true `
            -Detail "node not found on PATH; skipped JS syntax check ($($jsFiles.Count) file(s) discovered)" `
            -Skipped $true -DurationMs $sw.Elapsed.TotalMilliseconds
    } elseif ($jsFiles.Count -eq 0) {
        $sw.Stop()
        Add-CheckResult -Id "frontend_js_syntax" -Name "Frontend JS Syntax Check" -Passed $false `
            -Detail "No JS files found under khub/static" -Errors @("Missing khub/static/*.js") `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    } else {
        $jsErrors = New-Object System.Collections.ArrayList
        foreach ($jsf in $jsFiles) {
            $res = Invoke-ExternalCommand -FilePath $nodeCmd.Source -Arguments @("--check", $jsf.FullName)
            if ($res.exit_code -ne 0) {
                [void]$jsErrors.Add("$($jsf.Name): $($res.output)")
            }
        }
        $sw.Stop()
        if ($jsErrors.Count -eq 0) {
            Add-CheckResult -Id "frontend_js_syntax" -Name "Frontend JS Syntax Check" -Passed $true `
                -Detail "Checked $($jsFiles.Count) khub/static/*.js file(s) via node --check: 0 errors" `
                -DurationMs $sw.Elapsed.TotalMilliseconds
        } else {
            Add-CheckResult -Id "frontend_js_syntax" -Name "Frontend JS Syntax Check" -Passed $false `
                -Detail "JS syntax check failed on $($jsErrors.Count) file(s)" `
                -Errors @($jsErrors) -DurationMs $sw.Elapsed.TotalMilliseconds
        }
    }
} catch {
    $sw.Stop()
    Add-CheckResult -Id "frontend_js_syntax" -Name "Frontend JS Syntax Check" -Passed $false `
        -Detail "JS check failed: $($_.Exception.Message)" -Errors @($_.Exception.Message) `
        -DurationMs $sw.Elapsed.TotalMilliseconds
}

# ------------------------------------------------------------------
# Check 5: Python Standalone Runtime Tests
# ------------------------------------------------------------------
$sw = [System.Diagnostics.Stopwatch]::StartNew()
if ($SkipPython) {
    $sw.Stop()
    Add-CheckResult -Id "python_runtime_tests" -Name "Python Standalone Runtime Tests" -Passed $true `
        -Detail "Skipped via -SkipPython" -Skipped $true -DurationMs $sw.Elapsed.TotalMilliseconds
} else {
    $tempDataDir = Join-Path ([System.IO.Path]::GetTempPath()) ("zhishu_audit_py_" + [System.Guid]::NewGuid().ToString("N"))
    try {
        $pythonExe = Resolve-ZhishuPython
        if (-not $pythonExe) {
            throw "Python runtime not found (set ZHISHU_PYTHON or provide python\python.exe)"
        }
        New-Item -ItemType Directory -Force -Path $tempDataDir | Out-Null
        $pyErrs = New-Object System.Collections.ArrayList
        $pyEnv = @{
            "KHUB_DATA_DIR"   = $tempDataDir
            "PYTHONUTF8"      = "1"
            "PYTHONIOENCODING" = "utf-8"
        }

        $mainTest = Invoke-ExternalCommand -FilePath $pythonExe `
            -Arguments @("-X", "utf8", (Join-Path $repoRoot "khub_main.py"), "test") `
            -WorkingDirectory $repoRoot -EnvOverrides $pyEnv
        if ($mainTest.exit_code -ne 0) {
            [void]$pyErrs.Add("khub_main.py test failed (exit $($mainTest.exit_code)): $($mainTest.output)")
        }

        $scaleTestPath = Join-Path $repoRoot "khub\tests\test_v21_security_and_scale.py"
        if (-not (Test-Path -LiteralPath $scaleTestPath -PathType Leaf)) {
            [void]$pyErrs.Add("Missing V2.1 security & scale test suite: $scaleTestPath")
        } else {
            $scaleTest = Invoke-ExternalCommand -FilePath $pythonExe `
                -Arguments @("-X", "utf8", $scaleTestPath, "-v") `
                -WorkingDirectory $repoRoot -EnvOverrides $pyEnv
            if ($scaleTest.exit_code -ne 0) {
                [void]$pyErrs.Add("test_v21_security_and_scale.py failed (exit $($scaleTest.exit_code)): $($scaleTest.output)")
            }
        }

        $sw.Stop()
        if ($pyErrs.Count -eq 0) {
            Add-CheckResult -Id "python_runtime_tests" -Name "Python Standalone Runtime Tests" -Passed $true `
                -Detail "Passed khub_main.py test + test_v21_security_and_scale.py using $pythonExe" `
                -DurationMs $sw.Elapsed.TotalMilliseconds
        } else {
            Add-CheckResult -Id "python_runtime_tests" -Name "Python Standalone Runtime Tests" -Passed $false `
                -Detail "Python test suite failed using $pythonExe" -Errors @($pyErrs) `
                -DurationMs $sw.Elapsed.TotalMilliseconds
        }
    } catch {
        $sw.Stop()
        Add-CheckResult -Id "python_runtime_tests" -Name "Python Standalone Runtime Tests" -Passed $false `
            -Detail "Python check failed: $($_.Exception.Message)" -Errors @($_.Exception.Message) `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    } finally {
        if (Test-Path -LiteralPath $tempDataDir) {
            Remove-Item -LiteralPath $tempDataDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

# ------------------------------------------------------------------
# Check 6: Rust Cargo Tests
# ------------------------------------------------------------------
$sw = [System.Diagnostics.Stopwatch]::StartNew()
if ($SkipRust) {
    $sw.Stop()
    Add-CheckResult -Id "rust_tests" -Name "Rust Cargo Tests" -Passed $true `
        -Detail "Skipped via -SkipRust" -Skipped $true -DurationMs $sw.Elapsed.TotalMilliseconds
} else {
    try {
        $crateDir = Join-Path $repoRoot "desktop-tauri\src-tauri"
        if (-not (Test-Path -LiteralPath (Join-Path $crateDir "Cargo.toml") -PathType Leaf)) {
            throw "Missing Rust crate manifest under $crateDir"
        }
        $cargoCmd = Get-Command cargo -ErrorAction SilentlyContinue
        if ($null -eq $cargoCmd) {
            throw "cargo executable not found on PATH (pass -SkipRust to bypass)"
        }
        $cargoRes = Invoke-ExternalCommand -FilePath $cargoCmd.Source `
            -Arguments @("test") -WorkingDirectory $crateDir
        $sw.Stop()
        if ($cargoRes.exit_code -eq 0) {
            Add-CheckResult -Id "rust_tests" -Name "Rust Cargo Tests" -Passed $true `
                -Detail "cargo test passed in desktop-tauri/src-tauri" `
                -DurationMs $sw.Elapsed.TotalMilliseconds
        } else {
            Add-CheckResult -Id "rust_tests" -Name "Rust Cargo Tests" -Passed $false `
                -Detail "cargo test failed (exit $($cargoRes.exit_code))" `
                -Errors @($cargoRes.output) -DurationMs $sw.Elapsed.TotalMilliseconds
        }
    } catch {
        $sw.Stop()
        Add-CheckResult -Id "rust_tests" -Name "Rust Cargo Tests" -Passed $false `
            -Detail "Rust check failed: $($_.Exception.Message)" -Errors @($_.Exception.Message) `
            -DurationMs $sw.Elapsed.TotalMilliseconds
    }
}

# ------------------------------------------------------------------
# Summary & Exit Code
# ------------------------------------------------------------------
$passCount = @($results | Where-Object { $_.status -eq "PASS" }).Count
$failCount = @($results | Where-Object { $_.status -eq "FAIL" }).Count
$overallPass = ($failCount -eq 0)

$report = [ordered]@{
    overall   = if ($overallPass) { "PASS" } else { "FAIL" }
    passed    = $passCount
    failed    = $failCount
    total     = $results.Count
    repo_root = $repoRoot
    timestamp = [DateTime]::UtcNow.ToString("o")
    checks    = @($results)
}

if ($Json) {
    $report | ConvertTo-Json -Depth 6
} else {
    Write-Host "=== Zhishu Commercial Release Audit ==="
    Write-Host "Repo: $repoRoot"
    foreach ($c in $results) {
        $tag = if ($c.status -eq "PASS") { "[PASS]" } else { "[FAIL]" }
        Write-Host ("{0} {1} ({2} ms) - {3}" -f $tag, $c.name, $c.duration_ms, $c.detail)
        if ($c.status -eq "FAIL" -and $c.errors.Count -gt 0) {
            foreach ($e in $c.errors) {
                Write-Host "       ERROR: $e"
            }
        }
    }
    Write-Host ("=== SUMMARY: {0}/{1} PASS, {2} FAIL ===" -f $passCount, $results.Count, $failCount)
}

if (-not $overallPass) {
    exit 1
}
exit 0
