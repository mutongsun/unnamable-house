# 注册 / 查看 / 卸载 Windows 定时巡检任务（每 N 小时跑一次 ops/monitor.mjs）。
#
# 用法（在仓库根目录，普通 PowerShell 即可，不需要管理员）：
#   powershell -ExecutionPolicy Bypass -File ops\register-task.ps1 -Action register
#   powershell -ExecutionPolicy Bypass -File ops\register-task.ps1 -Action status
#   powershell -ExecutionPolicy Bypass -File ops\register-task.ps1 -Action unregister
#   powershell -ExecutionPolicy Bypass -File ops\register-task.ps1 -Action run
#
# 告警：如需失败时推送飞书/钉钉/企微机器人，先把 Webhook 地址写进用户环境变量
#   setx ALERT_WEBHOOK_URL "https://...";  然后重新注册任务（或注销后重新登录）。

param(
  [ValidateSet('register', 'unregister', 'status', 'run')]
  [string]$Action = 'register',
  [int]$Hours = 6
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$TaskName = 'UnnamableHouse-SiteMonitor'
$Monitor = Join-Path $PSScriptRoot 'monitor.mjs'
$Node = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $Node) { throw '找不到 node，请先安装 Node.js 并确保它在 PATH 里' }
if (-not (Test-Path $Monitor)) { throw "找不到巡检脚本：$Monitor" }

switch ($Action) {
  'register' {
    $tr = '"' + $Node + '" "' + $Monitor + '"'
    & schtasks.exe /Create /F /SC HOURLY /MO $Hours /TN $TaskName /TR $tr | Out-Host
    Write-Host ''
    Write-Host ("已注册定时巡检：每 {0} 小时运行一次 ops/monitor.mjs" -f $Hours)
    Write-Host ("结果日志：{0}" -f (Join-Path $PSScriptRoot 'logs\latest.json'))
    Write-Host '告警 Webhook：设置环境变量 ALERT_WEBHOOK_URL 后重新注册即可生效'
  }
  'unregister' {
    & schtasks.exe /Delete /TN $TaskName /F | Out-Host
  }
  'status' {
    & schtasks.exe /Query /TN $TaskName /V /FO LIST 2>&1 | Select-String -Pattern '任务名|TaskName|状态|Status|下次运行时间|Next Run Time|上次运行时间|Last Run Time|上次结果|Last Result|要运行的任务|Task To Run' | ForEach-Object { $_.Line.Trim() }
  }
  'run' {
    & $Node $Monitor
    exit $LASTEXITCODE
  }
}
