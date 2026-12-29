# Changelog / История изменений

## v0.3.1 — 2026-12-29

### Русский

- Установщик Windows на Qt с разделами «Установка», «Диагностика» и «Настройки». В настройках можно изменить имя пользователя SSH и вручную указать порт. Пустое поле оставляет режим «Авто».
- Логи NBT и локальный журнал установщика сохраняются отдельно. После записи и проверки файлов установщик предлагает перезапустить NBT. Если файлы уже совпадают, он сообщает об этом.
- Исправлена проверка Etch ID на NBT без `wc`, `printf` или временного каталога `/tmp` (#12). При неполной проверке установка останавливается.
- Исправление Etch ID также входит в сборки macOS с прежним интерфейсом.

### English

- Windows installer rebuilt with Qt and dedicated Installation, Diagnostics and Settings pages. Settings supports a custom SSH username and port. Leave the port blank for Auto.
- Export NBT logs and the local installer journal separately. The installer offers to restart NBT after writing and verifying the files. If the files already match, the installer reports that result.
- Fixed Etch ID checks on NBT units without `wc`, `printf` or `/tmp` (#12). Installation stops if the ID scan is incomplete.
- The macOS installers include the same Etch ID fix and retain their existing interface.

## v0.3.0 — 2026-12-28

### English
- Redesigned Windows/macOS installer: one Connect action, persistent SSH session, automatic compatibility identification, concise status cards and English/Russian guides.
- Desktop update card checks GitHub releases at startup and can download and launch a verified platform-specific ZIP after confirmation. The previous desktop copy remains available; this does not update the NBT automatically.
- Integrated independent SSH access companion for authorized original NBT over local ENET; no separate Python setup. Full ZIP includes its corresponding source and license.
- Detect installed Etch ID conflicts and select/preserve an available ID rather than overwriting another plugin. Abort if manifest inventory is incomplete.
- Improved SSH authentication/reconnect diagnostics, safe creation of a missing Plugins directory, file verification and session logs (#17, #18).
- Add isolated MOST 4.4→4.3 fallback only before diagnostic requests when the first client cannot attach; report connection and ECU identification separately.
- Documentation-based experimental manual gearbox support (#16), with positive gearbox identification and mandatory neutral/engine/stationary safeguards; keep existing automatic/hybrid checks.
- Additional bounded read-only observations after accepted switching for the F30 discrepancy (#14). An ECU acknowledgement does not prove physical disengagement. Offline Save logs analyzer and separate read-only MOST probe improve investigations.
- Synchronize native payload and desktop version; refresh compatibility evidence and documentation.

**Important:** this release has not been tested on a vehicle as a whole. Manual gearbox support, MOST 4.3 fallback, alternative Etch IDs and integrated SSH access are not hardware-verified. Unknown or invalid results must not be interpreted as successful switching. Keep normal AWD if uncertain; do not suppress stability warnings. macOS applications are not notarized. Original NBT only, not NBT EVO.

### Русский
- Новый лаконичный установщик Windows/macOS: подключение, автоматическая проверка совместимости, сохранение SSH-сеанса, отдельные карточки статуса и обновлений.
- Проверка обновлений при запуске и загрузка проверенного ZIP для своей ОС с запуском новой копии после подтверждения. Старая копия сохраняется; NBT не обновляется автоматически.
- Встроенный независимый SSH-компонент для авторизованного доступа к оригинальной NBT по ENET, без отдельного Python. В архиве прилагаются лицензионные материалы и исходники компонента.
- Обнаружение конфликтов Etch ID и выбор свободного ID без изменения чужих плагинов; при неполном инвентаре запись блокируется.
- Улучшения авторизации, восстановления SSH, проверок файлов и создания отсутствующего Plugins (#17, #18).
- Осторожный резервный MOST 4.3 при отсутствии подключения 4.4 до запросов ECU; раздельная диагностика SSH, MOST и блоков.
- Экспериментальная поддержка МКПП по документации (#16) с положительным определением типа КПП и обязательными условиями безопасности; штатная проверка АКПП/гибридов сохранена.
- Дополнительные наблюдения после принятой команды для F30 (#14), офлайн-анализатор Save logs и отдельная read-only диагностика MOST. Подтверждение команды не равно физическому отключению.
- Синхронизация версий, актуализация матрицы и инструкций.

**Важно:** новая версия целиком ещё не проверена на автомобиле. МКПП, MOST 4.3, альтернативные ID и встроенное открытие SSH пока не подтверждены аппаратно. При неопределённом результате оставляйте штатный полный привод, не подавляйте предупреждения DSC. Mac-приложения не нотаризованы. Только оригинальный NBT, не NBT EVO.
