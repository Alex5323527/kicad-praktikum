# Установка «Практикума KiCad 10» на компьютер

> Время: 10–15 минут. Интернет **не нужен**: библиотека `kicad-python` для
> плагина лежит в `plugin/wheels`. Инструкция для Windows; для Linux и macOS —
> раздел в конце.

## Что понадобится

| Что | Зачем | Где взять |
| :--- | :--- | :--- |
| KiCad **10.0.x** (с демо-проектами — они ставятся по умолчанию) | Сам редактор, его Python и kicad-cli | https://www.kicad.org/download/ |
| Папка практикума `kicad-praktikum` | Ядро и плагин | Флешка/архив или приватный репозиторий (ниже) |
| PowerShell (есть в Windows) | Запуск установщика | — |

Отдельно ставить Python **не нужно**: ядро работает в Python, встроенном в KiCad.

## Шаг 1. Скопировать папку практикума

Положите папку `kicad-praktikum` в **постоянное** место без пробелов в пути,
например `C:\Users\<вы>\.pcb-autolayout\kicad-praktikum` или `D:\tools\kicad-praktikum`.
Плагин будет обращаться к ядру по этому пути, поэтому после установки папку
не переносите. Если перенесли — запустите установщик снова.

Варианты получения:
- **Архив/флешка**: распаковать или скопировать папку целиком.
- **Git** (если есть доступ к приватному репозиторию):
  `git clone https://github.com/Alex5323527/kicad-praktikum.git`

## Шаг 2. Включить IPC API в KiCad

1. Запустите KiCad 10 хотя бы один раз (он создаст свои настройки).
2. **Preferences → Preferences → Plugins** → галочка **Enable IPC API Server** → OK.
3. Закройте KiCad: настройки записываются на диск при выходе.

Можно сделать это и установщиком: ключ `-EnableApi`. KiCad при этом должен быть
закрыт; установщик сохранит резервную копию настроек.

## Шаг 3. Запустить установщик

**Проще всего: закройте KiCad и дважды щёлкните `install.cmd`** в папке практикума.
Он сам запустит установщик с нужными ключами из правильной папки. Диагностика —
двойной щелчок по `diagnose.cmd`.

Если запускаете из PowerShell вручную, сначала **перейдите в папку практикума**
(`cd "путь\к\kicad-praktikum"`). Иначе будет ошибка «Аргумент .\install.ps1 … не существует».


В папке `kicad-praktikum`: правый клик → «Открыть в терминале», затем:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

(или с `-EnableApi` при **закрытом** KiCad — тогда установщик сам включит IPC API и пропишет Python для плагинов). Установщик:
1. найдёт KiCad 10;
2. скопирует плагин в `<Документы>\KiCad\10.0\plugins\praktikum`;
3. запишет `config.json`: путь к ядру, Python KiCad, рабочую папку `<Документы>\KiCad-Praktikum`;
4. запустит самодиагностику — все пункты должны быть `"ok": true`;
5. создаст первое задание и покажет путь к нему.

## Шаг 4. Первый запуск в KiCad

1. Откройте плату первого задания (путь показал установщик; файлы лежат в
   `<Документы>\KiCad-Praktikum\exercises\001-…`). Удобно сделать так:
   KiCad → File → Open Project → `.kicad_pro` из папки задания.
2. Откройте редактор плат. Подождите 1–2 минуты: при первом запуске KiCad создаёт
   окружение плагина и скачивает `kicad-python`. Затем на панели инструментов
   появятся четыре кнопки: задание (лист), проверить (✓), подсказка (лампочка), следующее задание (→).
3. Прочитайте `ЗАДАНИЕ.txt` в папке задания, исправьте ошибку и нажмите **✓**.

## Проверка, что всё работает (норма)

| Действие | Что должно получиться |
| :--- | :--- |
| `install.ps1` | Внизу JSON самодиагностики, все `"ok": true`; строка «Первое задание готово: …» |
| Открыли плату задания в KiCad | Через 1–2 мин четыре кнопки «Практикум» на панели |
| Нажали ✓, ничего не исправив | Открылся отчёт в браузере: «Исправлено 0 из 1» |
| Исправили и нажали ✓ | «Задание выполнено ✓» |

## Если не получилось

| Признак | Причина | Что делать |
| :--- | :--- | :--- |
| Кнопок нет на панели | Выключен IPC API | Preferences → Plugins → Enable IPC API Server, перезапустить KiCad |
| Кнопок нет, API включён | Окружение плагина не создалось (нет интернета или ошибка pip) | Preferences → Plugins → «Recreate Plugin Environment»; проверить интернет; посмотреть журнал KiCad |
| Кнопок нет, всё выше в порядке | Кнопки скрыты настройками панели | Preferences → Toolbars (или Plugins) → включить кнопки «Практикум»; известная проблема KiCad 10 — kicad-python issue #99 |
| Нажатие ничего не делает | Ядро не найдено (папку перенесли) | Запустить `install.ps1` снова |
| В сообщениях «Это не задание практикума» | Открыта обычная плата, а не задание | Открыть плату из `<Документы>\KiCad-Praktikum\exercises\…` или нажать ► |
| Самодиагностика: «демо-платы KiCad … нет» | KiCad установлен без демо-проектов | Переустановить KiCad с компонентом Demos |
| Отчёт не открывается | Не задан браузер по умолчанию | Открыть вручную `<Документы>\KiCad-Praktikum\reports\<номер>.html` |

## Перенос на другой компьютер

**Скопировать папку мало.** KiCad ищет плагины не в папке практикума, а в своей:
`<Документы>\KiCad\10.0\plugins`. Туда плагин кладёт `install.ps1`, и он же пишет
пути *этого* компьютера в `config.json`. Поэтому на новом компьютере:

1. Скопируйте папку `kicad-praktikum` (в постоянное место).
2. Шаг 2: включите IPC API в KiCad (настройки у каждого компьютера свои).
3. Шаг 3: запустите `install.ps1` **на новом компьютере**.
4. Кнопок нет — запустите диагностику (ниже) и пройдите её пункты сверху вниз. Чтобы сохранить свой
прогресс, скопируйте и папку `<Документы>\KiCad-Praktikum`: в `progress.json`
отмечены пройденные задания, а в `exercises` лежат ваши платы.

## Что где лежит (карта для сверки)

Если кнопок нет, сверьте пункты по порядку: KiCad показывает кнопки, только когда
выполнены **все**. Всё это проверяет и `diagnose.ps1`.

| № | Что | Где (Windows) | Как должно быть | Кто создаёт |
| :--- | :--- | :--- | :--- | :--- |
| 1 | KiCad 10 | `%LOCALAPPDATA%\Programs\KiCad\10.0\bin` или `C:\Program Files\KiCad\10.0\bin` | есть `kicad-cli.exe`, `python.exe`, `pythonw.exe`; лучше версия ≥ 10.0.1 | установщик KiCad |
| 2 | IPC API | `%APPDATA%\kicad\10.0\kicad_common.json`, раздел `"api"` | `"enable_server": true` | вы (Preferences → Plugins) или `install.ps1 -EnableApi` |
| 3 | Python для плагинов | там же: `"api"` → `"interpreter_path"` | путь к `<KiCad>\bin\pythonw.exe`, файл существует | вы (Preferences → Plugins → Python interpreter) или `install.ps1 -EnableApi` |
| 4 | Панели редактора плат | `%APPDATA%\kicad\10.0\toolbars\pcbnew-toolbars.json` | `"toolbars": []` (стандартные). Если панели настраивали вручную, в раскладке может не быть группы плагинов | KiCad |
| 5 | Плагин | `<Документы>\KiCad\10.0\plugins\praktikum\` | `plugin.json`, `praktikum_*.py`, `icons\`, `wheels\`, `requirements.txt`, `config.json` | `install.ps1` |
| 6 | Пути этого компьютера | `…\plugins\praktikum\config.json` | `core` → папка практикума (в ней `praktikum\__init__.py`); `python` → `<KiCad>\bin\python.exe` | `install.ps1` |
| 7 | Окружение плагина | `%LOCALAPPDATA%\KiCad\10.0\python-environments\ru.praktikum.kicad10\` | есть `Scripts\python.exe`; в нём работает `import kipy` | KiCad сам, при первом открытии редактора плат после запуска |
| 8 | kicad-python | в Python KiCad (`<KiCad>\bin\Lib\site-packages\kipy`) или в окружении п. 7 | ставится из `plugin\wheels`, интернет не нужен | `install.ps1` (или KiCad по `requirements.txt`) |
| 9 | Ядро практикума | папка `kicad-praktikum` (постоянное место) | папки `praktikum\`, `plugin\` | вы (копирование) |
| 10 | Задания и прогресс | `<Документы>\KiCad-Praktikum\` | `exercises\`, `reports\`, `progress.json` | ядро |

**Порядок на новом компьютере:**
1. Установить KiCad 10, запустить его один раз и закрыть.
2. Скопировать `kicad-praktikum`.
3. При **закрытом** KiCad выполнить `install.ps1 -EnableApi`. Этот шаг закрывает пункты 2, 3, 5, 6, 8.
4. Открыть KiCad → плату → подождать 1–2 минуты: KiCad создаст окружение (п. 7).
5. Кнопок нет → `diagnose.ps1`.

**Важно:** KiCad перезаписывает свои настройки при выходе. Если править
`kicad_common.json` или запускать `install.ps1 -EnableApi` при открытом KiCad,
изменения пропадут. Поэтому KiCad надо закрыть полностью, включая окно проекта.

## Диагностика: «кнопок нет» или «кнопки не работают»

```powershell
powershell -ExecutionPolicy Bypass -File .\diagnose.ps1
```

Скрипт ничего не меняет. Он проверяет по порядку: KiCad 10 → IPC API → плагин в
папке плагинов KiCad → пути в `config.json` → окружение плагина и `kicad-python` →
доступ к PyPI → самодиагностику ядра. На каждый пункт выводится «ОК» или
«ПРОБЛЕМА → что делать». Отчёт сохраняется в `diagnose-report.txt` — его можно прислать.

## Удаление

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Uninstall
```

Плагин удаляется, а рабочая папка с вашими заданиями и прогрессом остаётся.

## Linux и macOS (вручную)

1. Включите IPC API (шаг 2).
2. Скопируйте `plugin/` в папку плагинов KiCad 10
   (`~/Documents/KiCad/10.0/plugins/praktikum` или `~/.local/share/kicad/10.0/plugins/praktikum`;
   точное место — в KiCad: Preferences → Plugins).
3. Создайте `config.json` рядом с `plugin.json`:
   ```json
   {"core": "/путь/к/kicad-praktikum", "python": "/usr/bin/python3",
    "kicad_bin": "/usr/bin", "workspace": "/home/вы/Documents/KiCad-Praktikum"}
   ```
   `python` — интерпретатор, в котором работает `import pcbnew` (на Linux
   обычно системный `python3`; на macOS —
   `/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3`).
4. Проверка: `cd kicad-praktikum && python3 -m praktikum doctor`.
