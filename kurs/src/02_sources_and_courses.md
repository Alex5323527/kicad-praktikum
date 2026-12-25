# Источники, курсы, примеры

Надёжность: **A** — производитель ИС / стандарт / рецензируемая книга;
**B** — признанный практик, курс; **C** — блог, маркетинг вендора, препринт
(проверять). Ссылки проверены 2026-11-23, если не указано иное.

## 1. Аппноуты производителей (A)

| Документ | Тема | Ссылка |
| :--- | :--- | :--- |
| ADI, *Basic Guidelines for Layout Design of Mixed-Signal PCBs* (Analog Dialogue) | Обратный путь, сплошная земля, зонирование | https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html |
| ADI AN-136 *PCB Layout Considerations for Non-Isolated Switching Power Supplies* | Горячая петля, стеки слоёв, переходы | https://www.analog.com/en/resources/app-notes/an-136.html |
| ADI RAQ-207 *Minimizing Hot Loop PCB ESR/ESL* | Количественно: компоновка петли | https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html |
| ADI AN-1119 | Возвратные токи на 2-слойной плате, размещение | https://www.analog.com/en/resources/app-notes/an-1119.html |
| ADI AN-1142 *Techniques for High Speed ADC PCB Layout* | АЦП, развязка, плоскости | https://www.analog.com/en/resources/app-notes/an-1142.html |
| ADI MT-031 *Grounding Data Converters* | Земли АЦП/ЦАП | analog.com (поиск MT-031) |
| TI SCAA082 *High-Speed Layout Guidelines* | Плоскости, тракты, переходы | https://www.ti.com/lit/SCAA082 |
| TI SLLA284 (раздел о переходах и обратном токе) | Антипады не режут обратный путь | https://www.ti.com/lit/SLLA284 |
| TI SLVAFJ3 (LM5177 layout) | Горячие петли, AGND/PGND, затворы, тепловые переходы | https://www.ti.com/lit/SLVAFJ3 |
| TI SNVA021 (AN-1149) *Layout Guidelines for Switching Power Supplies* | Классика по импульсным источникам | https://www.ti.com/lit/SNVA021 |
| TI SLYP167 (семинар по прецизионному аналогу) | Разделение земли как учебный приём | https://www.ti.com/lit/SLYP167 |
| ST AN5093 *Getting started with STM32G4 hardware* | Питание, развязка, кварц нашего МК | st.com |
| ST AN2867 *Oscillator design guide* | Компоновка кварца | st.com |
| Infineon AN57821 (PSoC mixed-signal layout) | Смешанные платы | https://www.infineon.com/AN57821 |
| NXP AN3962 | Аналоговые ПП-практики | https://nxp.com/docs/en/application-note/AN3962.pdf |
| Вывод «Layout» в техническом описании каждой силовой ИС (IR2184, TPS54331, INA181…) | Конкретные рекомендации | технические описания в `hardware/datasheets/` |

## 2. Стандарты (A)

IPC-2221B/C, IPC-2152, IPC-7351, IPC-A-610, IEC 60664-1, IEC 62368-1,
ГОСТ Р 53429-2009. Обзоры и калькуляторы (B/C): Altium «Using an IPC-2221
calculator for HV design», «Using IPC-2152 calculator», «HV creepage and clearance»
(resources.altium.com); JLCPCB «PCB voltage clearance guide».

## 3. Книги (A)

| Книга | Зачем |
| :--- | :--- |
| H. Ott, *Electromagnetic Compatibility Engineering* (Wiley, 2009) | Главная книга про земли и разводку для ЭМС |
| E. Bogatin, *Signal and Power Integrity — Simplified* (3-е изд.) | Обратные токи, индуктивность, импеданс |
| H. Johnson, M. Graham, *High-Speed Digital Design: A Handbook of Black Magic* | Классика быстрой цифры |
| M. Montrose, *Printed Circuit Board Design Techniques for EMC Compliance* | Практические правила ЭМС |
| T. Hubing, LearnEMC course notes (CH08 Grounding и др.) | Бесплатно: https://learnemc.com |
| П. Хоровиц, У. Хилл, *Искусство схемотехники* (разделы о земле и монтаже) | На русском, для начинающих |

## 4. Курсы и видео (B)

| Курс | Формат | Тема |
| :--- | :--- | :--- |
| Rick Hartley, «How to Achieve Proper Grounding» (лекция AltiumLive, YouTube) | Бесплатно | Самая цитируемая лекция об обратных токах |
| Eric Bogatin, Signal Integrity Academy / вебинары | Платно/бесплатно | SI/PI |
| Robert Feranec, FEDEVEL Academy («Advanced Hardware Design», «KiCad Layout») + YouTube-интервью с Hartley, Bogatin | Платно + YouTube | Практика расстановки и трассировки |
| Phil's Lab (Phil Salmony), YouTube + курс «KiCad PCB Design» | Бесплатно/платно | Смешанные платы, STM32, KiCad — близко к нашему проекту |
| Clemson University, CVEL «PCB Layout» | Университетский курс | ЭМС, распределение питания, земли: https://cecas.clemson.edu/cvel/Courses/PCB_Layout.html |
| MIT 2.679 / pcb.mit.edu (лекции) | Бесплатно | Основы, лекция 8 — ширины/токи |
| Henry Ott / Thomas Van Doren, short courses по земле и ЭМС | Очно/платно | Классика |
| KiCad Docs (PCB Editor, Custom Rules, Interactive Router) | Бесплатно | https://docs.kicad.org |

Лекции на YouTube перед ссылкой в документацию для монтажников проверять по
названию и автору: каналы иногда переименовывают видео.

## 5. ИИ-расстановка и трассировка: исследования (C, препринты)

| Работа | Суть | Ссылка |
| :--- | :--- | :--- |
| *A double-layer placement algorithm for IC-based modules on PCB* (2025) | Глобальная расстановка + легализация, двусторонняя | https://arxiv.org/abs/2502.14012 |
| *Net Separation-Oriented PCB Placement via Margin Maximization* (2022) | Расстановка с разнесением цепей | https://arxiv.org/pdf/2210.14259 |
| HiePlace (TCAD 2026, CUHK) | Иерархическая расстановка | https://www.cse.cuhk.edu.hk/~byu/papers/J156-TCAD2026-HiePlace.pdf |
| PCBSchemaGen (2602.00510) | LLM-генерация схем; упоминает LayoutCopilot (мульти-агентная компоновка) | https://arxiv.org/abs/2602.00510v1 |
| pcbGPT (2606.01188) | LLM-синтез схем в среде KiCad | https://arxiv.org/html/2606.01188v1 |

Независимых бенчмарков, где LLM-агент расставляет детали на уровне опытного
конструктора, на ноябрь 2026 года **нет**.

## 6. Инструменты и обзоры (C — маркетинг, B — репозитории)

- Freerouting: https://github.com/freerouting/freerouting (B)
- mixelpixx/KiCAD-MCP-Server: https://github.com/mixelpixx/KiCAD-MCP-Server (B)
- glovepost/atoplace: https://github.com/glovepost/atoplace (B, alpha)
- lamaalrajih/kicad-mcp (установлен у нас как `kicad`): анализ, DRC, BOM (B)
- JLCPCB, «KiCad MCP: How to Design a PCB with Claude Code» (C): https://jlcpcb.com/blog/kicad-mcp-how-to-design-a-pcb-with-claude-code
- pcbeditor.com «KiCad AI» (C, вендор): https://pcbeditor.com/kicad-ai
- Cherry Blossom, «KiCad MCP Servers (2026): 5 compared» (C, вендор): https://www.trycherryblossom.com/blog/kicad-mcp
- DeepPCB vs Quilter (C, вендор-конкурент): https://deeppcb.ai/deeppcb-vs-quilter-open-source-routing-compared-2026/
- Quilter, «PCB autorouting in 2026» (C, вендор): https://www.quilter.ai/blog/pcb-autorouting-in-2026-a-review-of-traditional-tools-vs-quilters-ai-approach
- DEV Community, «I let AI design a PCB» (C, разовый опыт): https://dev.to/anypcba_official/i-let-ai-design-a-pcb-heres-how-it-went-5e41

## 7. Примеры внутри проекта

- `hardware/BRD-DRV_LAYOUT.md` — полноценное ТЗ на разводку силовой платы
  (зазоры, зоны, звезда PGND, Кельвин, петли 60 кГц, затворы, тахо, ширины,
  контрольный список). **Шаблон для остальных плат.**
- `hardware/pcb/README.md` — процесс, net-классы, история автотрассировки.
- `hardware/pcb/drc/*.rpt` — DRC после автотрассировки Freerouting 1.9 (июль 2026).
