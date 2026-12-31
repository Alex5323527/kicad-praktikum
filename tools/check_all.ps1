# Все проверки перед выдачей версии: курс, тексты, плагин, генератор заданий, автопроверка уроков.
# Нужен KiCad 10 (его Python с pcbnew). Полный прогон — около получаса; ключ -Quick пропускает
# долгие проверки (selftest и test_lessons) — для правок курса, не трогающих praktikum\.
# При успехе пишет номер коммита в .last-check: pack.ps1 предупредит, если архив собирают
# с другого (непроверенного) коммита.
param([string]$Python = "", [switch]$Quick)
$ErrorActionPreference = "Stop"
$Core = Split-Path $PSScriptRoot
if (-not $Python) {
  $cand = @("$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\python.exe", "$env:ProgramFiles\KiCad\10.0\bin\python.exe")
  $cfg = Join-Path $Core "plugin\config.json"
  if (Test-Path $cfg) { $c = Get-Content $cfg -Raw | ConvertFrom-Json; if ($c.python) { $cand = @($c.python) + $cand } }
  $Python = $cand | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if (-not $Python) { throw "Не найден Python KiCad 10: укажите  -Python <KiCad>\bin\python.exe" }
$env:PYTHONIOENCODING = "utf-8"
$failed = @()
function Step([string]$name, [scriptblock]$body) {
  Write-Host "== $name" -ForegroundColor Cyan
  $sw = [Diagnostics.Stopwatch]::StartNew()
  & $body
  $ok = $LASTEXITCODE -eq 0
  Write-Host ("   {0} за {1:N0} с" -f ($(if ($ok) { "ГОТОВО" } else { "ОШИБКА (код $LASTEXITCODE)" }), $sw.Elapsed.TotalSeconds)) -ForegroundColor ($(if ($ok) { "Green" } else { "Red" }))
  if (-not $ok) { $script:failed += $name }
}
Push-Location $Core
try {
  Step "сборка курса" { & $Python kurs\src\06_course\build_html.py }
  Step "покрытие курса (все разделы документации KiCad)" { & $Python kurs\src\06_course\coverage.py }
  Step "страница курса: ссылки, рисунки, без псевдографики" { & $Python tests\test_course.py }
  Step "русские тексты практикума" { & $Python tests\test_rutext.py }
  Step "граница с pcbnew (только через praktikum\kicad.py)" { & $Python tests\test_layering.py }
  Step "программа заданий: старые номера на месте" { & $Python tests\test_curriculum.py }
  Step "кнопки плагина при занятом KiCad" { & $Python tests\test_plugin_busy.py }
  Step "«начать заново»" { & $Python tests\test_reset.py }
  if (-not $Quick) {
    Step "генератор заданий (selftest)" {
      $out = & $Python -m praktikum selftest 1000 | Select-Object -Last 1
      $r = $out | ConvertFrom-Json
      Write-Host ("   случаев {0}: OK {1}, неприменимо {2}" -f $r.total, $r.ok_count, $r.not_applicable)
      $r.rows | Where-Object result -eq "СБОЙ" | ForEach-Object { Write-Host "   СБОЙ $($_.defect) на $($_.board): $($_.broken)" -ForegroundColor Red }
      $global:LASTEXITCODE = $(if ($r.ok) { 0 } else { 1 })
    }
    Step "автопроверка уроков" { & $Python tests\test_lessons.py }
  }
} finally { Pop-Location }
if ($failed) { Write-Host ("НЕ ПРОШЛО: " + ($failed -join ", ")) -ForegroundColor Red; exit 1 }
if (-not $Quick) {
  git -C $Core rev-parse HEAD | Set-Content (Join-Path $Core ".last-check") -Encoding ascii
  if (git -C $Core status --porcelain) { Write-Warning "Есть незакоммиченные правки: .last-check относится к коммиту HEAD без них." }
}
Write-Host "ВСЕ ПРОВЕРКИ ПРОШЛИ" -ForegroundColor Green
