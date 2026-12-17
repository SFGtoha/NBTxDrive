# NBTxDrive · Compatibility / Совместимость

[English guide](README.md) · [Инструкция на русском](README.ru.md) · [Report / Отправить отчёт](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml)

| BMW | Head unit / ГУ | DSC | LMV | EGS | Test / Проверка |
| --- | --- | --- | --- | --- | --- |
| X5 F15 · 2014 | NBT_M15392A | `0F1BD0` | `0F1480` | `0F14B0` | Developer vehicle / Автомобиль разработчика |

## Как читать таблицу

Сравните все три строки **Check compatibility**. Кузова и года выпуска для проверки недостаточно. В таблице приведены идентификаторы ПО блоков. Также их можно посмотреть в разделе идентификации DSC, LMV и EGS в ISTA или EDIABAS.

- **Установка.** При отсутствии любого ID установщик блокирует установку. Для другой полностью прочитанной комбинации он запрашивает подтверждение.
- **Переключение.** Плагин отдельно проверяет DSC `0F1BD0` и LMV `0F1480`. Другие версии этих блоков дадут `unsupported` даже после подтверждения установки. Другая версия EGS остаётся непроверенной.
- **Результат тестов.** На стоянке и закрытой площадке проверили оба режима. В OFF машина вела себя как заднеприводная. После возврата в ON журнал показал DSC `01` и LMV `20`. Предупреждения описаны в [инструкции](README.ru.md).

Для новой комбинации достаточно прислать результат проверки. Укажите модель, год, версию NBT и три ID. Если блок не ответил, напишите `Unknown`. Для статуса «проверено» нужен отчёт владельца о работе обоих режимов и результате возврата в ON.

## How to read the table

Compare all three software IDs from **Check compatibility**. Cars of the same year and chassis can have different software. You can also read the IDs from the DSC, LMV and EGS identification screens in ISTA or EDIABAS.

- **Installation.** Any missing ID blocks installation. A fully identified, untested combination requires confirmation.
- **Switching.** The plugin separately requires DSC `0F1BD0` and LMV `0F1480`. Other DSC or LMV versions return `unsupported` even after installation was confirmed. A different EGS version remains untested.
- **Test results.** Stationary and closed-course tests on this vehicle showed rear-drive behavior in OFF. Returning to ON restored DSC `01` and LMV `20` in the log. See the [guide](README.md) for observed warnings.

Check-only reports are welcome. Include the vehicle, year, NBT version and three IDs. Use `Unknown` for missing IDs. A tested entry requires an owner report covering both modes and the readback after returning to ON.
