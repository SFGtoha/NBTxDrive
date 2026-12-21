# NBTxDrive · Compatibility / Совместимость

[English guide](README.md) · [Инструкция на русском](README.ru.md) · [Report / Отправить отчёт](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml)

## Поддерживаемые комбинации ПО / Supported software combinations

**Обычная BMW NBT · Original BMW NBT only**

**Verified** означает совпадение всех обязательных ID (для 40e также EME) с одной из разрешённых комбинаций. В последнем столбце указано, что именно проверили на каждом автомобиле. Для F10, 428i и F15 30d 2016 года подтверждения переключений пока нет.

**Verified** means that all required IDs (including EME for the 40e) match a supported software combination. The last column lists the tests completed on each car. Switching is still unconfirmed on the F10, 428i and 2016 F15 30d.

[DSC](#dsc) · [LMV](#lmv) · [EGS](#egs) · [Проверка P / Park detection](#gsb231)

| BMW | Head unit / ГУ | DSC | LMV | EGS | Test / Проверка |
| --- | --- | --- | --- | --- | --- |
| X5 F15 · 2014 | NBT_M15392A | `0F1BD0` | `0F1480` | `0F14B0` | Developer vehicle / Автомобиль разработчика |
| X5 F15 30d xDrive · 2016 | NBT_L15325B | `0F1BD0` | `0F1480` | `0F14B8` | **Verified** · Подтверждено чтение в P на месте. ON/OFF не проверяли. / Stationary P reading confirmed. ON/OFF untested. [#5](https://github.com/SFGtoha/NBTxDrive/issues/5#issuecomment-7870641218) |
| X5 F15 xDrive40e · 2016 | Штатная NBT, версия неизвестна / Original NBT, version unknown | `0F1BD0` | `0F1480` | `0F1F20` | **Verified** · EME_F18 `0F1DE0`. Владелец [подтвердил в #8](https://github.com/SFGtoha/NBTxDrive/issues/8#issuecomment-7881520635), что меню и переключения работают. Приложены три замера READY, логов переключений нет. / The owner [confirmed in #8](https://github.com/SFGtoha/NBTxDrive/issues/8#issuecomment-7881520635) that the menu and switching work. The report includes three READY snapshots but no switching logs. |
| X3 F25 xDrive · 2013 | Original NBT · HU_NBT SWFL `003.009.004` | `0F1620` | `0F1480` | `0F14B0` | ON и OFF проверены на месте в P с работающим двигателем. Владелец также подтвердил успешные ходовые испытания на площадке по электронной почте. / ON and OFF passed while stationary in P with the engine running. The owner also confirmed successful driving tests on a test lot by email. [#4](https://github.com/SFGtoha/NBTxDrive/issues/4) |
| 5 Series F10 535i · 2012 | NBT · версия неизвестна / version unknown | — | — | — | Владелец подтвердил установку и работу. Лога и ID нет, оба направления отдельно не проверены. / Owner confirmed installation and operation. No log or IDs supplied. Individual switching directions unconfirmed. |
| 5 Series F10 · 2013 | Штатная NBT, версия неизвестна / Original NBT, version unknown | `0F1BD0` | `0F1480` | `0F14B0` | Владелец подтвердил работоспособность. ID указаны со слов владельца, диагностический лог не предоставлен. / Owner confirmed it works. IDs are owner-reported. No diagnostic log was provided. [#7](https://github.com/SFGtoha/NBTxDrive/issues/7#issuecomment-7871070252) |
| 5 Series F11 530d xDrive · 09/2015 | `NBT_O16255A` | `0F1BD0` | `0F1480` | `0F14B0` | **Verified** · v0.2.2, P, 0 km/h. Блоки подтвердили два цикла OFF → ON, фактическое отключение передней оси пока не подтверждено. / ECU responses confirmed two OFF → ON cycles. Physical disengagement remains unconfirmed. [#11](https://github.com/SFGtoha/NBTxDrive/issues/11#issuecomment-7916080244) |
| 5 Series F11 530d xDrive · 2016 | `NBT_016255A` (as reported) | `0F1BD0` | `0F1480` | `0F14B0` | **Verified** · v0.2.1, P, 0 km/h, 0 rpm, `01 / E0`. Проверены чтение и автоопределение порта 31. Переключения только в модифицированной версии владельца. / Readout and Auto on port 31 confirmed. Switching reported only on a custom build. [#10](https://github.com/SFGtoha/NBTxDrive/issues/10#issuecomment-7915822769) |
| 428i xDrive · 2014 | `NBT_H14174A` | `0F1860` | `0F1480` | `0F14B0` | **Verified** · DSC / LMV `00 / 60` (0 rpm) → `01 / 20` (819 rpm, P, 0 km/h). Кузов уточняется / Chassis code pending. [#2](https://github.com/SFGtoha/NBTxDrive/issues/2#issuecomment-7870645609) |
| 4 Series F32 428i xDrive · 2014 | `NBT_L15184A` | `0F1860` | `0F1480` | `0F14B0` | **Verified** · v0.2.1, P, 0 km/h. DSC / LMV `01 / 20` → `00 / 28` → `01 / 20`. Владелец подтвердил работу обоих режимов. В логе два цикла OFF → ON, 1,04–1,06 с на команду. После установки NBT перезагрузили вручную. / Owner confirmed both modes. Log shows two OFF → ON cycles, 1.04–1.06 s per command. NBT required a manual restart after installation. [#13](https://github.com/SFGtoha/NBTxDrive/issues/13) |
| 4 Series F32 xDrive · year unknown / год неизвестен | NBT · version unknown / версия неизвестна | `0F1860` | `0F1480` | `0F14B0` | **Verified** · v0.2.0, P, 0 km/h. DSC / LMV `00 / 28` → `01 / 20` → `00 / 28`. Обе команды приняты. Владелец подтвердил отключение, отметил задержки и разовую ошибку опроса вне двух записей. / Both commands accepted. Owner reports disengagement, delays and one polling error outside the two records. |
| 3 Series GT F34 xDrive · 2015 · N26 | Original NBT, version unknown / Штатная NBT, версия неизвестна | `0F1860` | `0F1480` | `0F14B0` | **Verified** · v0.2.0, P, 0 km/h. DSC / LMV `01 / 20` → `00 / 28` → `01 / 20`. Обе команды приняты на месте, отключение передней оси не подтверждено. / Both commands were accepted at rest. Front axle disengagement remains unconfirmed. [Лог / Log](https://github.com/SFGtoha/NBTxDrive/issues/3#issuecomment-7873161365) · [#3](https://github.com/SFGtoha/NBTxDrive/issues/3#issuecomment-7873303528) |

> **F15 · GSB231** — Проверка P в v0.1.3-beta ненадёжна. Обновитесь до v0.1.4.
>
> **F15 · GSB231** — The Park check in v0.1.3-beta is unreliable. Update to v0.1.4.

## BMW X5 xDrive40e · READY

С версии v0.2.0 при открытии меню на 40e плагин читает READY из EME. Если после открытия состояние изменилось, выйдите из меню и откройте его снова. На машине из #8 при выключенном ДВС и нулевых оборотах EME различал зажигание без READY и активный READY. При работающем ДВС (1199 об/мин) READY также был активен. Если EME не отвечает, плагин показывает «READY недоступен». Владелец проверил отображение статуса во всех трёх состояниях на тестовой сборке.

Starting with v0.2.0, opening the 40e menu reads READY from the EME. Reopen the menu to refresh it. In #8, the EME distinguished ignition on without READY from READY at zero RPM. READY was also active with the petrol engine running at 1,199 RPM. A missing EME response shows “READY unavailable”. The owner confirmed the menu display in all three states on the test build.

Для 40e нужны READY, скорость 0 и селектор в P. Проверка P обязательна. Плагин повторно читает EME перед переключением. Нулевые обороты бензинового двигателя допустимы только при активном READY на этом профиле.

The 40e requires READY, zero speed and Park. The Park check is mandatory. The plugin reads EME again before switching. Zero petrol engine RPM is allowed only with READY active on this profile.

## Ждём логи / Awaiting logs

Эти сообщения не меняют список разрешённых комбинаций. / These reports do not change the verified ID list.

- [#9](https://github.com/SFGtoha/NBTxDrive/issues/9) · F15 2016. Уточняем DSC 0F18D0 или 0F1BD0. / DSC ID pending confirmation.
- [#9](https://github.com/SFGtoha/NBTxDrive/issues/9) · 535d 2013, NBT_O16255A. Нужны кузов и ID блоков. / Chassis and ECU IDs pending.


## Как читать таблицу

Сравните все три строки **Check compatibility**. Кузова и года выпуска для проверки недостаточно. В таблице приведены идентификаторы ПО блоков. Также их можно посмотреть в разделе идентификации DSC, LMV и EGS в ISTA или EDIABAS.

- **Установка.** При отсутствии любого ID установщик блокирует установку. Для другой полностью прочитанной комбинации он запрашивает подтверждение.
- **Переключение.** С версии v0.1.3-beta плагин повторно проверяет все обязательные ID перед каждым переключением. При несовпадении хотя бы одного ID доступна только диагностика. Если блок не ответил, переключение блокируется.
- **Результат тестов на X5 F15 2014 года.** На стоянке и закрытой площадке проверили оба режима. В OFF машина вела себя как заднеприводная. После возврата в ON журнал показал DSC `01` и LMV `20`. Предупреждения описаны в [инструкции](README.ru.md).

К отчёту обязательно приложите файл `.log` из установщика. Нажмите **Сохранить логи** на стоянке в P. На 40e укажите, горит ли READY и работает ли ДВС. Укажите модель, год, версию NBT и три ID. Если блок не ответил, напишите `Unknown`. Не переключайте привод для отчёта.

## How to read the table

Compare all three software IDs from **Check compatibility**. Cars of the same year and chassis can have different software. You can also read the IDs from the DSC, LMV and EGS identification screens in ISTA or EDIABAS.

- **Installation.** Any missing ID blocks installation. A fully identified, untested combination requires confirmation.
- **Switching.** Starting with v0.1.3-beta the plugin checks all required IDs before each switch. A mismatch allows diagnostics only. A missing ID blocks switching.
- **Test results.** Stationary and closed-course tests on the 2014 X5 F15 showed rear-drive behavior in OFF. Returning to ON restored DSC `01` and LMV `20` in the log. See the [guide](README.md) for observed warnings.

A `.log` attachment is required. Click **Save logs** while parked in P. For the 40e, report whether READY was displayed and whether the petrol engine was running. Include the vehicle, year, NBT version and three IDs. Use `Unknown` for missing IDs. Please do not switch modes for a report.

## EDIABAS · Диагностические данные / Diagnostic reference

Каждая строка описывает один блок. Сравните ID из Check с соответствующим разделом. Только верхняя таблица перечисляет испытанные автомобили. Совпадения из разных строк не подтверждают совместимость автомобиля, доступность через MOST или возможность переключения. Проект предназначен для обычной NBT.

Each row describes one ECU. Look up each Check ID in its section. Only the first table lists tested vehicles. Combining rows cannot establish vehicle compatibility, MOST access or switching support. Original NBT only.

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

На X5 F15 2016 года с EGS `0F14B8` при 708,5 об/мин и 0 км/ч ответ в P совпал с ответом GSB231 на X5 F15 2014 года — `62 DA 27 00 01 00 00 00 00`. Для проверки P требуется полное совпадение. Данные для R, N и D на этой машине пока не получены. Статус **Verified** разрешает переключение для указанной комбинации ПО при выполнении условий плагина. Само переключение на этом автомобиле пока не проверяли.

On the 2016 X5 F15 with EGS `0F14B8`, the P reading at 708.5 rpm and 0 km/h matched the 2014 GSB231 response exactly. The Park check requires the full frame shown above. No R, N or D samples are available for this car. **Verified** allows this software combination to switch modes when the plugin conditions are met. Switching on this vehicle remains untested.

### GSB231

В v0.1.3-beta `DA2E` возвращал `00 01` в P, N и D. В v0.1.4 на F15 с EGS `0F14B0` проверка по `DA27` подтверждала P и блокировала R, N и D. Она включена по умолчанию и отключается в настройках. `DA27` показывает индикацию селектора. Механическое зацепление блокировки отдельно не проверялось.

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
