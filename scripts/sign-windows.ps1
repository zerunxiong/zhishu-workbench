[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Path,[Parameter(Mandatory=$true)][string]$CertificatePath,[Parameter(Mandatory=$true)][string]$Password,[string]$TimestampUrl='http://timestamp.digicert.com')
$ErrorActionPreference='Stop'
if (!(Test-Path -LiteralPath $Path)) { throw "文件不存在: $Path" }; if (!(Test-Path -LiteralPath $CertificatePath)) { throw "证书不存在: $CertificatePath" }
$signtool=Get-Command signtool.exe -ErrorAction SilentlyContinue; if (!$signtool) { throw '未找到 signtool.exe，请安装 Windows SDK' }
& $signtool.Source sign /fd SHA256 /f $CertificatePath /p $Password /tr $TimestampUrl /td SHA256 $Path; if ($LASTEXITCODE -ne 0) { throw '签名失败' }
& $signtool.Source verify /pa /all $Path; if ($LASTEXITCODE -ne 0) { throw 'signtool verify /pa 验证失败' }; Write-Host "签名验证成功: $Path"
