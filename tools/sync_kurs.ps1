# Обновить курс в папке kurs\ из исходников курса (только у автора курса).
# Курс собирается в репозитории olimp-005c: pcb_rules\06_course (build_html.py -> site\index.html).
# Без исходников (у ученика) скрипт ничего не делает: курс в kurs\ уже готов.
param([string]$Source = "C:\ol005\pcb_rules\06_course\site\index.html")
$Core = Split-Path $PSScriptRoot
$Dest = Join-Path $Core "kurs\Курс KiCad 10.html"
if (-not (Test-Path $Source)) { Write-Host "Исходник курса не найден ($Source) — kurs\ не меняется."; return }
$new = (Get-FileHash $Source).Hash
$old = if (Test-Path $Dest) { (Get-FileHash $Dest).Hash } else { "" }
if ($new -eq $old) { Write-Host "Курс в kurs\ уже свежий."; return }
Copy-Item $Source $Dest -Force
Write-Host "Курс обновлён: $Dest — закоммитьте его (git add kurs)."
