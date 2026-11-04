# run-e2e-local.ps1 — локальный стенд + полный Playwright e2e «одним блоком».
#
# Зачем: полный набор (24 теста, у каждого своя регистрация) на дефолтном
# rate-limit 100 запросов/мин на IP упирался в 429 в хвосте прогона.
# Скрипт поднимает backend с RATE_LIMIT_MAX_REQUESTS=600 (через env,
# код по умолчанию не меняется) и гоняет весь набор сериально.
#
# Запуск из корня проекта:
#   powershell -ExecutionPolicy Bypass -File scripts\run-e2e-local.ps1
#
# Параметры:
#   -RateLimit <int>   лимит запросов backend (по умолчанию 600)
#   -Spec <string>     запуск только указанных спек/файлов, напр. book-chat
#   -KeepBackend       не останавливать backend после прогона
#
# Поведение:
#   1) Освобождает порт 8642 и запускает СВЕЖИЙ backend с заданным лимитом;
#   2) Ждёт /health (до 90 с);
#   3) Гонит `npx playwright test --workers=1` (frontend Playwright поднимет
#      сам, если :3000 не занят, либо переиспользует уже запущенный);
#   4) Печатает итог и возвращает код возврата Playwright (0 = все зелёные).

param(
    [int]$RateLimit = 600,
    [string]$Spec = "",
    [switch]$KeepBackend
)

$ErrorActionPreference = 'Continue'
$repoRoot = Split-Path -Parent $PSScriptRoot
$port = 8642

Write-Host "=== Arkaim local e2e stand ===" -ForegroundColor Cyan
Write-Host "Репозиторий : $repoRoot"
Write-Host "Rate limit  : $RateLimit req/min (env RATE_LIMIT_MAX_REQUESTS)"

# ── 1. Свежий backend с нужным лимитом ─────────────────────
$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    Write-Host "Порт $port занят (PID $($listener.OwningProcess)) — останавливаю старый backend..." -ForegroundColor Yellow
    Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

# Дочерний процесс наследует окружение скрипта — лимит уходит в env backend.
$env:RATE_LIMIT_MAX_REQUESTS = "$RateLimit"
$backend = Start-Process -FilePath 'python' `
    -ArgumentList '-m', 'uvicorn', 'core.main:app', '--port', "$port" `
    -WorkingDirectory (Join-Path $repoRoot 'runtime') `
    -PassThru -WindowStyle Hidden
Write-Host "Backend запущен (PID $($backend.Id)), жду /health..." -ForegroundColor Cyan

# ── 2. Ожидание здоровья ────────────────────────────────────
$healthy = $false
for ($i = 1; $i -le 45; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$port/health" -UseBasicParsing -TimeoutSec 5
        if ($resp.StatusCode -eq 200) { $healthy = $true; break }
    } catch { Start-Sleep -Seconds 2 }
}
if (-not $healthy) {
    Write-Host "Backend не поднялся за 90 с — проверь логи и порт $port." -ForegroundColor Red
    if (-not $KeepBackend -and $backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
    exit 1
}
Write-Host "Backend healthy (лимит $RateLimit активен)." -ForegroundColor Green

# ── 3. Полный e2e одним блоком ──────────────────────────────
Push-Location (Join-Path $repoRoot 'arkaim-web')
$playwrightExit = 1
try {
    if ($Spec) {
        Write-Host "Playwright: только '$Spec', workers=1" -ForegroundColor Cyan
        npx playwright test $Spec --reporter=line --workers=1
    } else {
        Write-Host "Playwright: полный набор, workers=1" -ForegroundColor Cyan
        npx playwright test --reporter=line --workers=1
    }
    $playwrightExit = $LASTEXITCODE
} finally {
    Pop-Location
}

# ── 4. Итог и уборка ───────────────────────────────────────
if ($playwrightExit -eq 0) {
    Write-Host "=== e2e PASS: все тесты зелёные ===" -ForegroundColor Green
} else {
    Write-Host "=== e2e FAIL (код $playwrightExit): смотри вывод выше / playwright-report ===" -ForegroundColor Red
}

if (-not $KeepBackend) {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
        Write-Host "Backend (PID $($backend.Id)) остановлен. Вернись к обычному запуску стенда." -ForegroundColor Yellow
    }
} else {
    Write-Host "Backend оставлен запущенным (PID $($backend.Id)) с лимитом $RateLimit." -ForegroundColor Yellow
}

exit $playwrightExit
