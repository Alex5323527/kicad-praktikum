# Собрать страницу курса kurs\Курс KiCad 10.html из исходников kurs\src\06_course.
# Нужен любой Python 3.8+; подходит и встроенный в KiCad. Пакет markdown лежит в kurs\src\_vendor,
# интернет не нужен. Страницу не править руками: править *.md и пересобирать.
param([string]$Python = "")
$Core = Split-Path $PSScriptRoot
$Build = Join-Path $Core "kurs\src\06_course\build_html.py"
if (-not $Python) {
  $cand = @("$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\python.exe", "$env:ProgramFiles\KiCad\10.0\bin\python.exe")
  $cfg = Join-Path $Core "plugin\config.json"
  if (Test-Path $cfg) { $c = Get-Content $cfg -Raw | ConvertFrom-Json; if ($c.python) { $cand = @($c.python) + $cand } }
  $Python = $cand | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
  if (-not $Python) { $g = Get-Command python.exe -ErrorAction SilentlyContinue; if ($g) { $Python = $g.Source } }
}
if (-not $Python) { throw "Не найден Python: укажите путь, например  -Python C:\Python312\python.exe" }
$env:PYTHONIOENCODING = "utf-8"
& $Python $Build
if ($LASTEXITCODE -ne 0) { throw "Сборка курса не удалась (код $LASTEXITCODE)." }
