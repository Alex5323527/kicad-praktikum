# Архив для переноса: номер версии и в имени архива, и в имени папки — копии не перепутать.
$Core = Split-Path $PSScriptRoot
$Name = "kicad-praktikum-" + (Get-Content (Join-Path $Core "VERSION") -TotalCount 1)
$Tmp = Join-Path $env:TEMP ("pack-" + [guid]::NewGuid()); $Dir = Join-Path $Tmp $Name
New-Item -ItemType Directory $Dir | Out-Null
Get-ChildItem $Core -Force | Where-Object { $_.Name -notin '.git', '.gitignore', 'diagnose-report.txt', 'install-log.txt' } | Copy-Item -Destination $Dir -Recurse -Force
Get-ChildItem $Dir -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
$Zip = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "$Name.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
Compress-Archive -Path $Dir -DestinationPath $Zip
Remove-Item -Recurse -Force $Tmp
$Zip
