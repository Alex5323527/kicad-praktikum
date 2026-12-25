# Источники, курсы, примеры

Надёжность: **A** — производитель микросхем, стандарт, рецензируемая книга;
**B** — признанный практик, учебный курс; **C** — блог, рекламный материал разработчика,
препринт (неопубликованная статья) — такие источники нужно перепроверять. Ссылки проверены
23.11.2026, если не указано иное.

## 1. Указания по применению от производителей микросхем (A)

| Документ | Тема | Ссылка |
| :--- | :--- | :--- |
| ADI, *Basic Guidelines for Layout Design of Mixed-Signal PCBs* (Analog Dialogue) | Обратный путь, сплошная земля, разделение на зоны | https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html |
| ADI AN-136 *PCB Layout Considerations for Non-Isolated Switching Power Supplies* | Горячая петля, стеки слоёв, переходные отверстия | https://www.analog.com/en/resources/app-notes/an-136.html |
| ADI RAQ-207 *Minimizing Hot Loop PCB ESR/ESL* | Компоновка петли в числах | https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html |
| ADI AN-1119 | Обратные токи на двухслойной плате, расстановка | https://www.analog.com/en/resources/app-notes/an-1119.html |
| ADI AN-1142 *Techniques for High Speed ADC PCB Layout* | АЦП, развязка, сплошные слои | https://www.analog.com/en/resources/app-notes/an-1142.html |
| ADI MT-031 *Grounding Data Converters* | Земля АЦП и ЦАП | analog.com (поиск MT-031) |
| TI SCAA082 *High-Speed Layout Guidelines* | Сплошные слои, линии передачи, переходные отверстия | https://www.ti.com/lit/SCAA082 |
| TI SLLA284 (раздел о переходах и обратном токе) | Вырезы вокруг переходных отверстий не должны разрывать обратный путь | https://www.ti.com/lit/SLLA284 |
| TI SLVAFJ3 (LM5177 layout) | Горячие петли, аналоговая и силовая земля (AGND, PGND), затворы, тепловые переходные отверстия | https://www.ti.com/lit/SLVAFJ3 |
| TI SNVA021 (AN-1149) *Layout Guidelines for Switching Power Supplies* | Классика по импульсным источникам | https://www.ti.com/lit/SNVA021 |
| TI SLYP167 (семинар по прецизионному аналогу) | Разделение земли как учебный приём | https://www.ti.com/lit/SLYP167 |
| ST AN5093 *Getting started with STM32G4 hardware* | Питание, развязка и кварцевый резонатор микроконтроллеров STM32G4 | st.com |
| ST AN2867 *Oscillator design guide* | Компоновка кварца | st.com |
| Infineon AN57821 (PSoC mixed-signal layout) | Смешанные платы | https://www.infineon.com/AN57821 |
| NXP AN3962 | Приёмы разводки аналоговых плат | https://nxp.com/docs/en/application-note/AN3962.pdf |
| Раздел «Layout» в техническом описании каждой силовой микросхемы (IR2184, TPS54331, INA181 и др.) | Конкретные рекомендации для этой микросхемы | Техническое описание на сайте производителя |

## 2. Стандарты (A)

IPC-2221B/C, IPC-2152, IPC-7351, IPC-A-610, IEC 60664-1, IEC 62368-1,
ГОСТ Р 53429-2009. Обзоры и калькуляторы (B/C): Altium «Using an IPC-2221
calculator for HV design», «Using IPC-2152 calculator», «HV creepage and clearance»
(resources.altium.com); JLCPCB «PCB voltage clearance guide».

## 3. Книги (A)

| Книга | Зачем |
| :--- | :--- |
| H. Ott, *Electromagnetic Compatibility Engineering* (Wiley, 2009) | Главная книга о земле и разводке с точки зрения ЭМС |
| E. Bogatin, *Signal and Power Integrity — Simplified* (2-е и 3-е изд.) | Обратные токи, индуктивность, импеданс |
| H. Johnson, M. Graham, *High-Speed Digital Design: A Handbook of Black Magic* | Классика по быстрым цифровым схемам |
| M. Montrose, *Printed Circuit Board Design Techniques for EMC Compliance* | Практические правила ЭМС |
| T. Hubing, LearnEMC course notes (CH08 Grounding и др.) | Бесплатно: https://learnemc.com |
| П. Хоровиц, У. Хилл, *Искусство схемотехники* (разделы о земле и монтаже) | На русском, для начинающих |

## 4. Курсы и видео (B)

| Курс | Формат | Тема |
| :--- | :--- | :--- |
| Rick Hartley, «How to Achieve Proper Grounding» (лекция AltiumLive, YouTube) | Бесплатно | Самая цитируемая лекция об обратных токах |
| Eric Bogatin, Signal Integrity Academy и вебинары | Платно и бесплатно | Целостность сигналов и питания |
| Robert Feranec, FEDEVEL Academy («Advanced Hardware Design», «KiCad Layout») и интервью на YouTube с Р. Хартли и Э. Богатиным | Платно; видео бесплатно | Практика расстановки и трассировки |
| Phil's Lab (Phil Salmony), YouTube + курс «KiCad PCB Design» | Бесплатно и платно | Смешанные платы, STM32, KiCad — близко к проекту «Олимп» |
| Clemson University, CVEL «PCB Layout» | Университетский курс | ЭМС, распределение питания, земли: https://cecas.clemson.edu/cvel/Courses/PCB_Layout.html |
| MIT 2.679 / pcb.mit.edu (лекции) | Бесплатно | Основы, лекция 8 — ширина дорожек и токи |
| Henry Ott, Thomas Van Doren: краткие курсы о земле и ЭМС | Очно, платно | Классика |
| KiCad Docs (PCB Editor, Custom Rules, Interactive Router) | Бесплатно | https://docs.kicad.org |

Перед тем как ссылаться на лекцию с YouTube, проверяйте её название и автора: каналы иногда
переименовывают видео.

## 5. Расстановка и трассировка с помощью ИИ: исследования (C, препринты)

| Работа | Суть | Ссылка |
| :--- | :--- | :--- |
| *A double-layer placement algorithm for IC-based modules on PCB* (2025) | Общая расстановка с последующим выравниванием, детали с двух сторон платы | https://arxiv.org/abs/2502.14012 |
| *Net Separation-Oriented PCB Placement via Margin Maximization* (2022) | Расстановка с разнесением цепей | https://arxiv.org/pdf/2210.14259 |
| HiePlace (TCAD 2026, CUHK) | Иерархическая расстановка | https://www.cse.cuhk.edu.hk/~byu/papers/J156-TCAD2026-HiePlace.pdf |
| PCBSchemaGen (2602.00510) | Создание схем языковой моделью; упоминается LayoutCopilot (компоновка несколькими ИИ-агентами) | https://arxiv.org/abs/2602.00510v1 |
| pcbGPT (2606.01188) | Создание схем языковой моделью в KiCad | https://arxiv.org/html/2606.01188v1 |

Независимых сравнительных испытаний, в которых ИИ-помощник на основе языковой модели расставлял
бы детали на уровне опытного конструктора, на ноябрь 2026 года **нет**.

## 6. Программы и обзоры (C — рекламные материалы, B — открытые репозитории)

- Freerouting: https://github.com/freerouting/freerouting (B)
- mixelpixx/KiCAD-MCP-Server: https://github.com/mixelpixx/KiCAD-MCP-Server (B)
- glovepost/atoplace: https://github.com/glovepost/atoplace (B, ранняя версия)
- lamaalrajih/kicad-mcp (у автора курса установлен под именем `kicad`): анализ проекта, DRC, перечень элементов (B)
- JLCPCB, «KiCad MCP: How to Design a PCB with Claude Code» (C): https://jlcpcb.com/blog/kicad-mcp-how-to-design-a-pcb-with-claude-code
- pcbeditor.com «KiCad AI» (C, материал разработчика): https://pcbeditor.com/kicad-ai
- Cherry Blossom, «KiCad MCP Servers (2026): 5 compared» (C, материал разработчика): https://www.trycherryblossom.com/blog/kicad-mcp
- DeepPCB vs Quilter (C, материал конкурирующего разработчика): https://deeppcb.ai/deeppcb-vs-quilter-open-source-routing-compared-2026/
- Quilter, «PCB autorouting in 2026» (C, материал разработчика): https://www.quilter.ai/blog/pcb-autorouting-in-2026-a-review-of-traditional-tools-vs-quilters-ai-approach
- DEV Community, «I let AI design a PCB» (C, разовый опыт): https://dev.to/anypcba_official/i-let-ai-design-a-pcb-heres-how-it-went-5e41

## 7. Документы проекта «Олимп», на которых основана методика

Эти документы находятся в закрытом репозитории проекта и в курс не входят. Они перечислены, чтобы
было понятно, откуда взяты примеры:

- ТЗ на разводку силовой платы BRD-DRV: зазоры, зоны, общая точка силовой земли, подключение шунтов
  по схеме Кельвина, петли 60 кГц, цепи затворов, тахогенератор, ширина дорожек, контрольный
  список. **По этому образцу составлены ТЗ остальных плат проекта** и шаблон спецификации из
  материалов курса.
- Описание процесса разводки плат проекта: классы цепей и история автотрассировки.
- Отчёты DRC после автотрассировки программой Freerouting 1.9 (июль 2026 года).
