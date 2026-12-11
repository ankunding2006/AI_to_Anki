param(
    [int]$Port = 18766,
    [string]$HostAddr = "0.0.0.0",
    [switch]$Restart,
    [switch]$Open
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$VenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path $VenvPy) {
    $PyExe = $VenvPy
} else {
    $PyCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PyCmd) {
        Write-Error "未检测到 Python，请先安装 Python 3.11+。"
        exit 1
    }
    $PyExe = $PyCmd.Source
}

if (-not (Test-Path (Join-Path $RepoRoot "cards"))) {
    New-Item -ItemType Directory -Path (Join-Path $RepoRoot "cards") -Force | Out-Null
}
if ((-not (Test-Path (Join-Path $RepoRoot "config.toml"))) -and (Test-Path (Join-Path $RepoRoot "config.example.toml"))) {
    Copy-Item (Join-Path $RepoRoot "config.example.toml") (Join-Path $RepoRoot "config.toml")
    Write-Host "[INIT] 已生成 config.toml"
}

& $PyExe -c "import genanki, markdown, PIL, requests" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[SETUP] 检测到缺失依赖，正在安装 requirements.txt..."
    & $PyExe -m pip install -r (Join-Path $RepoRoot "requirements.txt")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$Existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($Existing) {
    $OldPids = $Existing | Select-Object -ExpandProperty OwningProcess -Unique
    if ($Restart) {
        foreach ($PidItem in $OldPids) {
            Stop-Process -Id $PidItem -Force -ErrorAction SilentlyContinue
        }
        Start-Sleep -Milliseconds 500
    } else {
        Write-Host ("[INFO] Web Studio 已在后台运行 (PID: " + ($OldPids -join ", ") + ")")
        Write-Host ("       本机访问: http://127.0.0.1:" + $Port)
        if ($Open) { Start-Process ("http://127.0.0.1:" + $Port) }
        exit 0
    }
}

$CmdLine = "`"$PyExe`" -m ai_anki ui --host $HostAddr --port $Port"
$ProcRes = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = $CmdLine
    CurrentDirectory = $RepoRoot
}
if ($ProcRes.ReturnValue -ne 0) {
    Write-Error ("后台启动失败，Win32_Process 返回码: " + $ProcRes.ReturnValue)
    exit 1
}

$ReadyStatus = $null
for ($i = 0; $i -lt 12; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $ReadyStatus = Invoke-RestMethod ("http://127.0.0.1:" + $Port + "/api/status") -TimeoutSec 2
        if ($ReadyStatus.ok) { break }
    } catch {
        $ReadyStatus = $null
    }
}

if (-not $ReadyStatus) {
    Write-Error ("进程已创建 (PID: " + $ProcRes.ProcessId + ")，但健康检查超时，请运行 python -m ai_anki doctor 排查。")
    exit 1
}

Write-Host ("[OK] AI_to_Anki Web Studio 后台已就绪 (PID: " + $ProcRes.ProcessId + ")")
Write-Host ("     本机访问: http://127.0.0.1:" + $Port)
if ($ReadyStatus.access_urls) {
    foreach ($u in $ReadyStatus.access_urls) {
        Write-Host ("     远程/手机访问: " + $u)
    }
}
if ($Open) {
    Start-Process ("http://127.0.0.1:" + $Port)
}
