# Скопировать курс (исходники уроков и снимки) в скилл Claude Code pcb-autolayout, чтобы ИИ-помощник
# объяснял по той же редакции курса, что и страница. Источник: kurs\src\06_course этого проекта.
# Назначение по умолчанию: %USERPROFILE%\.claude\skills\pcb-autolayout\references\06_course.
# Папка назначения очищается от старых файлов курса (*.md, img\), остальное не трогается.
param([string]$Skill = (Join-Path $env:USERPROFILE ".claude\skills\pcb-autolayout"))
$Core = Split-Path $PSScriptRoot
$Src = Join-Path $Core "kurs\src\06_course"
$Dst = Join-Path $Skill "references\06_course"
if (-not (Test-Path (Join-Path $Skill "SKILL.md"))) { throw "Скилл не найден: $Skill (укажите путь параметром -Skill)" }
New-Item -ItemType Directory -Force $Dst | Out-Null
Get-ChildItem $Dst -Filter *.md -File | Remove-Item -Force
foreach ($old in @("img", "site")) { $p = Join-Path $Dst $old; if (Test-Path $p) { Remove-Item $p -Recurse -Force } }
Copy-Item (Join-Path $Src "*.md") $Dst
Copy-Item (Join-Path $Src "img") (Join-Path $Dst "img") -Recurse
$n = (Get-ChildItem $Dst -Filter *.md -File).Count
"Курс скопирован в скилл: $Dst ($n файлов .md и папка img)"
