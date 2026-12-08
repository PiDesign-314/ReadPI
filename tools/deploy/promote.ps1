#Requires -Version 5.1
<#
.SYNOPSIS
    把已上传的 releases/<版本号>/ 切到线上，并重启 ReadPi。

.DESCRIPTION
    这是唯一会打断线上用户的动作。执行前会检查有没有正在跑的翻译；
    重启后如果 /api/health 报不出目标版本，会自动回滚到上一个 live 版本。

    app/offline-assets（214M 字体）不在发布范围内，切换时原样保留。
    data/ 从不参与发布，切换不会影响任何用户的配置和译文。

.EXAMPLE
    .\promote.ps1 -Version 1.10.0
    .\promote.ps1 -Version 1.9.1 -DryRun      # 只看会影响谁
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [switch]$DryRun,
    [switch]$Force,
    [string]$SshKey = "E:\05Pi_Design\RedMi_Service\.ssh\redmi_k60",
    [string]$Phone = "u0_a399@100.106.113.25",
    [int]$Port = 8022,
    [string]$RemoteRoot = "~/services/readpi",
    [int]$HealthTimeoutSec = 90
)

$ErrorActionPreference = "Stop"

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
    $b64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($Script))
    $out = Invoke-Native { & ssh -i $SshKey -p $Port -o StrictHostKeyChecking=no `
            -o UserKnownHostsFile=/dev/null -o BatchMode=yes $Phone "echo $b64 | base64 -d | bash" 2>&1 }
    return ($out | Where-Object { $_ -notmatch "Permanently added" })
}

$Version = $Version.TrimStart("v")
Info "目标版本: $Version"

# ------------------------------------------------------------ 前置检查 --
$probeTpl = @'
cd __ROOT__ || exit 3
[ -d releases/__VER__ ] || { echo "NO_RELEASE"; exit 4; }
echo "RELEASE_OK"
echo "JOBS:$(ps -eo args 2>/dev/null | grep -c '[b]abeldoc')"
cat releases/releases.json 2>/dev/null
'@
$probe = Invoke-Remote ($probeTpl.Replace('__ROOT__', $RemoteRoot).Replace('__VER__', $Version))
$probeText = ($probe | Out-String)
if ($probeText -match "NO_RELEASE") { Fail "releases/$Version 不存在，先跑 release.ps1" }

$jobs = 0
if ($probeText -match "JOBS:(\d+)") { $jobs = [int]$Matches[1] }
$currentLive = ""
if ($probeText -match '"live"\s*:\s*"([^"]+)"') { $currentLive = $Matches[1] }

if ($currentLive) { Info "当前 live: $currentLive" } else { Info "当前 live: (未知)" }
if ($jobs -gt 0) {
    Warn "手机上有 $jobs 个 babeldoc 进程在跑，重启会中断它们"
    if (-not $Force -and -not $DryRun) { Fail "先等翻译结束，或加 -Force 强制上线" }
}
if ($currentLive -eq $Version) {
    Warn "目标版本就是当前 live 版本，这只等于演练：仍会重启服务"
}

if ($DryRun) {
    Info "预览结束：没有改动线上。"
    return
}

# ---------------------------------------------------------------- 切换 --
$switchTpl = @'
set -u
cd __ROOT__
test -d releases/__VER__ || exit 4
tar -cf - -C releases/__VER__ . | tar -xf - -C app || exit 5
PID=$(ps -eo pid,args 2>/dev/null | grep 'app.py --server-only' | grep -v grep | awk '{print $1}' | head -1)
echo "KILLING:$PID"
[ -n "$PID" ] && kill -TERM "$PID" 2>/dev/null
echo "SYNCED"
'@
$syncResult = (Invoke-Remote ($switchTpl.Replace('__ROOT__', $RemoteRoot).Replace('__VER__', $Version)) | Out-String)
if ($syncResult -notmatch "SYNCED") { Fail "同步失败:`n$syncResult" }
Info "代码已切换，等待服务重启…"

# ------------------------------------------------------------ 健康检查 --
$checkTpl = @'
V=$(curl -s --max-time 3 http://127.0.0.1:8765/api/health | python3 -c "import sys,json;print(json.load(sys.stdin).get('version',''))" 2>/dev/null)
echo "VER:$V"
'@

$ok = $false
$seen = ""
$deadline = (Get-Date).AddSeconds($HealthTimeoutSec)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2
    $check = (Invoke-Remote $checkTpl | Out-String)
    if ($check -match "VER:(\S+)") {
        $seen = $Matches[1]
        if ($seen -eq $Version) { $ok = $true; break }
    }
}

if (-not $ok) {
    Warn "等待 $HealthTimeoutSec 秒后仍未运行 $Version（当前: '$seen'），开始回滚"
    if (-not $currentLive) { Fail "没有可回滚的版本，请人工处理" }
    $rollbackTpl = @'
set -u
cd __ROOT__
test -d releases/__VER__ || { echo "NO_ROLLBACK"; exit 6; }
tar -cf - -C releases/__VER__ . | tar -xf - -C app || exit 7
PID=$(ps -eo pid,args 2>/dev/null | grep 'app.py --server-only' | grep -v grep | awk '{print $1}' | head -1)
[ -n "$PID" ] && kill -TERM "$PID" 2>/dev/null
echo "ROLLED_BACK_TO:__VER__"
'@
    $rb = (Invoke-Remote ($rollbackTpl.Replace('__ROOT__', $RemoteRoot).Replace('__VER__', $currentLive)) | Out-String)
    Fail "上线失败，已回滚到 $currentLive ：`n$rb"
}

Info "服务已在 $Version 上运行"

# ------------------------------------------------------------ 更新索引 --
$indexJson = (Invoke-Remote "cat $RemoteRoot/releases/releases.json" | Out-String)
$index = $indexJson | ConvertFrom-Json
$stamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ssK")
foreach ($r in $index.releases) {
    if ($r.version -eq $Version) {
        $r | Add-Member -NotePropertyName promoted_at -NotePropertyValue $stamp -Force
    }
}
$index.live = $Version
$newJson = $index | ConvertTo-Json -Depth 6
$jb64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($newJson))
[void](Invoke-Remote "echo '$jb64' | base64 -d > $RemoteRoot/releases/releases.json")

Info ""
Info "上线完成: $Version"
if ($currentLive) { Info "回滚命令: .\promote.ps1 -Version $currentLive -Force" }
