param(
    [int]$Port = 18766
)

$ErrorActionPreference = "Stop"
$Conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $Conns) {
    Write-Host ("[INFO] 未检测到监听端口 " + $Port + " 的 Web Studio 服务。")
    exit 0
}

$TargetPids = $Conns | Select-Object -ExpandProperty OwningProcess -Unique
foreach ($PidItem in $TargetPids) {
    Stop-Process -Id $PidItem -Force -ErrorAction SilentlyContinue
    Write-Host ("[OK] 已停止进程 PID " + $PidItem + "（端口 " + $Port + "）")
}
