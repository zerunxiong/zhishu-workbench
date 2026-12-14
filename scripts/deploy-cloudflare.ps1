# =============================================================================
# 知枢 V2 · 0 元 Cloudflare 一键部署与验收脚本（PowerShell 5.1 兼容 · 无需信用卡/R2）
# -----------------------------------------------------------------------------
# 用法：
#   .\scripts\deploy-cloudflare.ps1 -Action status
#   .\scripts\deploy-cloudflare.ps1 -Action login
#   .\scripts\deploy-cloudflare.ps1 -Action deploy
#   .\scripts\deploy-cloudflare.ps1 -Action deploy-pwa
# =============================================================================

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('status', 'login', 'deploy', 'deploy-pwa')]
    [string]$Action,

    [string]$DatabaseName = 'khub',
    [string]$ProjectName = 'zhishu-pwa',
    [string]$ApiToken = '',
    [string]$AllowedOrigin = '*'
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot  = Split-Path -Parent $ScriptDir
$CfDir     = Join-Path $RepoRoot 'cloudflare'
$LocalToml = Join-Path $CfDir 'wrangler.local.toml'
$SchemaSql = Join-Path $CfDir 'schema.sql'
$PwaDir    = Join-Path $CfDir 'mobile-pwa'

function Write-Step { param([string]$Msg) Write-Host ("[知枢-CF] " + $Msg) -ForegroundColor Cyan }
function Write-Ok   { param([string]$Msg) Write-Host ("   OK    " + $Msg) -ForegroundColor Green }
function Write-Bad  { param([string]$Msg) Write-Host ("   !     " + $Msg) -ForegroundColor Red }

function Invoke-Wrangler {
    param([string[]]$WranglerArgs)
    Push-Location $CfDir
    try {
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $out = (& npx --yes wrangler @WranglerArgs 2>&1 | Out-String)
            $code = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevEap
        }
        return [pscustomobject]@{
            ExitCode = $code
            Output   = $out
        }
    } finally {
        Pop-Location
    }
}

function Invoke-Status {
    Write-Step '检查 Wrangler 登录状态'
    $res = Invoke-Wrangler @('whoami')
    Write-Host $res.Output
    if ($res.ExitCode -ne 0 -or $res.Output -match 'not authenticated|You are not logged in') {
        Write-Bad '尚未登录 Cloudflare，请先运行: .\scripts\deploy-cloudflare.ps1 -Action login'
        exit 1
    }
    Write-Ok 'Wrangler 已登录 Cloudflare'
}

function Invoke-Login {
    Write-Step '即将打开浏览器进行 Cloudflare 一次性 OAuth 登录授权（免费账号即可，无需绑卡）'
    Push-Location $CfDir
    try {
        & npx --yes wrangler login
        if ($LASTEXITCODE -ne 0) {
            throw ('wrangler login 失败，退出码: ' + $LASTEXITCODE)
        }
    } finally {
        Pop-Location
    }
    Write-Ok 'Cloudflare 登录授权完成！下一步可运行 -Action deploy 一键创建 D1 与发布 Worker'
}

function Get-OrCreateD1DatabaseId {
    param([string]$DbName)
    $listRes = Invoke-Wrangler @('d1', 'list', '--json')
    if ($listRes.ExitCode -eq 0 -and -not [string]::IsNullOrWhiteSpace($listRes.Output)) {
        try {
            $items = $listRes.Output | ConvertFrom-Json
            foreach ($db in $items) {
                if ($db.name -eq $DbName -and -not [string]::IsNullOrWhiteSpace($db.uuid)) {
                    return [string]$db.uuid
                }
            }
        } catch {
            # JSON 解析失败则继续走创建流程
        }
    }

    Write-Step ('创建免费 D1 数据库: ' + $DbName)
    $createRes = Invoke-Wrangler @('d1', 'create', $DbName)
    Write-Host $createRes.Output
    $m = [regex]::Match($createRes.Output, '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
    if ($m.Success) {
        return $m.Value
    }
    throw ('无法解析 D1 database_id，请检查 Wrangler 输出。')
}

function New-RandomHexToken {
    $bytes = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}

function Invoke-Deploy {
    Invoke-Status
    $dbId = Get-OrCreateD1DatabaseId -DbName $DatabaseName
    Write-Ok ('已获取 D1 database_id: ' + $dbId)

    $tomlContent = @"
name = "khub-relay"
main = "worker.js"
compatibility_date = "2024-09-01"

[vars]
ALLOWED_ORIGIN = "$AllowedOrigin"

[[d1_databases]]
binding = "DB"
database_name = "$DatabaseName"
database_id = "$dbId"
"@
    [System.IO.File]::WriteAllText($LocalToml, $tomlContent, (New-Object System.Text.UTF8Encoding($false)))
    Write-Ok ('已生成本地部署配置（已 gitignore 防泄漏）: ' + $LocalToml)

    Write-Step '执行远程 D1 建表 (schema.sql)'
    $execRes = Invoke-Wrangler @('d1', 'execute', $DatabaseName, '--remote', '--file=./schema.sql', '--config', 'wrangler.local.toml')
    Write-Host $execRes.Output
    if ($execRes.ExitCode -ne 0) {
        throw '远程执行 D1 schema.sql 失败'
    }

    $tokenToUse = $ApiToken
    $tokenGenerated = $false
    if ([string]::IsNullOrWhiteSpace($tokenToUse)) {
        $tokenToUse = New-RandomHexToken
        $tokenGenerated = $true
    }

    Write-Step '写入 Worker 加密环境变量 API_TOKEN'
    Push-Location $CfDir
    try {
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $secOut = ($tokenToUse | & npx --yes wrangler secret put API_TOKEN --config wrangler.local.toml 2>&1 | Out-String)
            $secCode = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevEap
        }
        Write-Host $secOut
        if ($secCode -ne 0) {
            throw '写入 API_TOKEN secret 失败'
        }
    } finally {
        Pop-Location
    }

    Write-Step '部署 0 元 Cloudflare Relay Worker'
    $depRes = Invoke-Wrangler @('deploy', '--config', 'wrangler.local.toml')
    Write-Host $depRes.Output
    if ($depRes.ExitCode -ne 0) {
        throw 'Worker 部署失败'
    }

    $urlMatch = [regex]::Match($depRes.Output, 'https://[a-zA-Z0-9._-]+\.workers\.dev')
    if ($urlMatch.Success) {
        $workerUrl = $urlMatch.Value.TrimEnd('/')
        Write-Ok ('Worker 公网地址: ' + $workerUrl)

        Write-Step '实测远程 /api/health 鉴权连通性'
        try {
            $health = Invoke-RestMethod -Uri ($workerUrl + '/api/health') -Headers @{ Authorization = ('Bearer ' + $tokenToUse) } -TimeoutSec 15
            Write-Ok ('健康检查通过: ' + ($health | ConvertTo-Json -Compress))
        } catch {
            Write-Bad ('健康检查访问异常（部分国内网络需开代理或绑定 Custom Domain）: ' + $_.Exception.Message)
        }

        Write-Host ''
        Write-Host '================ 请填写入知枢三端设置 ================' -ForegroundColor Yellow
        Write-Host ('Relay URL    : ' + $workerUrl)
        if ($tokenGenerated) {
            Write-Host ('Bearer Token : ' + $tokenToUse)
        } else {
            Write-Host 'Bearer Token : （您手动传入的 -ApiToken 值）'
        }
        Write-Host '======================================================' -ForegroundColor Yellow
    } else {
        Write-Step '部署成功，请在上方 Wrangler 输出中查看完整 workers.dev 地址。'
    }
}

function Invoke-DeployPwa {
    Invoke-Status
    if (-not (Test-Path $PwaDir)) {
        throw ('未找到 mobile-pwa 目录: ' + $PwaDir)
    }
    Write-Step ('部署 iPhone / 平板静态 WebApp 到 Cloudflare Pages: ' + $ProjectName)
    Push-Location $CfDir
    try {
        & npx --yes wrangler pages deploy mobile-pwa --project-name $ProjectName --branch main
        if ($LASTEXITCODE -ne 0) {
            throw ('Pages 部署失败，退出码: ' + $LASTEXITCODE)
        }
    } finally {
        Pop-Location
    }
    Write-Ok 'iPhone PWA Pages 部署完成！用 Safari 打开线上地址「添加到主屏幕」即可永久安装。'
}

switch ($Action) {
    'status'     { Invoke-Status }
    'login'      { Invoke-Login }
    'deploy'     { Invoke-Deploy }
    'deploy-pwa' { Invoke-DeployPwa }
}
