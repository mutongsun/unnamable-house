param(
    [ValidateSet('huohua', 'kezi', 'banben', 'shishua', 'zhengli')]
    [string]$Tool = '',
    [switch]$DryRun,
    [switch]$NoZip,
    [string]$OutDir = ''
)

# 统一打包脚本：固化 conda 运行库 PATH、PyInstaller 参数、产物自检（含 web / 不含 data）与 zip 命名。
# 用法：
#   powershell -ExecutionPolicy Bypass -File ops\build.ps1 -Tool kezi
#   powershell -ExecutionPolicy Bypass -File ops\build.ps1 -Tool zhengli -DryRun
# 产物 zip 默认输出到仓库根目录的 dist_release\<id>-<版本>-win64.zip（已加入 .gitignore）。

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot

$Tools = @{
    huohua  = @{ Dir = '火花守护'; Name = '火花守护'; Kind = 'gui'; Dist = 'dist'; Work = 'build'; ZipPrefix = 'sparkguard-v'; Spec = '火花守护.spec' }
    kezi    = @{ Dir = '课资守护'; Name = '课资守护'; Kind = 'gui'; Dist = 'dist_kezi'; Work = 'build_kezi'; ZipPrefix = 'kezi-'; ExtraData = @('web;web', 'assets;assets') }
    banben  = @{ Dir = '版本守护'; Name = '版本守护'; Kind = 'gui'; Dist = 'dist'; Work = 'build'; ZipPrefix = 'banben-'; ExtraData = @('web;web') }
    shishua = @{ Dir = '视刷守护'; Name = '视刷守护'; Kind = 'gui'; Dist = 'dist'; Work = 'build'; ZipPrefix = 'shishua-'; ExtraData = @('web;web') }
    zhengli = @{ Dir = '整理守护'; Name = '整理守护'; Kind = 'cli'; Dist = 'dist'; Work = 'build'; ZipPrefix = 'zhengli-'; ExtraData = @() }
}

function Get-ToolVersion([string]$ToolDir) {
    $py = Join-Path (Join-Path $ToolDir 'app') 'version.py'
    $text = Get-Content -Path $py -Raw -Encoding UTF8
    $version = ''
    $label = ''
    if ($text -match '(?m)^VERSION\s*=\s*"([^"]+)"') { $version = $Matches[1] }
    if ($text -match '(?m)^VERSION_LABEL\s*=\s*"([^"]+)"') { $label = $Matches[1] -replace '^v', '' }
    $v = if ($label) { $label } else { $version }
    while ($v -match '^\d+\.\d+\.0$') { $v = $v -replace '\.0$', '' }
    return $v
}

function Get-PyInstallerArgs([string]$Key, [hashtable]$T) {
    $args = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', $T.Dist, '--workpath', $T.Work)
    if ($T.Spec) {
        $args += $T.Spec
        return $args
    }
    if ($T.Kind -eq 'gui') {
        $args += @('--windowed', '--name', $T.Name)
        foreach ($d in $T.ExtraData) { $args += @('--add-data', $d) }
        $args += @('--exclude-module', 'PySide6', '--exclude-module', 'PySide2', '--exclude-module', 'PyQt6', '--exclude-module', 'tkinter')
    } else {
        $args += @('--console', '--name', $T.Name)
        $args += @('--exclude-module', 'PyQt5', '--exclude-module', 'PySide6', '--exclude-module', 'PySide2',
            '--exclude-module', 'PyQt6', '--exclude-module', 'tkinter', '--exclude-module', 'numpy',
            '--exclude-module', 'matplotlib', '--exclude-module', 'cv2')
    }
    $args += 'main.py'
    return $args
}

# conda 的运行库目录加进 PATH，否则 PyInstaller 找不到 Qt / sqlite3 的 DLL
$condaCandidates = @()
if ($env:CONDA_PREFIX) { $condaCandidates += (Join-Path $env:CONDA_PREFIX 'Library\bin') }
$condaCandidates += 'D:\anaconda3\Library\bin'
$condaCandidates += (Join-Path $env:USERPROFILE 'anaconda3\Library\bin')
$condaCandidates += (Join-Path $env:USERPROFILE 'miniconda3\Library\bin')
foreach ($c in $condaCandidates) {
    if (Test-Path $c) {
        if ($env:PATH -notlike "*$c*") { $env:PATH = "$c;$env:PATH" }
        Write-Host "运行库目录：$c"
        break
    }
}

if (-not $Tool) {
    Write-Host '用法：powershell -ExecutionPolicy Bypass -File ops\build.ps1 -Tool <huohua|kezi|banben|shishua|zhengli> [-DryRun] [-NoZip] [-OutDir 目录]'
    exit 1
}

$t = $Tools[$Tool]
$toolDir = Join-Path $RepoRoot $t.Dir
if (-not (Test-Path $toolDir)) { throw "找不到工具目录：$toolDir" }

$version = Get-ToolVersion $toolDir
if (-not $version) { throw "无法从 $($t.Dir)\app\version.py 读到版本号" }
$zipName = "$($t.ZipPrefix)$version-win64.zip"
$pyiArgs = Get-PyInstallerArgs $Tool $t

Write-Host ("=== 打包 {0} v{1} ===" -f $t.Name, $version)
Write-Host ("目录：{0}" -f $toolDir)
Write-Host ("命令：python {0}" -f ($pyiArgs -join ' '))

if ($DryRun) {
    Write-Host ("[DryRun] 跳过实际打包；预期产物：{0}\{1}\{2}，zip：{3}" -f $t.Dir, $t.Dist, $t.Name, $zipName)
    exit 0
}

Push-Location $toolDir
try {
    & python @pyiArgs
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 退出码 $LASTEXITCODE" }
} finally {
    Pop-Location
}

$appDir = Join-Path (Join-Path $toolDir $t.Dist) $t.Name
if (-not (Test-Path $appDir)) { throw "打包产物目录不存在：$appDir" }

# 产物自检 1：GUI 工具的网页版前端必须打进包
if ($t.Kind -eq 'gui') {
    $webIndex = Join-Path (Join-Path $appDir '_internal') 'web\index.html'
    if (-not (Test-Path $webIndex)) { throw "产物里缺少 _internal\web\index.html（检查 --add-data 或 spec 的 datas）：$appDir" }
}

# 产物自检 2：不能把本机 data/ 带出去（含配置/索引/学习通 Cookie）
$dataInside = Join-Path $appDir 'data'
if (Test-Path $dataInside) {
    Remove-Item -Recurse -Force $dataInside
    Write-Host '已移除产物里的 data/（不把本机配置和索引库打进安装包）'
}

if ($NoZip) {
    Write-Host ("打包完成（未生成 zip）：{0}" -f $appDir)
    exit 0
}

$out = if ($OutDir) { $OutDir } else { Join-Path $RepoRoot 'dist_release' }
if (-not (Test-Path $out)) { New-Item -ItemType Directory -Path $out | Out-Null }
$zipPath = Join-Path $out $zipName
if (Test-Path $zipPath) { Remove-Item -Force $zipPath }
Compress-Archive -Path (Join-Path $appDir '*') -DestinationPath $zipPath -Force
$sizeMb = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
Write-Host ("产物自检通过；安装包：{0}（{1} MB）" -f $zipPath, $sizeMb)
Write-Host '下一步：npm run release -- --tool <id> --version <版本> --zip <上面的 zip 路径>'
