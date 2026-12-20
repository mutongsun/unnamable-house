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
    $taskAction = New-ScheduledTaskAction -Execute $Node -Argument ('"' + $Monitor + '"') -WorkingDirectory $Root
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) `
      -RepetitionInterval (New-TimeSpan -Hours $Hours) -RepetitionDuration (New-TimeSpan -Days 3650)
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
      -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
    Register-ScheduledTask -TaskName $TaskName -Action $taskAction -Trigger $trigger -Settings $settings `
      -Description ("不可名状之屋官网定时巡检（每 {0} 小时跑一次 ops/monitor.mjs）" -f $Hours) -Force | Out-Null
    Write-Host ("已注册定时巡检：每 {0} 小时运行一次 ops/monitor.mjs" -f $Hours)
    Write-Host ("结果日志：{0}" -f (Join-Path $PSScriptRoot 'logs\latest.json'))
    Write-Host '告警 Webhook：设置环境变量 ALERT_WEBHOOK_URL 后重新注册即可生效'
  }
  'unregister' {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host ("已卸载定时任务：{0}" -f $TaskName)
  }
  'status' {
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $task) {
      Write-Host ("未注册定时任务：{0}" -f $TaskName)
      exit 0
    }
    $info = Get-ScheduledTaskInfo -TaskName $TaskName
    [pscustomobject]@{
      TaskName       = $task.TaskName
      State          = $task.State
      Execute        = $task.Actions[0].Execute
      Arguments      = $task.Actions[0].Arguments
      WorkingDir     = $task.Actions[0].WorkingDirectory
      LastRunTime    = $info.LastRunTime
      LastTaskResult = $info.LastTaskResult
      NextRunTime    = $info.NextRunTime
    } | Format-List
  }
  'run' {
    & $Node $Monitor
    exit $LASTEXITCODE
  }
}
