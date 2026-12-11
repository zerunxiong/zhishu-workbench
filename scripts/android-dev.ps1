# =============================================================================
# 知枢 Android 本机一键开发联调脚本（PowerShell 5.1 兼容）
# -----------------------------------------------------------------------------
# 针对 Boss 本机已核实路径编写：
#   JAVA_HOME    = D:\APP\tools\jdk-21
#   ANDROID_HOME = D:\APP\AndroidSdk
#   adb          = D:\APP\AndroidSdk\platform-tools\adb.exe
#
# 用法（在仓库根目录或任意位置均可，脚本自动定位 android/ 目录）：
#   .\scripts\android-dev.ps1 -Action doctor
#   .\scripts\android-dev.ps1 -Action build
#   .\scripts\android-dev.ps1 -Action install
#   .\scripts\android-dev.ps1 -Action share-test
#   .\scripts\android-dev.ps1 -Action share-test -Text "https://example.com/article"
#   .\scripts\android-dev.ps1 -Action logs
#   .\scripts\android-dev.ps1 -Action wireless -PairAddress "192.168.1.10:37000" -ConnectAddress "192.168.1.10:5555"
#
# 说明：严格使用 PowerShell 5.1 兼容语法，不使用 && / ||；所有敏感项
# （Token、签名密码、Relay 域名）一律不硬编码，由用户运行时输入。
# =============================================================================

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('doctor', 'build', 'install', 'share-test', 'logs', 'wireless')]
    [string]$Action,

    # share-test 投递文本（默认一条安全示例链接）
    [string]$Text = 'https://example.com/article',

    # 可选：覆盖分享受理组件（Debug 构建带 .debug 后缀时使用）
    [string]$Component = 'cn.zhishu.knowledge/.share.ShareReceiveActivity',

    # wireless 配对 / 连接地址（Android 11+ 无线调试，以设备界面实际端口为准）
    [string]$PairAddress = '',
    [string]$ConnectAddress = '',

    # 可选：覆盖本机工具路径（默认自动挑选带 jlink.exe 的 JDK 17-21，如 D:\APP\tools\temurin-jdk-21）
    [string]$JavaHome = '',
    [string]$AndroidHome = 'D:\APP\AndroidSdk'
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

function Get-JavaMajorVersion {
    param([string]$JavaBin)
    if (-not (Test-Path $JavaBin)) { return 0 }
    $prevEap = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $first = (& $JavaBin -version 2>&1 | Select-Object -First 1)
        $line = if ($null -ne $first) { $first.ToString() } else { '' }
        $m = [regex]::Match($line, 'version "(\d+)')
        if ($m.Success) { return [int]$m.Groups[1].Value }
        return 0
    } catch {
        return 0
    } finally {
        $ErrorActionPreference = $prevEap
    }
}

if ([string]::IsNullOrWhiteSpace($JavaHome)) {
    $candidates = @($env:JAVA_HOME, 'D:\APP\tools\temurin-jdk-21', 'D:\APP\tools\jdk-21', 'D:\APP\AndroidStudio\jbr') | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
    $picked = $candidates | Where-Object {
        $jBin = Join-Path $_ 'bin\java.exe'
        $lBin = Join-Path $_ 'bin\jlink.exe'
        if ((Test-Path $jBin) -and (Test-Path $lBin)) {
            $maj = Get-JavaMajorVersion $jBin
            $maj -ge 17 -and $maj -le 21
        } else {
            $false
        }
    } | Select-Object -First 1
    if (-not $picked) {
        $picked = $candidates | Where-Object { Test-Path (Join-Path $_ 'bin\java.exe') } | Select-Object -First 1
    }
    $JavaHome = if ($picked) { $picked } else { 'D:\APP\tools\temurin-jdk-21' }
}

# -----------------------------------------------------------------------------
# 路径解析
# -----------------------------------------------------------------------------
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot    = Split-Path -Parent $ScriptDir
$AndroidDir  = Join-Path $RepoRoot 'android'
$Gradlew     = Join-Path $AndroidDir 'gradlew.bat'
$Adb         = Join-Path $AndroidHome 'platform-tools\adb.exe'
$JavaExe     = Join-Path $JavaHome 'bin\java.exe'
$JlinkExe    = Join-Path $JavaHome 'bin\jlink.exe'
$Platform35  = Join-Path $AndroidHome 'platforms\android-35'
$BuildTools  = Join-Path $AndroidHome 'build-tools'
$DebugApk    = Join-Path $AndroidDir 'app\build\outputs\apk\debug\app-debug.apk'

function Write-Step { param([string]$Msg) Write-Host ("[知枢] " + $Msg) -ForegroundColor Cyan }
function Write-Ok   { param([string]$Msg) Write-Host ("  OK  " + $Msg) -ForegroundColor Green }
function Write-Bad  { param([string]$Msg) Write-Host ("  !   " + $Msg) -ForegroundColor Red }
function Write-Warn { param([string]$Msg) Write-Host ("  ~   " + $Msg) -ForegroundColor Yellow }

# 执行外部命令并检查退出码；失败时抛出。
function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments
    )
    & $FilePath @Arguments
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        throw ("命令失败(退出码 " + $code + "): " + $FilePath + " " + ($Arguments -join ' '))
    }
}

# -----------------------------------------------------------------------------
# doctor：实测检查本机开发环境
# -----------------------------------------------------------------------------
function Invoke-Doctor {
    Write-Step "检查本机 Android 开发环境"

    if (Test-Path $JavaHome) {
        if (Test-Path $JavaExe) {
            Write-Ok ("JAVA_HOME 存在: " + $JavaHome)
            $prevEap = $ErrorActionPreference
            try {
                $ErrorActionPreference = 'Continue'
                $jvLine = (& $JavaExe -version 2>&1 | Select-Object -First 1)
                $jv = if ($null -ne $jvLine) { $jvLine.ToString() } else { '' }
            } finally {
                $ErrorActionPreference = $prevEap
            }
            Write-Host ("        " + $jv)
            $maj = Get-JavaMajorVersion $JavaExe
            if ($maj -ge 17 -and $maj -le 21) {
                Write-Ok ("JDK 主版本兼容 Gradle 8.9: Java " + $maj)
            } else {
                Write-Bad ("JDK 主版本不兼容 Gradle 8.9（需 Java 17-21，当前为 " + $maj + "）: " + $JavaHome)
            }
            if (Test-Path $JlinkExe) {
                Write-Ok ("jlink 存在: " + $JlinkExe)
            } else {
                Write-Bad ("JAVA_HOME 缺 bin\jlink.exe（AGP 8.7 需要完整 JDK 17-21）: " + $JavaHome)
            }
        } else {
            Write-Bad ("JAVA_HOME 存在但缺 bin\java.exe: " + $JavaHome)
        }
    } else {
        Write-Bad ("JAVA_HOME 不存在: " + $JavaHome)
    }

    if (Test-Path $AndroidHome) {
        Write-Ok ("ANDROID_HOME 存在: " + $AndroidHome)
    } else {
        Write-Bad ("ANDROID_HOME 不存在: " + $AndroidHome)
    }

    if (Test-Path $Platform35) {
        Write-Ok ("android-35 平台已安装: " + $Platform35)
    } else {
        Write-Bad ("android-35 平台缺失: " + $Platform35)
    }

    if (Test-Path $BuildTools) {
        $btDirs = Get-ChildItem -Path $BuildTools -Directory -ErrorAction SilentlyContinue
        if ($btDirs.Count -gt 0) {
            Write-Ok ("build-tools 已安装: " + ($btDirs.Name -join ', '))
        } else {
            Write-Bad ("build-tools 目录为空: " + $BuildTools)
        }
    } else {
        Write-Bad ("build-tools 目录缺失: " + $BuildTools)
    }

    if (Test-Path $Adb) {
        Write-Ok ("adb 存在: " + $Adb)
        Write-Step "adb devices -l"
        $prevEap = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $Adb devices -l
        } finally {
            $ErrorActionPreference = $prevEap
        }
    } else {
        Write-Bad ("adb 缺失: " + $Adb)
    }
}

# -----------------------------------------------------------------------------
# 设置 JAVA_HOME 并在 android/ 目录内运行 gradlew.bat
# -----------------------------------------------------------------------------
function Invoke-Gradle {
    param([string[]]$Tasks)
    if (-not (Test-Path $Gradlew)) {
        throw ("未找到 gradlew.bat: " + $Gradlew + "。请先由 B1 生成 Android 构建骨架。")
    }
    if (-not (Test-Path $JavaExe)) {
        throw ("未找到 Java: " + $JavaExe + "。请核对 -JavaHome。")
    }
    if (-not (Test-Path $JlinkExe)) {
        throw ("JAVA_HOME 缺少 bin\jlink.exe（AGP 8.7 需要完整 JDK 17-21，如 D:\APP\tools\temurin-jdk-21）: " + $JavaHome)
    }
    $maj = Get-JavaMajorVersion $JavaExe
    if ($maj -lt 17 -or $maj -gt 21) {
        throw ("JAVA_HOME 主版本不兼容 Gradle 8.9（需 Java 17-21，当前 Java " + $maj + "）: " + $JavaHome)
    }
    $env:JAVA_HOME = $JavaHome
    $env:ANDROID_HOME = $AndroidHome
    Push-Location $AndroidDir
    try {
        Write-Step ("gradlew " + ($Tasks -join ' '))
        $prevEap = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & .\gradlew.bat @Tasks
            $code = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevEap
        }
        if ($code -ne 0) {
            throw ("gradlew 失败(退出码 " + $code + "): " + ($Tasks -join ' '))
        }
    }
    finally {
        Pop-Location
    }
}

# -----------------------------------------------------------------------------
# build：:app:assembleDebug
# -----------------------------------------------------------------------------
function Invoke-Build {
    Invoke-Gradle ':app:assembleDebug'
    Write-Ok ("Debug APK 构建完成: " + $DebugApk)
}

# -----------------------------------------------------------------------------
# install：优先 :app:installDebug，缺 gradlew 时回退 adb install -r
# -----------------------------------------------------------------------------
function Invoke-Install {
    if (-not (Test-Path $Adb)) { throw ("未找到 adb: " + $Adb) }

    if (Test-Path $Gradlew) {
        Invoke-Gradle ':app:installDebug'
        Write-Ok "已通过 gradlew :app:installDebug 安装（需已连接并通过授权的真机）"
    } else {
        Write-Warn "未找到 gradlew.bat，回退到 adb install -r（使用已有 Debug APK）"
        if (-not (Test-Path $DebugApk)) {
            throw ("未找到 Debug APK: " + $DebugApk + "。请先 -Action build。")
        }
        Invoke-Checked $Adb install -r $DebugApk
        Write-Ok ("adb install -r 完成: " + $DebugApk)
    }
}

# -----------------------------------------------------------------------------
# share-test：单行 adb shell am start 投递测试文本/链接到分享受理 Activity
# -----------------------------------------------------------------------------
function Invoke-ShareTest {
    if (-not (Test-Path $Adb)) { throw ("未找到 adb: " + $Adb) }

    # 设备 shell 侧单引号包裹，转义内容中的单引号，避免注入额外 am 参数。
    $safeText = $Text -replace "'", "''"
    $amCmd = "am start -a android.intent.action.SEND -t text/plain --es android.intent.extra.TEXT '" + $safeText + "' -n " + $Component

    Write-Step ("投递测试分享 -> " + $Component)
    Write-Host ("        " + $Text)
    & $Adb shell $amCmd
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        throw ("adb shell am start 失败(退出码 " + $code + ")")
    }
    Write-Ok "已发出 ACTION_SEND 文本投递（真机界面请确认收到并排队）"
}

# -----------------------------------------------------------------------------
# logs：过滤知枢应用日志与异常栈
# -----------------------------------------------------------------------------
function Invoke-Logs {
    if (-not (Test-Path $Adb)) { throw ("未找到 adb: " + $Adb) }

    # 先尝试按进程过滤（Debug 包名带 .debug 后缀；Release 为 cn.zhishu.knowledge）
    $pkgCandidates = @('cn.zhishu.knowledge.debug', 'cn.zhishu.knowledge')
    $pid = ''
    foreach ($pkg in $pkgCandidates) {
        $out = & $Adb shell pidof $pkg 2>$null
        if ($LASTEXITCODE -eq 0) {
            $t = ($out | Out-String).Trim()
            if ($t.Length -gt 0) {
                $pid = $t.Split(' ')[0]
                Write-Step ("进程已找到: " + $pkg + " (pid " + $pid + ")")
                break
            }
        }
    }

    if ($pid.Length -gt 0) {
        & $Adb logcat -d -v time --pid=$pid
    } else {
        Write-Warn "未找到知枢运行进程，回退输出崩溃缓冲与错误级别日志"
        & $Adb logcat -d -b crash -v time
        & $Adb logcat -d -v time *:E
    }
}

# -----------------------------------------------------------------------------
# wireless：Android 11+ 无线调试（配对 + 连接）
# -----------------------------------------------------------------------------
function Invoke-Wireless {
    if (-not (Test-Path $Adb)) { throw ("未找到 adb: " + $Adb) }

    if ($PairAddress.Length -gt 0) {
        Write-Step ("无线配对: " + $PairAddress)
        Write-Warn "请按设备「无线调试」界面的 6 位配对码输入（配对端口通常与连接端口不同）"
        & $Adb pair $PairAddress
        if ($LASTEXITCODE -ne 0) {
            throw ("adb pair 失败，请核对设备界面实际配对 IP:端口")
        }
        Write-Ok "配对成功"
    }

    if ($ConnectAddress.Length -gt 0) {
        Write-Step ("无线连接: " + $ConnectAddress)
        & $Adb connect $ConnectAddress
        if ($LASTEXITCODE -ne 0) {
            throw ("adb connect 失败，请核对设备界面实际连接 IP:端口")
        }
    }

    Write-Step "当前设备列表"
    & $Adb devices -l
}

# -----------------------------------------------------------------------------
# 主分发
# -----------------------------------------------------------------------------
try {
    switch ($Action) {
        'doctor'     { Invoke-Doctor }
        'build'      { Invoke-Build }
        'install'    { Invoke-Install }
        'share-test' { Invoke-ShareTest }
        'logs'       { Invoke-Logs }
        'wireless'   { Invoke-Wireless }
    }
}
catch {
    Write-Bad ($_.Exception.Message)
    exit 1
}
