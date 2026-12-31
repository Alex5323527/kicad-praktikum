# Архив «всё в одном» (курс + практикум) для передачи ученику или на другой компьютер.
# Номер версии и в имени архива, и в имени папки — копии не перепутать. VERSION поднимать при каждой выдаче.
$Core = Split-Path $PSScriptRoot
& (Join-Path $PSScriptRoot "build_kurs.ps1")   # курс из исходников kurs\src
$dirty = git -C $Core status --porcelain -- kurs
if ($dirty) { Write-Warning "Курс в kurs\ изменён и не закоммичен — в архив попадёт новая версия, в GitHub — старая." }
$checked = Join-Path $Core ".last-check"
$head = git -C $Core rev-parse HEAD
if (-not (Test-Path $checked) -or (Get-Content $checked -TotalCount 1) -ne $head) {
  Write-Warning "Полная проверка не запускалась на этом коммите: сначала  tools\check_all.ps1  (около получаса)."
}
if (-not (Test-Path (Join-Path $Core "kurs\Курс KiCad 10.html"))) { throw "Нет kurs\Курс KiCad 10.html — архив без курса не собираю." }
$Name = "kicad10-kurs-praktikum-" + (Get-Content (Join-Path $Core "VERSION") -TotalCount 1)
$Tmp = Join-Path $env:TEMP ("pack-" + [guid]::NewGuid()); $Dir = Join-Path $Tmp $Name
New-Item -ItemType Directory $Dir | Out-Null
# info\ — книги и исходные снимки экрана автора: только для работы, в архив для раздачи не входят
Get-ChildItem $Core -Force | Where-Object { $_.Name -notin '.git', '.gitignore', '.github', '.last-check', 'diagnose-report.txt', 'install-log.txt', 'info' } | Copy-Item -Destination $Dir -Recurse -Force
Get-ChildItem $Dir -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
foreach ($f in 'plugin\config.json', 'plugin\plugin-error.log') { $p = Join-Path $Dir $f; if (Test-Path $p) { Remove-Item $p -Force } }
$Zip = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "$Name.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
# Не Compress-Archive: в PowerShell 5.1 он пишет пути с «\», и 7-Zip/Linux распаковывают их криво.
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$za = [System.IO.Compression.ZipFile]::Open($Zip, 'Create')
try {
  Get-ChildItem $Dir -Recurse -File | ForEach-Object {
    $rel = $Name + '/' + $_.FullName.Substring($Dir.Length + 1).Replace([char]92, [char]47)
    [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($za, $_.FullName, $rel, 'Optimal')
  }
} finally { $za.Dispose() }
Remove-Item -Recurse -Force $Tmp
$Zip
