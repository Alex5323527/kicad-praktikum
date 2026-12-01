<#
.SYNOPSIS
  Установка «Практикума KiCad 10» на этот компьютер (Windows).

.DESCRIPTION
  1. Находит KiCad 10 (Python и kicad-cli из его папки bin).
  2. Копирует плагин в папку плагинов KiCad: <Документы>\KiCad\10.0\plugins\praktikum.
  3. Пишет config.json плагина: где лежит ядро (эта папка), Python KiCad, рабочая папка.
  4. По ключу -EnableApi включает IPC API в настройках KiCad (KiCad должен быть закрыт;
     делается резервная копия kicad_common.json).
  5. Запускает самодиагностику (python -m praktikum doctor).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -EnableApi
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -Uninstall
#>
param(
  [string]$Workspace = "",
  [string]$KiCadBin = "",
  [switch]$EnableApi,
  [switch]$Uninstall,
  [switch]$Quiet
)
$ErrorActionPreference = "Stop"
$Core = $PSScriptRoot
. (Join-Path $Core "console.ps1")
$Version = (Get-Content (Join-Path $Core "VERSION") -TotalCount 1)
$Docs = [Environment]::GetFolderPath("MyDocuments")
$PluginDest = Join-Path $Docs "KiCad\10.0\plugins\praktikum"

# Вызов Python без обрыва скрипта: PowerShell 5.1 при $ErrorActionPreference=Stop
# превращает вывод программы в stderr (даже с 2>$null) в исключение NativeCommandError.
function Invoke-Native([scriptblock]$Block) {
  $old = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try { & $Block 2>&1 | Out-Null } catch { }
  $code = $LASTEXITCODE
  $ErrorActionPreference = $old
  return $code
}

$Log = New-Object System.Collections.Generic.List[string]
function Say($t, $c = "Gray") { Write-Host $t -ForegroundColor $c; $script:Log.Add("$t") }
function Finish([bool]$Good) {
  [IO.File]::WriteAllLines((Join-Path $Core "install-log.txt"), $Log, (New-Object System.Text.UTF8Encoding $true))
  if (-not $Quiet) { Show-Result ($Log -join "`n") $Good }
}
Say "PRAKTIKUM $Version  ($Core)" Cyan
trap { Say "Ошибка установки: $_" Red; Finish $false; exit 1 }

if ($Uninstall) {
  if (Test-Path $PluginDest) { Remove-Item -Recurse -Force $PluginDest; Say "Плагин удалён: $PluginDest" Green }
  else { Say "Плагин не найден: $PluginDest" Yellow }
  Say "Рабочая папка с вашими заданиями и прогрессом НЕ удалялась." Yellow
  exit 0
}

# 1. KiCad 10
if (-not $KiCadBin) {
  $cands = @("$env:LOCALAPPDATA\Programs\KiCad\10.0\bin", "$env:ProgramFiles\KiCad\10.0\bin")
  $KiCadBin = $cands | Where-Object { Test-Path (Join-Path $_ "kicad-cli.exe") } | Select-Object -First 1
}
if (-not $KiCadBin -or -not (Test-Path (Join-Path $KiCadBin "kicad-cli.exe"))) {
  Say "Не найден KiCad 10. Установите его (https://www.kicad.org/download/) или укажите -KiCadBin <папка bin>." Red
  Finish $false
  exit 1
}
$Py = Join-Path $KiCadBin "python.exe"
Say "KiCad 10: $KiCadBin" Green

# 2. Плагин
if (-not $Workspace) { $Workspace = Join-Path $Docs "KiCad-Praktikum" }
New-Item -ItemType Directory -Force $PluginDest, $Workspace | Out-Null
Copy-Item -Recurse -Force (Join-Path $Core "plugin\*") $PluginDest
# 3. config.json
$cfg = [ordered]@{ core = $Core; python = $Py; kicad_bin = $KiCadBin; workspace = $Workspace }
$Utf8NoBom = New-Object System.Text.UTF8Encoding $false
[IO.File]::WriteAllText((Join-Path $PluginDest "config.json"), ($cfg | ConvertTo-Json), $Utf8NoBom)
# kicad-python без интернета: из папки wheels плагина.
#  а) в сам Python KiCad (окружение плагина видит его библиотеки);
#  б) requirements.txt плагина указывает на локальную папку — KiCad возьмёт пакеты оттуда.
$Wheels = Join-Path $PluginDest "wheels"
[IO.File]::WriteAllText((Join-Path $PluginDest "requirements.txt"),
  "--find-links `"$Wheels`"`r`n--prefer-binary`r`nkicad-python>=0.4.0`r`n", $Utf8NoBom)
if ((Invoke-Native { & $Py -c "import kipy" }) -ne 0) {
  Invoke-Native { & $Py -m pip install --no-index --find-links $Wheels "kicad-python>=0.4.0" -q } | Out-Null
  if ((Invoke-Native { & $Py -c "import kipy" }) -eq 0) { Say "kicad-python установлен в Python KiCad из локальной папки (интернет не нужен)." Green }
  else { Say "kicad-python не ставится в Python KiCad (KiCad в Program Files — нужны права администратора). Это нормально: KiCad поставит его в окружение плагина из $Wheels без интернета." Yellow }
} else { Say "kicad-python уже есть в Python KiCad." Green }
Say "Плагин установлен: $PluginDest" Green
Say "Рабочая папка (задания, прогресс, отчёты): $Workspace" Green

# 4. IPC API
$common = Join-Path $env:APPDATA "kicad\10.0\kicad_common.json"
if (Test-Path $common) {
  $j = Get-Content $common -Raw | ConvertFrom-Json
  $enabled = $j.api -and $j.api.enable_server
  $ipOk = $j.api -and $j.api.interpreter_path -and (Test-Path $j.api.interpreter_path)
  if ($enabled -and $ipOk) { Say "IPC API включён, Python для плагинов задан." Green }
  elseif ($EnableApi) {
    if (Get-Process -Name kicad, pcbnew, eeschema -ErrorAction SilentlyContinue) {
      Say "Закройте KiCad и запустите установщик снова (KiCad перезапишет настройки при выходе)." Red
      Finish $false
      exit 1
    }
    Copy-Item $common "$common.bak-praktikum" -Force
    if (-not $j.api) { $j | Add-Member -NotePropertyName api -NotePropertyValue ([pscustomobject]@{}) }
    $j.api | Add-Member -NotePropertyName enable_server -NotePropertyValue $true -Force
    $j.api | Add-Member -NotePropertyName interpreter_path -NotePropertyValue (Join-Path $KiCadBin "pythonw.exe") -Force
    [IO.File]::WriteAllText($common, ($j | ConvertTo-Json -Depth 50), $Utf8NoBom)
    Say "IPC API включён, Python для плагинов задан (копия настроек: $common.bak-praktikum)." Green
  }
  else {
    if (-not $enabled) { Say "IPC API выключен." Yellow }
    if (-not $ipOk) { Say "Не задан Python для плагинов: нужен $(Join-Path $KiCadBin 'pythonw.exe')." Yellow }
    Say "Включите: KiCad → Preferences → Preferences… → Plugins → «Enable KiCad API» и «Path to Python interpreter»," Yellow
    Say "или запустите установщик с ключом -EnableApi при закрытом KiCad." Yellow
  }
} else {
  Say "Настройки KiCad ещё не созданы — запустите KiCad один раз, затем включите KiCad API (Preferences → Preferences… → Plugins → Enable KiCad API)." Yellow
}

# 5. Самодиагностика
$env:PRAKTIKUM_WORKSPACE = $Workspace
Push-Location $Core
$ErrorActionPreference = "Continue"
$good = $true
try {
  $d = (& $Py -m praktikum doctor 2>$null | Select-Object -Last 1) | ConvertFrom-Json
  foreach ($c in $d.checks) {
    if ($c.ok) { Say "  ОК        $($c.check)" Green } else { $good = $false; Say "  ПРОБЛЕМА  $($c.check): $($c.detail)" Red }
  }
} catch { $good = $false; Say "  ПРОБЛЕМА  самодиагностика не запустилась: $_" Red } finally { Pop-Location }
Push-Location $Core
try {
  $first = (& $Py -m praktikum next 2>$null | Select-Object -Last 1) | ConvertFrom-Json
  if ($first.path) { Say "Текущее задание: $($first.path)" Green }
} catch { Say "Первое задание создастся кнопкой «Практикум: следующее задание»." Yellow } finally { Pop-Location }
Say ""
Say "Дальше: откройте в KiCad проект текущего задания (путь выше), затем редактор плат." Cyan
Say "Через 1–2 минуты на панели инструментов появятся пять кнопок «Практикум». Подробно — README.md." Cyan
Finish $good
