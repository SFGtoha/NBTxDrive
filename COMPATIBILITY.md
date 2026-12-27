# NBTxDrive · Compatibility / Совместимость

[English guide](README.md) · [Инструкция на русском](README.ru.md) · [Report / Отправить отчёт](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml)

**Только BMW NBT / Original BMW NBT only**

В тестовой версии нажмите **Подключиться**, совместимость проверится автоматически (в v0.2.3 — **Проверить совместимость**). Кузов и год помогут найти отзывы. Статус **Verified** определяется по [комбинации ID блоков](#profiles).

In the test installer use **Connect** for automatic identification (v0.2.3: **Check compatibility**). Use the chassis to find owner reports. **Verified** requires a matching [set of ECU IDs](#profiles).

<!-- vehicles:start -->

**Отзывы владельцев / Owner reports · 15**

| BMW | Всего / Total | С логом / Logged | OFF + ON¹ | Без лога / Owner only | Ждём данные / Pending |
| --- | ---: | ---: | ---: | ---: | ---: |
| F10 (3) / F11 (3) | 6 | 3 | 1 | 3 | 0 |
| X5 F15 | 3 | 2 | 0 | 1 | 0 |
| X3 F25 | 1 | 1 | 1 | 0 | 0 |
| F30 | 1 | 1 | 1 | 0 | 0 |
| F32 | 2 | 2 | 2 | 0 | 0 |
| 3 GT F34 | 1 | 1 | 1 | 0 | 0 |
| Кузов уточняется / Unknown | 1 | 1 | 0 | 0 | 0 |
| **Итого / Total** | **15** | **11** | **6** | **4** | **0** |

¹ Обе команды есть в логе. Этот столбец входит в «С логом». Ответы блоков сами по себе не подтверждают отключение передней оси.

¹ Both commands appear in the log. This is a subset of Logged. ECU responses alone cannot confirm front axle disengagement.

<a id="profiles"></a>

## Verified · Комбинации ПО / Software profiles

Сверьте все ID в одной строке. Для 40e обязателен EME. Прочерк означает обычную конфигурацию без EME.

Match all IDs in one row. The 40e requires EME. A dash denotes a conventional drivetrain without EME.

| DSC | LMV | EGS | EME |
| --- | --- | --- | --- |
| `0F1BD0` | `0F1480` | `0F14B0` | — |
| `0F1BD0` | `0F1480` | `0F14B8` | — |
| `0F1BD0` | `0F1480` | `0F1F20` | `0F1DE0` |
| `0F1860` | `0F1480` | `0F14B0` | — |
| `0F1620` | `0F1480` | `0F14B0` | — |

<!-- vehicles:end -->

**Manual candidate / Manual** · Documented manual gearbox path, distinct from Verified. The candidate requires known conventional DSC/LMV and documented DDE neutral data; in-car CDS and fresh neutral conditions are mandatory before switching. No confirmed manual-car hardware result yet. / Реализация МКПП по документации, не аппаратно подтверждённый профиль.

**Diagnostic only** · ID прочитаны, но комбинации нет в списке. Доступна только диагностика. / The IDs were read but the combination is unlisted. Only diagnostics are available.

**Identification failed** · Не удалось прочитать обязательный ID. Установка и переключение заблокированы. / A required ID is missing. Installation and switching are blocked.

## Что проверили / Test results

- **F10 / F11** · На F11 530d 2015 записаны два цикла на месте без ходового теста. На F11 530d 2016 (`NBT_016255A`) парные снимки при работающем двигателе в P и принятие OFF подтверждают 01/20 → 00/E8; из всех DTC только статус DSC 480684 изменился (6C → 2F). Обратная команда ON и физический результат не записаны. На F10 535i 2013 (`NBT_B13185A`, `0F1BD0 / 0F1480 / 0F14B0`) в v0.2.1 и v0.2.3 записано принятие OFF на месте в P с обратным чтением 00/E8. Оба снимка получены в OFF. Позже владелец сообщил о фактическом эффекте OFF; обратный ON и условия испытания отдельно не задокументированы. / A 2015 F11 530d logged two stationary cycles without a driving test. On a 2016 F11 530d (`NBT_016255A`), paired engine-running Park snapshots and an accepted OFF command confirm 01/20 → 00/E8; only DSC DTC 480684 changed status (6C → 2F). The return-to-ON command and physical result were not logged. On a 2013 F10 535i, v0.2.1 and v0.2.3 logs show accepted OFF commands at rest in Park and matching 00/E8 readback. Both snapshots are from OFF. The owner later reported actual OFF behavior; the return to ON and test conditions were not separately documented. [#11](https://github.com/SFGtoha/NBTxDrive/issues/11#issuecomment-7917431438) · [#12: v0.2.1](https://github.com/SFGtoha/NBTxDrive/issues/12#issuecomment-7935916746) · [#12: v0.2.3](https://github.com/SFGtoha/NBTxDrive/issues/12#issuecomment-7935922105) · [#12: owner follow-up](https://github.com/SFGtoha/NBTxDrive/issues/12#issuecomment-8094320916) · [#10: ON/OFF](https://github.com/SFGtoha/NBTxDrive/issues/10#issuecomment-8005518258)
- **X5 F15** · Владелец 30d подтвердил работу после проверки P. На 40e владелец подтвердил оба режима. Для 40e обязательны READY, 0 км/ч и P, бензиновый двигатель может быть выключен. / The 30d owner confirmed operation after the Park check. The 40e owner confirmed both modes. The 40e requires READY, zero speed and Park even with the petrol engine off. [#5](https://github.com/SFGtoha/NBTxDrive/issues/5#issuecomment-7871133754) · [#8](https://github.com/SFGtoha/NBTxDrive/issues/8#issuecomment-7881520635)
- **X3 F25** · Владелец подтвердил оба режима на месте и на площадке. / Owner confirmed both modes at rest and on a test lot. [#4](https://github.com/SFGtoha/NBTxDrive/issues/4)
- **F32** · На одной машине отмечены задержки. На 428i 2014 года обе команды занимали около секунды. / One owner reported delays. On the 2014 428i, each command took about a second. [#13](https://github.com/SFGtoha/NBTxDrive/issues/13)
- **F34** · Блоки приняли обе команды, но владелец не подтвердил отключение передней оси. / Both commands were accepted, but the owner could not confirm front axle disengagement. [#3](https://github.com/SFGtoha/NBTxDrive/issues/3#issuecomment-7873303528)
- **428i 2014** · Кузов уточняется. Проверено чтение в P. / Chassis pending. Readout confirmed in Park. [#2](https://github.com/SFGtoha/NBTxDrive/issues/2#issuecomment-7870645609)

**Автомобиль разработчика / Developer car** · X5 F15 2014, `NBT_M15392A`. Оба режима проверены на месте и на закрытой площадке. В OFF машина вела себя как заднеприводная. / Both modes tested at rest and on a closed course. The car showed rear-drive behavior in OFF.

## Как учитываем отзывы / How we count

Одна машина даёт один отчёт, включая личные отзывы без логов. Повторные замеры уточняют результат. Автомобиль разработчика в итог не входит. В графе «Ждём данные» пока нет результата по работе привода. [Реестр по автомобилям](VEHICLES.csv) содержит версии NBT, ID и источники. ID со слов владельца могут требовать уточнения.

We count each owner vehicle once, including private reports without logs. Follow-ups update the same record. The developer car is excluded. Pending means no operating result yet. The [vehicle register](VEHICLES.csv) lists NBT versions, IDs and sources. Owner-supplied IDs may need confirmation.

**Новый отчёт** · На стоянке в P нажмите **Сохранить логи** и приложите файл `.log` к [отчёту](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml). Уберите VIN, серийные номера и личные данные. Переключать привод для отчёта не требуется.

**New report** · While stationary in Park, use **Save logs** and attach the `.log` to your [report](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml). Remove VIN, serial numbers and personal details. No switching required.

<details>
<summary>Справочник EDIABAS / EDIABAS reference</summary>

[DSC](#dsc) · [LMV](#lmv) · [EGS](#egs) · [Park](#gsb231)

Справочник описывает отдельные блоки. Совпадение отдельного ID не подтверждает совместимость или доступ через MOST.

This reference describes individual ECUs. A single ID cannot establish compatibility or MOST access.

| Знак / Key | Проверка по файлам | Offline evidence |
| --- | --- | --- |
| ✓ | Найдено описание параметра | Parameter signature found |
| — | Такой записи не найдено, возможен другой формат | No matching signature, format may differ |
| ? | Нет соответствующего PRG | Matching PRG unavailable |

В справочнике 39 ID, для 32 доступны файлы PRG. Варианты из других поколений приведены для распознавания блоков. Досылать файлы для более новых платформ сейчас не нужно.

The reference includes IDs from other generations for identification only. No additional files for newer platforms are needed at this time.

Источник / Source — local EDIABAS `T_GRTB.PRG` (39 IDs, 32 with matching PRG files). DSC and EGS use name + DID pairs. LMV entries use job-specific read requests or DID result tables.

- **DSC** · `DBE1` — функция LMV / LMV function.
- **LMV_01** · `4002` — заданный момент / requested torque. Не измеряет момент на колёсах / does not measure wheel torque.
- **EGS** · `DA2E` — текущая передача / current gear. `DA27` — индикация и положение селектора / selector display and position. `4001` — положение селектора / selector position.

### GKEB23TU

На X5 F15 2016 года с EGS `0F14B8` при 708,5 об/мин и 0 км/ч ответ в P совпал с ответом GSB231 на X5 F15 2014 года — `62 DA 27 00 01 00 00 00 00`. Для проверки P требуется полное совпадение. Данные для R, N и D на этой машине пока не получены. Статус **Verified** разрешает переключение для указанной комбинации ПО при выполнении условий плагина. Владелец подтвердил работу, лога переключений нет.

On the 2016 X5 F15 with EGS `0F14B8`, the P reading at 708.5 rpm and 0 km/h matched the 2014 GSB231 response exactly. The Park check requires the full frame shown above. No R, N or D samples are available for this car. **Verified** allows this software combination to switch modes when the plugin conditions are met. The owner confirmed operation without a switching log.

### GSB231

`DA2E` возвращал `00 01` в P, N и D. На F15 с EGS `0F14B0` проверка по `DA27` подтверждала P и блокировала R, N и D. Она включена по умолчанию и отключается в настройках. `DA27` показывает индикацию селектора. Механическое зацепление блокировки отдельно не проверялось.

On the F15, `DA2E` returned `00 01` in P, N and D. With the new check enabled, `DA27` admitted P and blocked R, N and D during validation on EGS `0F14B0`. The Park check is enabled by default and configurable in Settings. `DA27` reports the selector display. Mechanical lock engagement was not verified separately.

### DSC

| ID | EDIABAS | 0xDBE1 |
| --- | --- | --- |
| `0F1060` | `DSC_01` | ✓ |
| `0F1620` | `DSC_25` | ✓ |
| `0F1860` | `DSC_25` | ✓ |
| `0F18F0` | `DSC_25` | ✓ |
| `0F1970` | `DSC_I1` | ✓ |
| `0F1BD0` | `DSC_10` | ✓ |
| `0F1C50` | `DSC_I1` | ✓ |
| `0F1CE0` | `DSC_I1` | ✓ |
| `0F1F30` | `DSC_25` | ✓ |
| `0F2100` | `DSC_G11` | ✓ |
| `0F2500` | `IB_G05` | ? |
| `0F2510` | `DSC_G20` | ✓ |
| `0F2850` | `DSC_G30N` | ✓ |
| `0F29F0` | `IB_I20` | ? |
| `0F2CE0` | `IB_G2X` | ? |

### LMV

| ID | EDIABAS | Заданный / Requested | Фактический или оценочный / Actual or estimated | Статус / Status |
| --- | --- | --- | --- | --- |
| `0F1480` | `LMV_01` | `4002` | `4003` | `4004` |
| `0F2180` | `LMV_G11` | `DB32` | `DB32` | `DFEA` |
| `0F2190` | `LMV_F45` | `DB31` | `401D` | `4034` |
| `0F29D0` | `LMV_U06` | ? | ? | ? |
| `0F29E0` | `LMV_G70` | ? | ? | ? |

**Только чтение, офлайн.** Для G11 и F45 нет ответов с машины. Байты состояния F15 нельзя переносить на другие варианты. Наличие описания в EDIABAS не гарантирует доступность через MOST.

- **G11** · `LMV_MOMENT` возвращает фактический момент на переднюю ось, его квалификатор, заданный момент и его квалификатор. Оба момента знаковые, шаг 0,25 Н·м. `DFEA` содержит сервисные признаки, включая аварийный режим и защиту.
- **F45** · `LMV_SOLLMOMENT` возвращает заданный момент, `MOMENT_ESTIMATED` — оценку фактического. Оба беззнаковые, шаг 1 Н·м. В описании `4034` флаг связан с сервисной командой. Он не подтверждает положение муфты независимо от команды. Ноль не доказывает замыкание.
- **LMV_01 / LMV_84** · В трёх файлах LMV_01 и четырёх LMV_84 совпадают запросы чтения трёх параметров. В данной версии T_GRTB нет отдельного ID группы G_LMV для LMV_84.

**Offline read reference.** No G11 or F45 vehicle responses yet. Do not reuse F15 status bytes. MOST access remains unverified.

- **G11** · `DB32` reports actual front axle torque, its qualifier, requested torque and its qualifier. Both torque fields are signed, 0.25 Nm per count. `DFEA` contains service qualifiers including fallback and protection.
- **F45** · Requested and estimated torque are unsigned, 1 Nm per count. The open flag reflects a service command. It cannot independently verify clutch position. Zero does not establish engagement.
- **LMV_01 / LMV_84** · Three LMV_01 files and four LMV_84 files share the three read requests. This T_GRTB has no separate G_LMV ID for LMV_84.

### EGS

| ID | EDIABAS | 0xDA2E | 0xDA27 | 0x4001 |
| --- | --- | --- | --- | --- |
| `0F1270` | `GS100A` | ✓ | ✓ | ✓ |
| `0F14B0` | `GSB231` | ✓ | ✓ | ✓ |
| `0F14B8` | `GKEB23TU` | ✓ | ✓ | ✓ |
| `0F1870` | `DKG_10` | — | — | — |
| `0F1890` | `GKEHY23` | ✓ | ✓ | ✓ |
| `0F1C80` | `GSAW01` | ✓ | — | — |
| `0F1F20` | `GKEG3HY` | ✓ | ✓ | ✓ |
| `0F21D0` | `GSZFB1` | ✓ | — | — |
| `0F21E0` | `GSZFBHY1` | ✓ | — | — |
| `0F2380` | `GSGE01QT` | ✓ | — | — |
| `0F2388` | `GSGE01QW` | ✓ | — | — |
| `0F23A0` | `GSAW02FH` | ✓ | — | — |
| `0F23A8` | `GSAW02FP` | ✓ | — | — |
| `0F25D0` | `GSZFBCE` | ✓ | — | — |
| `0F28F0` | `GSGE02QZ` | ? | ? | ? |
| `0F2900` | `GSGE02HY` | ? | ? | ? |
| `0F2D60` | `GSZF04GA` | ✓ | — | — |
| `0F2D70` | `GSZF04GD` | ✓ | — | — |
| `0F2D80` | `GSZF04GF` | ✓ | — | — |

</details>
