# Финальный checkpoint: A + bounded queue, offline candidate

12.12.2026. Source HEAD ba70db30090ea9dbd4efdf291ab9f1a41bcb0c62, ZIP cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca. Исходный ZIP и20 overlay hashes проверены. Branch tasklet/event-semantics-latency-2026-12-11; main не изменялся. Первый progressive commit34018cb5c029d613897e6eb027f4d04d9e126073.

## Что сделано
- Реальная регрессия async manual path исправлена: independent7м candidate не блокируется unknown15s, его minute/history/clock guards сохранены.
- Downstream fixtures теперь явно materialize через put, non-flat minutes имеют valid positive volume. Pure setup_7m stub — только в policy unit fixtures; supplied analysis не обход temporal gate. Проверки не удалялись.
- Дополнен temporal invalid-revision guard: invalid->original-valid ABA также инвалидирует inflight snapshot.
- Bounded latest-pending queue max100: отдельный captured context/immutable ticket identity, explicit pending supersession/overload counters. Не unbounded backlog и не historical catch-up. Newer pending symbol ticket заменяет старый с сохранением FIFO позиции; inflight не заменяется. Unknown admitted work не upgraded незаметно. Existing equality/freshness/TTL/claim/dedup сохранены. Это инженерная политика потерь, НЕ lossless recall fix.

## Новые результаты проверки
- Полный suite **535/535 OK** после изменений (изначально524:19 failures18 errors; после regression исправления524/524). Python3.15.1,aiohttp3.14.5. Offline runner запрещает non-loopback DNS/connect на Python уровне, не OS isolation. Package install был отдельно до тестов.
-7 отдельных A tests: real setup/entry engine без detector stubs,8 direction/midnight/sync/async combinations, future-minute exclusion from setup/ATR/SL/RR, correction ABA, invalid ABA, REST warm+DB15s reload unknown, stream generation/capacity unknown, invalid volume. Synthetic complete-market, НЕ recording реального потока.
-4 queue tests: deterministic1/25/100 symbols, supersession/overload/duplicate/inflight ticket, real fresh positive vs stale rejection, unknown ticket не становится входом. Эти functional tests НЕ throughput/endurance benchmark.
- Canonical engine invariance against separately extracted original engine: PASS1490 entry comparisons/150positive,864setup,680full-prefix,2frozen-prefix. Original fields/reasons совпадают после удаления добавленного trigger_evidence. Это не equality поведения старого и нового Scanner: временной контракт намеренно другой.
- Чистый ZIP-кандидат: runtime+tests+required research fixture+launchers, без settings/БД/venv/media/старых QA results. Manifest SHA256 и deterministic ZIP timestamps; проверяется повторным unpack+full suite. Статус окончательной unpack проверки — в FINAL-MANIFEST.json и unpack-535.log.

## Как улучшать качество сигналов
Устранены технические источники несопоставимости: смешение позднего minute horizon со старым15с trigger в entry расчёте; обход provenance supplied analysis; неявная symbol-only очередь заменена явной admission policy. Это улучшает воспроизводимость и контролируемость, но НЕ доказывает уменьшение рыночных ложных сигналов или рост прибыли.

Дальше: preregister recorded-stream offline replay с независимым per-close denominator; сравнить baseline/A при одинаковом knowledge snapshot, отмечая unknown/censored/superseded. Измерять eligibility/SL/RR deltas, latency и recall относительно code-reference вместе, а не только число уведомлений. Затем independent setup/anchor/entry labels, chronological development/validation/untouched holdout; сравнивать baseline против ОДНОГО фильтра за раз с coverage, precision/recall и netR после fees/spread/slippage/funding. Close trigger не executable fill; stop/target intrabar ambiguity учитывать явно. Новые RSI/retest/RR thresholds и правила автора не добавлены; fidelity стратегии и прибыльность неизвестны.

## Ограничения / продолжение
НЕ live-certified release. Windows/BAT, перенос реальной БД/rollback, UI browser, actual WS end-to-end и21min endurance matrix не запускались. Текущие A tests дополняют ingestion/recovery suite, но не доказывают весь dependency graph под всеми сбоями. No latency SLA: metadata prune/hash overhead не профилирован. Queue supersedes pending prefixes и reject-new при capacity; оценка потерь требует recorded stream, не green functional tests. Unknown после restart не мигрируется в invented usability.
O1 notifier SQL-fault liveness и O2 durable ACK projection остаются известными P1 OUT OF SCOPE. До практического запуска: независимый review diff+queue policy, WS/finalizer/reconcile causal fault matrix, профилирование deterministic100symbols и отдельно согласованная endurance preregistration, Windows clean install/migration/rollback. Launch/migration/rollback guidance внутри00-CANDIDATE-RU.md. No trading/orders, real Telegram, exchange, proxy, server.start не запускались.

Бюджет: worker251 recorded перед финализацией; остановка с резервом до300worker и общего380. Финальный measured расход сообщит координатор отдельно; не считать это точным итогом.
