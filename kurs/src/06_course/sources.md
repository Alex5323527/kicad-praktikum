# Источники курса

Курс собран по официальной документации KiCad 10, признанным курсам и книгам,
аппноутам производителей ИС и стандартам. Полная библиография базы знаний —
[../02_sources_and_courses.md](../02_sources_and_courses.md). Проверено 2026-11-24.

## KiCad 10 — официально

| Материал | Ссылка | Для каких уроков |
| :--- | :--- | :--- |
| Getting Started in KiCad 10 (на основе 10.0.8) | https://docs.kicad.org/10.0/en/getting_started_in_kicad/getting_started_in_kicad.html | 1–8 |
| PCB Editor manual 10.0 (Board Setup, net-классы, классы компонентов, трассировщик, профили, зоны, правила) | https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html | 4–8, 13, 15–16 |
| KiCad Library Conventions (KLC) | https://klc.kicad.org | 3 |
| Учебные ресурсы, рекомендованные проектом KiCad | https://kicad.org/help/learning-resources | все |
| Скачать KiCad | https://www.kicad.org/download/ | 1 |

## Что нового в KiCad 10 (обзоры)

- Tech Explorations, «KiCad 10 review: new features, high-speed tuning,
  variants…» (23.03.2026): https://techexplorations.com/kicad/kicad-10-review-new-features-high-speed-tuning-variants-and-more/
- Elektor, «KiCad 10 Release: Dark Mode, Variants, and New DRC Tools»:
  https://www.elektormagazine.com/news/kicad-10-release
- 9to5Linux, «KiCad 10.0 … Released as a Major Update»:
  https://9to5linux.com/kicad-10-0-pcb-design-and-electronics-cad-software-released-as-a-major-update

Главное для учащегося: профили трассировки и выравнивание по времени
задержки; классы компонентов; Design Blocks в редакторе платы; графический
редактор правил; варианты сборки; «мостики» на пересечениях проводов;
3D-модели только STEP; лассо-выделение; тёмная тема Windows.

## Курсы и видео

| Курс | Формат | Замечание |
| :--- | :--- | :--- |
| DigiKey «KiCad 9.0 Getting Started» (7 частей, Shawn Hymel) | Видео, бесплатно | Интерфейс 10 почти тот же: https://www.digikey.com/en/videos/d/digi-key-electronics/kicad-9-0-getting-started-part-1-intro-download-digikey |
| Contextual Electronics, «Getting to Blinky» (Chris Gammell) | Видео, бесплатно | Версия под KiCad 5; логика та же |
| Phil's Lab (Phil Salmony), YouTube | Видео | Смешанные платы, STM32, KiCad |
| Rick Hartley, «How to Achieve Proper Grounding» (AltiumLive) | Лекция | Урок 9 — обязательно |
| Robert Feranec (FEDEVEL), YouTube-интервью с Hartley, Bogatin | Видео | Расстановка, земля, стеки |
| MIT pcb.mit.edu, Lab 01 KiCad | Лаб. работа | https://pcb.mit.edu/archive/IAP2024/labs/lab_01_KiCAD |
| Clemson CVEL, PCB Layout | Университетский курс | ЭМС, земли: https://cecas.clemson.edu/cvel/Courses/PCB_Layout.html |

## Книги

- P. Dalmaris, *KiCad Like a Pro* (3-е изд. рекомендовано проектом KiCad; есть
  4-е издание): https://techexplorations.com/so/kicad-like-a-pro-3e-special-edition/
- H. Ott, *Electromagnetic Compatibility Engineering*.
- E. Bogatin, *Signal and Power Integrity — Simplified*.
- H. Johnson, M. Graham, *High-Speed Digital Design*.
- П. Хоровиц, У. Хилл, *Искусство схемотехники* (на русском).

## Аппноуты (уроки 9–18)

ADI: Mixed-Signal Layout Guidelines, AN-136, RAQ-207, AN-1119, AN-1142,
MT-031, MT-101. TI: SCAA082, SLLA284, SLVAFJ3, SNVA021, SLYP167.
ST: AN5093, AN2867. Ссылки — в [../02_sources_and_courses.md](../02_sources_and_courses.md).

## Стандарты

IPC-2221, IPC-2152, IPC-7351, IPC-A-610, IEC 60664-1, IEC 62368-1,
ГОСТ Р 53429-2009.

## Контрольные списки для самопроверки

UIUC ECE445: https://courses.grainger.illinois.edu/ece445/lab/PCB%20Checklist%20FA25.pdf ·
Purdue ECE477: https://engineering.purdue.edu/ece477/Course/Process/PCBVerificationChecklist.pdf ·
embedded-systems-design: https://embedded-systems-design.github.io/pcb-design-checklist ·
наш: [../05_review/CHECKLIST.md](../05_review/CHECKLIST.md)
