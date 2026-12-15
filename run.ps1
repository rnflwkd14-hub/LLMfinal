# 다정한 덫 — 한 번에 실행 (Windows)
#   run.cmd 를 더블클릭하거나:  powershell -ExecutionPolicy Bypass -File run.ps1 [-NoLLM] [-Lan]
#   -NoLLM : LLM 대화 서버 없이 게임 화면만 (자유 입력은 선택지로 진행)
#   -Lan   : 같은 네트워크의 다른 기기에서도 접속 (서버 컴퓨터에서 실행할 때)
# 하는 일: 준비물 확인 → 처음이면 화면 설치(npm ci)·모델 받기(ollama pull) → 대화 서버·게임 화면 켜기 → 브라우저 열기
# 끄기: 이 창에서 Ctrl+C (이 스크립트가 켠 것만 끈다)
param([switch]$NoLLM, [switch]$Lan)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Set-Location $PSScriptRoot

$WebPort = 5180
$ApiPort = 8010
$Model = if ($env:PREV_LLM_MODEL) { $env:PREV_LLM_MODEL } else { 'qwen3.5:4b' }
$LlmUrl = if ($env:PREV_LLM_URL) { $env:PREV_LLM_URL.TrimEnd('/') } else { 'http://localhost:11434' }
$LogDir = Join-Path $PSScriptRoot '.run'
New-Item -ItemType Directory -Force $LogDir | Out-Null

function Say($m) { Write-Host "[다정한 덫] $m" -ForegroundColor Yellow }
function Warn($m) { Write-Host "[다정한 덫] $m" -ForegroundColor Red }
function Has($c) { [bool](Get-Command $c -ErrorAction SilentlyContinue) }
function UrlOk($u, $sec = 3) {
  try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec $sec $u; return $true } catch { return $false }
}
function PortBusy($p) {
  try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $p); $c.Close(); return $true } catch { return $false }
}

# ── 1. 준비물 ────────────────────────────────────────────────
if (-not (Has 'node')) {
  Warn 'Node.js가 없습니다. https://nodejs.org 에서 LTS(20 이상)를 설치한 뒤 다시 실행하세요.'
  Warn '  (또는 명령: winget install OpenJS.NodeJS.LTS)'
  exit 1
}
$nodeMajor = [int]((node -v).TrimStart('v').Split('.')[0])
if ($nodeMajor -lt 20) { Warn "Node.js $(node -v) 는 너무 낮습니다. 20 이상으로 올려 주세요 (https://nodejs.org)."; exit 1 }
foreach ($p in @($WebPort, $ApiPort)) {
  if (PortBusy $p) { Warn "포트 $p 를 이미 다른 프로그램이 쓰고 있습니다. 그 프로그램을 끄고 다시 실행하세요."; exit 1 }
}

$useLlm = -not $NoLLM
if ($useLlm -and -not (Has 'uv')) {
  Warn 'uv(파이썬 실행기)가 없어 LLM 대화 서버를 건너뜁니다. 설치 명령:'
  Warn '  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
  $useLlm = $false
}
$startedOllama = $null
if ($useLlm -and -not (UrlOk "$LlmUrl/api/version")) {
  if (Has 'ollama') {
    Say 'Ollama를 켭니다...'
    $startedOllama = Start-Process ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
      -RedirectStandardOutput "$LogDir\ollama.log" -RedirectStandardError "$LogDir\ollama.err.log"
    for ($i = 0; $i -lt 30 -and -not (UrlOk "$LlmUrl/api/version"); $i++) { Start-Sleep 1 }
  }
  if (-not (UrlOk "$LlmUrl/api/version")) {
    Warn "Ollama($LlmUrl)에 연결할 수 없어 LLM 대화 서버를 건너뜁니다. https://ollama.com/download 에서 설치하세요."
    $useLlm = $false
  }
}
if ($useLlm) {
  $tags = (Invoke-WebRequest -UseBasicParsing "$LlmUrl/api/tags").Content | ConvertFrom-Json
  $names = @($tags.models | ForEach-Object { $_.name })
  if (-not ($names -contains $Model -or $names -contains "${Model}:latest")) {
    if (Has 'ollama') {
      Say "모델 $Model 을 받습니다 (처음 한 번, 약 3GB)..."
      & ollama pull $Model
      if ($LASTEXITCODE -ne 0) { Warn "모델 받기 실패 — Ollama를 최신으로 올려 보세요. LLM 없이 진행합니다."; $useLlm = $false }
    } else { Warn "Ollama 서버에 $Model 이 없어 LLM 없이 진행합니다."; $useLlm = $false }
  }
}

# ── 2. 게임 화면 설치 (처음 한 번) ───────────────────────────
if (-not (Test-Path 'prevention\web\node_modules\vite')) {
  Say '게임 화면을 설치합니다 (처음 한 번, 1분 안팎)...'
  & npm --prefix prevention/web ci --no-audit --no-fund
  if ($LASTEXITCODE -ne 0) { Warn 'npm ci 실패 — 위 오류를 확인하세요.'; exit 1 }
}

# ── 3. 켜기 ─────────────────────────────────────────────────
$procs = @()
try {
  if ($useLlm) {
    Say "LLM 대화 서버를 켭니다 (포트 $ApiPort, 모델 $Model)..."
    $env:PREV_LLM_URL = $LlmUrl; $env:PREV_LLM_MODEL = $Model
    $procs += Start-Process uv -ArgumentList 'run', '--directory', 'prevention/server', 'uvicorn', 'app:app', '--port', "$ApiPort" `
      -WindowStyle Hidden -PassThru -RedirectStandardOutput "$LogDir\server.log" -RedirectStandardError "$LogDir\server.err.log"
  }
  $viteArgs = @('node_modules/vite/bin/vite.js', '--port', "$WebPort", '--strictPort')
  if ($Lan) { $viteArgs += @('--host', '0.0.0.0') }
  Say "게임 화면을 켭니다 (포트 $WebPort)..."
  $procs += Start-Process node -ArgumentList $viteArgs -WorkingDirectory 'prevention/web' `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput "$LogDir\web.log" -RedirectStandardError "$LogDir\web.err.log"

  $url = "http://localhost:$WebPort"
  for ($i = 0; $i -lt 60 -and -not (UrlOk $url); $i++) { Start-Sleep 1 }
  if (-not (UrlOk $url)) { Warn "게임 화면이 켜지지 않았습니다. 기록: $LogDir\web.err.log"; exit 1 }
  Write-Host ''
  Say "게임 주소: $url"
  if ($Lan) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1).IPAddress
    if ($ip) { Say "다른 기기에서: http://${ip}:$WebPort" }
  }
  if ($useLlm) { Say 'LLM 대화: 켜짐 — 모델을 GPU(또는 CPU)에 올리는 중입니다. 준비되면 알려 드립니다.' }
  else { Say 'LLM 대화: 꺼짐 — 자유 입력 자리는 선택지로 진행됩니다.' }
  Say '끄려면 이 창에서 Ctrl+C 를 누르세요.'
  Start-Process $url

  $warm = -not $useLlm
  while ($true) {
    foreach ($p in $procs) { if ($p.HasExited) { Warn "프로그램 하나가 멈췄습니다. 기록 폴더: $LogDir"; exit 1 } }
    if (-not $warm) {
      try {
        $h = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 "http://localhost:$ApiPort/api/health").Content | ConvertFrom-Json
        if ($h.warm) { Say "LLM 준비 완료 ($Model) — 자유 입력에 직접 말을 써 보세요."; $warm = $true }
      } catch {}
    }
    Start-Sleep 2
  }
}
finally {
  Say '끄는 중...'
  foreach ($p in $procs) { if ($p -and -not $p.HasExited) { & taskkill /PID $p.Id /T /F 2>$null | Out-Null } }
  if ($startedOllama -and -not $startedOllama.HasExited) { & taskkill /PID $startedOllama.Id /T /F 2>$null | Out-Null }
  Say '모두 껐습니다.'
}
