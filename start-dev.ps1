<#
.SYNOPSIS
    IT 运维智能工单 Agent —— 本地开发环境一键启动脚本。

.DESCRIPTION
    按依赖顺序拉起本地开发所需的全部服务，全部就绪后自动打开浏览器：
      1) MySQL 8   隔离实例，端口 3307，数据目录 .runtime\mysql-data（不是 Windows 的 MySQL80 服务）
      2) Ollama    Embedding 服务，端口 11434，使用 .env 中的 qwen3-embedding:0.6b
      3) FastAPI   后端，端口 8000（Milvus Lite 内嵌在后端进程里，无需单独启动）
      4) Vite      前端，端口 5173
    已在运行的服务会被直接复用；本脚本只新增启动脚本和日志，不修改任何项目源码。

.PARAMETER Stop
    停止由本脚本启动的服务（按 前端 → 后端 → Ollama → MySQL 的顺序）。

.PARAMETER Migrate
    启动前执行 alembic upgrade head，用于数据库结构未初始化或落后时。

.PARAMETER NoBrowser
    启动完成后不自动打开浏览器。

.PARAMETER Reload
    后端以 uvicorn --reload 方式启动，改后端代码自动重载（开发时更方便，启动稍慢）。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\start-dev.ps1

.EXAMPLE
    .\start-dev.ps1 -Migrate

.EXAMPLE
    .\start-dev.ps1 -Stop
#>
[CmdletBinding()]
param(
    [switch]$Stop,
    [switch]$Migrate,
    [switch]$NoBrowser,
    [switch]$Reload
)

$ErrorActionPreference = 'Stop'

# ------------------------------------------------------------------
# 路径与端口配置
# ------------------------------------------------------------------
$Root        = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir  = Join-Path $Root 'backend'
$FrontendDir = Join-Path $Root 'frontend'
$RuntimeDir  = Join-Path $Root '.runtime'
$MysqlData   = Join-Path $RuntimeDir 'mysql-data'
$LogDir      = Join-Path $RuntimeDir 'logs'
$StateFile   = Join-Path $LogDir 'dev-stack.json'

$MysqldExe     = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'
$MysqlAdminExe = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqladmin.exe'
$PythonExe     = Join-Path $BackendDir '.venv\Scripts\python.exe'

$BackendPort    = 8000
$FrontendPort   = 5173
$MysqlPort      = 3307
$OllamaPort     = 11434
$EmbeddingModel = 'qwen3-embedding:0.6b'

$BackendUrl  = "http://127.0.0.1:$BackendPort"
$FrontendUrl = "http://127.0.0.1:$FrontendPort"

# Ollama 优先使用已知安装位置，其次从 PATH 查找
$OllamaExe = 'E:\Development\ollama.exe'
if (-not (Test-Path -LiteralPath $OllamaExe)) {
    $ollamaCmd = Get-Command 'ollama.exe' -ErrorAction SilentlyContinue
    if ($ollamaCmd) { $OllamaExe = $ollamaCmd.Source } else { $OllamaExe = $null }
}

# ------------------------------------------------------------------
# 输出辅助
# ------------------------------------------------------------------
function Write-Step {
    param([string]$Text)
    Write-Host ''
    Write-Host "== $Text ==" -ForegroundColor Cyan
}
function Write-Ok   { param([string]$Text) Write-Host "  [OK]   $Text" -ForegroundColor Green }
function Write-Info { param([string]$Text) Write-Host "  [....] $Text" -ForegroundColor Gray }
function Write-Warn { param([string]$Text) Write-Host "  [WARN] $Text" -ForegroundColor Yellow }
function Write-Err  { param([string]$Text) Write-Host "  [FAIL] $Text" -ForegroundColor Red }

function Get-DisplayWidth {
    param([string]$Text)
    $width = 0
    foreach ($ch in $Text.ToCharArray()) {
        if ([int]$ch -gt 127) { $width += 2 } else { $width += 1 }
    }
    return $width
}

function Write-SummaryRow {
    param([string]$Name, [string]$Address, [string]$Note, [string]$Color = 'Gray')
    $pad = 10 - (Get-DisplayWidth $Name)
    if ($pad -lt 1) { $pad = 1 }
    Write-Host ('  ' + $Name + (' ' * $pad) + $Address.PadRight(30) + $Note) -ForegroundColor $Color
}

# ------------------------------------------------------------------
# 通用工具
# ------------------------------------------------------------------
function Test-Port {
    param([int]$Port, [string]$TargetHost = '127.0.0.1', [int]$TimeoutMs = 300)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($TargetHost, $Port, $null, $null)
        if ($async.AsyncWaitHandle.WaitOne($TimeoutMs)) {
            $client.EndConnect($async)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Get-PortProcessId {
    param([int]$Port)
    $conn = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($conn) { return [int]$conn.OwningProcess }
    return 0
}

function Wait-Port {
    param([int]$Port, [int]$TimeoutSeconds = 60)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Port -Port $Port) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Wait-PortDown {
    param([int]$Port, [int]$TimeoutSeconds = 15)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (-not (Test-Port -Port $Port)) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Wait-Http {
    param([string]$Url, [int]$TimeoutSeconds = 90)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400) { return $resp }
        } catch { }
        Start-Sleep -Milliseconds 700
    }
    return $null
}

function Reset-LogFile {
    param([string]$Path)
    if (Test-Path -LiteralPath $Path) {
        try { Remove-Item -LiteralPath $Path -Force -ErrorAction Stop } catch { }
    }
    return $Path
}

function Start-Background {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$WorkingDirectory,
        [string]$OutLog,
        [string]$ErrLog
    )
    $out = Reset-LogFile $OutLog
    $err = Reset-LogFile $ErrLog
    return Start-Process -FilePath $FilePath `
        -ArgumentList $Arguments `
        -WorkingDirectory $WorkingDirectory `
        -WindowStyle Hidden `
        -PassThru `
        -RedirectStandardOutput $out `
        -RedirectStandardError $err
}

function Show-LogTail {
    param([string[]]$Paths, [int]$Lines = 20)
    foreach ($path in $Paths) {
        if ($path -and (Test-Path -LiteralPath $path)) {
            Write-Host "  --- $path （最后 $Lines 行）---" -ForegroundColor DarkGray
            Get-Content -LiteralPath $path -Tail $Lines -ErrorAction SilentlyContinue |
                ForEach-Object { Write-Host "  $_" -ForegroundColor DarkGray }
        }
    }
}

function Invoke-NativeQuiet {
    param([string]$FilePath, [string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'SilentlyContinue'
    try {
        & $FilePath @Arguments 2>&1 | Out-Null
    } catch { } finally {
        $ErrorActionPreference = $previous
    }
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) { return }
    if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) { return }
    Invoke-NativeQuiet -FilePath 'taskkill.exe' -Arguments @('/T', '/F', '/PID', "$ProcessId")
}

# ------------------------------------------------------------------
# 启动记录（用于 -Stop）
# ------------------------------------------------------------------
function Read-State {
    if (-not (Test-Path -LiteralPath $StateFile)) { return }
    try {
        # 显式按 UTF-8 读取，避免 Windows PowerShell 5.1 按 ANSI 解码中文
        $raw = [System.IO.File]::ReadAllText($StateFile, (New-Object System.Text.UTF8Encoding($false)))
        if ([string]::IsNullOrWhiteSpace($raw)) { return }
        $parsed = ConvertFrom-Json -InputObject $raw
        foreach ($item in $parsed) { Write-Output $item }
    } catch {
        return
    }
}

function Save-StateEntry {
    param(
        [string]$Name,
        [int]$Port,
        [int]$ProcessId,
        [string]$Url,
        [string]$LogPath,
        [int]$Order
    )
    $list = @(Read-State | Where-Object { $_.name -ne $Name })
    $list += [pscustomobject]@{
        name      = $Name
        port      = $Port
        pid       = $ProcessId
        url       = $Url
        log       = $LogPath
        order     = $Order
        startedAt = (Get-Date).ToString('s')
    }

    # 逐条序列化后拼成 JSON 数组，避免 ConvertTo-Json 对数组参数的嵌套问题
    $parts = @()
    foreach ($entry in $list) {
        $parts += (ConvertTo-Json -InputObject $entry -Depth 4 -Compress)
    }
    $json = "[`r`n" + ([string]::Join(",`r`n", $parts)) + "`r`n]"
    [System.IO.File]::WriteAllText($StateFile, $json, (New-Object System.Text.UTF8Encoding($true)))
}

# ------------------------------------------------------------------
# 读取 backend\.env 中的真实配置
# ------------------------------------------------------------------
function Read-BackendEnv {
    $envPath = Join-Path $BackendDir '.env'
    if (-not (Test-Path -LiteralPath $envPath)) { return }
    $text = Get-Content -LiteralPath $envPath -Raw

    if ($text -match '(?m)^\s*MYSQL_URL\s*=\s*(\S+)') {
        try {
            $uri = [uri]$Matches[1]
            if ($uri.Port -gt 0) { $script:MysqlPort = $uri.Port }
        } catch { }
    }
    if ($text -match '(?m)^\s*EMBEDDING_BASE_URL\s*=\s*(\S+)') {
        try {
            $uri = [uri]$Matches[1]
            if ($uri.Port -gt 0) { $script:OllamaPort = $uri.Port }
        } catch { }
    }
    if ($text -match '(?m)^\s*EMBEDDING_MODEL\s*=\s*([^\r\n]+)') {
        $script:EmbeddingModel = $Matches[1].Trim()
    }
}

# ------------------------------------------------------------------
# 停止
# ------------------------------------------------------------------
function Invoke-StopStack {
    Write-Step '停止由本脚本启动的服务'
    $state = @(Read-State)
    if ($state.Count -eq 0) {
        Write-Warn "没有找到启动记录（$StateFile），未停止任何服务。"
        return
    }

    foreach ($entry in @($state | Sort-Object -Property order -Descending)) {
        $name = [string]$entry.name
        $port = [int]$entry.port
        $recordedPid = [int]$entry.pid

        if ($name -eq 'MySQL') {
            if (-not (Test-Port $port)) { Write-Info 'MySQL 已停止'; continue }
            Write-Info "停止 MySQL（端口 $port）..."
            if (Test-Path -LiteralPath $MysqlAdminExe) {
                Invoke-NativeQuiet -FilePath $MysqlAdminExe -Arguments @("--host=127.0.0.1", "--port=$port", '--user=root', 'shutdown')
            }
            $down = Wait-PortDown -Port $port -TimeoutSeconds 20
            if (-not $down) {
                $owner = Get-PortProcessId $port
                $proc = if ($owner -gt 0) { Get-Process -Id $owner -ErrorAction SilentlyContinue } else { $null }
                if ($proc -and $proc.ProcessName -eq 'mysqld') {
                    Stop-ProcessTree $owner
                    $down = Wait-PortDown -Port $port -TimeoutSeconds 10
                }
            }
            if ($down) { Write-Ok 'MySQL 已停止' } else { Write-Warn "MySQL 仍在运行（端口 $port）" }
            continue
        }

        $owner = Get-PortProcessId $port
        if ($owner -gt 0) {
            $proc = Get-Process -Id $owner -ErrorAction SilentlyContinue
            $procName = if ($proc) { $proc.ProcessName } else { 'unknown' }
            $expected = @{ '后端' = 'python'; '前端' = 'node'; 'Ollama' = 'ollama' }[$name]
            if ($expected -and $procName -eq $expected) {
                Write-Info "停止 $name（PID $owner，端口 $port）..."
                Stop-ProcessTree $owner
                Write-Ok "$name 已停止"
            } else {
                Write-Warn "端口 $port 被 $procName（PID $owner）占用，与 $name 不符，跳过以免误杀。"
            }
        } else {
            Write-Info "$name 未在运行"
        }

        # npm 由 cmd 包装启动，端口被 node 占用时顺带清理启动器进程（仅前端）
        if ($name -eq '前端') {
            $launcher = Get-Process -Id $recordedPid -ErrorAction SilentlyContinue
            if ($launcher -and $launcher.ProcessName -eq 'cmd') {
                Stop-ProcessTree $recordedPid
            }
        }
    }

    if (Test-Path -LiteralPath $StateFile) {
        Remove-Item -LiteralPath $StateFile -Force -ErrorAction SilentlyContinue
    }
    Write-Host ''
    Write-Host '  已停止本脚本启动的服务。' -ForegroundColor Green
}

# ------------------------------------------------------------------
# 启动
# ------------------------------------------------------------------
function Invoke-StartStack {
    Write-Host ''
    Write-Host '  IT 运维智能工单 Agent · 本地一键启动' -ForegroundColor White
    Write-Host "  项目目录：$Root" -ForegroundColor DarkGray

    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    # ---------- 1 环境检查 ----------
    Write-Step '[1/5] 环境检查'
    if (-not (Test-Path -LiteralPath $PythonExe)) {
        throw "未找到后端虚拟环境：$PythonExe`n请先按 backend\README.md 第 2 步创建 .venv 并安装依赖。"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $BackendDir '.env'))) {
        throw "未找到 backend\.env，请先复制 backend\.env.example 为 .env。"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $FrontendDir 'package.json'))) {
        throw "未找到 frontend\package.json，项目结构不完整。"
    }
    if (-not (Test-Path -LiteralPath $MysqldExe)) {
        throw "未找到 mysqld.exe：$MysqldExe"
    }
    $npmCmd = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
    if (-not $npmCmd) { throw '未找到 npm，请确认 Node.js 已安装并在 PATH 中。' }
    if (-not (Test-Path -LiteralPath $MysqlData)) {
        throw "未找到 MySQL 数据目录：$MysqlData"
    }

    Read-BackendEnv
    Write-Ok "Python 虚拟环境就绪"
    Write-Ok "MySQL 端口 $MysqlPort / Ollama 端口 $OllamaPort / 后端端口 $BackendPort / 前端端口 $FrontendPort"

    # ---------- 2 MySQL ----------
    Write-Step '[2/5] MySQL 数据库'
    if (Test-Port $MysqlPort) {
        Write-Ok "复用已运行的 MySQL（127.0.0.1:$MysqlPort）"
    } else {
        Write-Info "启动隔离 MySQL 实例（数据目录 .runtime\mysql-data）..."
        $mysqlArgs = @(
            '--no-defaults',
            "--datadir=$MysqlData",
            "--port=$MysqlPort",
            '--bind-address=127.0.0.1',
            '--lower-case-table-names=1',
            '--mysqlx=0',
            "--log-error=$(Join-Path $LogDir 'mysql.err')",
            "--pid-file=$(Join-Path $LogDir 'mysql.pid')"
        )
        $proc = Start-Background -FilePath $MysqldExe -Arguments $mysqlArgs `
            -WorkingDirectory $RuntimeDir `
            -OutLog (Join-Path $LogDir 'mysql.out') `
            -ErrLog (Join-Path $LogDir 'mysql.stderr')

        if (-not (Wait-Port -Port $MysqlPort -TimeoutSeconds 90)) {
            Show-LogTail -Paths @((Join-Path $LogDir 'mysql.err'), (Join-Path $LogDir 'mysql.stderr'))
            throw "MySQL 未能在 90 秒内监听端口 $MysqlPort。"
        }
        Save-StateEntry -Name 'MySQL' -Port $MysqlPort -ProcessId $proc.Id -Url "127.0.0.1:$MysqlPort" -LogPath (Join-Path $LogDir 'mysql.err') -Order 1
        Write-Ok "MySQL 已启动（127.0.0.1:$MysqlPort）"
    }

    if ($Migrate) {
        Write-Info '执行数据库迁移 alembic upgrade head ...'
        $env:PYTHONPATH = $BackendDir
        Push-Location $BackendDir
        try {
            & $PythonExe -m alembic upgrade head
            if ($LASTEXITCODE -ne 0) { throw "alembic upgrade head 失败（退出码 $LASTEXITCODE）。" }
        } finally {
            Pop-Location
            Remove-Item Env:\PYTHONPATH -ErrorAction SilentlyContinue
        }
        Write-Ok '数据库迁移完成'
    }

    # ---------- 3 Ollama ----------
    Write-Step '[3/5] Ollama Embedding 服务'
    if (Test-Port $OllamaPort) {
        Write-Ok "复用已运行的 Ollama（127.0.0.1:$OllamaPort）"
    } elseif ($OllamaExe) {
        Write-Info "启动 Ollama：$OllamaExe"
        $proc = Start-Background -FilePath $OllamaExe -Arguments @('serve') `
            -WorkingDirectory $RuntimeDir `
            -OutLog (Join-Path $LogDir 'ollama.out') `
            -ErrLog (Join-Path $LogDir 'ollama.err')

        if (-not (Wait-Port -Port $OllamaPort -TimeoutSeconds 60)) {
            Show-LogTail -Paths @((Join-Path $LogDir 'ollama.err'), (Join-Path $LogDir 'ollama.out'))
            throw "Ollama 未能在 60 秒内监听端口 $OllamaPort。"
        }
        Save-StateEntry -Name 'Ollama' -Port $OllamaPort -ProcessId $proc.Id -Url "127.0.0.1:$OllamaPort" -LogPath (Join-Path $LogDir 'ollama.err') -Order 2
        Write-Ok "Ollama 已启动（127.0.0.1:$OllamaPort）"
    } else {
        Write-Warn '未找到 ollama.exe，跳过 Embedding 服务；知识库索引与 RAG 检索会不可用。'
    }

    if ($OllamaExe -and (Test-Port $OllamaPort)) {
        try {
            $modelList = (& $OllamaExe list 2>$null | Out-String)
            if ($modelList -match [regex]::Escape($EmbeddingModel)) {
                Write-Ok "Embedding 模型就绪：$EmbeddingModel"
            } else {
                Write-Warn "未找到 Embedding 模型 $EmbeddingModel，知识库检索会失败。可执行：ollama pull $EmbeddingModel"
            }
        } catch {
            Write-Warn '无法查询 Ollama 模型列表，跳过模型检查。'
        }
    }

    # ---------- 4 后端 ----------
    Write-Step '[4/5] FastAPI 后端'
    $backendOwner = Get-PortProcessId $BackendPort
    if ($backendOwner -gt 0) {
        $health = $null
        try {
            $health = Invoke-WebRequest -Uri "$BackendUrl/health" -UseBasicParsing -TimeoutSec 3
        } catch { }
        if ($health -and $health.StatusCode -eq 200 -and $health.Content -match '"status"\s*:\s*"ok"') {
            Write-Ok "复用已运行的后端（$BackendUrl）"
        } else {
            $proc = Get-Process -Id $backendOwner -ErrorAction SilentlyContinue
            $procName = if ($proc) { $proc.ProcessName } else { 'unknown' }
            throw "端口 $BackendPort 被 $procName（PID $backendOwner）占用，但不是本项目的正常后端。请先关闭该进程后重试。"
        }
    } else {
        Write-Info "启动 uvicorn app.main:app ..."
        $env:PYTHONPATH = $BackendDir
        $env:PYTHONUNBUFFERED = '1'
        $uvicornArgs = @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$BackendPort")
        if ($Reload) { $uvicornArgs += '--reload' }
        $proc = Start-Background -FilePath $PythonExe -Arguments $uvicornArgs `
            -WorkingDirectory $BackendDir `
            -OutLog (Join-Path $LogDir 'backend.out') `
            -ErrLog (Join-Path $LogDir 'backend.err')
        Remove-Item Env:\PYTHONPATH -ErrorAction SilentlyContinue
        Remove-Item Env:\PYTHONUNBUFFERED -ErrorAction SilentlyContinue

        $health = Wait-Http -Url "$BackendUrl/health" -TimeoutSeconds 150
        if (-not $health) {
            Show-LogTail -Paths @((Join-Path $LogDir 'backend.err'), (Join-Path $LogDir 'backend.out'))
            throw '后端未能在 150 秒内通过健康检查。'
        }
        Save-StateEntry -Name '后端' -Port $BackendPort -ProcessId $proc.Id -Url $BackendUrl -LogPath (Join-Path $LogDir 'backend.err') -Order 3
        Write-Ok "后端已启动（$BackendUrl，Swagger：$BackendUrl/docs）"
    }

    # ---------- 5 前端 ----------
    Write-Step '[5/5] Vite 前端'
    if (-not (Test-Path -LiteralPath (Join-Path $FrontendDir 'node_modules\vite\package.json'))) {
        Write-Info '首次运行，安装前端依赖（npm install）...'
        Push-Location $FrontendDir
        try {
            & $npmCmd.Source install --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw 'npm install 失败，请检查网络或 Node.js 版本。' }
        } finally {
            Pop-Location
        }
        Write-Ok '前端依赖安装完成'
    }

    $frontendOwner = Get-PortProcessId $FrontendPort
    if ($frontendOwner -gt 0) {
        $page = $null
        try {
            $page = Invoke-WebRequest -Uri "$FrontendUrl/" -UseBasicParsing -TimeoutSec 3
        } catch { }
        if ($page -and $page.StatusCode -eq 200 -and $page.Content -match 'Aurora Ops') {
            Write-Ok "复用已运行的前端（$FrontendUrl）"
        } else {
            $proc = Get-Process -Id $frontendOwner -ErrorAction SilentlyContinue
            $procName = if ($proc) { $proc.ProcessName } else { 'unknown' }
            throw "端口 $FrontendPort 被 $procName（PID $frontendOwner）占用，但不是本项目的 Vite 页面。请先关闭该进程后重试。"
        }
    } else {
        Write-Info '启动 vite dev server ...'
        $proc = Start-Background -FilePath $env:ComSpec -Arguments @('/d', '/c', 'npm run dev') `
            -WorkingDirectory $FrontendDir `
            -OutLog (Join-Path $LogDir 'frontend.out') `
            -ErrLog (Join-Path $LogDir 'frontend.err')

        $page = Wait-Http -Url "$FrontendUrl/" -TimeoutSeconds 120
        if (-not $page) {
            Show-LogTail -Paths @((Join-Path $LogDir 'frontend.out'), (Join-Path $LogDir 'frontend.err'))
            throw '前端未能在 120 秒内启动。'
        }
        Save-StateEntry -Name '前端' -Port $FrontendPort -ProcessId $proc.Id -Url $FrontendUrl -LogPath (Join-Path $LogDir 'frontend.out') -Order 4
        Write-Ok "前端已启动（$FrontendUrl）"
    }

    # ---------- 完成 ----------
    Write-Host ''
    Write-Host '  启动完成，服务一览' -ForegroundColor Green
    Write-Host '  ----------------------------------------------------------------' -ForegroundColor DarkGray
    Write-SummaryRow -Name '服务' -Address '地址' -Note '说明' -Color 'White'
    Write-SummaryRow -Name 'MySQL' -Address "127.0.0.1:$MysqlPort" -Note '业务数据库 ticket_agent'
    Write-SummaryRow -Name 'Ollama' -Address "127.0.0.1:$OllamaPort" -Note "Embedding：$EmbeddingModel"
    Write-SummaryRow -Name '后端' -Address $BackendUrl -Note 'Swagger 文档 /docs'
    Write-SummaryRow -Name '前端' -Address $FrontendUrl -Note '登录账号 admin / Admin@123456'
    Write-Host '  ----------------------------------------------------------------' -ForegroundColor DarkGray
    Write-Host "  运行日志：$LogDir" -ForegroundColor DarkGray
    Write-Host '  停止服务：.\start-dev.ps1 -Stop' -ForegroundColor DarkGray

    if (-not $NoBrowser) {
        Start-Process $FrontendUrl
        Write-Host "  已打开浏览器：$FrontendUrl" -ForegroundColor Green
    }
}

# ------------------------------------------------------------------
# 入口
# ------------------------------------------------------------------
try {
    if ($Stop) {
        Invoke-StopStack
    } else {
        Invoke-StartStack
    }
    exit 0
} catch {
    Write-Host ''
    Write-Err $_.Exception.Message
    Write-Host "  详细日志：$LogDir" -ForegroundColor DarkGray
    exit 1
}
