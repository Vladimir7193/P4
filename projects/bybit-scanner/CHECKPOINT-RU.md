# Bybit Scanner — checkpoint кода, 11.12.2026

## Актуализация 18:17 UTC

Финальная повторная проверка выполнена: **457 tests OK** без clock offset; повторный invariance текущего engine **PASS** с исходными/current SHA; baseline raw 3 stale-clock fixture failures, baseline test-only +1000 monotonic **440 OK**. Inline JS syntax PASS, пересобранный patch чисто применяется к original ZIP. Production overlay сохранён без новых изменений; verify_invariance.py дополнен provenance. Подробности и ограничения: [FINAL-VALIDATION-2026-12-11-RU.md](FINAL-VALIDATION-2026-12-11-RU.md), результаты `results/revalidated-2026-12-11/manifest.json`. Старый текст ниже — исторический checkpoint до повторной проверки; фраза о невыполненном 457-прогоне больше не актуальна. Пользователь разрешил подготовить публикацию docs/patch/results только в рабочую ветку; ожидается tool approval, никакого main/PR/merge/deploy/live. Сохранение сделано до пользовательского порога 300 credits.

**Сохранение текущего кода по просьбе Владимира. Не выпуск и не deployment.**

Рабочая ветка: `tasklet/event-semantics-latency-2026-12-11`. Main/PR/merge/deploy не изменять. Live Bybit/Telegram/прокси и autoorders запрещены. Разрешены этап A и измерительная часть C полного ТЗ, без изменения торговых правил.

## База и размещение

Восстановлено с нуля по сохранившимся вложениям. Предыдущей новой реализации не обнаружено: исходно рабочая ветка и main были на `b68017914d9ab689445f4c9de274b617609003f4`. Первый документационный checkpoint: `efaaf20ef414a0f1d454807b34c116dbe0d4925f`.

Приоритет у содержимого `Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip`, SHA256 `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`, внутренняя папка `Bybit-Scanner-MANUAL-MTF`. Корневой исторический код repo не подменён. `implementation/` — overlay к этому ZIP, не самостоятельная полная установка. `prepare_worktree.py` создаёт новую изолированную копию из проверенного ZIP и накладывает overlay.

## Сохранённая реализация

- Отдельные `manual_candidate`, `baseline_code_entry`, experimental P3/MTF assessments, notification. Кодовый триггер не авторски подтверждённая сделка и не fill.
- Schema/rules/code/input hashes; UTC/anchor; frozen inputs в отдельной SQLite таблице и evidence export. Evidence локальной линии: anchors/availability, previous/reference close, проекции; верхняя линия отдельно experimental P3. Degree неизвестен/null. Legacy evidence/version/times остаются unknown/null и не реконструируются.
- SQLite journal: создание события/длина очередей, переходы delivery, enrichment start/end, каждая попытка отправки и outcome, retry_after, request invocation/response/ACK когда действительно наблюдались. ContextVar различает local configuration failure, API acceptance/rejection, 429, timeout/transport unknown без токенов/URL.
- Durable ACK сохраняет factual acceptance в API/export даже при crash до обновления legacy delivery. Исходная restart/retry policy не изменяется; lifecycle status остаётся отдельным. Delete triggers не позволяют reused row id унаследовать старый ACK/input.
- Единая projection для status/API/export/UI; старые wire `delivery` оставлены совместимыми. API acceptance не доставка/прочтение/исполнение.
- `/api/export` совместимый список baseline; `/api/events-export` оба потока; `/api/latency-export` журнал+percentiles; `/api/evidence-export` frozen input prefixes.
- Новые сетевые вызовы не добавлены. Торговые формулы/gates, entry/SL/TP, P3/MTF, ordering/TTL/retry не менялись. Две stale-clock fixtures исправлены только в тестах (`monotonic()-1000` вместо 0), production guard не ослаблен.

## Реально выполненные проверки этого checkpoint

- Baseline: **440 OK**, с test-runner-only `monotonic+1000` (прежняя оговорка low uptime); `results/baseline-440-clock-offset.log`.
- Промежуточная patched версия: **455 OK**, network-denying offline runner; `results/intermediate-455-tests.log`. После этого дополнены metadata/2 теста; этот полный лог не выдаётся за финальный прогон текущих 457.
- Текущий контракт: **17 OK**, включая legacy/new, restart, durable-ACK crash-window, 429/failed/unknown, local credential failure, mock Telegram parsing, отмену попытки, immutable inputs, exports и loopback HTTP routes, reused IDs; `results/current-17-contract-tests.log`.
- Invariance: **1490 entry comparisons (150 positive), 864 setup comparisons, 680 sequential complete-market prefixes, 2 frozen-prefix checks — PASS**. Исходные поля и причины отказа совпадают после исключения добавленной evidence; synthetic, не реальная статистика рынка. `results/invariance.json`.
- JS source syntax `node --check` — PASS. Браузер не запускался.
- Независимый read-review выявил 2 semantic bugs (ACK restart projection и api_failed при локальном отказе); оба исправлены и follow-up reviewer подтвердил исправления. Это не замена тестам.

## Что НЕ проверено / ограничения

- **Финальный полный 457-test прогон текущего snapshot ещё не выполнен.** Следующее действие — он и повтор invariance после последней metadata правки, затем финальный отчёт/patch hashes.
- Нет Windows/BAT, реального браузера desktop/mobile, 100-pair нагрузки, live reconnect/Bybit/Telegram/proxy; не заявлять готовность к эксплуатации.
- Нет bid/ask/depth: entry остаётся прошлым close, executable entry/fill unknown. Latest received market message — не доказанная причинная метка свечи/триггера; exact event-linked exchange_event_at/received_at остаются null, доступный latest-message snapshot помечен отдельно.
- Времена стеновых часов — corrected exchange-clock estimate, при restart без синхронизации local estimate. Длительности внутри процесса — monotonic. Отрицательные wall-deltas исключаются с отдельным счётчиком, неизвестное не заменяется нулём. Queue-to-attempt включает enrichment/retries, не чистое ожидание. API invocation не доказанное время socket write. API request durations — до полученного body либо ошибки; cancelled requests могут не иметь длительности.
- Percentiles на synthetic тестах не оценивают реальные рыночные задержки. Новые hashing/SQLite writes сами добавляют overhead, live impact не измерен.
- Авторские правила не верифицированы; модель исполнения/доходность не реализована. Текущие 100 кандидатов не использовались для доходности/настройки. Утраченные документы не запрашивать.
- MTF reference 7м (last1m в исходнике) не менялся; отдельное решение пользователя.

## Продолжить

```sh
python projects/bybit-scanner/prepare_worktree.py --source Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip --destination /tmp/bybit-isolated
cd /tmp/bybit-isolated/Bybit-Scanner-MANUAL-MTF
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run_offline_tests.py
# invariance требует отдельно распакованный неизменённый ZIP:
.venv/bin/python verify_invariance.py /path/to/original/Bybit-Scanner-MANUAL-MTF/engine.py
```

Не запускать `server.py`, START/BAT или live paper/shadow без отдельного согласования. `observation.patch` накладывается только на внутреннюю папку исходного ZIP (`patch -p1`). Не заменять установленный data/settings. Для отката сначала backup SQLite: новый журнал/таблицы/триггеры требуют осознанной миграции, простое удаление overlay не считается проверенным rollback.
