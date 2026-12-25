<#
.SYNOPSIS
  Диагностика «Практикума KiCad 10»: почему не видно кнопок или они не работают.

.DESCRIPTION
  Проверяет по порядку всю цепочку и для каждого шага пишет «ОК» или «ПРОБЛЕМА: что делать».
  Ничего не меняет. Отчёт также сохраняется в diagnose-report.txt рядом со скриптом —
  его удобно прислать.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\diagnose.ps1
#>
param([switch]$Quiet)
$ErrorActionPreference = "Continue"
$Core = $PSScriptRoot
. (Join-Path $Core "console.ps1")
$Version = (Get-Content (Join-Path $Core "VERSION") -TotalCount 1)
$Docs = [Environment]::GetFolderPath("MyDocuments")
$lines = New-Object System.Collections.Generic.List[string]
$problems = 0
$kipyOk = $false
function Ok($t) { $script:lines.Add("ОК        $t"); Write-Host "ОК        $t" -ForegroundColor Green }
function Bad($t, $fix) { $script:problems++; $m = "ПРОБЛЕМА  $t`n          → $fix"; $script:lines.Add($m); Write-Host $m -ForegroundColor Red }
function Info($t) { $script:lines.Add("          $t"); Write-Host "          $t" -ForegroundColor Gray }

Info "PRAKTIKUM $Version"
Info "Практикум: $Core"
Info "Документы: $Docs"

# 1. KiCad 10
$bins = @("$env:LOCALAPPDATA\Programs\KiCad\10.0\bin", "$env:ProgramFiles\KiCad\10.0\bin")
$bin = $bins | Where-Object { Test-Path (Join-Path $_ "kicad-cli.exe") } | Select-Object -First 1
if ($bin) {
  $ver = (& (Join-Path $bin "kicad-cli.exe") version 2>$null) -join " "
  Ok "KiCad 10 найден: $bin (версия $ver)"
  if ($ver -match "^10\.0\.0\b") {
    Bad "KiCad 10.0.0: известная ошибка — кнопки IPC-плагинов не появляются на панели (kicad-python #99)" "Обновите KiCad до последней 10.0.x (https://www.kicad.org/download/). Временно: Preferences → Preferences… → PCB Editor → Plugins → Reload Plugins после каждого запуска"
  }
} else { Bad "KiCad 10 не найден в стандартных папках" "Установите KiCad 10 (https://www.kicad.org/download/)" }

# 2. Настройки KiCad: IPC API
$common = Join-Path $env:APPDATA "kicad\10.0\kicad_common.json"
if (Test-Path $common) {
  $j = Get-Content $common -Raw -Encoding UTF8 | ConvertFrom-Json
  if ($j.api -and $j.api.enable_server) { Ok "IPC API включён" }
  else { Bad "IPC API выключен — без него KiCad не показывает кнопки плагинов" "KiCad → Preferences → Preferences… → Plugins → «Enable KiCad API», затем перезапустить KiCad" }
  $ip = $j.api.interpreter_path
  if ($ip -and (Test-Path $ip)) { Ok "Python для плагинов: $ip" }
  elseif ($ip) { Bad "Python для плагинов не существует: $ip" "Preferences → Preferences… → Plugins → Path to Python interpreter: <KiCad>\bin\pythonw.exe (или install.ps1 -EnableApi при закрытом KiCad)" }
  else { Bad "Путь к Python для плагинов пуст — KiCad не запускает Python-плагины" "Preferences → Preferences… → Plugins → Path to Python interpreter: <KiCad>\bin\pythonw.exe (или install.ps1 -EnableApi при закрытом KiCad)" }
} else { Bad "Нет настроек KiCad ($common)" "Запустите KiCad 10 хотя бы один раз, затем включите IPC API" }

# 2б. Своя раскладка панелей: в ней может не быть группы кнопок плагинов
$tb = Join-Path $env:APPDATA "kicad\10.0\toolbars\pcbnew-toolbars.json"
if (Test-Path $tb) {
  $t = Get-Content $tb -Raw -Encoding UTF8 | ConvertFrom-Json
  if ($t.toolbars -and @($t.toolbars).Count -gt 0) {
    Bad "Панели редактора плат настроены вручную ($tb) — группы кнопок плагинов в раскладке может не быть" "Preferences → Preferences… → PCB Editor → Toolbars: вернуть стандартные (или переименовать этот файл — KiCad вернёт стандартные панели)"
  } else { Ok "Панели редактора плат — стандартные" }
}
# 2в. KiCad запущен? Настройки, изменённые снаружи, KiCad перезапишет при выходе
if (Get-Process -Name kicad, pcbnew -ErrorAction SilentlyContinue) { Info "KiCad сейчас запущен: после установки плагина его нужно закрыть полностью и открыть снова" }

# 3. Плагин в папке плагинов KiCad
$plug = Join-Path $Docs "KiCad\10.0\plugins\praktikum"
if (Test-Path (Join-Path $plug "plugin.json")) { Ok "Плагин на месте: $plug" }
else { Bad "Плагина нет в папке плагинов KiCad ($plug). Копирования папки практикума недостаточно" "Запустите install.ps1 на ЭТОМ компьютере: powershell -ExecutionPolicy Bypass -File .\install.ps1" }

# 4. config.json плагина: пути этого компьютера
$cfgPath = Join-Path $plug "config.json"
if (Test-Path $cfgPath) {
  $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
  if (Test-Path (Join-Path $cfg.core "praktikum\__init__.py")) { Ok "Ядро по пути из config.json: $($cfg.core)" }
  else { Bad "config.json указывает на ядро, которого нет: $($cfg.core) (папку перенесли)" "Запустите install.ps1 из новой папки практикума" }
  if (Test-Path $cfg.python) { Ok "Python KiCad из config.json: $($cfg.python)" }
  else { Bad "Python KiCad из config.json не найден: $($cfg.python)" "Запустите install.ps1 заново" }
} elseif (Test-Path $plug) { Bad "Нет config.json плагина" "Запустите install.ps1" }

# 5. Окружение плагина (KiCad создаёт его сам при первом запуске; kicad-python — из папки wheels плагина)
$env1 = Join-Path $env:LOCALAPPDATA "KiCad\10.0\python-environments\ru.praktikum.kicad10"
if (Test-Path $env1) {
  # окружение видит и свои пакеты, и пакеты Python KiCad — проверяем импортом
  $envPy = Join-Path $env1 "Scripts\python.exe"
  & $envPy -c "import kipy" 2>$null
  $kipyOk = ($LASTEXITCODE -eq 0)
  if ($kipyOk) { Ok "Окружение плагина создано, kicad-python доступен" }
  else { Bad "Окружение плагина есть, но kicad-python не установлен (pip не сработал)" "Запустите install.cmd заново, затем KiCad → Preferences → Preferences… → PCB Editor → Plugins → «Recreate Plugin Environment», перезапустить KiCad; текст ошибки — там же, «Show Plugin Errors»" }
} else {
  Bad "Окружение плагина ещё не создано ($env1)" "Откройте в KiCad любую плату и подождите 1–2 минуты. Если не появилось — проверьте пункты выше и Preferences → Preferences… → PCB Editor → Plugins → «Recreate Plugin Environment»"
}

# 6. Интернет до PyPI — нужен, только если kicad-python не поставился из plugin\wheels
if (-not $kipyOk) {
  try {
    $r = Invoke-WebRequest -UseBasicParsing -Uri "https://pypi.org/simple/kicad-python/" -TimeoutSec 10
    if ($r.StatusCode -eq 200) { Ok "Доступ к PyPI есть" }
  } catch { Bad "Нет доступа к pypi.org, а kicad-python в окружении плагина нет" "Проверьте, что в папке плагина есть wheels\, и запустите install.cmd заново" }
} else { Info "Интернет не нужен: kicad-python уже доступен окружению плагина" }

# 7. Самодиагностика ядра
if ($bin) {
  Push-Location $Core
  try {
    $out = (& (Join-Path $bin "python.exe") -m praktikum doctor 2>$null | Select-Object -Last 1)
    $d = $out | ConvertFrom-Json
    foreach ($c in $d.checks) { if ($c.ok) { Ok "ядро: $($c.check)" } else { Bad "ядро: $($c.check) — $($c.detail)" "См. INSTALL.md, «Если не получилось»" } }
  } catch { Bad "Ядро не запустилось из $Core" "Проверьте, что папка скопирована целиком (есть папка praktikum)" }
  finally { Pop-Location }
}

$sum = if ($problems -eq 0) { "Проблем не найдено. Если кнопок всё равно нет — Preferences → Preferences… → PCB Editor → Plugins: установлен ли флажок Show Button у кнопок «Практикум»." } else { "Найдено проблем: $problems. Исправляйте сверху вниз." }
$lines.Add(""); $lines.Add($sum)
Write-Host ""; Write-Host $sum -ForegroundColor Cyan
$rep = Join-Path $Core "diagnose-report.txt"
[IO.File]::WriteAllLines($rep, $lines, (New-Object System.Text.UTF8Encoding $true))
Write-Host "Отчёт: $rep" -ForegroundColor Cyan
if (-not $Quiet) { Start-Process notepad.exe "`"$rep`"" }  # отчёт читается при любом шрифте консоли
