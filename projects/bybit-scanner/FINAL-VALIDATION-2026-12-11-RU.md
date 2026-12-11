# Итог повторной offline-проверки 11.12.2026

**Проверенный checkpoint, не выпуск и не разрешение эксплуатации.** Восстановлен сохранённый overlay GitHub ad983615; production implementation не потребовал исправлений в этой сессии. Добавлены provenance пути/SHA в differential runner, актуальные документы, результаты и пересобранный patch.

## Результаты

| Проверка | Результат |
|---|---|
| Полный текущий suite | **457 tests OK**, 11.367s, без clock offset |
| Исходный baseline raw | 440 tests, 3 fixture failures: stale_clock, каскадный stale_minutes, native clock |
| Baseline с test-only monotonic+1000 | **440 tests OK**, 10.615s; production не менялся |
| Differential текущего engine | **PASS**, 1490 entry comparisons (150 positive), 864 setup, 680 sequential prefixes, 2 frozen-prefix checks |
| Inline JS | `node --check` PASS |
| Patch | Чисто применён `patch -p1` к новой распаковке original ZIP |
| Независимый read-review | Существенных конкретных ошибок не найдено; static review, не повтор полного suite |

Среда: Linux, Python 3.13.5, aiohttp 3.14.5; точные SHA/Node version — `results/revalidated-2026-12-11/manifest.json`. Системный Python 3.15 не имел aiohttp: первый неуспешный прогон сохранён отдельно и не скрыт. Зависимости установлены в изолированное тестовое окружение; это не добавление запросов продукта. Тестовый runner блокирует non-loopback connect/connect_ex и внешний DNS; mock Telegram/Bybit и loopback HTTP fixtures, без реальных учётных данных.

Актуальный invariance JSON содержит пути и SHA baseline/current engine и самого runner; результат заново вычислен из текущей изолированной копии, не скопирован из старого snapshot. Patch SHA256 `2fd81200199ec7e49932a16ac79d69195aa9a2e498ad27c3e9c9d7d577f4309d`.

## Охват

17 контрактных тестов внутри 457 покрывают new/legacy, restart, crash-window ACK, errors/429, local configuration, cancellation, immutable inputs, reused IDs, экспорты и loopback routes. Независимый static review сравнений server/engine/index/event_contract/manual_timeframes не нашёл изменений entry/SL/TP/RR/P3, MTF gating, queue order/TTL/retry. Единственная новая правка к восстановленному overlay — provenance в verify_invariance.py (тестовый инструмент).

## Ограничения и остаток

Не проверены Windows/BAT, browser desktop/mobile, 100-pair нагрузка, live reconnect, Bybit/Telegram/proxy. Не измерен live overhead hashing/SQLite; wall clock corrections могут искажать межэтапные wall-deltas, отрицательные исключаются с count. Queue-to-attempt включает enrichment и retries, не чистое ожидание scheduler. API invocation не socket write; response наблюдается после body parsing, не на сетевой границе. Exact causal market timestamps остаются unknown; latest-message snapshot не подменяет их. Нет bid/ask/depth, executable price/fill или доходности. Synthetic percentiles не являются оценкой реальных задержек. Авторские правила не верифицированы. MTF reference 7м last1m оставлен исходным; его изменение требует отдельного решения.

SQLite новые observation tables/triggers требуют backup и осознанной migration/rollback; простое удаление overlay не является проверенным откатом. Установленные данные/settings не трогались. GitHub публикация документации/patch/checkpoint разрешена пользователем только в рабочую ветку и ожидает tool approval; main/PR/merge/deploy не выполнялись.
