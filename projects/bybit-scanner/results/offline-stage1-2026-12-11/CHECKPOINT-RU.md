# Stage 1: offline missed-prefix / latency — начальный checkpoint

Разрешение Владимира: только этап 1, 11.12.2026. HEAD перед началом подтверждён: `01d8789957ca9650cc99f5d5887c5a70f66b121d`, ветка `tasklet/event-semantics-latency-2026-12-11`.

План: переиспользовать существующий AST scheduler7 harness с настоящими evaluate/entry/SQLite; добавить SHORT, generation/reset и controlled burst сценарии. Затем ограниченный синтетический 100-symbol workload, одинаковые входы telemetry on/off, измерение monotonic durations/event-loop lag и export/retention, раздельные identity/attempt denominators. Setup discovery, evidence sink и транспорт остаются заглушками; сервер не импортируется и не запускается. Внешние socket connect/DNS запрещены до импорта модулей.

Production logic/tests/patch, TTL, queue policy, filters, stale policy не изменяются. Нет live Bybit/Telegram/proxy, торговли, PR/main/merge/deploy. Новый stale-policy этап не разрешён. Нет обещания precision/recall/PnL или production SLA. Fake-clock deltas не выдаются за реальные latency.

Последний handoff базы: `PACKAGING-REPAIR-HANDOFF-RU.md` (482 OK — записанное прежнее свидетельство, не новый прогон). Обнаруженные ранее fixture/packaging blockers закрыты. Accounting v1 и bounded100 pure experiment уже существуют; новый этап измеряет отсутствовавшие scheduler/workload/on-off/export аспекты, не реализует accounting заново.

Исходный ZIP SHA256 проверен: `cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca`; из него извлечены только divergence.py, p3_assessment.py, test_engine.py. Server/engine/scan_observation — canonical overlay указанного SHA. Секреты/settings/data не извлекались.

Этот checkpoint — подготовка, результатов пока нет. Исполнение и финальные hashes/окружение/ограничения будут сохранены отдельным commit с резервом до 380 credits. Отчёт и latest handoff — после узкого прогона, без расширения scope.
