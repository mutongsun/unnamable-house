param(
    [switch]$SkipE2e
)

# 本地一键跑完整测试（Windows 原生版，等价于 ops/run-tests.sh）：
# 官网校验 + 校验脚本自测 + 5 个守护的 pytest（+ 可选 Playwright 冒烟）。
# 用法：powershell -ExecutionPolicy Bypass -File ops\run-tests.ps1 [-SkipE2e]

$ErrorActionPreference = 'Continue'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$script:failed = 0

function Invoke-Step {
    param([string]$Name, [string]$Exe, [string[]]$StepArgs)
    Write-Host ""
    Write-Host "▶ $Name"
    & $Exe @StepArgs
    if ($LASTEXITCODE -ne 0) {
        $script:failed = 1
        Write-Host "✗ 失败：$Name"
    }
}

Invoke-Step -Name '官网校验（validate）' -Exe 'node' -StepArgs @('ops/validate.mjs')
Invoke-Step -Name '校验脚本自测（test:ops）' -Exe 'node' -StepArgs @('--test', 'ops/tests/validate.test.mjs', 'ops/tests/repo-checks.test.mjs', 'ops/tests/ideas-tool.test.mjs')

$tools = @('火花守护', '课资守护', '版本守护', '视刷守护', '整理守护')
foreach ($t in $tools) {
    Push-Location (Join-Path $RepoRoot $t)
    try {
        Invoke-Step -Name "$t pytest" -Exe 'python' -StepArgs @('-m', 'pytest', 'tests', '-q')
    } finally {
        Pop-Location
    }
}

if (-not $SkipE2e) {
    Invoke-Step -Name 'Playwright 冒烟' -Exe 'npx' -StepArgs @('playwright', 'test')
}

Write-Host ""
if ($script:failed -eq 0) {
    Write-Host '✔ 全部测试通过'
} else {
    Write-Host '✘ 有测试失败，见上方输出'
}
exit $script:failed
