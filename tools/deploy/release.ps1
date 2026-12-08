#Requires -Version 5.1
<#
.SYNOPSIS
    把本地 ReadPi 代码上传到手机上的 releases/<版本号>/，不重启、不影响线上。

.DESCRIPTION
    只做三件事：校验、打包、上传登记。真正上线请用 promote.ps1。

    校验内容：
      - app.py 里的 APP_VERSION 必须大于手机上正在运行的版本
      - git 当前 tag 应该和 APP_VERSION 一致（不一致只警告）
      - 工作区有未提交改动时警告（-Force 可跳过）

    -DryRun 只做校验和打包，不上传。

.EXAMPLE
    .\release.ps1 -Note "修了长文档分页"
    .\release.ps1 -DryRun
#>
[CmdletBinding()]
param(
    [string]$Note = "",
    [switch]$DryRun,
    [switch]$Force,
    [string]$SshKey = "E:\05Pi_Design\RedMi_Service\.ssh\redmi_k60",
    [string]$Phone = "u0_a399@100.106.113.25",
    [int]$Port = 8022,
    [string]$RemoteRoot = "~/services/readpi",
    [string]$HealthUrl = "http://100.106.113.25:8081/api/health"
)

$ErrorActionPreference = "Stop"

# 发布只带代码，offline-assets（214M 字体）常驻在 app/ 里，永不重传。
$CodeItems = @("app.py", "core", "web", "presets", "tools", "CHANGELOG.md", "README.md", "requirements-portable.txt")

function Info($msg) { Write-Host $msg }
function Warn($msg) { Write-Host "警告: $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host "失败: $msg" -ForegroundColor Red; exit 1 }

function Invoke-Native([scriptblock]$Action) {
    # ssh/scp/tar 会往 stderr 写提示，EAP=Stop 时会被当成致命错误。
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { return (& $Action) } finally { $ErrorActionPreference = $previous }
}

function Invoke-Remote([string]$Script) {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Script)
    $b64 = [Convert]::ToBase64String($bytes)
    $out = Invoke-Native { & ssh -i $SshKey -p $Port -o StrictHostKeyChecking=no `
            -o UserKnownHostsFile=/dev/null -o BatchMode=yes $Phone "echo $b64 | base64 -d | bash" 2>&1 }
    return ($out | Where-Object { $_ -notmatch "Permanently added" })
}

function Get-VersionTuple([string]$Text) {
    $parts = ($Text -replace "^v", "") -split "\."
    $nums = @()
    foreach ($p in $parts) {
        $n = 0
        [void][int]::TryParse(($p -replace "[^0-9].*$", ""), [ref]$n)
        $nums += $n
    }
    while ($nums.Count -lt 3) { $nums += 0 }
    return $nums
}

function Compare-Version([string]$A, [string]$B) {
    $x = Get-VersionTuple $A
    $y = Get-VersionTuple $B
    for ($i = 0; $i -lt 3; $i++) {
        if ($x[$i] -gt $y[$i]) { return 1 }
        if ($x[$i] -lt $y[$i]) { return -1 }
    }
    return 0
}

# ---------------------------------------------------------------- 定位仓库 --
$repo = $PSScriptRoot
while ($repo -and -not (Test-Path -LiteralPath (Join-Path $repo "app.py"))) {
    $repo = Split-Path -Parent $repo
}
if (-not $repo) { Fail "找不到 BabelDOC 仓库根目录" }

Push-Location $repo
try {
    $appPy = Join-Path $repo "app.py"
    $match = Select-String -LiteralPath $appPy -Pattern '^APP_VERSION\s*=\s*"([^"]+)"' -Encoding UTF8
    if (-not $match) { Fail "在 app.py 里读不到 APP_VERSION" }
    $version = $match.Matches[0].Groups[1].Value
    Info "本地版本: $version"

    # tag 一致性（只警告：开发中 tag 常常还没打）
    $tag = (Invoke-Native { & git describe --tags --abbrev=0 2>&1 } | Out-String).Trim()
    if ($tag -and $tag -ne "v$version") { Warn "git tag 是 $tag，和 APP_VERSION $version 不一致" }

    $dirty = Invoke-Native { & git status --porcelain 2>&1 } | Where-Object { $_ -match '\S' }
    if ($dirty) {
        if ($Force) { Warn "工作区有未提交改动（已用 -Force 继续）" }
        else { Fail "工作区有未提交改动。确认要发布就先 commit，或加 -Force" }
    }

    # 线上版本：优先问 /api/health，拿不到再读 releases.json
    $live = ""
    try {
        $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 6
        $live = [string]$health.version
    } catch {
        Warn "读不到 /api/health，改从 releases.json 取线上版本"
    }
    if (-not $live) {
        $json = Invoke-Remote "cat $RemoteRoot/releases/releases.json 2>/dev/null"
        if ($json) { $live = [string](($json | Out-String | ConvertFrom-Json).live) }
    }
    if (-not $live) { Fail "无法确定手机上的当前版本" }
    Info "线上版本: $live"

    $cmp = Compare-Version $version $live
    if ($cmp -le 0) {
        if ($DryRun) { Warn "预览：正式执行会中止，因为 $version 不大于 $live" }
        else { Fail "版本号没有递增（$version <= $live）。先改 app.py 的 APP_VERSION" }
    }

    # ------------------------------------------------------------ 打包 --
    $existing = @($CodeItems | Where-Object { Test-Path -LiteralPath (Join-Path $repo $_) })
    $missing = @($CodeItems | Where-Object { -not (Test-Path -LiteralPath (Join-Path $repo $_)) })
    if ($missing.Count) { Warn ("缺少条目，已跳过: " + ($missing -join ", ")) }

    $tgz = Join-Path $env:TEMP "readpi-$version.tgz"
    if (Test-Path -LiteralPath $tgz) { Remove-Item -LiteralPath $tgz -Force }
    Invoke-Native { & tar -czf $tgz -C $repo --exclude=__pycache__ --exclude="*.pyc" @existing } | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "打包失败" }
    $sizeMb = [math]::Round((Get-Item -LiteralPath $tgz).Length / 1MB, 2)
    Info "打包完成: $sizeMb MB -> $tgz"

    $localMd5 = (Get-FileHash -Algorithm MD5 -LiteralPath $appPy).Hash.ToLower()
    Info "app.py md5: $localMd5"

    if ($DryRun) {
        Info "预览结束：没有上传任何东西。"
        return
    }

    # ------------------------------------------------------------ 上传 --
    $tarballName = ".upload-$version.tgz"
    Invoke-Native { & scp -i $SshKey -P $Port -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null `
            -o BatchMode=yes $tgz "${Phone}:$RemoteRoot/$tarballName" } | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "scp 失败" }

    $extractTpl = @'
set -eu
cd __ROOT__
mkdir -p releases/__VER__
tar -xzf __TAR__ -C releases/__VER__
rm -f __TAR__
echo "SIZE:$(du -sh releases/__VER__ | awk '{print $1}')"
echo "MD5:$(md5sum releases/__VER__/app.py | awk '{print $1}')"
'@
    $extract = $extractTpl.Replace('__ROOT__', $RemoteRoot).Replace('__VER__', $version).Replace('__TAR__', $tarballName)
    $result = (Invoke-Remote $extract | Out-String)
    Info $result.Trim()

    $remoteMd5 = ""
    if ($result -match "MD5:([0-9a-f]{32})") { $remoteMd5 = $Matches[1] }
    if (-not $remoteMd5) { Fail "上传后读不到远端 md5：`n$result" }
    if ($remoteMd5 -ne $localMd5) { Fail "md5 不一致（本地 $localMd5 / 远端 $remoteMd5）" }
    Info "md5 校验通过"

    # -------------------------------------------------------- 登记索引 --
    $stamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ssK")
    $noteText = if ($Note) { $Note } else { "（未填写说明）" }
    $entry = [ordered]@{
        version     = $version
        uploaded_at = $stamp
        note        = $noteText
        source      = "release.ps1"
        md5_app_py  = $localMd5
        size_mb     = $sizeMb
    }

    $indexJson = Invoke-Remote "cat $RemoteRoot/releases/releases.json 2>/dev/null"
    $index = ($indexJson | Out-String | ConvertFrom-Json)
    if (-not $index) {
        $index = [pscustomobject]@{ schema = 1; live = $live; releases = @() }
    }
    $list = @($index.releases | Where-Object { $_.version -ne $version })
    $newIndex = [ordered]@{
        schema   = 1
        live     = $index.live
        releases = @($list) + @([pscustomobject]$entry)
    }
    $newJson = $newIndex | ConvertTo-Json -Depth 6
    $jb64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($newJson))
    $writeTpl = @'
echo '__B64__' | base64 -d > __ROOT__/releases/releases.json
'@
    [void](Invoke-Remote ($writeTpl.Replace('__B64__', $jb64).Replace('__ROOT__', $RemoteRoot)))
    $verify = ((Invoke-Remote "cat $RemoteRoot/releases/releases.json" | Out-String) | ConvertFrom-Json)
    Info "索引已更新：live=$($verify.live)，共 $(@($verify.releases).Count) 个版本"

    Info ""
    Info "已上传 $version（未上线）。上线：.\promote.ps1 -Version $version"
}
finally {
    Pop-Location
}
